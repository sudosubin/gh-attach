#!/usr/bin/env python3
"""Reproducible dependency and Go compiler benchmark matrix.

Only the Python standard library is used. All build, test, and runtime data is
collected serially in an isolated temporary directory. Module downloads happen
before any timed operation.
"""

import argparse
import hashlib
import io
import json
import math
import os
import platform
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

MIB = 1024 * 1024
DEFAULT_BASELINE = "769e6b1e93aac919715da4a67460aa39859976d7"
BENCHMARK_PACKAGES = [
    "github.com/sudosubin/gh-attach/internal/config",
    "github.com/sudosubin/gh-attach/internal/github/web",
    "github.com/sudosubin/gh-attach/internal/github/attachments",
]
EXPECTED_BENCHMARKS = {
    "github.com/sudosubin/gh-attach/internal/config": ["BenchmarkLoadConfig"],
    "github.com/sudosubin/gh-attach/internal/github/web": ["BenchmarkMultipartPayload1MiB"],
    "github.com/sudosubin/gh-attach/internal/github/attachments": ["BenchmarkUploadCloud1MiB"],
}
METRIC_KEYS = {
    "ns/op": "ns_op",
    "B/op": "b_per_op",
    "allocs/op": "allocs_per_op",
    "MB/s": "mb_per_s",
}


def log(message, file=None):
    print(message, file=file if file is not None else sys.stdout, flush=True)


