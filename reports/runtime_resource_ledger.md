# Runtime and resource ledger

Hardware: Apple M1 Pro, 10 CPU cores, 32 GiB RAM, macOS 26.6.2; Python 3.12.15 arm64; CPU only, 4 threads.
Times are wall-clock seconds measured in-process (`time.perf_counter`); they vary with machine load.

## Classical models (all origins of a stage, including monthly refits)

| Model | Pretest Dec 2024–Dec 2025 (396 origins, 13 refits) s | Test 2026 (273 origins, 9 refits) s |
|---|---:|---:|
| last_value | 0.1 | 0.1 |
| daily_seasonal | 0.1 | 0.0 |
| weekly_seasonal | 0.1 | 0.1 |
| ridge | 1.7 | 1.6 |
| harmonic_ar1 | 2.5 | 1.4 |
| lightgbm | 60.8 | 58.7 |
| lightgbm_demand_only | 60.6 | 64.4 |
| lightgbm_q0.05 | 45.0 | 36.0 |
| lightgbm_q0.10 | 57.6 | 39.8 |
| lightgbm_q0.50 | 59.1 | 55.1 |
| lightgbm_q0.90 | 47.6 | 36.0 |
| lightgbm_q0.95 | 46.1 | 32.7 |

## Chronos-2 (pinned, CPU float32, batch 1)

| Stage | Origins | Load s | First call s | Warm mean s | Warm max s | Total inference s | Peak RSS (ru_maxrss) GiB | Failures |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| pilot2025 | 8 | 3.03 | 0.075 | 0.045 | 0.046 | 0.4 | 0.95 | 0 |
| pretest | 396 | 3.08 | 0.076 | 0.045 | 0.089 | 17.9 | 0.97 | 0 |
| test | 273 | 3.02 | 0.074 | 0.045 | 0.047 | 12.2 | 0.96 | 0 |
| sensitivity_delay48 | 273 | 3.44 | 0.076 | 0.044 | 0.046 | 12.1 | 0.96 | 0 |

Pilot projection for 669 calibration-plus-test origins: 33 s (gate 12 h); additional RSS 0.81 GiB (gate 8 GiB). All gates passed; Bolt-small fallback not used.
Weight download (one-time, network-dependent): 13.7 s for 477,930,472 bytes; cache 478 MB.

## Storage

Raw API pages per region ≈ 6.9–7.7 MB; bulk extracts kept for 4 regions; transient national bulk downloads
≈ 473 MB per pass (two passes, deleted after extraction). AWS: no resources used (S3 gate pending approval).
