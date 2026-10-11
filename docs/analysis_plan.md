# GridWatch frozen analysis plan (protocol v1)

Frozen: 2026-10-11, before acquiring the study series or computing any forecast. Machine-readable
contract: [configs/protocol.yaml](../configs/protocol.yaml); its SHA-256 is recorded in
[implementation_status.md](implementation_status.md) at the M0 commit.

**Blinding statement.** During planning, 3,239 bounded EIA D/DF rows (four candidate regions, three
short windows) and one count-only query were inspected for feasibility. No GridWatch forecast was
computed. This is a *frozen prospective analysis procedure for a retrospective dataset*, not a wholly
blinded preregistration.

## 1. Estimand and experiment

Retrospective rolling-origin backtest on a **revised** EIA-930 demand snapshot under an **assumed**
24-hour observation delay. It is information-restricted in code; it is not a verified historical
point-in-time experiment (original public vintages are unavailable).

- Series: EIA `electricity/rto/region-data`, type `D`, one respondent. Provisional ISNE
  (ISO New England), subject to the outcome-blind region gate (section 3).
- Keys: `(respondent, metric, hour_end_utc)`. API MWh labels preserved (`value_units_source`);
  equivalent hourly-average MW = MWh / 1 h is derived explicitly after reconciliation.
- Origin `o` = 00:00 UTC daily. Available anchor `c = o − 24h`. Context: 504 slots `c−503h … c`.
- Every model outputs steps 1–48 after `c`; steps 25–48 (hour ends `o+1h … o+24h`) are scored.
  Steps 1–24 are the unscored bridge. Optional exploratory secondary window: steps 25–36.
- `y[target−24h]` is unavailable for every scored target. The daily seasonal baseline repeats the
  latest available 24-hour pattern; its scored values equal `y[target−48h]`.

## 2. Splits and maturity

| Role | Origins (UTC dates, inclusive) | Use |
|---|---|---|
| Initial training | 2022-01-01 – 2023-12-31 | Fit parameters only |
| Validation | 2024-01-01 – 2024-12-31 | Bounded tuning, context choice, champion lock (origins ≤ 2024-12-30) |
| Interval development | 2025-01-01 – 2025-12-31 | Prequential residuals; Jan–Mar burn-in; Apr–Dec assessment; lock with origins ≤ 2025-12-30 |
| Final test | 2026-01-01 – 2026-09-30 | Locked adaptive protocol; ≤ 273 origins, ≤ 6,552 targets |

At any origin `o`, a training or calibration path from origin `r` is admissible only when
`r + 24h ≤ o − 24h`. All scalers, thresholds and parameters inherit the fit cutoff. Classical
models refit monthly at the first origin of each month on all admissible paths since 2022-01-01.
Forecasts are append-only and never replaced after outcomes are known.

## 3. Data quality and region gate (outcome-blind)

Pretest (2022–2025) gates: ≥ 99% valid hourly D values; zero unresolved conflicting keys; no
unexplained authority break; ≥ 95% eligible daily origins in each pretest year. Fixed preference
ISNE → NYIS → ERCO → PJM; the first passing candidate is selected. If none pass, stop for a revised
data plan. Test-period completeness below 90% of planned origins triggers a restricted-cohort label.

Common eligibility mask (shared by all models, fixed before modelling): all 504 context slots and all
24 scored targets present, non-null, finite and > 0. No imputation. Exclusions are reported by reason,
split and month. Model failures are never a further exclusion.

## 4. Models (fit in order)

1. Last value; 2. recursive daily seasonal (delay-adjusted); 3. weekly seasonal naive (prespecified
reference); 4. pooled direct ridge (α grid 0.1–1000, training-only standardisation); 5. dynamic
harmonic regression with AR(1) errors (K_daily, K_weekly ∈ {1,2,3}, constant, holiday dummy, 56-day
trailing fit window, monthly refit, residual state through the bridge); 6. pooled direct LightGBM
(`regression_l1`, 8 enumerated configurations, early stopping on the last 56 admissible training
origins inside each fit, refit at best iteration) plus quantile models (0.05/0.10/0.50/0.90/0.95) at
the locked point hyperparameters; demand-only LightGBM ablation; context-168 ablation.

Pretrained: `amazon/chronos-2` revision `e19c427c…` (weights SHA-256 `ddcda3c7…`), CPU, context 504,
48 steps, native median point, native quantiles; every origin in its own group. Bolt-small fallback
only after a documented pretest resource failure.

Features: anchor lags 0/1/2/24/48/168/336 h, rolling mean/std/min/max over 24/168/504 h ending at `c`,
recent changes, target-aligned seasonal values (latest-available same UTC hour, `y[target−168h]`,
`y[target−336h]`), lead, and known target calendar (local interval-start hour, weekday, month,
day-of-year sin/cos, weekend, US federal holiday with observed days, UTC offset). Demand features are
de-levelled by the 168-hour mean ending at `c`; models predict `y − level`. Weather and EIA DF are
excluded.

## 5. Selection (pretest only)

Within each family, the lowest 2024 origin-weighted daily-path MAE (origins mature at 2025-01-01);
ties within 1% relative go to the simpler configuration. Champion among ridge, harmonic-AR and
LightGBM by the same rule with complexity order ridge < harmonic-AR < LightGBM. Context 504 is
primary unless context 168 is better by more than 1% relative. Final-test scores never change any
choice.

## 6. Metrics and contrasts

Primary: daily-path MAE (per-origin mean over 24 targets, then equal-weight mean over origins).
Secondary: RMSE, WAPE, MASE (scale = mean |y[t] − y[t−168h]| over valid 2022–2023 pairs), bias
(forecast − actual), daily peak error. Primary contrasts: champion − weekly naive; Chronos-2 −
champion (if executed). Paired moving-block bootstrap, 2,000 replicates, 7-day blocks inside
contiguous runs of eligible origins (blocks never bridge gaps), same blocks for both models, 97.5%
percentile intervals; 3/14-day sensitivity. Practical threshold 2% relative MAE (0%/5% sensitivity),
illustrative only.

## 7. Uncertainty

80% and 90% central intervals. (a) Signed-residual intervals per scored step from the last 90
matured prequential paths (order-statistic rule in the protocol). (b) LightGBM quantile models and
Chronos-2 native quantiles, raw. (c) Past-only adjustment: `E = max(l − y, y − u, 0)` per step over the
last 90 matured paths, widen by the `ceil((n+1)(1−α))` order statistic; unsupported if rank > n.
180-path sensitivity is exploratory. 2025 Jan–Mar burn-in; Apr–Dec assessment selects each model's
primary variant by the protocol lock rule; locked before 2026. Coverage, width, pinball loss and
two-level WIS. No exchangeability guarantee is claimed; marginal hourly coverage ≠ path or peak
coverage.

## 8. Reliability slices

Lead, local interval-start hour, origin month, local season, US federal holidays, ex-post high demand
(> 2022–2023 hourly 95th percentile), ex-post large ramp (|Δy| > training 95th percentile),
origin-known high anchor (y[c] > training 95th percentile), missingness/drift. Fewer than 30 distinct
origins → low-support flag, descriptive only. Realized load/ramp slices are ex-post diagnostics, not
alerts. January–September 2026 is a partial annual test.

## 9. Reporting rules

Negative and inconclusive results are retained. No fabricated metrics, runtime, business impact,
platform execution or coverage guarantees. Any protocol change is logged in
[deviations.md](deviations.md) before rerunning; changed-test analyses are exploratory.
