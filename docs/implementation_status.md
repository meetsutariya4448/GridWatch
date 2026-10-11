# Implementation status

Status vocabulary: **planned** (not started), **executing**, **executed** (ran, gate not yet
judged), **passed** (gate criteria met with evidence), **failed**, **blocked** (external dependency),
**pending-approval**. A missing or skipped gate is never marked passed.

| Milestone | Status | Evidence | Unresolved dependencies |
|---|---|---|---|
| M0 Freeze | **passed** | configs/protocol.yaml (SHA-256 5617534f…, commit cecece3), docs/analysis_plan.md, docs/assumptions.md | — |
| M1 Environment & acquisition | **passed** | uv.lock; ISNE/NYIS/ERCO 59-partition API pulls (42,361/42,361 rows each, contracts + overlap re-checks passed); 11 bulk extracts; data/processed/data_manifest_snap_20261011.json | — |
| M2 Quality & availability | **passed** | reports/data_quality_report.md; sql/01–04; region gate ISNE failed, NYIS failed, ERCO passed (selected); registry 1,734/1,734 eligible; 24 tests passed | — |
| M3 Baselines & ridge | planned | — | M2 |
| M4 Harmonic AR(1) | planned | — | M2 |
| M5 LightGBM & selection | planned | — | M2–M4 |
| M6 MLflow evidence | planned | — | M3–M5 |
| M7 Chronos-2 | planned | — | M2, M5 |
| M8 Uncertainty | planned | — | M3–M7 |
| M9 Reliability & paired inference | planned | — | M8 |
| M10 Figures; S3 | planned | — | M9; S3 needs separate approval + non-root credentials |
| M11 Tests & clean rebuild | planned | — | M0–M10 |
| M12 Evidence & interview | planned | — | M11 |

## Log

- 2026-10-11: repository initialised; Python 3.12.15 arm64 `.venv` created with `uv` (lock: `uv.lock`,
  150 packages). Imports verified (numpy 2.5.4, pandas 3.0.6, LightGBM 4.7.0, statsmodels 0.15.0,
  MLflow 3.17.0, torch 2.14.1, chronos-forecasting 2.3.2, DuckDB 1.5.6). LightGBM required Homebrew
  `libomp` (D2); 100-tree L1 training probe on 5,000 synthetic rows succeeded in 0.21 s.
- 2026-10-11: EIA DEMO_KEY returned HTTP 429 (limit 10, retry-after 19,718 s): the planned
  59-partition API acquisition requires a free personal key in `.env`.
- 2026-10-11: personal EIA key added by the user to `.env`; API acquisition executed for ISNE, NYIS,
  ERCO (61 requests each). Region gate: ISNE failed (3 null hours → 2024 eligible origins 94.0%),
  NYIS failed (11 zero hours), ERCO passed and was selected under the fixed preference (D4).
- 2026-10-11: API vs bulk reconciliation for ERCO: 41,960/42,361 exact value matches; 401 differing
  hours are not ±1 h shifts (value discrepancies between products, documented). DST offsets verified.
- 2026-10-11: Phase 1 gate review — frozen manifests/config exist; region gate passed for the selected
  region via the fixed order; registry/target keys reconcile (test_frozen_data); tests cover
  future-value invariance (DST and leap-day origins), DST calendar, maturity boundaries and bridge
  alignment (24 passed). No forecast performance computed. **Phase 1 passed.**
