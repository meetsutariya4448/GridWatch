# Resume bullet candidates (not applied to any resume)

Every number below is measured and traceable to `evidence/claim_ledger.md`. Pick 2–3 for a given role. Do not add
savings, outage prevention, production deployment or cloud compute — none occurred.

1. **Forecasting + evaluation** — Backtested 8 demand-forecasting methods on 273 daily origins (6,552 hourly targets)
   of ERCOT EIA-930 data under an explicit 24-hour data-delay protocol; a validation-locked LightGBM model reduced
   daily-path MAE by 37.7% versus a weekly seasonal baseline (97.5% paired block-bootstrap interval 29.4%–45.2%).
   *Evidence: C7 — reports/tables/test2026_contrasts.csv, MLflow run 8faa3c89….*

2. **Uncertainty** — Built past-only calibrated 80%/90% prediction intervals (quantile LightGBM + rolling conformal-style
   adjustment) that reached 81.4%/91.3% hourly coverage on the held-out 2026 period, up from 70.2%/82.0% for raw quantiles,
   and reported weighted interval scores and the weaker 42% whole-day coverage.
   *Evidence: C9 — reports/tables/test2026_locked_interval_metrics.csv.*

3. **Foundation-model comparison** — Compared a checksum-pinned Chronos-2 foundation model (PyTorch, CPU, 0.045 s per
   forecast, ~1 GiB RAM) with the classical champion on identical inputs; the 3.9% MAE gap was statistically inconclusive,
   so the simpler model was retained.
   *Evidence: C8, C10 — test2026_contrasts.csv, evidence/m7/runtime_test.json.*

4. **Data engineering / reproducibility** — Acquired and audited 42,361 hourly EIA records per region with DuckDB SQL
   (grid, duplicate, gap, unit and DST reconciliation against official bulk files); tracked 60+ runs in MLflow with
   data/code hashes, reloaded models to reproduce predictions exactly, and verified a clean rebuild from a locked
   environment (91/91 outputs matched).
   *Evidence: C1, C3, C5, rebuild — evidence/rebuild_report.md.*

5. **Optional cloud clause** (only if relevant) — Verified a least-privilege S3 artifact round trip (58 objects,
   SHA-256-checked, public and out-of-prefix access denied, resources deleted).
   *Evidence: C11 — evidence/aws/.*

ATS-relevant terms that are truthful for this project: Python, pandas, SQL/DuckDB, LightGBM, scikit-learn, statsmodels,
PyTorch (inference only), MLflow, time-series forecasting, model evaluation, prediction intervals/calibration, bootstrap,
Git, AWS S3 (storage round trip only). Not truthful here: AWS compute/SageMaker, deployment/production, real-time
systems, Spark.
