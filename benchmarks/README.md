# Dependency and compiler benchmarks

This directory contains a reproducible local benchmark matrix for gh-attach. It compares the dependency state before the update with the current updated state, and runs both states under go1.27.3, go1.27.5 stable, and go1.28rc1 pre-release.

## Prerequisites

- macOS arm64 with `/usr/bin/time -l`.
- Python 3.9 or newer. The scripts use only the Python standard library.
- Git and a checkout of this repository. Go does not need to be on `PATH`.
- These explicit toolchains:
  - go1.27.3: `/nix/store/0n6nm2j8ymbrnzb9kc5y5sar4d9vp93s-go-1.27.3/bin/go`
  - go1.27.5 stable: `/tmp/gh-attach-toolchains/go1.27.5/bin/go`
  - go1.28rc1 pre-release: `/tmp/gh-attach-toolchains/go1.28rc1/bin/go`
- Network access for `go mod download` before timing. The benchmarks themselves use no live network.

`toolchains.json` records the official darwin-arm64 archive URLs, verified SHA-256 values, release channels, and local paths. The archives were verified on 2026-12-20. If the `/tmp` toolchains are missing, download the exact archives from that file, verify their checksums, and extract them under `/tmp/gh-attach-toolchains`.

## Reproduce

Run from the repository root. `SOURCE_REF` must resolve to a commit containing the three new `benchmark_test.go` files. `UPDATED_DEP_REF` normally resolves to the same commit or a later commit with the updated go.mod/go.sum. The baseline dependency ref is the pre-update commit.

```sh
cd /Users/elvin/Code/github.com/sudosubin/gh-attach

SOURCE_REF="$(git rev-parse HEAD)"
UPDATED_DEP_REF="$SOURCE_REF"
BASELINE_DEP_REF=769e6b1e93aac919715da4a67460aa39859976d7

./benchmarks/run.sh \
  --toolchain go1.27.3=/nix/store/0n6nm2j8ymbrnzb9kc5y5sar4d9vp93s-go-1.27.3/bin/go \
  --toolchain go1.27.5=/tmp/gh-attach-toolchains/go1.27.5/bin/go \
  --toolchain go1.28rc1=/tmp/gh-attach-toolchains/go1.28rc1/bin/go \
  --source-ref "$SOURCE_REF" \
  --baseline-dep-ref "$BASELINE_DEP_REF" \
  --updated-dep-ref "$UPDATED_DEP_REF" \
  --output benchmarks/results/2026-12-20-deps-compiler-results.json \
  --cold-samples 5 \
  --warm-samples 20 \
  --help-samples 50 \
  --error-samples 30 \
  --warmups 3 \
  --bench-time 500ms \
  --bench-count 10

python3 benchmarks/report.py \
  benchmarks/results/2026-12-20-deps-compiler-results.json \
  --output benchmarks/results/2026-12-20-deps-compiler-report.md
```

For an exact replay of the committed result, use the full source and updated-dependency commit SHAs in the result JSON's `reproduction.command` instead of assigning `SOURCE_REF` from the current checkout. A result committed after the source commit has the same go.mod/go.sum as the source commit, but its SHA differs.

Each `--toolchain` name must equal the executable's `GOVERSION` and have a `toolchains.json` entry with verified archive metadata, so a wrong path cannot be reported under another compiler's name and every accepted compiler has archive and checksum data for the report. The harness rejects unlisted names, name/version mismatches, and duplicate actual compilers before it starts measuring. To benchmark another compiler, add its version, channel, archive URL, and verified archive checksum to `toolchains.json` first. `report.py` also supports toolchain subsets: without a `latest_stable` record it recommends the newest stable selection, and with no stable selection it omits the production recommendation.

## What the harness does

1. Resolves all refs to full commit SHAs and extracts the benchmark source once with `git archive`.
2. For each of six cells, copies that source and replaces only `go.mod` and `go.sum` from the selected dependency ref. The before and after cells therefore compile identical source.
3. Creates one temporary work root with temporary HOME, GOPATH, GOMODCACHE, and per-cell GOCACHE directories. It sets `GOENV=off`, `GO111MODULE=on`, `GOTOOLCHAIN=local`, and `GOFLAGS=-mod=readonly`.
4. Runs `go mod download` before timing. Module downloads use one temporary module cache shared by all cells.
5. Measures cold builds with a fresh empty GOCACHE per sample, then warm builds in a primed per-cell GOCACHE. Cold means an empty compile cache, not an empty module cache.
6. Measures normal and goreleaser-style release binaries. Release builds use `CGO_ENABLED=0`, `GOOS=darwin`, `GOARCH=arm64`, `-trimpath`, and `-ldflags '-s -w'`.
7. Runs the release binary locally for `--help` and a missing-file upload error. GitHub token/session environment variables are cleared, HTTP(S) proxies point to loopback port 9, and no runtime workload contacts GitHub.
8. Runs the Go benchmarks for each cell and parses ns/op, B/op, allocs/op, and MB/s when present.
9. For the after-dependency state under every compiler, runs `go mod verify`, `go vet ./...`, `go test -race -cover ./...`, and `go build ./...`. The harness fails if any command fails.

All cells and measurements run serially. Timing uses `time.perf_counter`. Peak RSS comes from `/usr/bin/time -l`.

## Sample counts

| Measurement | Default |
| --- | ---: |
| Cold build | 5 |
| Warm build, after one untimed priming build | 20 |
| Release build | 1 |
| `--help`, after 3 warmups | 50 |
| Missing-file upload, after 3 warmups | 30 |
| Go benchmark `-count` at `-benchtime=500ms` | 10 |

`--cold-samples`, `--warm-samples`, `--help-samples`, `--error-samples`, `--warmups`, `--bench-time`, and `--bench-count` override these values.

## Outputs and cleanup

- Structured results: `benchmarks/results/2026-12-20-deps-compiler-results.json`.
- Markdown report: `benchmarks/results/2026-12-20-deps-compiler-report.md`.
- Raw command logs, benchmark output, binaries, and caches stay in the temporary work root. They are not committed.

The harness creates one `/tmp/gh-attach-bench-*` directory and removes only that directory after a successful run. `--keep-work` preserves it after success. A failed run retains it for diagnosis. Existing Go caches elsewhere are never cleaned or reused.

## Benchmark workloads

- `internal/config`: parse a fixed realistic `attach.yml`.
- `internal/github/web`: construct and stream a fixed 1 MiB multipart payload to `io.Discard`.
- `internal/github/attachments`: run the full cloud upload flow against a loopback `httptest` server with a fixed 1 MiB file.
- Runtime `help`: release binary `--help`.
- Runtime `missing_file`: release binary with an absent local file, which must exit 1 before network access.

The suite does not call GitHub or any other live host.
