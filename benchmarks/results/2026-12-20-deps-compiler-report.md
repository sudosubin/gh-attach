# Dependency and Go compiler benchmark report

Generated 2026-12-20T07:45:13.005255+00:00 on macOS 26.7.3 (25G342), Apple M4 Pro with 12 logical CPUs and 48.0 GiB RAM.

go1.27.5 is the latest stable compiler in this matrix. go1.28rc1 is a pre-release and is not a production stable release.

## Methodology

The benchmark source was extracted once from commit `9c53672d1fd02922c3c1edc531680f26cb51ec94`. The before cell replaces only go.mod/go.sum from `769e6b1e93aac919715da4a67460aa39859976d7`; the after cell replaces only go.mod/go.sum from `9c53672d1fd02922c3c1edc531680f26cb51ec94`. Both dependency states therefore compile the identical benchmark source.

Cold builds use 5 samples with a fresh empty GOCACHE per sample. Warm builds use 20 samples after one untimed priming build in the same per-cell GOCACHE. Cold means an empty compile cache, not an empty module cache. `go mod download` finishes before every cell's timers. All cells and measurements are serialized.

Normal builds run `go build ./cmd/gh-attach`. Release builds run `go build -trimpath -ldflags '-s -w' ./cmd/gh-attach` with CGO_ENABLED=0, GOOS=darwin and GOARCH=arm64. The release build time is one warm-cache sample.

Runtime measurements use the release binary with isolated HOME, XDG_CONFIG_HOME and GH_CONFIG_DIR. GitHub token/session variables are cleared and HTTP(S) proxies point to loopback port 9. `--help` has 50 measured runs and `upload <work>/definitely-missing.png -R owner/repo --session-token bench-token` has 30; both have 3 warmups. Latency is measured around `/usr/bin/time -l`, which also supplies per-process peak RSS and peak memory footprint.

The missing-file command exits 1 at local stat before any DNS or HTTP path. Neither runtime workload uses a live GitHub endpoint. Throughput is 1 / median latency. Go benchmarks use `-benchtime=500ms -count=10`; tables show medians across all counts and raw values are retained in JSON.

Timing summaries use population standard deviation. p95 uses linear interpolation at `(n-1)*0.95`. Build and runtime timing can vary with host load; a 5% threshold is used only to highlight observed timing regressions, not as a significance test.

### Reproduce

```sh
./benchmarks/run.sh --toolchain go1.27.3=/nix/store/0n6nm2j8ymbrnzb9kc5y5sar4d9vp93s-go-1.27.3/bin/go --toolchain go1.27.5=/tmp/gh-attach-toolchains/go1.27.5/bin/go --toolchain go1.28rc1=/tmp/gh-attach-toolchains/go1.28rc1/bin/go --source-ref 9c53672d1fd02922c3c1edc531680f26cb51ec94 --baseline-dep-ref 769e6b1e93aac919715da4a67460aa39859976d7 --updated-dep-ref 9c53672d1fd02922c3c1edc531680f26cb51ec94 --output benchmarks/results/2026-12-20-deps-compiler-results.json --cold-samples 5 --warm-samples 20 --help-samples 50 --error-samples 30 --warmups 3 --bench-time 500ms --bench-count 10
```

## Toolchain and dependency matrix

