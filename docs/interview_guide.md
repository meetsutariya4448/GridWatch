# Interview guide: GridWatch

Each question has the criteria a strong answer meets, tied to this project's actual evidence. Questions 1–10 are the
difficult ones. Numbers are from `reports/tables/` and are reproduced by `scripts/recompute_headlines.py`.

## Ten difficult questions

1. **Why is a next-24-hour forecast a 48-step forecast here?**
   Criteria: origin 00:00 UTC; latest available demand c = o − 24h (assumed delay); the model must forecast steps
   1–24 (bridge, o−23h … o) before steps 25–48 (o+1h … o+24h); only 25–48 are scored. Draw the timeline; mention the
   72-step / steps 49–72 delay-48 sensitivity.

2. **Does delaying the data by 24 hours make the backtest point-in-time?**
   Criteria: no. The values are a revised snapshot retrieved 2026-10-11; delay restricts timestamps but does not
   recover first-release vintages. Evidence: 401 ERCOT hours differ between same-day API and bulk products, and ISNE
   API nulls exist where bulk has values — the series is mutable.

3. **Why does a literal "yesterday" baseline leak, and what did you use instead?**
   Criteria: target − 24h > c for every scored target; the feature guard raises `AvailabilityError` (tested). The
   delay-adjusted daily baseline repeats the latest available day, i.e. y[target − 48h]; it scored MAE 3,569 and beat
   weekly naive by 16.8%.

4. **Which December 2025 forecasts could calibrate the January 1, 2026 test intervals?**
   Criteria: a path from origin r is mature at o only if r + 24h ≤ o − 24h, so r ≤ Dec 30; the Dec 31 path ends at
   Jan 1 00:00 > c. Same rule at the 2025-01-01 champion lock (validation origins ≤ 2024-12-30) and at every monthly refit
   (tested in `test_fit_maturity_at_monthly_and_year_boundaries`).

5. **Your models refit monthly during the test. Is the test still fair?**
   Criteria: yes under a prespecified prequential rule — schedule, hyperparameters and interval recipes were locked and
   committed (tags `champion-lock-2025-01-01`, `calibration-lock-2026-01-01`) before any 2026 forecast; refits use only
   matured labels; original forecasts are never replaced. It differs from a static model; both facts are reported.

6. **Chronos-2's checkpoint predates 2026. Is the test clean for it?**
   Criteria: date overlap is excluded (weights first published 2025-10-30, verified SHA-256), but domain/region overlap
   is not: Chronos Datasets contains ERCOT weather-zone load 2004–2021. Held out from my training ≠ held out from vendor
   pretraining. 2025 development inference is a retrospective simulation with a later checkpoint.

7. **How could batching leak information between origins with Chronos-2, and how did you test it?**
   Criteria: Chronos-2 supports grouped (cross-learning) attention; a batch containing later origins could inform
   earlier ones. Each origin was its own group; the test changes later contexts radically and asserts the earlier
   forecast is unchanged, and a positive control with cross-learning shows the test can detect sharing.

8. **Why not compute a confidence interval from the 6,552 hourly errors?**
   Criteria: hours within a day and adjacent days are dependent; paired daily losses were resampled with 7-day moving
   blocks (3/14 sensitivity), identical blocks for both models, blocks never bridging excluded dates; 97.5% for two
   contrasts. Limits: nonstationarity, block-length choice, a single partial year.

9. **Your 80% intervals covered 81.4% of hours. Are they good?**
   Criteria: marginal coverage is near nominal, but whole-day coverage was only 42%; coverage was 73.7% in spring and
   67.7% in May; width (9,045 MWh) matters — weekly-naive intervals also covered ~81% but were far wider (WIS 2,289 vs
   1,330). No exchangeability guarantee for dependent, drifting demand.

10. **How would you build a forecast-error risk flag without leakage?**
    Criteria: generate genuinely out-of-sample base forecasts; freeze the threshold from pretest prequential errors;
    train the classifier on later origins with origin-known features only (anchor level, recent changes, calendar,
    interval width, model disagreement); calibrate in a later year; evaluate once. Fitted residuals and realized peaks
    are invalid predictors. Not implemented here (optional, out of scope).

## Data and protocol

11. **Why one region, and why ERCOT rather than ISO New England?** A frozen, outcome-blind gate (≥ 95% eligible origins
    per pretest year) failed ISNE (3 null hours → 94.0% in 2024) and NYISO; ERCOT was next in the fixed order. Never
    chosen by accuracy; limits external validity.
12. **What is the demand unit?** API label MWh per hourly row; bulk labels MW (hourly integrated); numerically equal for
    one hour (verified on 41,960 hours); MW and MWh remain different dimensions; both columns kept.
13. **Why UTC keys?** Unambiguous through DST; local calendar features come from interval starts; a UTC day always has 24
    targets while local days have 23/25 hours (tested on 2024-03-10 and 2024-11-03 America/Chicago).
14. **Why not random cross-validation?** Serial dependence and future information; chronology plus maturity both matter.
15. **Why exclude EIA's day-ahead forecast and weather?** Issue times/vintages are unverified; realized weather is
    unknowable at origin; would need archived forecasts with verified publication time.
