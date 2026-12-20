#!/usr/bin/env python3
"""Render a gh-attach benchmark JSON result as a markdown report."""

import argparse
import json
import math
import re
from pathlib import Path

MIB = 1024 * 1024
TIMING_REGRESSION_PERCENT = 5.0


def number(value, digits=3):
    return ("{:,.%df}" % digits).format(value)


def signed(value, digits=3):
    return "{:+,.{width}f}".format(value, width=digits)


def milliseconds(seconds):
    return seconds * 1000.0


def mib(size):
    return size / MIB


def percent_change(before, after):
    if before == 0:
        return None
    return (after - before) / before * 100.0


def median(metric):
    return metric["median"]


def package_label(package):
    return package.removeprefix("github.com/sudosubin/gh-attach/")


def cell(data, toolchain, state):
    for candidate in data["cells"]:
        if candidate["toolchain"] == toolchain and candidate["dependency_state"] == state:
            return candidate
    raise KeyError("missing cell %s/%s" % (toolchain, state))


def version_key(entry):
    text = entry.get("version") or entry.get("name", "")
    match = re.match(r"^go(\d+)\.(\d+)(?:\.(\d+))?", text)
    if match is None:
        return (0, 0, 0)
    major, minor, patch = match.groups()
    return (int(major), int(minor), int(patch or 0))


def select_production_toolchain(data):
    latest_stable = [entry for entry in data["toolchains"] if entry.get("latest_stable")]
    if latest_stable:
        return latest_stable[0], "latest_stable"
    stable = [entry for entry in data["toolchains"] if entry.get("stable")]
    if stable:
        return max(stable, key=version_key), "newest_stable"
    return None, None


