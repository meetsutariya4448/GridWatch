# Pretest selection record (M3–M5), locked at origin 2025-01-01

Scope: 2024 validation origins mature at the lock (2024-01-01 … 2024-12-30; **365 origins, 8,760
scored targets** per model, identical keys for all 28 ledgers). Forecasts come from monthly refits at
the first origin of each 2024 month using only paths with `r + 24h ≤ refit_origin − 24h`. No 2025 or
2026 outcome was read. MASE scale (2022–2023, 17,520 valid weekly pairs): 4,525.7 MWh.

## Locked choices

| Choice | Locked value | Evidence |
|---|---|---|
| Ridge | α = 1000, context 504 (`ridge-a6e54d00`), MAE 2,888.2 | lowest MAE; ctx168 MAE 2,962.6 |
| Harmonic AR(1) | K_daily = 2, K_weekly = 1, 56-day window (`harmonic_ar1-ca778f0b`), MAE 3,792.4 | lowest MAE of 9 |
| LightGBM | 31 leaves, min leaf 50, lr 0.03, context 504 (`lightgbm-0ef50615`), MAE 2,746.7 | lowest MAE of 8; ctx168 MAE 2,776.4 (not >1% better) |
| Context | 504 for ridge and LightGBM | ctx168 worse for both |
| **Classical champion** | **LightGBM `lightgbm-0ef50615`** | 4.9% lower MAE than ridge (outside the 1% tie band) |
| Reference | weekly seasonal naive (MAE 4,489.7) | prespecified |
| Demand-only LightGBM ablation | MAE 2,878.7 (`lightgbm_demand_only-a7273ed4`) | known-calendar features reduce validation MAE by 4.6% |
| Refit schedule, features, thresholds, contrasts | as frozen in configs/protocol.yaml | unchanged |

Validation-period observations (not test claims): the delay-adjusted daily seasonal baseline
(y[target−48h], MAE 3,480.0) beat the weekly reference (4,489.7); harmonic-AR(1) was weaker than both
learned models and than daily seasonal, with a negative bias (−682 MWh). LightGBM's per-refit early-stopping
iterations ranged 106–938 (never the 3,000 cap).

## Numerical / model failures (logged, qualified)

Four of nine harmonic-AR configurations had one monthly fit each (refit 2024-03-01) whose MLE
converged to φ ≈ 0.99996, failing the prespecified near-unit-root gate (|φ| < 0.999). The
prespecified OLS + lag-1 autocorrelation fallback produced that month's forecasts and the failure is
counted in `fit_failures`. The locked harmonic configuration had **zero** failures. One earlier MLflow
parent run failed before any model fit (dataset-source string error) and is retained in the store
as status FAILED.

## All candidates (2024, origins ≤ 2024-12-30)

