# Methods report

This report describes what was executed. Contract: [configs/protocol.yaml](../configs/protocol.yaml) (frozen
2026-10-11, commit `cecece3`); deviations: [docs/deviations.md](../docs/deviations.md).

## 1. Data

- **Source.** EIA API v2 `electricity/rto/region-data`, `type=D`, `frequency=hourly` (UTC hour ending), one
  respondent, 59 month partitions (Dec 2021 … Sep 2026 + a single-hour Oct 1 2026 partition), deterministic
  `period` ordering, 5,000-row pages, capped retries, redacted key, raw page bytes with SHA-256 and retrieval time.
  Overlap re-fetches of the first and last month were byte-identical.
- **Grain and keys.** `(respondent, metric, hour_end_utc)`; 42,361 expected slots, 42,361 keys returned for each
  audited region. Absent keys and explicit nulls are kept distinct; non-positive values are invalid, never zero load.
- **Units.** API `megawatthours` per hourly row; official bulk files label the same numbers `MW` (hourly
  integrated). Values matched the bulk `Demand (MW) (Adjusted)` column on 41,960 of 42,361 ERCOT hours; the 401
  differing hours are not ±1 h shifts (product/revision differences, documented). `demand_mwh` keeps the source label;
  `demand_avg_mw = demand_mwh / 1 h` is derived explicitly.
- **Time.** UTC hour-end keys for chronology; calendar features from the interval *start* converted to
  `America/Chicago` (DST offsets and fold retained). Bulk local/UTC offsets matched the tz database on every row.
- **Region gate** (outcome-blind, fixed order ISNE → NYIS → ERCO → PJM): ISNE and NYIS failed the ≥ 95% eligible
  origins per pretest year rule; ERCO passed (100%). See [data_quality_report.md](data_quality_report.md).

## 2. Information-availability contract

Origin `o` = 00:00 UTC. Latest available demand `c = o − 24h` (assumed delay). Context: 504 slots `c−503h … c`.
Every model forecasts steps 1–48 after `c`; steps 25–48 (hour ends `o+1h … o+24h`) are scored; steps 1–24 are the
unscored bridge. Feature functions receive only the 504-slot window, so later values cannot enter; helper functions
raise on any request for a value after `c` (e.g. the literal `y[target−24h]` at a scored step). The daily seasonal
baseline therefore repeats the latest available day (scored values = `y[target−48h]`).

Splits by origin: train 2022–2023, validation 2024, interval development 2025, test 2026-01-01 … 09-30. A path from
origin `r` may enter any fit, selection or calibration at origin `o` only if `r + 24h ≤ o − 24h`. Hence the champion
lock (2025-01-01) used validation origins through 2024-12-30 and the calibration lock (2026-01-01) used 2025 origins
through 2025-12-30. Tests cover future-value invariance at DST and leap-day origins, the forbidden-lag guard,
maturity boundaries, bridge alignment and calendar labelling.

## 3. Models

| Model | Specification |
|---|---|
| Last value | `y[c]` for all 48 steps |
| Daily seasonal (delay-adjusted) | Latest available same UTC hour: `y[c + k − 24⌈k/24⌉]` |
| Weekly naive (reference) | `y[target − 168h]` |
| Ridge | Pooled direct over leads 1–48; target `y − level` (level = mean of 168 h ending at `c`); standardized numeric features + one-hot lead/hour/weekday/month; α ∈ {0.1, 1, 10, 100, 1000} → **1000** |
| Harmonic regression + AR(1) errors | statsmodels SARIMAX MLE on the trailing 56 days to the fit cutoff; local-time daily (K_d) and weekly (K_w) Fourier terms, holiday dummy; forecast `X_{c+k}β + φ^k(y_c − X_cβ)` through the bridge; grid K_d, K_w ∈ {1,2,3} → **K_d=2, K_w=1**; gate |φ| < 0.999 with logged OLS-AR(1) fallback |
| LightGBM | `regression_l1`, pooled direct leads 1–48, same target transform; features: anchor lags 0/1/2/24/48/168/336, rolling mean/std/min/max over 24/168/504 h, changes, target-aligned seasonal values (latest same hour, `t−168h`, `t−336h`), lead and known target calendar (local start hour, weekday, month, day-of-year sin/cos, weekend, US federal holiday, UTC offset); 8-config grid → **31 leaves, min leaf 50, lr 0.03**; early stopping on the last 56 admissible training origins, then refit at the best iteration |
| LightGBM quantile | Same features/hyperparameters, `quantile` objective at 0.05/0.10/0.50/0.90/0.95; crossing repaired by per-row sorting (18.4% of test rows) |
| LightGBM demand-only (ablation) | Champion configuration without calendar features except lead |
| Chronos-2 | `amazon/chronos-2` @ `e19c427c…`, weights SHA-256 verified; CPU float32, context 504, 48 steps, native median point, native 0.05/0.10/0.50/0.90/0.95; each origin its own group (`cross_learning=False`) |

