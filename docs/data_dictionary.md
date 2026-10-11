# Data dictionary

## source_demand_<region>_<snapshot>.parquet (grain: one row per expected UTC hour end)

| Column | Type | Meaning |
|---|---|---|
| snapshot_id | str | Acquisition snapshot (`snap_20261011`) |
| respondent | str | EIA respondent code (null if the key was absent) |
| metric | str | `D` (demand) |
| hour_end_utc | timestamp UTC | Canonical key: end of the hourly interval |
| hour_start_utc | timestamp UTC | `hour_end_utc − 1h`; local calendar features derive from this |
| period | str | Raw API period string (`YYYY-MM-DDTHH`, UTC hour ending) |
| value_raw | str | Raw API value string |
| value_source | float | Parsed numeric value (NaN if null/non-numeric) |
| value_units_source | str | API unit label (`megawatthours`), preserved |
| status | str | `valid`, `null`, `nonnumeric`, `nonfinite`, `nonpositive`, `absent` |
| demand_mwh | float | Value when `status == valid`, else NaN (no imputation) |
| demand_avg_mw | float | Equivalent hourly-average MW = `demand_mwh / 1 h` (derived) |
| respondent_name | str | API respondent name |
| partition, source_file, retrieved_at_utc | str | Provenance of the raw page |

## origins_<region>_<snapshot>.parquet (grain: one row per daily origin)

| Column | Meaning |
|---|---|
| origin_utc | Forecast origin, 00:00 UTC |
| anchor_utc | Latest assumed-available demand `c = o − 24h` |
| context_start_utc | `c − 503h` |
| first_target_end_utc / last_target_end_utc | `o + 1h` / `o + 24h` (scored steps 25 / 48) |
| split | train / validation / calibration / test |
| context_valid_slots, target_valid_slots, bridge_valid_slots | Valid counts in each window |
| eligible, exclusion_reason | Shared data mask and reason |

## Forecast ledgers (artifacts/forecasts/<stage>/<model>.parquet; grain: origin_utc × step)

Stages: `validation2024`, `pilot2025`, `pretest` (2024-12-01 … 2025-12-31), `test` (2026-01-01 … 09-30),
`sensitivity_delay48`. Ledgers are append-only and never edited after outcomes are known.

| Column | Meaning |
|---|---|
| model, config_id | Model family and frozen configuration identifier (hash of the configuration) |
| origin_utc, anchor_utc | Forecast origin (00:00 UTC) and latest available demand time `c = o − 24h` |
| step, target_end_utc | Step 1–48 after the anchor (1–72 under the 48 h delay sensitivity); target = anchor + step h; scored steps 25–48 |
| point | Unmodified point forecast, MWh per hour (Chronos-2: native median) |
| q0.05 … q0.95 | Quantile forecasts where supported (Chronos-2 native; LightGBM quantile ledger after the frozen crossing repair) |
| q0.05_raw … q0.95_raw, crossing_repaired | LightGBM quantile ledger only: raw quantiles and whether the row was re-sorted |
| fit_cutoff_utc | Latest observation time available to the parameters (= anchor of the refit origin) |
| refit_origin_utc | Monthly refit origin whose parameters produced the forecast (null for zero-shot Chronos-2) |
| created_at_utc | Creation timestamp |

## Interval tables (artifacts/intervals/intervals_<stage>.parquet; grain: model × variant × origin × step)

`actual`, `median`, `l80/u80`, `l90/u90`, `supported80/90`, `cover*`, `below*`, `above*`, `width*`, `is80/is90`
(interval scores), `wis`, `pinball_mean5`, `crossed*`. Variants: `resid90`/`resid180` (signed-residual), `native_raw`,
`native_adj90`/`native_adj180` (past-only adjusted). The `*180` variants are exploratory sensitivities.

## Scores (reports/tables)

`daily_scores` (grain: model, origin): 24-target MAE, squared error sum, bias, peak error, interval
scores; `slice_scores` (grain: model, slice_type, slice_value): support, metrics, low-support flag.
