# Executive memo: next-day ERCOT demand forecasting under a 24-hour data delay

**Audience:** an energy-analytics lead choosing a day-ahead demand forecast method. **Status:** retrospective
benchmark on a revised EIA-930 snapshot; not a production system and not operational evidence.

## 1. Question, data and protocol

Which forecasting approach should be used to predict the next 24 hourly demand values for ERCOT when the
latest demand observation available at the 00:00 UTC forecast time is assumed to be 24 hours old? Data: EIA
API `region-data`, type D, retrieved 2026-10-11, 42,361 hourly values (Dec 2021–Oct 1 2026), none missing.
ISO New England was the provisional region but failed the pre-registered data-completeness gate (three null
hours), as did NYISO; ERCOT was selected by the fixed fallback order before any forecast was made. Models were
tuned on 2024, intervals calibrated on 2025, and everything was locked before the final test: 273 daily origins,
January 1 – September 30, 2026 (6,552 hourly targets; no exclusions; no model failures).

## 2. Recommended model and the evidence

The pretest-locked **LightGBM** model (pooled direct forecasts with causal demand lags and known calendar
features, monthly refits) had test MAE **2,670 MWh per hour** (WAPE 4.4%) versus **4,288** for the weekly
seasonal reference: a **37.7% reduction** (97.5% paired block-bootstrap interval 29.4% to 45.2%). The improvement
is well above the illustrative 2% threshold under 3-, 7- and 14-day blocks and in every leave-one-month-out
check (35.8%–38.8%). LightGBM also beat ridge regression by 6.5% (secondary, interval 2.0%–11.4%).

## 3. Uncertainty and weak conditions

The locked 80% and 90% intervals (LightGBM quantile models widened by a past-only adjustment learned on 2025)
covered **81.4% and 91.3%** of test hours, at mean widths of 9,045 and 12,152 MWh. Raw quantile models
under-covered (70.2% / 82.0%) and needed the adjustment. Coverage is per hour: the whole 24-hour path fell
inside the 80% band on only 42% of days. Weak observed conditions: spring (March–May 80% coverage 73.7%; May
67.7%), January and May errors (MAE 3,504 and 3,843), afternoon local hours (worst hour-start 16:00, MAE 3,797),
and consistent under-forecasting on realized high-demand hours (bias −1,072 MWh). Mean 2026 demand exceeded 2025
in every month from March to September (+1.5% to +14.6%, largest in August–September; January–February were
1.8%–4.1% lower), so load growth beyond the training range is a plausible contributor to the under-forecasting (not proven). The high-load
findings are ex-post diagnostics, not alerts that would have fired at forecast time.

## 4. Pretrained model (Chronos-2)

The pinned Chronos-2 checkpoint (weights SHA-256-verified, released before 2026, zero-shot, CPU) reached MAE
**2,773**, **3.9% worse** than LightGBM, but the 97.5% interval (−2.6% to +10.9%) includes zero: **inconclusive**,
not evidence of equality. Interval quality was similar (WIS +1.5%, interval −4.4% to +7.3%). It was cheap to run
(0.045 s per origin, about 1 GiB of memory, 15 s for the whole test including model load). Against a demand-only
LightGBM (same information as Chronos), the difference was −1.3% (interval −7.3% to +4.6%). Caveat: Chronos'
public training collection includes ERCOT weather-zone load for 2004–2021; region overlap with its pretraining is
plausible and unresolved.

## 5. Recommendation and limits

Use the LightGBM recipe with its locked adjusted quantile intervals as the default next-day forecast under this
delay assumption; keep weekly naive as a monitoring reference. Chronos-2 is a reasonable low-maintenance
challenger but did not justify replacing the champion on this evidence. Review forecasts with extra care in spring
and during load growth beyond the training range. This study does **not** show operational savings, real-time
performance, behaviour with true first-release data vintages, October–December performance, or results for other
regions. A prospective deployment would need archived release-time data, full-year monitoring, weather forecasts
with verified issue times, and operator-defined cost thresholds.