| Config | Role | Settings | MAE | RMSE | WAPE | MASE | Bias | Fit failures |
|---|---|---|---:|---:|---:|---:|---:|---:|
| last_value-90ef42fd | baseline | {} | 8,334.3 | 11,054.1 | 15.78% | 1.842 | 6,653.9 | 0 |
| daily_seasonal-d3b4a260 | baseline | {} | 3,480.0 | 4,788.6 | 6.59% | 0.769 | 8.6 | 0 |
| weekly_seasonal-9ed9b254 | baseline | {} | 4,489.7 | 6,279.6 | 8.50% | 0.992 | 38.9 | 0 |
| ridge-5f552086 | candidate | {"alpha": 0.1, "variant": "ctx504"} | 2,935.2 | 4,025.6 | 5.56% | 0.649 | -360.9 | 0 |
| ridge-6bc2681d | candidate | {"alpha": 1.0, "variant": "ctx504"} | 2,934.1 | 4,028.3 | 5.56% | 0.648 | -360.9 | 0 |
| ridge-7ba34f5e | candidate | {"alpha": 10.0, "variant": "ctx504"} | 2,938.2 | 4,044.5 | 5.56% | 0.649 | -359.1 | 0 |
| ridge-4c9a6080 | candidate | {"alpha": 100.0, "variant": "ctx504"} | 2,929.2 | 4,044.4 | 5.55% | 0.647 | -333.7 | 0 |
| ridge-a6e54d00 | candidate | {"alpha": 1000.0, "variant": "ctx504"} | 2,888.2 | 4,028.0 | 5.47% | 0.638 | -218.0 | 0 |
| harmonic_ar1-e31354dd | candidate | {"k_daily": 1, "k_weekly": 1} | 4,037.1 | 5,660.2 | 7.64% | 0.892 | -689.3 | 0 |
| harmonic_ar1-806d6408 | candidate | {"k_daily": 1, "k_weekly": 2} | 4,055.2 | 5,688.5 | 7.68% | 0.896 | -712.4 | 1 |
| harmonic_ar1-095fa7b7 | candidate | {"k_daily": 1, "k_weekly": 3} | 4,069.5 | 5,704.4 | 7.70% | 0.899 | -719.3 | 1 |
| harmonic_ar1-ca778f0b | candidate | {"k_daily": 2, "k_weekly": 1} | 3,792.4 | 5,331.2 | 7.18% | 0.838 | -681.6 | 0 |
| harmonic_ar1-a274a0f9 | candidate | {"k_daily": 2, "k_weekly": 2} | 3,821.6 | 5,370.9 | 7.24% | 0.844 | -704.2 | 0 |
| harmonic_ar1-9f7c44bc | candidate | {"k_daily": 2, "k_weekly": 3} | 3,837.1 | 5,387.9 | 7.26% | 0.848 | -715.6 | 0 |
| harmonic_ar1-aba94b3f | candidate | {"k_daily": 3, "k_weekly": 1} | 3,860.6 | 5,465.6 | 7.31% | 0.853 | -711.5 | 1 |
| harmonic_ar1-c7820583 | candidate | {"k_daily": 3, "k_weekly": 2} | 3,902.6 | 5,525.2 | 7.39% | 0.862 | -730.7 | 1 |
| harmonic_ar1-5b272460 | candidate | {"k_daily": 3, "k_weekly": 3} | 3,822.6 | 5,362.6 | 7.24% | 0.845 | -631.4 | 0 |
| lightgbm-da275c9b | candidate | {"num_leaves": 15, "min_data_in_leaf": 50, "learning_rate": 0.03, "variant": "ctx504", "calendar": true} | 2,781.5 | 4,030.3 | 5.27% | 0.615 | -59.8 | 0 |
| lightgbm-a1006a8d | candidate | {"num_leaves": 15, "min_data_in_leaf": 50, "learning_rate": 0.1, "variant": "ctx504", "calendar": true} | 2,780.7 | 4,015.5 | 5.26% | 0.614 | -135.8 | 0 |
| lightgbm-700fe723 | candidate | {"num_leaves": 15, "min_data_in_leaf": 200, "learning_rate": 0.03, "variant": "ctx504", "calendar": true} | 2,801.3 | 4,048.1 | 5.30% | 0.619 | -39.6 | 0 |
| lightgbm-2b76e6dd | candidate | {"num_leaves": 15, "min_data_in_leaf": 200, "learning_rate": 0.1, "variant": "ctx504", "calendar": true} | 2,784.7 | 4,010.5 | 5.27% | 0.615 | -63.9 | 0 |
| lightgbm-0ef50615 | candidate | {"num_leaves": 31, "min_data_in_leaf": 50, "learning_rate": 0.03, "variant": "ctx504", "calendar": true} | 2,746.7 | 3,968.6 | 5.20% | 0.607 | -71.9 | 0 |
| lightgbm-530cfba2 | candidate | {"num_leaves": 31, "min_data_in_leaf": 50, "learning_rate": 0.1, "variant": "ctx504", "calendar": true} | 2,795.0 | 4,041.9 | 5.29% | 0.618 | -74.8 | 0 |
| lightgbm-902fe429 | candidate | {"num_leaves": 31, "min_data_in_leaf": 200, "learning_rate": 0.03, "variant": "ctx504", "calendar": true} | 2,793.3 | 4,000.0 | 5.29% | 0.617 | -103.6 | 0 |
| lightgbm-b55e021f | candidate | {"num_leaves": 31, "min_data_in_leaf": 200, "learning_rate": 0.1, "variant": "ctx504", "calendar": true} | 2,819.3 | 4,035.5 | 5.34% | 0.623 | -96.6 | 0 |

MLflow: experiment `gridwatch/ERCO/h24/delay24/protocol-v1`, parent run
`9f2f0a9ef7f04995abae2242fe8ce223`; the lock is also logged as `selection_lock.json` in that run.
