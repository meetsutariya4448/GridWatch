# GridWatch — next-day electricity-demand forecasting under a 24-hour data delay

Source repository: [GridWatch](https://github.com/meetsutariya4448/GridWatch). See [GitHub publication scope](docs/github_publication.md) for included assets and reproduction boundaries.

A retrospective forecasting and reliability study of ERCOT hourly demand (EIA-930). At 00:00 UTC each day, forecast
the next 24 hourly demand values when the newest available observation is assumed to be 24 hours old, so every model
issues a 48-step forecast and only steps 25–48 are scored. The study compares seasonal baselines, ridge, harmonic
regression with AR(1) errors, LightGBM and a pinned Chronos-2 foundation model. It tests calibrated 80%/90% intervals
and reports where forecasts fail. A simpler model winning was an acceptable outcome.

**Status:** milestones M0–M12 executed and verified, including the pinned Chronos-2 comparison and one approved,
bounded S3 artifact round trip (58 objects, checksums verified, bucket deleted). Open user follow-ups: delete the
temporary IAM user/key and check the AWS bill after settlement. See [DELIVERABLES.md](DELIVERABLES.md) and
[docs/implementation_status.md](docs/implementation_status.md).

## Main results (final test: 273 daily origins, Jan 1 – Sep 30 2026, 6,552 hourly targets, no exclusions)

| Model | MAE (MWh/h) | WAPE | vs weekly naive |
|---|---:|---:|---:|
| **LightGBM (validation-locked champion)** | **2,670** | 4.4% | −37.7% [−45.2%, −29.4%] |
| Chronos-2 (pinned, zero-shot, CPU) | 2,773 | 4.6% | −35.3% |
| LightGBM demand-only (ablation) | 2,810 | 4.7% | |
| Ridge | 2,856 | 4.7% | −33.4% |
| Daily seasonal (y[t−48h]) | 3,569 | 5.9% | −16.8% |
| Harmonic regression + AR(1) | 3,726 | 6.2% | −13.1% (interval spans 0) |
| Weekly seasonal naive (reference) | 4,288 | 7.1% | — |

- Chronos-2 − LightGBM: +3.9% MAE, 97.5% paired block-bootstrap interval −2.6% … +10.9% → **inconclusive**.
- Locked intervals: LightGBM 81.4% / 91.3% hourly coverage for nominal 80% / 90% (whole-day 80% coverage only 42%);
  raw quantiles under-covered (70.2% / 82.0%).
- Weak conditions: spring coverage, May and January, afternoon hours, and under-forecasting during 2026 load growth.
- Full write-ups: [executive memo](reports/executive_memo.md), [methods](reports/methods_report.md),
  [reliability](reports/reliability_report.md), [calibration](reports/calibration_report.md),
  [model cards](reports/model_cards.md), [figures](reports/figures/).

## Check a fresh checkout

Run `uv sync --frozen` (on macOS, install `libomp` first), then run `uv run --frozen python -m pytest -ra`.
No EIA key or model download is needed for this check. The suite verifies the published snapshot CSV
and JSON against the frozen manifest. It reports skips for frozen-registry reconciliation when either
local Parquet file is missing and for Chronos adapter tests when the pinned weights are absent.

## Reproduce the study

```bash
# 1. Environment (Python 3.12 arm64; macOS also needs: brew install libomp)
uv sync --frozen

# 2. Data. Either use the frozen raw snapshot in data/raw/ (shipped in the release), or re-acquire:
#    put EIA_API_KEY=... in .env (git-ignored; free key from https://www.eia.gov/opendata/register.php)
.venv/bin/python scripts/acquire_api.py ERCO snap_20261011     # plus ISNE, NYIS for the region gate
.venv/bin/python scripts/acquire_bulk.py ISNE,NYIS,ERCO          # official bulk reconciliation extracts
#    (a re-acquisition is a new, possibly revised snapshot; the frozen manifest records the original hashes)

# 3. Pinned Chronos-2 weights (revision e19c427c…, SHA-256 verified; not redistributed)
.venv/bin/python scripts/download_model.py

# 4. Everything else, offline, no AWS:
./scripts/rebuild_all.sh
.venv/bin/python scripts/compare_rebuild.py <path-to-another-build>   # optional comparison
```

Optional MLflow UI (localhost only):
`.venv/bin/mlflow ui --backend-store-uri sqlite:///tracking/mlflow.db --host 127.0.0.1 --port 5000`.

## Layout

```
configs/    protocol.yaml (frozen contract), locked_selection.yaml, locked_calibration.yaml, aws/ policy
src/gridwatch/  acquire, quality, timeline, calendar_features, features, models, backtest, calibration,
                metrics, bootstrap, chronos_adapter, tracking, experiment
scripts/    pipeline steps (acquire → audit → validate → prequential → calibrate → evaluate → figures → reports)
sql/        annotated DuckDB audits and reconciliations
tests/      48 tests: acquisition contract, units/DST, future-value invariance, maturity, bridge alignment,
            Chronos grouping/quantiles, metrics, bootstrap, calibration, MLflow recovery
reports/    memo, methods, reliability, calibration, model cards, tables/, figures/
docs/       analysis plan, deviations, status, data dictionary, selection record, audits, interview guide
evidence/   claim ledger, MLflow index, rebuild and recomputation checks, Chronos provenance, AWS plan evidence
```

## Honest scope

Revised data, not historical release vintages; the 24-hour delay is an assumption; one region; January–September only;
interval coverage is empirical and hourly-marginal; Chronos-2 may have seen ERCOT load during pretraining. No business
impact, savings, deployment or cloud compute is claimed; AWS use was limited to one temporary S3 round trip. Data: U.S. Energy Information Administration (EIA-930),
accessed 2026-10-11; EIA does not endorse this work.
