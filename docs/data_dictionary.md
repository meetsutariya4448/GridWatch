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

## Forecast ledger (artifacts/forecasts/<stage>/<model>.parquet; grain: model, origin, step, quantile)

| Column | Meaning |
|---|---|
| model, config_id | Model family and frozen configuration identifier |
| origin_utc, anchor_utc, step, target_end_utc | Timeline keys; step 1–48 from anchor, scored 25–48 |
| q | `NaN` for the point forecast, else quantile level |
| value | Unmodified prediction in source units (MWh per hour) |
| fit_cutoff_utc | Latest label time used by the parameters (≤ anchor) |
| refit_origin_utc | Origin at which the parameters were fitted (monthly refit) |
| created_at_utc, run_id | Creation time and MLflow run |

## Scores (reports/tables)

`daily_scores` (grain: model, origin): 24-target MAE, squared error sum, bias, peak error, interval
scores; `slice_scores` (grain: model, slice_type, slice_value): support, metrics, low-support flag.