16. **How did you audit the data?** DuckDB SQL: expected grid vs keys, duplicates/conflicts, gap runs (gaps-and-islands),
    monthly unit/name domains, API vs bulk reconciliation with ±1 h shift test, DST offsets.
17. **What would change with 48 hours of delay?** Measured: LightGBM 3,215 vs 2,670; Chronos-2 3,352; weekly unchanged
    (y[t−168h] available either way).

## Models and selection

18. **What does LightGBM learn here?** Pooled direct map from causal demand summaries, target-aligned seasonal values,
    lead and known calendar to y − level; L1 objective; no future weather.
19. **Why can ridge be competitive?** Strong linear seasonal/lag structure; ridge was 6.5% worse than LightGBM on test
    (interval 2.0%–11.4%), 2,856 MWh.
20. **Why include harmonic regression with AR(1) errors?** Structured, interpretable comparator; it was weak (MAE 3,726)
    because a 56-day window and few harmonics cannot track shape and level changes; numerical gate rejected near-unit-root fits.
21. **How did you control selection optimism?** ≤ 25 bounded configurations, 2024 only, simpler-config tie rule, locked
    before 2025/2026 outcomes; test leaderboard is descriptive.
22. **Why the demand-only ablation?** Separates calendar information from architecture: calendar features improved
    LightGBM by 5.0%; Chronos-2 vs demand-only LightGBM was −1.3% (inconclusive).
23. **Why early stopping inside each fit, and could it leak?** Window = last 56 admissible training origins, all matured
    before the refit cutoff; then refit at the best iteration.
24. **What happens when a model fails?** Logged and counted, never dropped from the denominator; e.g. near-unit-root
    harmonic fits used the prespecified fallback; no test failures occurred for any model.

## Uncertainty and evaluation

25. **What metrics and why MAE primary?** Daily-path MAE, origin-equal weight; RMSE, WAPE, MASE (scale 4,525.7), bias,
    peak error secondary; MAE is interpretable in MWh.
26. **What is MASE here?** MAE divided by the mean |y[t] − y[t−168h]| over 2022–2023; not a percentage; LightGBM 0.590.
27. **How is WIS computed?** (0.5·|y − median| + Σ α/2 · interval score) / (K + 0.5), K = 2 (80%, 90%); not exact CRPS.
28. **How were quantile crossings handled?** Separately fitted LightGBM quantiles crossed on 18.4% of test rows; frozen
    per-row sorting, rate logged; never fabricated tails.
29. **Is a native foundation-model interval calibrated?** Not here: Chronos-2 raw 80% covered 74.2%; adjusted 81.7%.
30. **What does conformal-style adjustment guarantee here?** Nothing exact; it is a past-only empirical widening; coverage
    is measured, not guaranteed.
31. **What does a wide difference interval mean?** Chronos − LightGBM: −2.6% … +10.9% — inconclusive, not equivalence.
32. **Where does the champion fail?** Spring coverage, May and January errors, afternoon hours (16:00 local start), and
    under-forecasting on ex-post high-load hours (bias −1,072 MWh) during 2026 load growth (+1.5% to +14.6% vs 2025 Mar–Sep).
33. **Are high-load slices alerts?** No; realized high-load/ramp labels are ex-post diagnostics. Only the anchor-level
    slice is origin-known.

## Engineering and communication

34. **How is MLflow useful here?** SQLite + local artifacts; each run tagged with data/protocol/lock/code hashes;
    recovered a forecast artifact by run ID, reloaded the model and reproduced predictions exactly, and recomputed the
    score in DuckDB.
35. **How do you reproduce the results?** `uv sync --frozen`, frozen raw pages, pinned weights; `scripts/rebuild_all.sh`
    in a clean clone; compared keys exactly and values within tolerances frozen beforehand (`evidence/rebuild_report.md`).
36. **Why was AWS limited to S3, and what exactly ran?** Small data and CPU inference fit locally. After separate
    approval, one private bucket held 58 objects (18.9 MB) for about 2.5 minutes. Every download matched SHA-256;
    anonymous, plain-HTTP and out-of-prefix requests were denied; the bucket was deleted. Estimated cost ≤ $0.0021, bill
    pending. A non-root, bucket- and prefix-scoped IAM user was used. Gap disclosed: the post-delete HeadBucket code
    wasn't recorded.
37. **Can you promise a $1 AWS cap?** No; Budgets alerts are not hard caps; the plan enforces activity limits.
38. **What would make this impressive if Chronos had lost clearly?** Strong baselines, fair protocol, calibrated
    uncertainty, measured compute trade-off and honest negative evidence — the same as now.
39. **What remains before operational use?** Archived release-time data, full-year evaluation, other regions, verified
    weather forecasts, monitoring, prospective validation with operator cost functions.
40. **What would you do next?** Prospective vintage capture; weather-forecast extension with verified issue times; a
    second region; adaptive calibration for drift.

## 30-second summary (measured)

"I benchmarked next-day ERCOT demand forecasts under an explicit 24-hour data delay. A pretest-locked LightGBM cut
daily MAE by about 38% versus a weekly seasonal baseline on 273 test days (interval 29%–45%), with calibrated 80%/90%
intervals near nominal per hour. A pinned Chronos-2 model was fast on CPU but not distinguishable from LightGBM. All runs
are tracked in MLflow and reproduce in a clean rebuild."
