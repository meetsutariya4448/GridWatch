# Model cards and dataset card

Common contract for every model: **intended use** — retrospective benchmarking of next-24-hour ERCOT demand
forecasts issued at 00:00 UTC under an assumed 24-hour data delay; **not** for operational dispatch, market bidding,
reliability decisions or other regions without new validation. Input: the 504 hourly values ending at `c = o − 24h`
(plus known calendar where stated). Output: 48 hourly values after `c`; steps 25–48 are the next 24 hours after
origin. Units: MWh per hour (≈ average MW). Test: 273 origins, 6,552 targets, 2026-01-01 … 09-30. Code license:
project code (no license chosen yet); data: EIA public data with attribution.

## LightGBM direct (classical champion) — `lightgbm-0ef50615`

- **Training:** pooled direct regression over leads 1–48, `regression_l1`, 31 leaves, min 50 per leaf, learning rate
  0.03, feature fraction 0.9, deterministic, seed 20261011, 4 threads; early stopping (100 rounds, ≤ 3,000 trees) on
  the last 56 admissible origins, refit at best iteration; monthly refits on matured paths since 2022-01-01
  (34,992 rows at the first 2024 refit to 81,744 at the last 2026 refit).
- **Tuning budget:** 8 enumerated configurations + context-168 and demand-only ablations, 2024 validation only.
- **Metrics (test):** MAE 2,670, RMSE 3,713, WAPE 4.4%, MASE 0.590, bias −284; −37.7% MAE vs weekly naive
  (97.5% interval −45.2% … −29.4%). Locked intervals (quantile models + past-only adjustment): coverage 81.4% / 91.3%,
  WIS 1,330.4; whole-day 80% coverage 42%.
- **Runtime:** 58.7 s for the 2026 test (9 monthly refits, M1 Pro CPU); quantile models add five fits per month.
- **Failure cases observed:** spring (MAM) 80% coverage 73.7%; May 2026 67.7%; under-forecasting on realized high-demand
  hours (bias −1,072). Quantile models cross on ~18% of rows before repair.

## LightGBM demand-only (ablation) — `lightgbm_demand_only-a7273ed4`

Same as the champion without known-calendar features (lead retained). Test MAE 2,810 (+5.0% vs champion; interval
1.9%–8.3% worse). Purpose: separate architecture from calendar information when comparing with univariate Chronos-2.

## Ridge — `ridge-a6e54d00`

α = 1000 from {0.1, 1, 10, 100, 1000}; training-only standardization; one-hot lead, local hour, weekday, month. Test
MAE 2,856 (LightGBM 6.5% lower, interval 2.0%–11.4%); residual intervals 81.8% / 91.1%; 1.6 s for the test stage.

## Harmonic regression with AR(1) errors — `harmonic_ar1-ca778f0b`

K_daily = 2, K_weekly = 1, constant, holiday dummy; 56-day trailing MLE window; residual state carried through the
bridge. Test MAE 3,726 (−13.1% vs weekly, interval spans zero). Near-unit-root fits (|φ| ≥ 0.999) are rejected and
replaced by a logged OLS-AR(1) fallback: one such month in the 2025 interval-development run (none for this
configuration in 2024 validation and none in the test). Residual intervals under-covered (77.1% / 88.8%).

## Baselines

Weekly naive (reference) MAE 4,288; delay-adjusted daily seasonal 3,569 (beat weekly by 16.8%, interval 5.0%–28.4%);
last value 9,584. No fitting; residual intervals.

## Chronos-2 (pinned pretrained) — `amazon/chronos-2@e19c427c73837c00b5e932da5fbfede2929677ce`

- **Checkpoint:** 119.5 M float32 parameters; weights SHA-256 `ddcda3c7…4f42` verified locally; Apache-2.0 (card
  metadata); weights not redistributed. Released 2025-10-30/11-05 — before the 2026 targets.
- **Inference:** zero-shot, no fine-tuning; CPU, 4 threads, batch 1, context 504, 48 steps; native median point;
  native 0.05/0.10/0.50/0.90/0.95; one group per origin (isolation and positive-control tests pass).
- **Metrics (test):** MAE 2,773 (+3.9% vs LightGBM, interval −2.6% … +10.9%: inconclusive); locked intervals (native +
  past-only adjustment) 81.7% / 91.2%, WIS 1,349.8; raw native intervals 74.2% / 87.4%.
- **Runtime/resources:** load 3.0 s, 0.045 s per origin warm, 12.2 s for 273 origins, peak RSS 0.96 GiB; download
  13.7 s (478 MB).
- **Contamination:** Chronos Datasets includes ERCOT weather-zone load 2004–2021; inclusion in Chronos-2's training
  subset is not stated. Held out from this study's training ≠ held out from vendor pretraining. 2025 development
  forecasts are a retrospective simulation with a later checkpoint.

## Dataset card — EIA-930 ERCOT demand snapshot `snap_20261011`

- **Content:** hourly demand (type D) for respondent ERCO, UTC hour ending 2021-12-01 00:00 … 2026-10-01 00:00;
  42,361 values, all valid (31,563–91,075 MWh). Retrieved 2026-10-11 via EIA API v2.
- **Provenance:** revised snapshot; the API exposes no row-level revision/imputation flags. Same-day bulk files differ on
  401 hours (mostly Oct–Nov 2024 and Dec 2025) and flag 24 imputed hours; the API values were used unchanged.
- **Not available:** first-release vintages, actual publication times (the 24 h delay is assumed), weather.
- **Rights:** EIA public data, reuse with attribution; EIA does not endorse this study.
