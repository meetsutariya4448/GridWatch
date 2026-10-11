# Sources, licenses and assumptions

## Data sources

| Source | Use | Terms |
|---|---|---|
| EIA API v2 `electricity/rto/region-data` (https://api.eia.gov/v2/electricity/rto/region-data/data/) | Primary demand series (type D), retrieved 2026-10-11 | EIA public data; reuse with attribution; no endorsement implied (https://www.eia.gov/about/copyrights_reuse.php). A free personal API key is required; it is stored only in the ignored `.env`. |
| EIA-930 six-month BALANCE bulk CSVs (https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/) | Independent timestamp/unit/value reconciliation and imputation flags | Same EIA terms |
| EIA-930 form instructions | Definitions (hourly integrated demand, corrections) | Reference only |

Attribution text for any public use: "Source: U.S. Energy Information Administration, Form EIA-930 Hourly Electric Grid
Monitor, accessed 2026-10-11."

## Software and model licenses

| Component | Version | License |
|---|---|---|
| Python | 3.12.15 | PSF |
| LightGBM | 4.7.0 | MIT |
| scikit-learn | 1.9.1 | BSD-3 |
| statsmodels | 0.15.0 | BSD-3 |
| MLflow | 3.17.0 | Apache-2.0 |
| PyTorch | 2.14.1 | BSD-style |
| chronos-forecasting | 2.3.2 | Apache-2.0 |
| DuckDB | 1.5.6 | MIT |
| pandas / numpy / pyarrow / matplotlib / holidays | locked in `uv.lock` | BSD/MIT/Apache family |
| Chronos-2 weights `amazon/chronos-2@e19c427c…` | SHA-256 `ddcda3c7…4f42` | Apache-2.0 per model-card metadata; **not redistributed** — downloaded by pinned revision via `scripts/download_model.py` |

Full resolved dependency set: `uv.lock` (150 packages). LightGBM on macOS additionally needs Homebrew `libomp`.

## Assumptions (final status)

| ID | Assumption | Final status | Evidence |
|---|---|---|---|
| A1 | Demand available 24 h after hour end | **assumed** (study rule); 48 h sensitivity run | reports/reliability_report.md |
| A2 | API `period` is UTC hour ending | **verified** | 41,960 exact value matches at the same UTC hour end; 0 at ±1 h for differing hours |
| A3 | API MWh per hour = bulk hourly MW numerically | **verified** (one-hour equivalence) | quality_report_ERCO |
| A4 | Snapshot is revised, not first-release | **known limitation** | 401 API–bulk differing hours |
| A5 | Provisional ISNE passes the region gate | **failed** → ERCO selected by fixed order | reports/data_quality_report.md |
| A6 | US federal holidays approximate regional holidays | **assumed** | holiday slice is low-support (15 origins) |
| A7 | Chronos-2 weights predate 2026 targets | **verified** | evidence/m7/chronos2_weight_verification.json |
| A8 | Chronos-2 pretraining excluded ERCOT | **unresolved; overlap plausible** | ERCOT zone load 2004–2021 in Chronos Datasets |
| A9 | Calendar features origin-known | **verified by construction** | calendar from timestamps only |
| A10 | Exchangeability for conformal guarantees | **not assumed** | empirical coverage reported |