| Compiler | Local path | Channel | Dependencies | Ref | go.mod SHA-256 | go.sum SHA-256 |
| --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | `/nix/store/0n6nm2j8ymbrnzb9kc5y5sar4d9vp93s-go-1.27.3/bin/go` | stable | before | `769e6b1e93aac919715da4a67460aa39859976d7` | `4242bb5f95210935648a3b3bc727449a6eab189e913d072bb7c6401c016d6f99` | `d2ca35e65c2422b5097248905628af2303795175285ad0db108b4fe1e5710ac7` |
| go1.27.3 | `/nix/store/0n6nm2j8ymbrnzb9kc5y5sar4d9vp93s-go-1.27.3/bin/go` | stable | after | `9c53672d1fd02922c3c1edc531680f26cb51ec94` | `3545356cabf3a90a6c046631f716811bfd52a22d5341b35efaa680cbdfbf5a76` | `1a6c36317236e873123c62d969468684043a7ae6bda42988bffb69928ebbbe25` |
| go1.27.5 | `/tmp/gh-attach-toolchains/go1.27.5/bin/go` | stable, latest stable (2026-12-04) | before | `769e6b1e93aac919715da4a67460aa39859976d7` | `4242bb5f95210935648a3b3bc727449a6eab189e913d072bb7c6401c016d6f99` | `d2ca35e65c2422b5097248905628af2303795175285ad0db108b4fe1e5710ac7` |
| go1.27.5 | `/tmp/gh-attach-toolchains/go1.27.5/bin/go` | stable, latest stable (2026-12-04) | after | `9c53672d1fd02922c3c1edc531680f26cb51ec94` | `3545356cabf3a90a6c046631f716811bfd52a22d5341b35efaa680cbdfbf5a76` | `1a6c36317236e873123c62d969468684043a7ae6bda42988bffb69928ebbbe25` |
| go1.28rc1 | `/tmp/gh-attach-toolchains/go1.28rc1/bin/go` | pre-release, not production stable | before | `769e6b1e93aac919715da4a67460aa39859976d7` | `4242bb5f95210935648a3b3bc727449a6eab189e913d072bb7c6401c016d6f99` | `d2ca35e65c2422b5097248905628af2303795175285ad0db108b4fe1e5710ac7` |
| go1.28rc1 | `/tmp/gh-attach-toolchains/go1.28rc1/bin/go` | pre-release, not production stable | after | `9c53672d1fd02922c3c1edc531680f26cb51ec94` | `3545356cabf3a90a6c046631f716811bfd52a22d5341b35efaa680cbdfbf5a76` | `1a6c36317236e873123c62d969468684043a7ae6bda42988bffb69928ebbbe25` |

All archive checksums below were verified against the official Go download metadata.

