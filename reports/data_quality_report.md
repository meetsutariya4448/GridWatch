# Data quality, region gate and exclusion report (M1–M2)

Snapshot `snap_20261011` — EIA API v2 `electricity/rto/region-data`, type `D`, hourly (UTC),
retrieved 2026-10-11 18:46–18:52 UTC. Source attribution: U.S. Energy Information Administration,
Form EIA-930 / Hourly Electric Grid Monitor. EIA does not endorse this study.

## Acquisition (executed)

| Item | ISNE | NYIS | ERCO |
|---|---|---|---|
| Month partitions (incl. single-hour Oct-2026) | 59 | 59 | 59 |
| Rows returned / expected slots | 42,361 / 42,361 | 42,361 / 42,361 | 42,361 / 42,361 |
| Every partition count/key/grid contract | passed | passed | passed |
| Overlap re-fetch (2021-12, 2026-09) row hashes | identical | identical | identical |
| API requests (incl. 2 re-checks) | 61 | 61 | 61 |

Credentials are read from the ignored `.env`; stored URLs carry `api_key=REDACTED` (checked: the
key string occurs in no stored file). Retries are capped at 3 per request; a long `Retry-After`
stops acquisition instead of waiting. Raw page bytes, SHA-256 and retrieval times are in
`data/raw/eia_api/snap_20261011/<region>/` and the frozen manifest
`data/processed/data_manifest_snap_20261011.json`.

Independent reconciliation source: eleven EIA-930 six-month BALANCE bulk CSVs (2021 Jul–Dec through
2026 Jul–Dec; 473,005,506 national bytes downloaded transiently because the server ignores byte
ranges; candidate rows extracted and national files deleted — deviation D1).

## Region gate (outcome-blind, fixed preference ISNE → NYIS → ERCO → PJM)

| Candidate | Pretest valid hours | Eligible origins 2022 / 2023 / 2024 / 2025 | Invalid hours | Gate |
|---|---|---|---|---|
| ISNE | 99.991% | 100% / 100% / **94.0%** / 100% | 3 null (2024-06-27 05:00, 19:00, 21:00 UTC) | **failed** (2024 < 95%) |
| NYIS | 99.986% | 100% / 100% / **88.0%** / **94.0%** | 11 zero values (4 runs, 2024-01 to 2026-02) | **failed** |
| ERCO | 100% | 100% / 100% / 100% / 100% | none | **passed** → selected |
| PJM | — | — | — | not audited (earlier candidate passed) |

A single invalid hour removes every origin whose 504-hour context or 24 scored targets contain it
(about 22 origins), which is why three isolated ISNE nulls fail the 95% per-year rule. The rule was
frozen before acquisition and applied as written; ISNE was **not** rescued by imputation, and no
forecast had been computed for any region. ERCO (Electric Reliability Council of Texas) is therefore
the study region, with `America/Chicago` local calendar labels. ISNE's three API nulls have
non-imputed values in today's bulk file — an API-versus-bulk product discrepancy that is recorded,
not filled.

## ERCO series (selected)

- 42,361 expected UTC hour-end slots; 42,361 distinct keys; 0 duplicates; 0 conflicting keys;
  0 absent; 0 null; 0 non-positive; 0 extra keys (sql/01, sql/02).
- Unit string `megawatthours` on every row; respondent name constant
  ("Electric Reliability Council of Texas, Inc.") in every month (sql/03;
  `reports/tables/erco_monthly_source_domains.csv`). No authority or unit break.
- Values 31,563–91,075 MWh per hour (mean 53,198).
- Descriptive anomaly screen (value / trailing-168 h median outside 0.6–1.6; not an exclusion rule):
  3 hours, all 2022-02-04 (a winter cold event), retained as valid.

### Timestamp and unit reconciliation (API vs official bulk)

| Check | Result |
|---|---|
| API rows joined to a bulk row on UTC hour end | 42,361 / 42,361 |
| API value exactly equal to bulk `Demand (MW) (Adjusted)` | 41,960 (99.05%) |
| Of the 401 differing hours, matches when bulk is shifted ±1 h | 0 / 0 (not a timing error) |
| Bulk local-end minus UTC-end offset vs tz database (America/Chicago) | 0 mismatches; offsets −6 and −5 |

Conclusion: API `period` is the UTC hour-ending timestamp, and API `megawatthours` per hourly row is
numerically the bulk hourly-integrated `MW` value. The study keeps the source label (`demand_mwh`)
and derives `demand_avg_mw = demand_mwh / 1 h` explicitly; MW and MWh are not the same dimension.

The 401 differing hours are value differences between two EIA products retrieved the same day:
337 h in Oct–Nov 2024 (validation year; API higher by ~500 MWh on average, max 2,523), 47 h in
Dec 2025 (calibration year; mean +1,085), and 17 h with 1–3 MWh differences (Aug 2024, Aug–Sep 2026).
The bulk file flags 24 imputed ERCO hours, 23 of them among the differing hours. We cannot tell which
product is "correct"; the API (specified primary source) is used unchanged, and this is a documented
revision/provenance limitation. The test period (2026) contains only 12 hours differing by ≤ 3 MWh.

## Origin registry and shared eligibility mask (frozen)

| Split | Origins | Eligible | Excluded |
|---|---|---|---|
| Train (2022–2023) | 730 | 730 | 0 |
| Validation (2024) | 366 | 366 | 0 |
| Calibration (2025) | 365 | 365 | 0 |
| Test (2026-01-01 – 09-30) | 273 | 273 | 0 |

Total 1,734 origins; scheduled test targets 273 × 24 = 6,552. Registry:
`data/processed/origins_ERCO_snap_20261011.{parquet,csv}` (hashes in the data manifest).

## Limitations

Revised snapshot, not first-publication vintages; the 24 h delay is assumed. The API exposes no
row-level imputation/revision flags; bulk-file flags are a different product snapshot. EIA DF
(day-ahead forecast) and weather are not used as predictors.