def remove_tree(path):
    if not os.path.exists(path):
        return
    for root, directories, _files in os.walk(path):
        os.chmod(root, 0o700)
        for name in directories:
            os.chmod(os.path.join(root, name), 0o700)

    def make_writable_and_retry(function, target, _exc_info):
        try:
            os.chmod(os.path.dirname(target), 0o700)
            os.chmod(target, 0o700)
            function(target)
        except FileNotFoundError:
            pass

    shutil.rmtree(str(path), onerror=make_writable_and_retry)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--toolchain",
        action="append",
        required=True,
        metavar="NAME=/PATH/TO/BIN/GO",
        help="Toolchain to measure. Repeat for each compiler. NAME must match the executable's GOVERSION.",
    )
    parser.add_argument("--source-ref", default="HEAD", help="Commit containing the benchmark source")
    parser.add_argument("--baseline-dep-ref", default=DEFAULT_BASELINE, help="Commit for before go.mod/go.sum")
    parser.add_argument("--updated-dep-ref", default="HEAD", help="Commit for after go.mod/go.sum")
    parser.add_argument("--output", required=True, help="Destination JSON file")
    parser.add_argument("--keep-work", action="store_true", help="Keep the isolated temporary work root")
    parser.add_argument("--cold-samples", type=int, default=5)
    parser.add_argument("--warm-samples", type=int, default=20)
    parser.add_argument("--help-samples", type=int, default=50)
    parser.add_argument("--error-samples", type=int, default=30)
    parser.add_argument("--warmups", type=int, default=3)
    parser.add_argument("--bench-time", default="500ms")
    parser.add_argument("--bench-count", type=int, default=10)
    args = parser.parse_args()

    for name in ("cold_samples", "warm_samples", "help_samples", "error_samples", "warmups", "bench_count"):
        if getattr(args, name) < 1:
            parser.error("--%s must be at least 1" % name.replace("_", "-"))
    return args


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_output(repo, args, binary=False):
    result = subprocess.run(
        ["git"] + args,
        cwd=str(repo),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    if binary:
        return result.stdout
    return result.stdout.decode("utf-8").strip()


def resolve_ref(repo, ref):
    return git_output(repo, ["rev-parse", "--verify", ref + "^{commit}"])


def command_result(argv, cwd, env, log_path=None, timeout=None):
    completed = subprocess.run(
        [str(part) for part in argv],
        cwd=str(cwd),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        timeout=timeout,
    )
    if log_path is not None:
        Path(log_path).write_text(completed.stdout, encoding="utf-8")
    return completed


def require_success(completed, description):
    if completed.returncode != 0:
        raise RuntimeError(
            "%s failed with exit code %d\n%s" % (description, completed.returncode, completed.stdout)
        )


def timed_command(argv, cwd, env, log_path=None, timeout=None):
    start = time.perf_counter()
    completed = command_result(argv, cwd, env, log_path=log_path, timeout=timeout)
    elapsed = time.perf_counter() - start
    require_success(completed, "command " + shlex.join(str(part) for part in argv))
    return elapsed, completed


def summarize(samples):
    values = [float(value) for value in samples]
    if not values:
        raise ValueError("cannot summarize an empty sample set")
    ordered = sorted(values)
    position = (len(ordered) - 1) * 0.95
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        p95 = ordered[lower]
    else:
        weight = position - lower
        p95 = ordered[lower] * (1.0 - weight) + ordered[upper] * weight
    return {
        "count": len(values),
        "raw_samples": values,
        "median": statistics.median(values),
        "mean": statistics.mean(values),
        "stddev": statistics.pstdev(values),
        "min": min(values),
        "max": max(values),
        "p95": p95,
    }


def size_record(path):
    size = Path(path).stat().st_size
    return {
        "bytes": size,
        "mib": size / MIB,
        "sha256": sha256_file(path),
    }


def sysctl_value(name):
    return subprocess.check_output(["sysctl", "-n", name], text=True).strip()


def hardware_info():
    memory_bytes = int(sysctl_value("hw.memsize"))
    return {
        "os": "macOS",
        "os_version": platform.mac_ver()[0],
        "os_build": subprocess.check_output(["sw_vers", "-buildVersion"], text=True).strip(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "cpu": sysctl_value("machdep.cpu.brand_string"),
        "logical_cpus": int(sysctl_value("hw.logicalcpu")),
        "memory_bytes": memory_bytes,
        "memory_gib": memory_bytes / (1024 ** 3),
        "python": platform.python_version(),
    }


def parse_toolchains(specs):
    toolchains = []
    seen = set()
    for spec in specs:
        if "=" not in spec:
            raise ValueError("--toolchain must have the form NAME=/path/to/bin/go: " + spec)
        name, raw_path = spec.split("=", 1)
        name = name.strip()
        path = Path(os.path.abspath(os.path.expanduser(raw_path)))
        if not name or name in seen:
            raise ValueError("toolchain names must be non-empty and unique: " + spec)
        if not path.is_file() or not os.access(str(path), os.X_OK):
            raise ValueError("toolchain is not executable: " + str(path))
        seen.add(name)
        toolchains.append({"name": name, "path": path})
    return toolchains


def common_env(work_root, toolchain, gocache):
    home = work_root / "home"
    gopath = work_root / "gopath"
    modcache = gopath / "pkg" / "mod"
    for directory in (home, gopath, modcache, Path(gocache)):
        directory.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.pop("GOROOT", None)
    for key in ("GOOS", "GOARCH", "CGO_ENABLED"):
        env.pop(key, None)
    env.update(
        {
            "PATH": str(toolchain["path"].parent) + os.pathsep + env.get("PATH", ""),
            "HOME": str(home),
            "GOPATH": str(gopath),
            "GOMODCACHE": str(modcache),
            "GOCACHE": str(gocache),
            "GOENV": "off",
            "GOTOOLCHAIN": "local",
            "GO111MODULE": "on",
            "GOFLAGS": "-mod=readonly",
            "GOTELEMETRY": "off",
        }
    )
    return env


def validate_toolchain_records(toolchain_records, archive_metadata):
    seen_versions = {}
    for record in toolchain_records:
        name = record["name"]
        actual_version = record["version"]
        if name not in archive_metadata:
            raise RuntimeError(
                "toolchain %s has no entry in toolchains.json; add its verified archive metadata before benchmarking"
                % name
            )
        metadata = archive_metadata[name]
        for field in ("archive_url", "archive_sha256"):
            if not metadata.get(field):
                raise RuntimeError(
                    "toolchains.json entry %s is missing %s; add its verified archive metadata before benchmarking"
                    % (name, field)
                )
        expected_version = metadata.get("version")
        if expected_version is not None and actual_version != expected_version:
            raise RuntimeError(
                "toolchain %s is %s at %s, but toolchains.json declares %s; fix the --toolchain path"
                % (name, actual_version, record["path"], expected_version)
            )
        if name != actual_version:
            raise RuntimeError(
                "toolchain name %s does not match its GOVERSION %s at %s; use the version as the name"
                % (name, actual_version, record["path"])
            )
        if actual_version in seen_versions:
            raise RuntimeError(
                "toolchains %s and %s both resolve to %s; pass each compiler only once"
                % (seen_versions[actual_version], name, actual_version)
            )
        seen_versions[actual_version] = name


def inspect_toolchain(work_root, toolchain, archive_metadata):
    scratch = work_root / "toolchain-check" / toolchain["name"]
    scratch.mkdir(parents=True, exist_ok=True)
    env = common_env(work_root, toolchain, scratch / "gocache")
    version_output = subprocess.check_output(
        [str(toolchain["path"]), "version"], env=env, text=True
    ).strip()
    names = ["GOOS", "GOARCH", "GOVERSION", "GOROOT"]
    values = subprocess.check_output(
        [str(toolchain["path"]), "env"] + names, env=env, text=True
    ).splitlines()
    go_env = dict(zip(names, values))
    if go_env.get("GOOS") != "darwin" or go_env.get("GOARCH") != "arm64":
        raise RuntimeError("benchmark host must be darwin/arm64, got %s/%s" % (go_env.get("GOOS"), go_env.get("GOARCH")))

    metadata = dict(archive_metadata.get(toolchain["name"], {}))
    metadata.pop("local_path", None)
    return {
        "name": toolchain["name"],
        "path": str(toolchain["path"]),
        "version": go_env["GOVERSION"],
        "version_output": version_output,
        "goos": go_env["GOOS"],
        "goarch": go_env["GOARCH"],
        "goroot": go_env["GOROOT"],
        "executable_sha256": sha256_file(toolchain["path"]),
        "channel": metadata.get("channel", "unknown"),
        "stable": metadata.get("stable"),
        "latest_stable": metadata.get("latest_stable", False),
        "release_date": metadata.get("release_date"),
        "archive_url": metadata.get("archive_url"),
        "archive_sha256": metadata.get("archive_sha256"),
        "archive_verified": metadata.get("archive_verified"),
        "installation": metadata.get("installation"),
    }


def extract_source(repo, source_sha, work_root):
    source_dir = work_root / "source"
    source_dir.mkdir()
    archive = work_root / "source.tar"
    subprocess.run(
        ["git", "archive", "--format=tar", "--output=" + str(archive), source_sha],
        cwd=str(repo),
        check=True,
    )
    with tarfile.open(str(archive), "r:") as bundle:
        bundle.extractall(str(source_dir))
    archive.unlink()
    return source_dir


def prepare_cell(repo, source_dir, work_root, toolchain, state, dependency_sha, index):
    cell_dir = work_root / "cells" / ("%02d-%s-%s" % (index, toolchain["name"], state))
    source_copy = cell_dir / "src"
    cell_dir.mkdir(parents=True)
    shutil.copytree(str(source_dir), str(source_copy))
    for filename in ("go.mod", "go.sum"):
        data = git_output(repo, ["show", "%s:%s" % (dependency_sha, filename)], binary=True)
        (source_copy / filename).write_bytes(data)
    return cell_dir, source_copy


def parse_go_benchmarks(output):
    packages = {}
    current_package = None
    for line in output.splitlines():
        if line.startswith("pkg: "):
            current_package = line[len("pkg: "):].strip()
            packages.setdefault(current_package, {})
            continue
        if not line.startswith("Benchmark") or current_package is None:
            continue
        fields = line.split()
        if len(fields) < 4:
            continue
        name = re.sub(r"-\d+$", "", fields[0])
        raw_metrics = {}
        for index in range(2, len(fields) - 1, 2):
            unit = fields[index + 1]
            if unit not in METRIC_KEYS:
                continue
            try:
                value = float(fields[index])
            except ValueError:
                continue
            raw_metrics.setdefault(METRIC_KEYS[unit], []).append(value)
        if not raw_metrics:
            continue
        benchmark = packages[current_package].setdefault(name, {})
        for metric, samples in raw_metrics.items():
            benchmark.setdefault(metric, []).extend(samples)

    summarized = {}
    for package, benchmarks in packages.items():
        summarized[package] = {}
        for name, metrics in benchmarks.items():
            summarized[package][name] = {}
            for metric, samples in metrics.items():
                summarized[package][name][metric] = summarize(samples)
    return summarized


def validate_benchmarks(parsed, expected_count):
    for package, names in EXPECTED_BENCHMARKS.items():
        if package not in parsed:
            raise RuntimeError("benchmark package did not run: " + package)
        for name in names:
            if name not in parsed[package]:
                raise RuntimeError("benchmark did not run: %s %s" % (package, name))
            for metric in ("ns_op", "b_per_op", "allocs_per_op"):
                values = parsed[package][name].get(metric)
                if values is None or values["count"] != expected_count:
                    raise RuntimeError(
                        "%s %s %s has %s samples, want %d"
                        % (package, name, metric, values and values["count"], expected_count)
                    )
            if package.endswith("/web") or package.endswith("/attachments"):
                throughput = parsed[package][name].get("mb_per_s")
                if throughput is None or throughput["count"] != expected_count:
                    raise RuntimeError("SetBytes throughput missing for %s %s" % (package, name))


def coverage_summary(output):
    packages = {}
    pattern = re.compile(r"^ok\s+(\S+)\s+.*?coverage:\s+([0-9.]+)% of statements")
    for line in output.splitlines():
        match = pattern.match(line.strip())
        if match:
            packages[match.group(1)] = float(match.group(2))
    values = list(packages.values())
    return {
        "packages": packages,
        "tested_package_count": len(values),
        "mean_percent": statistics.mean(values) if values else None,
        "min_percent": min(values) if values else None,
        "max_percent": max(values) if values else None,
    }


def portable(value, work_root):
    return str(value).replace(str(work_root), "<work>")


def command_record(argv, cwd, work_root, env_overrides=None):
    return {
        "argv": [portable(part, work_root) for part in argv],
        "cwd": portable(cwd, work_root),
        "env_overrides": env_overrides or {},
    }


def runtime_environment(base_env, cell_dir):
    runtime_home = cell_dir / "runtime-home"
    xdg_config = runtime_home / ".config"
    gh_config = runtime_home / ".config" / "gh"
    for directory in (runtime_home, xdg_config, gh_config):
        directory.mkdir(parents=True, exist_ok=True)
    env = base_env.copy()
    env.update(
        {
            "HOME": str(runtime_home),
            "XDG_CONFIG_HOME": str(xdg_config),
            "GH_CONFIG_DIR": str(gh_config),
        }
    )
    for key in (
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "GH_ENTERPRISE_TOKEN",
        "GITHUB_ENTERPRISE_TOKEN",
        "GH_SESSION_TOKEN",
        "GITHUB_SESSION_TOKEN",
        "GH_HOST",
        "GH_REPO",
    ):
        env.pop(key, None)
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env[key] = "http://127.0.0.1:9"
    env["NO_PROXY"] = ""
    env["no_proxy"] = ""
    return env


def check_runtime_process(completed, expected_exit, require_stdout, label):
    if completed.returncode != expected_exit:
        raise RuntimeError(
            "%s exited %d, want %d\n%s"
            % (label, completed.returncode, expected_exit, completed.stdout + completed.stderr)
        )
    if require_stdout and not completed.stdout:
        raise RuntimeError(label + " produced empty stdout")


def measure_runtime(name, binary, arguments, expected_exit, require_stdout, samples, warmups, env, cwd, work_root, cell_dir):
    for _ in range(warmups):
        completed = subprocess.run(
            [str(binary)] + arguments,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        check_runtime_process(completed, expected_exit, require_stdout, name + " warmup")

    latency_samples = []
    rss_samples = []
    footprint_samples = []
    for _ in range(samples):
        start = time.perf_counter()
        completed = subprocess.run(
            ["/usr/bin/time", "-l", str(binary)] + arguments,
            cwd=str(cwd),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        elapsed = time.perf_counter() - start
        check_runtime_process(completed, expected_exit, require_stdout, name + " measured run")
        rss_match = re.search(r"^\s*(\d+)\s+maximum resident set size\s*$", completed.stderr, re.MULTILINE)
        if rss_match is None:
            raise RuntimeError("could not parse peak RSS for %s\n%s" % (name, completed.stderr))
        latency_samples.append(elapsed)
        rss_samples.append(int(rss_match.group(1)))
        footprint_match = re.search(r"^\s*(\d+)\s+peak memory footprint\s*$", completed.stderr, re.MULTILINE)
        if footprint_match is not None:
            footprint_samples.append(int(footprint_match.group(1)))

    latency = summarize(latency_samples)
    result = {
        "command": command_record([binary] + arguments, cwd, work_root),
        "expected_exit_code": expected_exit,
        "warmups": warmups,
        "latency_seconds": latency,
        "throughput_operations_per_second": 1.0 / latency["median"],
        "peak_rss_bytes": summarize(rss_samples),
    }
    if len(footprint_samples) == samples:
        result["peak_memory_footprint_bytes"] = summarize(footprint_samples)
    return result


def run_verification(work_root, toolchain, source_copy, cell_dir, env):
    checks = {}
    commands = [
        ("mod_verify", [toolchain["path"], "mod", "verify"]),
        ("vet", [toolchain["path"], "vet", "./..."]),
        ("test", [toolchain["path"], "test", "-race", "-cover", "./..."]),
        ("build", [toolchain["path"], "build", "./..."]),
    ]
    logs = cell_dir / "logs"
    logs.mkdir(exist_ok=True)
    for name, argv in commands:
        log("  verify %s: %s" % (toolchain["name"], " ".join(str(part) for part in argv[1:])))
        elapsed, completed = timed_command(
            argv,
            source_copy,
            env,
            log_path=logs / ("verify-" + name + ".log"),
            timeout=1200,
        )
        record = {
            "status": "pass",
            "exit_code": completed.returncode,
            "duration_seconds": elapsed,
            "command": command_record(argv, source_copy, work_root),
        }
        if name == "mod_verify":
            record["summary"] = completed.stdout.strip()
        if name == "test":
            record["coverage"] = coverage_summary(completed.stdout)
        checks[name] = record
    return checks


def run_cell(repo, source_dir, work_root, toolchain, state, dependency_sha, index, args, archive_metadata):
    log("Cell %d: %s with %s dependencies" % (index, toolchain["name"], state))
    cell_dir, source_copy = prepare_cell(
        repo, source_dir, work_root, toolchain, state, dependency_sha, index
    )
    logs = cell_dir / "logs"
    logs.mkdir()
    bins = cell_dir / "bin"
    bins.mkdir()

    download_cache = cell_dir / "gocache-download"
    env = common_env(work_root, toolchain, download_cache)
    log("  downloading modules before timing")
    timed_command(
        [toolchain["path"], "mod", "download"],
        source_copy,
        env,
        log_path=logs / "mod-download.log",
        timeout=1200,
    )

    cold_cache_root = cell_dir / "gocache-cold"
    cold_output = bins / "gh-attach-cold"
    cold_argv = [toolchain["path"], "build", "-o", cold_output, "./cmd/gh-attach"]
    cold_samples = []
    for sample in range(args.cold_samples):
        cold_cache = cold_cache_root / str(sample)
        cold_env = common_env(work_root, toolchain, cold_cache)
        elapsed, _ = timed_command(
            cold_argv,
            source_copy,
            cold_env,
            log_path=logs / ("cold-build-%02d.log" % sample),
            timeout=1200,
        )
        cold_samples.append(elapsed)
        remove_tree(cold_cache)
    log("  cold build median: %.3f ms" % (statistics.median(cold_samples) * 1000))

    warm_cache = cell_dir / "gocache-warm"
    warm_env = common_env(work_root, toolchain, warm_cache)
    normal_output = bins / "gh-attach-normal"
    warm_argv = [toolchain["path"], "build", "-o", normal_output, "./cmd/gh-attach"]
    timed_command(warm_argv, source_copy, warm_env, log_path=logs / "warm-prime.log", timeout=1200)
    warm_samples = []
    for sample in range(args.warm_samples):
        elapsed, _ = timed_command(
            warm_argv,
            source_copy,
            warm_env,
            log_path=logs / ("warm-build-%02d.log" % sample),
            timeout=1200,
        )
        warm_samples.append(elapsed)
    log("  warm build median: %.3f ms" % (statistics.median(warm_samples) * 1000))

    release_output = bins / "gh-attach-release"
    release_argv = [
        toolchain["path"],
        "build",
        "-trimpath",
        "-ldflags",
        "-s -w",
        "-o",
        release_output,
        "./cmd/gh-attach",
    ]
    release_env = warm_env.copy()
    release_env.update({"CGO_ENABLED": "0", "GOOS": "darwin", "GOARCH": "arm64"})
    release_elapsed, _ = timed_command(
        release_argv,
        source_copy,
        release_env,
        log_path=logs / "release-build.log",
        timeout=1200,
    )

    missing_file = cell_dir / "definitely-missing.png"
    if missing_file.exists():
        raise RuntimeError("runtime missing-file fixture unexpectedly exists: " + str(missing_file))
    runtime_env = runtime_environment(warm_env, cell_dir)
    runtime = {
        "help": measure_runtime(
            "help",
            release_output,
            ["--help"],
            0,
            True,
            args.help_samples,
            args.warmups,
            runtime_env,
            source_copy,
            work_root,
            cell_dir,
        ),
        "missing_file": measure_runtime(
            "missing_file",
            release_output,
            ["upload", str(missing_file), "-R", "owner/repo", "--session-token", "bench-token"],
            1,
            False,
            args.error_samples,
            args.warmups,
            runtime_env,
            source_copy,
            work_root,
            cell_dir,
        ),
    }
    log(
        "  runtime medians: help %.3f ms, missing file %.3f ms"
        % (runtime["help"]["latency_seconds"]["median"] * 1000, runtime["missing_file"]["latency_seconds"]["median"] * 1000)
    )

    benchmark_argv = [
        toolchain["path"],
        "test",
        "-run",
        "^$",
        "-bench",
        ".",
        "-benchmem",
        "-benchtime=" + args.bench_time,
        "-count=" + str(args.bench_count),
    ] + BENCHMARK_PACKAGES
    _, benchmark_output = timed_command(
        benchmark_argv,
        source_copy,
        warm_env,
        log_path=logs / "go-benchmarks.log",
        timeout=1800,
    )
    parsed_benchmarks = parse_go_benchmarks(benchmark_output.stdout)
    validate_benchmarks(parsed_benchmarks, args.bench_count)

    result = {
        "toolchain": toolchain["name"],
        "dependency_state": state,
        "dependency_ref": dependency_sha,
        "build": {
            "cold": {
                "command": command_record(cold_argv, source_copy, work_root),
                "gocache": portable(str(cold_cache_root / "<sample>"), work_root),
                "time_seconds": summarize(cold_samples),
            },
            "warm": {
                "command": command_record(warm_argv, source_copy, work_root),
                "gocache": portable(warm_cache, work_root),
                "untimed_priming_builds": 1,
                "time_seconds": summarize(warm_samples),
            },
        },
        "binary": {
            "normal": size_record(normal_output),
            "release": dict(
                size_record(release_output),
                build_time_seconds=summarize([release_elapsed]),
                command=command_record(
                    release_argv,
                    source_copy,
                    work_root,
                    {"CGO_ENABLED": "0", "GOOS": "darwin", "GOARCH": "arm64"},
                ),
            ),
        },
        "runtime": runtime,
        "go_benchmarks": {
            "command": command_record(benchmark_argv, source_copy, work_root),
            "raw_output_log": portable(logs / "go-benchmarks.log", work_root),
            "packages": parsed_benchmarks,
        },
    }
    if state == "after":
        result["verification"] = run_verification(work_root, toolchain, source_copy, cell_dir, warm_env)
    log("  completed %s/%s" % (toolchain["name"], state))
    # Keep logs for the work root, but release large per-cell caches and binaries.
    for directory in (cold_cache_root, warm_cache, download_cache, bins, source_copy):
        remove_tree(directory)
    return result


def main():
    args = parse_args()
    repo = Path(git_output(Path.cwd(), ["rev-parse", "--show-toplevel"]))
    source_sha = resolve_ref(repo, args.source_ref)
    baseline_sha = resolve_ref(repo, args.baseline_dep_ref)
    updated_sha = resolve_ref(repo, args.updated_dep_ref)

    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    toolchains = parse_toolchains(args.toolchain)
    metadata_path = Path(__file__).resolve().with_name("toolchains.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    archive_metadata = {entry["name"]: entry for entry in metadata["toolchains"]}

    work_root = Path(tempfile.mkdtemp(prefix="gh-attach-bench-"))
    succeeded = False
    log("Temporary work root: " + str(work_root))
    try:
        source_dir = extract_source(repo, source_sha, work_root)
        required_source_files = [
            "internal/config/benchmark_test.go",
            "internal/github/web/benchmark_test.go",
            "internal/github/attachments/benchmark_test.go",
        ]
        for relative in required_source_files:
            if not (source_dir / relative).is_file():
                raise RuntimeError("%s does not contain %s" % (source_sha, relative))

        toolchain_records = [
            inspect_toolchain(work_root, toolchain, archive_metadata) for toolchain in toolchains
        ]
        validate_toolchain_records(toolchain_records, archive_metadata)
        dependency_records = {}
        for state, ref in (("before", baseline_sha), ("after", updated_sha)):
            go_mod = git_output(repo, ["show", "%s:go.mod" % ref], binary=True)
            go_sum = git_output(repo, ["show", "%s:go.sum" % ref], binary=True)
            dependency_records[state] = {
                "ref": ref,
                "go_mod_sha256": sha256_bytes(go_mod),
                "go_sum_sha256": sha256_bytes(go_sum),
            }

        reproduction = [
            "./benchmarks/run.sh",
        ]
        for toolchain in toolchains:
            reproduction += ["--toolchain", "%s=%s" % (toolchain["name"], toolchain["path"])]
        reproduction += [
            "--source-ref", source_sha,
            "--baseline-dep-ref", baseline_sha,
            "--updated-dep-ref", updated_sha,
            "--output", args.output,
            "--cold-samples", str(args.cold_samples),
            "--warm-samples", str(args.warm_samples),
            "--help-samples", str(args.help_samples),
            "--error-samples", str(args.error_samples),
            "--warmups", str(args.warmups),
            "--bench-time", args.bench_time,
            "--bench-count", str(args.bench_count),
        ]
        reproduction_command = " ".join(shlex.quote(part) for part in reproduction)

        results = {
            "schema_version": 1,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "repository": str(repo),
            "source": {
                "requested_ref": args.source_ref,
                "commit": source_sha,
                "extraction": "git archive; one source tree copied per cell before replacing only go.mod/go.sum",
                "required_benchmark_files": required_source_files,
            },
            "dependencies": dependency_records,
            "toolchains": toolchain_records,
            "hardware": hardware_info(),
            "configuration": {
                "sample_counts": {
                    "cold_build": args.cold_samples,
                    "warm_build": args.warm_samples,
                    "release_build": 1,
                    "help_runtime": args.help_samples,
                    "missing_file_runtime": args.error_samples,
                    "go_benchmark_count": args.bench_count,
                },
                "runtime_warmups": args.warmups,
                "go_benchmark_time": args.bench_time,
                "build_target": "./cmd/gh-attach",
                "release_flags": {
                    "CGO_ENABLED": "0",
                    "GOOS": "darwin",
                    "GOARCH": "arm64",
                    "flags": ["-trimpath", "-ldflags", "-s -w"],
                },
                "isolation": {
                    "work_root": "one tempfile.mkdtemp directory; removed after success unless --keep-work is set",
                    "home": "temporary HOME per work root",
                    "gopath": "temporary GOPATH per work root",
                    "gomodcache": "one temporary module cache shared by cells",
                    "gocache": "fresh per cell, per cold sample, and per warm-cache priming",
                    "go_env": "GOENV=off, GO111MODULE=on, GOTOOLCHAIN=local, GOFLAGS=-mod=readonly",
                    "path": "selected toolchain bin directory prepended; system compiler remains available",
                    "concurrency": "all cells and measurements are serialized",
                },
                "cold_definition": "empty GOCACHE with modules already downloaded; cold does not mean an empty module cache",
                "warm_definition": "same per-cell GOCACHE after one untimed priming build",
                "module_downloads": "go mod download completes before any timer starts",
                "statistics": "population standard deviation; p95 uses linear interpolation at (n-1)*0.95",
                "latency_timer": "time.perf_counter around /usr/bin/time -l and the release binary",
                "runtime_network": "GitHub token/session environment variables are cleared and HTTP(S) proxies point to loopback port 9; both workloads are local",
                "runtime_rss": "per-process maximum resident set size parsed from /usr/bin/time -l",
            },
            "reproduction": {"command": reproduction_command},
            "cells": [],
        }

        index = 0
        for toolchain in toolchains:
            for state, ref in (("before", baseline_sha), ("after", updated_sha)):
                cell = run_cell(
                    repo,
                    source_dir,
                    work_root,
                    toolchain,
                    state,
                    ref,
                    index,
                    args,
                    archive_metadata,
                )
                results["cells"].append(cell)
                index += 1

        results["completed_at"] = datetime.now(timezone.utc).isoformat()
        output_path.write_text(json.dumps(results, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        succeeded = True
        log("Wrote " + str(output_path))
    finally:
        if succeeded:
            if args.keep_work:
                log("Keeping temporary work root: " + str(work_root))
            else:
                remove_tree(work_root)
                log("Removed temporary work root")
        else:
            log("Failure: temporary work root retained at " + str(work_root), file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        log("ERROR: " + str(error), file=sys.stderr)
        sys.exit(1)