| Compiler | Version | Official archive | Verified SHA-256 | Installation |
| --- | --- | --- | --- | --- |
| go1.27.3 | go version go1.27.3 darwin/arm64 | [go1.27.3.darwin-arm64.tar.gz](https://go.dev/dl/go1.27.3.darwin-arm64.tar.gz) | `dd3908cf20959d798c1e06ebe5b72213f0505ce01373b40ce3110975a6cd99c2` | Nix store toolchain; the official archive checksum was verified separately |
| go1.27.5 | go version go1.27.5 darwin/arm64 | [go1.27.5.darwin-arm64.tar.gz](https://go.dev/dl/go1.27.5.darwin-arm64.tar.gz) | `fc3e42ad253316ca380b8c79650e5949a2070035240bcba14020400eef19d2b0` | Official archive downloaded to /tmp and extracted under /tmp/gh-attach-toolchains |
| go1.28rc1 | go version go1.28rc1 darwin/arm64 | [go1.28rc1.darwin-arm64.tar.gz](https://go.dev/dl/go1.28rc1.darwin-arm64.tar.gz) | `9633d23998f703c693263809b855b06fb5437cd44a480c094306784383d4bd89` | Official archive downloaded to /tmp and extracted under /tmp/gh-attach-toolchains |

## Cold and warm build times

| Compiler | Dependencies | Cold n | Cold median +/- stddev (ms) | Cold p95 (ms) | Cold min to max (ms) | Warm n | Warm median +/- stddev (ms) | Warm p95 (ms) | Warm min to max (ms) | Release build (ms, n=1) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | 5 | 7,684.326 +/- 444.078 | 8,543.657 | 7,554.068 to 8,748.099 | 20 | 226.572 +/- 16.542 | 259.365 | 213.309 to 264.284 | 9,598.382 |
| go1.27.3 | after | 5 | 7,481.157 +/- 794.707 | 9,022.613 | 7,289.439 to 9,399.067 | 20 | 204.457 +/- 6.628 | 212.945 | 202.282 to 233.772 | 7,284.561 |
| go1.27.5 | before | 5 | 7,268.718 +/- 588.615 | 8,431.980 | 7,150.809 to 8,713.361 | 20 | 260.064 +/- 5.481 | 275.292 | 256.533 to 276.068 | 7,065.252 |
| go1.27.5 | after | 5 | 7,684.460 +/- 2,726.837 | 13,659.309 | 7,413.640 to 14,431.581 | 20 | 263.542 +/- 4.062 | 271.335 | 258.360 to 277.483 | 7,209.742 |
| go1.28rc1 | before | 5 | 6,690.690 +/- 1,242.410 | 9,306.594 | 6,581.013 to 9,844.075 | 20 | 265.847 +/- 3.955 | 271.902 | 262.382 to 280.075 | 3,809.992 |
| go1.28rc1 | after | 5 | 6,634.240 +/- 175.950 | 6,948.852 | 6,510.524 to 7,020.875 | 20 | 269.339 +/- 5.057 | 284.070 | 267.158 to 286.529 | 3,824.348 |

## Binary sizes and release hashes

| Compiler | Artifact | Before bytes | Before MiB | After bytes | After MiB | Delta bytes | Delta MiB | After SHA-256 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | normal | 24,779,042 | 23.631136 | 24,820,306 | 23.670488 | +41264 | +0.039352 | `4d4e5556360b3908ba6a57578baec21484c5f65132fe9ecb8dcfdaec58d95697` |
| go1.27.3 | release | 16,709,826 | 15.935732 | 16,644,882 | 15.873796 | -64944 | -0.061935 | `9aeeadf32362aac19a8cfac46c98828c74c064a31f9ef4c62c409a154dca7f90` |
| go1.27.5 | normal | 24,780,290 | 23.632326 | 24,821,554 | 23.671679 | +41264 | +0.039352 | `a431827bd4cab31cdd21567386565438d22ef3ab30574b94f383daf268eec770` |
| go1.27.5 | release | 16,726,610 | 15.951738 | 16,661,666 | 15.889803 | -64944 | -0.061935 | `83103c575bd279513400662d7231e146ab764492dac6cb1c6d3dfbd646a96566` |
| go1.28rc1 | normal | 25,131,682 | 23.967440 | 25,107,010 | 23.943911 | -24672 | -0.023529 | `7e9c1a18a455c894abd5bd4dda43b3c765ef6b4615398308b178658ca7d79caf` |
| go1.28rc1 | release | 16,524,290 | 15.758791 | 16,459,458 | 15.696962 | -64832 | -0.061829 | `e4af8d2a8af66a6d0a82200f1ba1ed63c358ffe529f8d91b667405ebc4b9417a` |

## Runtime latency and throughput

Workload commands use `<release-binary>` for the cell's release build:

- `help`: `<release-binary> --help`, required exit 0 and non-empty stdout
- `missing_file`: `<release-binary> upload <work>/definitely-missing.png -R owner/repo --session-token bench-token`, required exit 1

| Compiler | Dependencies | Workload | n | Median ms | Mean ms | Stddev ms | p95 ms | Max ms | Operations/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | help | 50 | 11.351 | 11.985 | 1.548 | 14.980 | 17.731 | 88.10 |
| go1.27.3 | before | missing_file | 30 | 12.626 | 12.500 | 0.802 | 13.391 | 14.813 | 79.20 |
| go1.27.3 | after | help | 50 | 8.719 | 8.762 | 0.258 | 9.240 | 9.349 | 114.69 |
| go1.27.3 | after | missing_file | 30 | 8.768 | 9.113 | 0.787 | 10.915 | 11.220 | 114.05 |
| go1.27.5 | before | help | 50 | 11.430 | 11.560 | 0.470 | 12.221 | 13.444 | 87.49 |
| go1.27.5 | before | missing_file | 30 | 11.204 | 11.286 | 0.266 | 11.743 | 12.187 | 89.26 |
| go1.27.5 | after | help | 50 | 9.203 | 9.203 | 0.193 | 9.569 | 9.716 | 108.66 |
| go1.27.5 | after | missing_file | 30 | 8.761 | 8.758 | 0.220 | 9.114 | 9.458 | 114.14 |
| go1.28rc1 | before | help | 50 | 11.064 | 11.211 | 0.492 | 12.144 | 12.946 | 90.38 |
| go1.28rc1 | before | missing_file | 30 | 11.207 | 11.412 | 0.560 | 12.530 | 13.275 | 89.23 |
| go1.28rc1 | after | help | 50 | 8.688 | 8.999 | 0.716 | 10.448 | 10.590 | 115.09 |
| go1.28rc1 | after | missing_file | 30 | 8.533 | 8.622 | 0.383 | 9.113 | 10.421 | 117.19 |

## Per-process peak memory

| Compiler | Dependencies | Workload | Peak RSS median (MiB) | Peak RSS p95 (MiB) | Peak RSS max (MiB) | Footprint median (MiB) | Footprint max (MiB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | help | 18.820 | 19.121 | 20.016 | 9.907 | 10.547 |
| go1.27.3 | before | missing_file | 18.828 | 19.347 | 20.172 | 9.782 | 11.063 |
| go1.27.3 | after | help | 15.281 | 15.375 | 15.453 | 6.344 | 6.516 |
| go1.27.3 | after | missing_file | 14.984 | 15.104 | 15.156 | 6.016 | 6.172 |
| go1.27.5 | before | help | 18.773 | 19.196 | 19.500 | 9.790 | 10.516 |
| go1.27.5 | before | missing_file | 18.812 | 19.060 | 19.188 | 9.766 | 10.157 |
| go1.27.5 | after | help | 15.203 | 15.297 | 15.312 | 6.344 | 6.485 |
| go1.27.5 | after | missing_file | 14.984 | 15.149 | 15.172 | 6.063 | 6.282 |
| go1.28rc1 | before | help | 18.758 | 19.095 | 19.406 | 9.907 | 10.547 |
| go1.28rc1 | before | missing_file | 18.852 | 19.257 | 19.828 | 9.821 | 10.766 |
| go1.28rc1 | after | help | 15.062 | 15.135 | 15.328 | 6.321 | 6.579 |
| go1.28rc1 | after | missing_file | 15.125 | 15.250 | 15.281 | 6.125 | 6.282 |

## Go benchmark results

Each value is the median of 10 `-count` samples. Raw per-count samples are in the JSON file. `B/op` reports allocated bytes, not the 1 MiB fixture size.

### ns/op

| Compiler | Dependencies | Package | Benchmark | Median ns/op | p95 ns/op | n |
| --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | internal/config | BenchmarkLoadConfig | 46,526.500 | 54,836.800 | 10 |
| go1.27.3 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 345,856.500 | 357,524.750 | 10 |
| go1.27.3 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 119,099.500 | 120,081.750 | 10 |
| go1.27.3 | after | internal/config | BenchmarkLoadConfig | 48,040.500 | 48,667.800 | 10 |
| go1.27.3 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 403,528.000 | 407,891.550 | 10 |
| go1.27.3 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 121,626.500 | 122,293.600 | 10 |
| go1.27.5 | before | internal/config | BenchmarkLoadConfig | 47,672.500 | 48,308.900 | 10 |
| go1.27.5 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 402,484.000 | 405,887.750 | 10 |
| go1.27.5 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 120,995.500 | 122,317.950 | 10 |
| go1.27.5 | after | internal/config | BenchmarkLoadConfig | 47,484.500 | 48,235.350 | 10 |
| go1.27.5 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 399,860.000 | 407,058.650 | 10 |
| go1.27.5 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 121,066.500 | 122,659.500 | 10 |
| go1.28rc1 | before | internal/config | BenchmarkLoadConfig | 47,811.500 | 51,244.700 | 10 |
| go1.28rc1 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 400,760.500 | 405,871.500 | 10 |
| go1.28rc1 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 121,417.500 | 121,909.750 | 10 |
| go1.28rc1 | after | internal/config | BenchmarkLoadConfig | 47,234.500 | 50,777.000 | 10 |
| go1.28rc1 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 399,368.000 | 401,914.350 | 10 |
| go1.28rc1 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 120,967.500 | 121,973.150 | 10 |

### B/op

| Compiler | Dependencies | Package | Benchmark | Median B/op | p95 B/op | n |
| --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,616.550 | 10 |
| go1.27.3 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 78,244.500 | 78,550.050 | 10 |
| go1.27.3 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 5,931.000 | 5,934.100 | 10 |
| go1.27.3 | after | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,616.550 | 10 |
| go1.27.3 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 77,970.500 | 78,328.850 | 10 |
| go1.27.3 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 5,929.000 | 5,934.850 | 10 |
| go1.27.5 | before | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,616.550 | 10 |
| go1.27.5 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 77,850.000 | 78,247.000 | 10 |
| go1.27.5 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 5,929.500 | 5,935.750 | 10 |
| go1.27.5 | after | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,616.550 | 10 |
| go1.27.5 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 77,888.500 | 78,036.800 | 10 |
| go1.27.5 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 5,931.500 | 5,936.100 | 10 |
| go1.28rc1 | before | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,617.100 | 10 |
| go1.28rc1 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 76,368.500 | 76,913.800 | 10 |
| go1.28rc1 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 5,930.500 | 5,937.100 | 10 |
| go1.28rc1 | after | internal/config | BenchmarkLoadConfig | 12,616.000 | 12,617.100 | 10 |
| go1.28rc1 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 76,432.500 | 76,818.300 | 10 |
| go1.28rc1 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 5,930.000 | 5,934.100 | 10 |

### allocs/op

| Compiler | Dependencies | Package | Benchmark | Median allocs/op | p95 allocs/op | n |
| --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | before | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.27.3 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 515.000 | 515.000 | 10 |
| go1.27.3 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |
| go1.27.3 | after | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.27.3 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 515.000 | 515.000 | 10 |
| go1.27.3 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |
| go1.27.5 | before | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.27.5 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 515.000 | 515.000 | 10 |
| go1.27.5 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |
| go1.27.5 | after | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.27.5 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 515.000 | 515.000 | 10 |
| go1.27.5 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |
| go1.28rc1 | before | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.28rc1 | before | internal/github/attachments | BenchmarkUploadCloud1MiB | 488.000 | 488.000 | 10 |
| go1.28rc1 | before | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |
| go1.28rc1 | after | internal/config | BenchmarkLoadConfig | 149.000 | 149.000 | 10 |
| go1.28rc1 | after | internal/github/attachments | BenchmarkUploadCloud1MiB | 488.000 | 488.000 | 10 |
| go1.28rc1 | after | internal/github/web | BenchmarkMultipartPayload1MiB | 101.000 | 101.000 | 10 |

## Dependency effects within each compiler

| Compiler | Cold build median | Warm build median | Release build | Normal size bytes | Release size bytes | help latency median | Missing-file latency median |
| --- | --- | --- | --- | --- | --- | --- | --- |
| go1.27.3 | -2.64% | -9.76% | -24.11% | +41264 | -64944 (-0.389%) | -23.19% | -30.56% |
| go1.27.5 | +5.72% | +1.34% | +2.05% | +41264 | -64944 (-0.388%) | -19.48% | -21.80% |
| go1.28rc1 | -0.84% | +1.31% | +0.38% | -24672 | -64832 (-0.392%) | -21.47% | -23.86% |

Positive values mean the updated dependency state is slower or larger.

## Compiler effects on updated dependencies

| Comparison | Cold build ms (delta) | Warm build ms (delta) | Release bytes (delta) | help latency ms (delta) | Missing-file latency ms (delta) |
| --- | --- | --- | --- | --- | --- |
| go1.27.5 vs go1.27.3 | 7,684.460 (+2.72%) | 263.542 (+28.90%) | 16,661,666 (+16784 bytes) | 9.203 (+5.55%) | 8.761 (-0.07%) |
| go1.28rc1 vs go1.27.3 | 6,634.240 (-11.32%) | 269.339 (+31.73%) | 16,459,458 (-185424 bytes) | 8.688 (-0.35%) | 8.533 (-2.68%) |

## Observed regressions

A regression is any binary-size or allocation increase, or a timing/RSS increase greater than 5% in medians. Timing changes are observations from this run, not proof of a statistically significant compiler or dependency effect.

- go1.27.3 normal binary grew by 41,264 bytes (0.167%).
- go1.27.3 internal/github/attachments/BenchmarkUploadCloud1MiB median ns/op increased by 16.67% with updated dependencies.
- go1.27.5 normal binary grew by 41,264 bytes (0.167%).
- go1.27.5 cold build median increased by 5.72% with updated dependencies.
- go1.27.5 internal/github/attachments/BenchmarkUploadCloud1MiB median B/op increased by 38.500 (0.05%).
- go1.27.5 internal/github/web/BenchmarkMultipartPayload1MiB median B/op increased by 2.000 (0.03%).
- go1.28rc1 internal/github/attachments/BenchmarkUploadCloud1MiB median B/op increased by 64.000 (0.08%).
- On updated dependencies, go1.27.5 normal binary is 1,248 bytes larger than go1.27.3.
- On updated dependencies, go1.27.5 release binary is 16,784 bytes larger than go1.27.3.
- On updated dependencies, go1.27.5 warm build median is 28.90% higher than go1.27.3.
- On updated dependencies, go1.27.5 --help latency median is 5.55% higher than go1.27.3.
- On updated dependencies, go1.28rc1 normal binary is 286,704 bytes larger than go1.27.3.
- On updated dependencies, go1.28rc1 warm build median is 31.73% higher than go1.27.3.

## Updated-dependency verification

| Compiler | go mod verify | go vet ./... | go test -race -cover ./... | Coverage summary | go build ./... |
| --- | --- | --- | --- | --- | --- |
| go1.27.3 | PASS (0.942 s) | PASS (2.303 s) | PASS (16.939 s) | 8 test packages, mean 77.17%, min 57.60%, max 88.90% | PASS (1.081 s) |
| go1.27.5 | PASS (0.932 s) | PASS (2.366 s) | PASS (15.176 s) | 8 test packages, mean 77.17%, min 57.60%, max 88.90% | PASS (1.083 s) |
| go1.28rc1 | PASS (0.888 s) | PASS (2.338 s) | PASS (10.841 s) | 8 test packages, mean 77.17%, min 57.60%, max 88.90% | PASS (0.993 s) |

## Recommendation

Use **go1.27.5** for production. It is the latest stable Go release in this comparison (released 2026-12-04). On updated dependencies its cold/warm build medians are 7,684.460/263.542 ms, its release binary is 16,661,666 bytes (15.889803 MiB), and its missing-file median latency is 8.761 ms.

Relative to go1.27.3 on updated dependencies, go1.27.5 changes cold build time by 2.72% and release size by +16784 bytes. The compatibility checks pass on all tested compilers, but the observed regressions above must be weighed before rollout.

go1.28rc1 is useful for forward-compatibility testing, but it is a release candidate. Do not use it for production without explicitly accepting pre-release risk. The synthetic local benchmarks measure this CLI's parsing, multipart streaming, loopback upload flow, startup, and local error path; they do not predict GitHub network latency.

## Caveats

- Results cover one macOS 26.7.3 arm64 host and cannot establish cross-platform behavior.
- Runtime latency includes the `/usr/bin/time -l` wrapper. RSS is per-process peak RSS, not incremental memory used by Go.
- Warm builds reuse the compile cache; cold builds reuse only the downloaded module cache.
- No benchmark test or runtime workload contacts GitHub. The report makes no claim about live upload throughput.
- The dependency comparison is controlled because only go.mod/go.sum differ. Compiler comparisons use the updated dependency state.