Classical models refit at the first origin of every month on all admissible paths since 2022-01-01. Weather and
EIA DF are excluded. Context 168 was evaluated on 2024 for ridge and LightGBM and rejected (not > 1% better).

## 4. Selection

Within each family, lowest origin-weighted 2024 MAE with a 1% simpler-configuration tie rule; champion across ridge,
harmonic-AR and LightGBM by the same rule (complexity order ridge < harmonic-AR < LightGBM). LightGBM (validation MAE
2,746.7) beat ridge (2,888.2) by 4.9% and was locked. Details: [docs/selection_record.md](../docs/selection_record.md).

## 5. Uncertainty

(a) Signed-residual intervals from each model's last 90 matured prequential paths, per scored step
(order statistics ⌊(n+1)α/2⌋ and ⌈(n+1)(1−α/2)⌉); (b) native quantiles (LightGBM quantile models, Chronos-2), raw;
(c) native intervals widened by the ⌈(n+1)(1−α)⌉-th order statistic of `max(l−y, y−u, 0)` over the last 90 matured
paths. 2025 Jan–Mar burn-in, Apr 1 – Dec 30 assessment; lock rule: lowest WIS among variants within 5 pp of nominal
at both levels. Locked: LightGBM → quantile + adjustment; Chronos-2 → native + adjustment; others → residual.
WIS = (0.5·|y−m| + Σ_k α_k/2·IS_α_k)/(K + 0.5), K = 2. Report: [calibration_report.md](calibration_report.md).

## 6. Evaluation and inference

Primary metric: daily-path MAE (mean over 24 targets per origin, then equal-weight mean over origins). Secondary:
RMSE, WAPE, MASE (scale 4,525.7 MWh from 2022–2023 weekly differences), bias (forecast − observed), daily peak error.
Primary contrasts: champion − weekly naive and Chronos-2 − champion. Paired moving-block bootstrap with 2,000 seeded
replicates, 7-day blocks inside contiguous runs (3- and 14-day sensitivity), identical blocks across models,
97.5% percentile intervals; practical threshold 2% relative MAE (0%/5% sensitivity). Reliability slices and drift
diagnostics: [reliability_report.md](reliability_report.md). Robustness: 48-hour delay (72-step forecasts) for weekly,
daily, LightGBM and Chronos-2.

## 7. Tracking and reproducibility

Local MLflow (SQLite metadata, local artifacts) records every run with data, protocol, lock-file and code hashes;
recovery of artifacts by run ID, model reload with exact prediction reproduction and independent DuckDB score
recomputation passed ([evidence/mlflow_evidence_index.md](../evidence/mlflow_evidence_index.md)). Clean rebuild results:
[evidence/rebuild_report.md](../evidence/rebuild_report.md).

## 8. Limitations

Revised snapshot rather than release-time vintages; the 24-hour delay is assumed; one region; January–September only;
intervals are empirically calibrated without exchangeability guarantees; marginal hourly coverage ≠ whole-path or peak
coverage; Chronos-2 pretraining may include ERCOT load (2004–2021); development-period Chronos inference is a
retrospective simulation with a later checkpoint; holiday effects use US federal holidays only.