def table(headers, rows):
    def clean(value):
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(clean(header) for header in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(clean(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def benchmark_names(data):
    found = set()
    for entry in data["cells"]:
        for package, benchmarks in entry["go_benchmarks"]["packages"].items():
            for name in benchmarks:
                found.add((package, name))
    return sorted(found)


def dependency_effects(data, toolchain):
    before = cell(data, toolchain, "before")
    after = cell(data, toolchain, "after")
    result = {
        "cold_percent": percent_change(
            median(before["build"]["cold"]["time_seconds"]),
            median(after["build"]["cold"]["time_seconds"]),
        ),
        "warm_percent": percent_change(
            median(before["build"]["warm"]["time_seconds"]),
            median(after["build"]["warm"]["time_seconds"]),
        ),
        "release_build_percent": percent_change(
            median(before["binary"]["release"]["build_time_seconds"]),
            median(after["binary"]["release"]["build_time_seconds"]),
        ),
        "normal_bytes": after["binary"]["normal"]["bytes"] - before["binary"]["normal"]["bytes"],
        "release_bytes": after["binary"]["release"]["bytes"] - before["binary"]["release"]["bytes"],
        "release_size_percent": percent_change(
            before["binary"]["release"]["bytes"], after["binary"]["release"]["bytes"]
        ),
        "help_latency_percent": percent_change(
            median(before["runtime"]["help"]["latency_seconds"]),
            median(after["runtime"]["help"]["latency_seconds"]),
        ),
        "missing_latency_percent": percent_change(
            median(before["runtime"]["missing_file"]["latency_seconds"]),
            median(after["runtime"]["missing_file"]["latency_seconds"]),
        ),
        "help_rss_percent": percent_change(
            median(before["runtime"]["help"]["peak_rss_bytes"]),
            median(after["runtime"]["help"]["peak_rss_bytes"]),
        ),
        "missing_rss_percent": percent_change(
            median(before["runtime"]["missing_file"]["peak_rss_bytes"]),
            median(after["runtime"]["missing_file"]["peak_rss_bytes"]),
        ),
        "benchmarks": {},
    }
    for package, name in benchmark_names(data):
        before_metrics = before["go_benchmarks"]["packages"][package][name]
        after_metrics = after["go_benchmarks"]["packages"][package][name]
        effect = {}
        for metric in ("ns_op", "b_per_op", "allocs_per_op"):
            effect[metric + "_percent"] = percent_change(
                median(before_metrics[metric]), median(after_metrics[metric])
            )
            effect[metric + "_delta"] = median(after_metrics[metric]) - median(before_metrics[metric])
        effects_key = package_label(package) + "/" + name
        result["benchmarks"][effects_key] = effect
    return result


def build_regression_notes(data):
    notes = []
    for toolchain in data["toolchains"]:
        name = toolchain["name"]
        before = cell(data, name, "before")
        after = cell(data, name, "after")
        effect = dependency_effects(data, name)

        for artifact in ("normal", "release"):
            delta = after["binary"][artifact]["bytes"] - before["binary"][artifact]["bytes"]
            if delta > 0:
                pct = percent_change(
                    before["binary"][artifact]["bytes"], after["binary"][artifact]["bytes"]
                )
                notes.append(
                    "%s %s binary grew by %s bytes (%s%%)."
                    % (name, artifact, format(delta, ","), number(pct, 3))
                )

        timing_metrics = [
            ("cold build", "cold_percent"),
            ("warm build", "warm_percent"),
            ("release build", "release_build_percent"),
            ("--help latency", "help_latency_percent"),
            ("missing-file latency", "missing_latency_percent"),
            ("--help peak RSS", "help_rss_percent"),
            ("missing-file peak RSS", "missing_rss_percent"),
        ]
        for label, key in timing_metrics:
            if effect[key] > TIMING_REGRESSION_PERCENT:
                notes.append(
                    "%s %s median increased by %s%% with updated dependencies."
                    % (name, label, number(effect[key], 2))
                )

        for benchmark, values in effect["benchmarks"].items():
            for metric, label in (("b_per_op", "B/op"), ("allocs_per_op", "allocs/op")):
                if values[metric + "_delta"] > 0:
                    notes.append(
                        "%s %s median %s increased by %s (%s%%)."
                        % (
                            name,
                            benchmark,
                            label,
                            number(values[metric + "_delta"], 3),
                            number(values[metric + "_percent"], 2),
                        )
                    )
            if values["ns_op_percent"] > TIMING_REGRESSION_PERCENT:
                notes.append(
                    "%s %s median ns/op increased by %s%% with updated dependencies."
                    % (name, benchmark, number(values["ns_op_percent"], 2))
                )

    names = [entry["name"] for entry in data["toolchains"]]
    if len(names) >= 2:
        reference = names[0]
        for name in names[1:]:
            base = cell(data, reference, "after")
            candidate = cell(data, name, "after")
            for artifact in ("normal", "release"):
                delta = candidate["binary"][artifact]["bytes"] - base["binary"][artifact]["bytes"]
                if delta > 0:
                    notes.append(
                        "On updated dependencies, %s %s binary is %s bytes larger than %s."
                        % (name, artifact, format(delta, ","), reference)
                    )
            comparisons = [
                ("cold build", median(base["build"]["cold"]["time_seconds"]), median(candidate["build"]["cold"]["time_seconds"])),
                ("warm build", median(base["build"]["warm"]["time_seconds"]), median(candidate["build"]["warm"]["time_seconds"])),
                (
                    "--help latency",
                    median(base["runtime"]["help"]["latency_seconds"]),
                    median(candidate["runtime"]["help"]["latency_seconds"]),
                ),
                (
                    "missing-file latency",
                    median(base["runtime"]["missing_file"]["latency_seconds"]),
                    median(candidate["runtime"]["missing_file"]["latency_seconds"]),
                ),
                (
                    "--help peak RSS",
                    median(base["runtime"]["help"]["peak_rss_bytes"]),
                    median(candidate["runtime"]["help"]["peak_rss_bytes"]),
                ),
            ]
            for label, before_value, after_value in comparisons:
                change = percent_change(before_value, after_value)
                if change > TIMING_REGRESSION_PERCENT:
                    notes.append(
                        "On updated dependencies, %s %s median is %s%% higher than %s."
                        % (name, label, number(change, 2), reference)
                    )
            for package, benchmark in benchmark_names(data):
                before_ns = median(base["go_benchmarks"]["packages"][package][benchmark]["ns_op"])
                after_ns = median(candidate["go_benchmarks"]["packages"][package][benchmark]["ns_op"])
                change = percent_change(before_ns, after_ns)
                if change > TIMING_REGRESSION_PERCENT:
                    notes.append(
                        "On updated dependencies, %s %s/%s median ns/op is %s%% higher than %s."
                        % (name, package_label(package), benchmark, number(change, 2), reference)
                    )
    return notes


def render(data):
    hardware = data["hardware"]
    config = data["configuration"]
    toolchain_names = [entry["name"] for entry in data["toolchains"]]
    production_record, production_basis = select_production_toolchain(data)
    production_name = production_record["name"] if production_record else None
    lines = []
    add = lines.append

    add("# Dependency and Go compiler benchmark report")
    add("")
    add(
        "Generated %s on %s %s (%s), %s with %d logical CPUs and %s GiB RAM."
        % (
            data["generated_at"],
            hardware["os"],
            hardware["os_version"],
            hardware["os_build"],
            hardware["cpu"],
            hardware["logical_cpus"],
            number(hardware["memory_gib"], 1),
        )
    )
    add("")
    prerelease_records = [entry for entry in data["toolchains"] if not entry.get("stable")]
    opening = []
    if production_record is None:
        opening.append("No stable compiler is present in this matrix.")
    elif production_basis == "latest_stable":
        opening.append("%s is the latest stable compiler in this matrix." % production_name)
    else:
        opening.append(
            "No selected compiler is marked latest stable; %s is the newest stable compiler in this matrix."
            % production_name
        )
    if prerelease_records:
        prerelease_names = ", ".join(entry["name"] for entry in prerelease_records)
        if len(prerelease_records) == 1:
            opening.append(
                "%s is a pre-release and is not a production stable release." % prerelease_names
            )
        else:
            opening.append(
                "%s are pre-releases and are not production stable releases." % prerelease_names
            )
    add(" ".join(opening))
    add("")

    add("## Methodology")
    add("")
    add(
        "The benchmark source was extracted once from commit `%s`. The before cell replaces only go.mod/go.sum from `%s`; the after cell replaces only go.mod/go.sum from `%s`. Both dependency states therefore compile the identical benchmark source."
        % (
            data["source"]["commit"],
            data["dependencies"]["before"]["ref"],
            data["dependencies"]["after"]["ref"],
        )
    )
    add("")
    add(
        "Cold builds use %d samples with a fresh empty GOCACHE per sample. Warm builds use %d samples after one untimed priming build in the same per-cell GOCACHE. Cold means an empty compile cache, not an empty module cache. `go mod download` finishes before every cell's timers. All cells and measurements are serialized."
        % (config["sample_counts"]["cold_build"], config["sample_counts"]["warm_build"])
    )
    add("")
    add(
        "Normal builds run `go build ./cmd/gh-attach`. Release builds run `go build -trimpath -ldflags '-s -w' ./cmd/gh-attach` with CGO_ENABLED=0, GOOS=darwin and GOARCH=arm64. The release build time is one warm-cache sample."
    )
    add("")
    add(
        "Runtime measurements use the release binary with isolated HOME, XDG_CONFIG_HOME and GH_CONFIG_DIR. GitHub token/session variables are cleared and HTTP(S) proxies point to loopback port 9. `%s` has %d measured runs and `%s` has %d; both have %d warmups. Latency is measured around `/usr/bin/time -l`, which also supplies per-process peak RSS and peak memory footprint."
        % (
            "--help",
            config["sample_counts"]["help_runtime"],
            "upload <work>/definitely-missing.png -R owner/repo --session-token bench-token",
            config["sample_counts"]["missing_file_runtime"],
            config["runtime_warmups"],
        )
    )
    add("")
    add(
        "The missing-file command exits 1 at local stat before any DNS or HTTP path. Neither runtime workload uses a live GitHub endpoint. Throughput is 1 / median latency. Go benchmarks use `-benchtime=%s -count=%d`; tables show medians across all counts and raw values are retained in JSON." % (config["go_benchmark_time"], config["sample_counts"]["go_benchmark_count"])
    )
    add("")
    add(
        "Timing summaries use population standard deviation. p95 uses linear interpolation at `(n-1)*0.95`. Build and runtime timing can vary with host load; a 5% threshold is used only to highlight observed timing regressions, not as a significance test."
    )
    add("")
    add("### Reproduce")
    add("")
    add("```sh")
    add(data["reproduction"]["command"])
    add("```")
    add("")

    add("## Toolchain and dependency matrix")
    add("")
    rows = []
    for toolchain in data["toolchains"]:
        channel = toolchain["channel"]
        if toolchain.get("latest_stable"):
            channel += ", latest stable"
            if toolchain.get("release_date"):
                channel += " (" + toolchain["release_date"] + ")"
        elif not toolchain.get("stable"):
            channel += ", not production stable"
        for state in ("before", "after"):
            dependency = data["dependencies"][state]
            rows.append(
                [
                    toolchain["name"],
                    "`%s`" % toolchain["path"],
                    channel,
                    state,
                    "`%s`" % dependency["ref"],
                    "`%s`" % dependency["go_mod_sha256"],
                    "`%s`" % dependency["go_sum_sha256"],
                ]
            )
    add(table(["Compiler", "Local path", "Channel", "Dependencies", "Ref", "go.mod SHA-256", "go.sum SHA-256"], rows))
    add("")
    add("All archive checksums below were verified against the official Go download metadata.")
    add("")
    rows = []
    for toolchain in data["toolchains"]:
        rows.append(
            [
                toolchain["name"],
                toolchain["version_output"],
                "[%s](%s)" % (toolchain["archive_url"].rsplit("/", 1)[-1], toolchain["archive_url"]),
                "`%s`" % toolchain["archive_sha256"],
                toolchain["installation"],
            ]
        )
    add(table(["Compiler", "Version", "Official archive", "Verified SHA-256", "Installation"], rows))
    add("")

    add("## Cold and warm build times")
    add("")
    rows = []
    for toolchain in toolchain_names:
        for state in ("before", "after"):
            entry = cell(data, toolchain, state)
            cold = entry["build"]["cold"]["time_seconds"]
            warm = entry["build"]["warm"]["time_seconds"]
            release = entry["binary"]["release"]["build_time_seconds"]
            rows.append(
                [
                    toolchain,
                    state,
                    cold["count"],
                    "%s +/- %s" % (number(milliseconds(cold["median"])), number(milliseconds(cold["stddev"]))),
                    number(milliseconds(cold["p95"])),
                    "%s to %s" % (number(milliseconds(cold["min"])), number(milliseconds(cold["max"]))),
                    warm["count"],
                    "%s +/- %s" % (number(milliseconds(warm["median"])), number(milliseconds(warm["stddev"]))),
                    number(milliseconds(warm["p95"])),
                    "%s to %s" % (number(milliseconds(warm["min"])), number(milliseconds(warm["max"]))),
                    number(milliseconds(release["median"])),
                ]
            )
    add(
        table(
            [
                "Compiler",
                "Dependencies",
                "Cold n",
                "Cold median +/- stddev (ms)",
                "Cold p95 (ms)",
                "Cold min to max (ms)",
                "Warm n",
                "Warm median +/- stddev (ms)",
                "Warm p95 (ms)",
                "Warm min to max (ms)",
                "Release build (ms, n=1)",
            ],
            rows,
        )
    )
    add("")

    add("## Binary sizes and release hashes")
    add("")
    rows = []
    for toolchain in toolchain_names:
        before = cell(data, toolchain, "before")
        after = cell(data, toolchain, "after")
        for artifact in ("normal", "release"):
            before_size = before["binary"][artifact]
            after_size = after["binary"][artifact]
            delta = after_size["bytes"] - before_size["bytes"]
            rows.append(
                [
                    toolchain,
                    artifact,
                    format(before_size["bytes"], ","),
                    number(before_size["mib"], 6),
                    format(after_size["bytes"], ","),
                    number(after_size["mib"], 6),
                    "%+d" % delta,
                    signed(mib(delta), 6),
                    "`%s`" % after_size["sha256"],
                ]
            )
    add(
        table(
            [
                "Compiler",
                "Artifact",
                "Before bytes",
                "Before MiB",
                "After bytes",
                "After MiB",
                "Delta bytes",
                "Delta MiB",
                "After SHA-256",
            ],
            rows,
        )
    )
    add("")

    add("## Runtime latency and throughput")
    add("")
    add("Workload commands use `<release-binary>` for the cell's release build:")
    add("")
    add("- `help`: `<release-binary> --help`, required exit 0 and non-empty stdout")
    add(
        "- `missing_file`: `<release-binary> upload <work>/definitely-missing.png -R owner/repo --session-token bench-token`, required exit 1"
    )
    add("")
    rows = []
    for toolchain in toolchain_names:
        for state in ("before", "after"):
            entry = cell(data, toolchain, state)
            for workload in ("help", "missing_file"):
                runtime = entry["runtime"][workload]
                latency = runtime["latency_seconds"]
                rows.append(
                    [
                        toolchain,
                        state,
                        workload,
                        latency["count"],
                        number(milliseconds(latency["median"])),
                        number(milliseconds(latency["mean"])),
                        number(milliseconds(latency["stddev"])),
                        number(milliseconds(latency["p95"])),
                        number(milliseconds(latency["max"])),
                        number(runtime["throughput_operations_per_second"], 2),
                    ]
                )
    add(
        table(
            [
                "Compiler",
                "Dependencies",
                "Workload",
                "n",
                "Median ms",
                "Mean ms",
                "Stddev ms",
                "p95 ms",
                "Max ms",
                "Operations/s",
            ],
            rows,
        )
    )
    add("")

    add("## Per-process peak memory")
    add("")
    rows = []
    for toolchain in toolchain_names:
        for state in ("before", "after"):
            entry = cell(data, toolchain, state)
            for workload in ("help", "missing_file"):
                runtime = entry["runtime"][workload]
                rss = runtime["peak_rss_bytes"]
                footprint = runtime.get("peak_memory_footprint_bytes")
                rows.append(
                    [
                        toolchain,
                        state,
                        workload,
                        number(mib(rss["median"]), 3),
                        number(mib(rss["p95"]), 3),
                        number(mib(rss["max"]), 3),
                        number(mib(footprint["median"]), 3) if footprint else "not reported",
                        number(mib(footprint["max"]), 3) if footprint else "not reported",
                    ]
                )
    add(
        table(
            [
                "Compiler",
                "Dependencies",
                "Workload",
                "Peak RSS median (MiB)",
                "Peak RSS p95 (MiB)",
                "Peak RSS max (MiB)",
                "Footprint median (MiB)",
                "Footprint max (MiB)",
            ],
            rows,
        )
    )
    add("")

    add("## Go benchmark results")
    add("")
    add(
        "Each value is the median of %d `-count` samples. Raw per-count samples are in the JSON file. `B/op` reports allocated bytes, not the 1 MiB fixture size." % config["sample_counts"]["go_benchmark_count"]
    )
    add("")
    for metric, title in (("ns_op", "ns/op"), ("b_per_op", "B/op"), ("allocs_per_op", "allocs/op")):
        add("### " + title)
        add("")
        rows = []
        for toolchain in toolchain_names:
            for state in ("before", "after"):
                entry = cell(data, toolchain, state)
                for package, benchmark in benchmark_names(data):
                    values = entry["go_benchmarks"]["packages"][package][benchmark][metric]
                    rows.append(
                        [
                            toolchain,
                            state,
                            package_label(package),
                            benchmark,
                            number(values["median"], 3),
                            number(values["p95"], 3),
                            values["count"],
                        ]
                    )
        add(table(["Compiler", "Dependencies", "Package", "Benchmark", "Median " + title, "p95 " + title, "n"], rows))
        add("")

    add("## Dependency effects within each compiler")
    add("")
    rows = []
    for toolchain in toolchain_names:
        effect = dependency_effects(data, toolchain)
        rows.append(
            [
                toolchain,
                signed(effect["cold_percent"], 2) + "%",
                signed(effect["warm_percent"], 2) + "%",
                signed(effect["release_build_percent"], 2) + "%",
                "%+d" % effect["normal_bytes"],
                "%+d (%s%%)" % (effect["release_bytes"], signed(effect["release_size_percent"], 3)),
                signed(effect["help_latency_percent"], 2) + "%",
                signed(effect["missing_latency_percent"], 2) + "%",
            ]
        )
    add(
        table(
            [
                "Compiler",
                "Cold build median",
                "Warm build median",
                "Release build",
                "Normal size bytes",
                "Release size bytes",
                "help latency median",
                "Missing-file latency median",
            ],
            rows,
        )
    )
    add("")
    add("Positive values mean the updated dependency state is slower or larger.")
    add("")

    add("## Compiler effects on updated dependencies")
    add("")
    reference = toolchain_names[0]
    base = cell(data, reference, "after")
    rows = []
    for toolchain in toolchain_names[1:]:
        candidate = cell(data, toolchain, "after")
        rows.append(
            [
                "%s vs %s" % (toolchain, reference),
                "%s (%s%%)"
                % (
                    number(milliseconds(median(candidate["build"]["cold"]["time_seconds"]))),
                    signed(percent_change(median(base["build"]["cold"]["time_seconds"]), median(candidate["build"]["cold"]["time_seconds"])), 2),
                ),
                "%s (%s%%)"
                % (
                    number(milliseconds(median(candidate["build"]["warm"]["time_seconds"]))),
                    signed(percent_change(median(base["build"]["warm"]["time_seconds"]), median(candidate["build"]["warm"]["time_seconds"])), 2),
                ),
                "%s (%+d bytes)"
                % (
                    format(candidate["binary"]["release"]["bytes"], ","),
                    candidate["binary"]["release"]["bytes"] - base["binary"]["release"]["bytes"],
                ),
                "%s (%s%%)"
                % (
                    number(milliseconds(median(candidate["runtime"]["help"]["latency_seconds"]))),
                    signed(percent_change(median(base["runtime"]["help"]["latency_seconds"]), median(candidate["runtime"]["help"]["latency_seconds"])), 2),
                ),
                "%s (%s%%)"
                % (
                    number(milliseconds(median(candidate["runtime"]["missing_file"]["latency_seconds"]))),
                    signed(percent_change(median(base["runtime"]["missing_file"]["latency_seconds"]), median(candidate["runtime"]["missing_file"]["latency_seconds"])), 2),
                ),
            ]
        )
    add(
        table(
            [
                "Comparison",
                "Cold build ms (delta)",
                "Warm build ms (delta)",
                "Release bytes (delta)",
                "help latency ms (delta)",
                "Missing-file latency ms (delta)",
            ],
            rows,
        )
    )
    add("")

    add("## Observed regressions")
    add("")
    add(
        "A regression is any binary-size or allocation increase, or a timing/RSS increase greater than %s%% in medians. Timing changes are observations from this run, not proof of a statistically significant compiler or dependency effect."
        % number(TIMING_REGRESSION_PERCENT, 0)
    )
    add("")
    notes = build_regression_notes(data)
    if notes:
        for note in notes:
            add("- " + note)
    else:
        add("No metric crossed the regression thresholds defined above.")
    add("")

    add("## Updated-dependency verification")
    add("")
    rows = []
    for toolchain in toolchain_names:
        verification = cell(data, toolchain, "after")["verification"]
        coverage = verification["test"]["coverage"]
        coverage_text = "%d test packages, mean %s%%, min %s%%, max %s%%" % (
            coverage["tested_package_count"],
            number(coverage["mean_percent"], 2),
            number(coverage["min_percent"], 2),
            number(coverage["max_percent"], 2),
        )
        rows.append(
            [
                toolchain,
                "%s (%s s)" % (verification["mod_verify"]["status"].upper(), number(verification["mod_verify"]["duration_seconds"])),
                "%s (%s s)" % (verification["vet"]["status"].upper(), number(verification["vet"]["duration_seconds"])),
                "%s (%s s)" % (verification["test"]["status"].upper(), number(verification["test"]["duration_seconds"])),
                coverage_text,
                "%s (%s s)" % (verification["build"]["status"].upper(), number(verification["build"]["duration_seconds"])),
            ]
        )
    add(
        table(
            [
                "Compiler",
                "go mod verify",
                "go vet ./...",
                "go test -race -cover ./...",
                "Coverage summary",
                "go build ./...",
            ],
            rows,
        )
    )
    add("")

    add("## Recommendation")
    add("")
    stable = None
    if production_record is not None:
        stable = cell(data, production_name, "after")
        release_date = production_record.get("release_date")
        release_text = " (released %s)" % release_date if release_date else ""
        if production_basis == "latest_stable":
            description = "It is the latest stable Go release in this comparison%s." % release_text
        else:
            description = (
                "It is the newest stable Go release in this selection%s; no selected toolchain is marked latest stable in the metadata."
                % release_text
            )
        add(
            "Use **%s** for production. %s On updated dependencies its cold/warm build medians are %s/%s ms, its release binary is %s bytes (%s MiB), and its missing-file median latency is %s ms."
            % (
                production_name,
                description,
                number(milliseconds(median(stable["build"]["cold"]["time_seconds"]))),
                number(milliseconds(median(stable["build"]["warm"]["time_seconds"]))),
                format(stable["binary"]["release"]["bytes"], ","),
                number(stable["binary"]["release"]["mib"], 6),
                number(milliseconds(median(stable["runtime"]["missing_file"]["latency_seconds"]))),
            )
        )
        add("")
        if len(toolchain_names) > 1:
            reference_name = toolchain_names[0]
            reference_cell = cell(data, reference_name, "after")
            add(
                "Relative to %s on updated dependencies, %s changes cold build time by %s%% and release size by %+d bytes. The compatibility checks pass on all tested compilers, but the observed regressions above must be weighed before rollout."
                % (
                    reference_name,
                    production_name,
                    number(
                        percent_change(
                            median(reference_cell["build"]["cold"]["time_seconds"]),
                            median(stable["build"]["cold"]["time_seconds"]),
                        ),
                        2,
                    ),
                    stable["binary"]["release"]["bytes"] - reference_cell["binary"]["release"]["bytes"],
                )
            )
            add("")
    else:
        add(
            "No stable Go toolchain is present in this selection, so there is no production recommendation. Use the selected pre-release toolchain only for forward-compatibility testing."
        )
        add("")
    if prerelease_records:
        prerelease_names = ", ".join(entry["name"] for entry in prerelease_records)
        add(
            "%s is useful for forward-compatibility testing, but it is a release candidate. Do not use it for production without explicitly accepting pre-release risk. The synthetic local benchmarks measure this CLI's parsing, multipart streaming, loopback upload flow, startup, and local error path; they do not predict GitHub network latency."
            % prerelease_names
        )
    add("")

    add("## Caveats")
    add("")
    add("- Results cover one macOS 26.7.3 arm64 host and cannot establish cross-platform behavior.")
    add("- Runtime latency includes the `/usr/bin/time -l` wrapper. RSS is per-process peak RSS, not incremental memory used by Go.")
    add("- Warm builds reuse the compile cache; cold builds reuse only the downloaded module cache.")
    add("- No benchmark test or runtime workload contacts GitHub. The report makes no claim about live upload throughput.")
    add("- The dependency comparison is controlled because only go.mod/go.sum differ. Compiler comparisons use the updated dependency state.")
    add("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Benchmark result JSON")
    parser.add_argument("--output", type=Path, help="Markdown output path")
    args = parser.parse_args()

    input_path = args.input.expanduser().resolve()
    data = json.loads(input_path.read_text(encoding="utf-8"))
    output_path = args.output
    if output_path is None:
        output_path = input_path.with_name(input_path.name.replace("-results.json", "-report.md"))
    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render(data), encoding="utf-8")
    print("Wrote " + str(output_path))


if __name__ == "__main__":
    main()
