# Implementation status

Status vocabulary: **planned** (not started), **executing**, **executed** (ran, gate not yet
judged), **passed** (gate criteria met with evidence), **failed**, **blocked** (external dependency),
**pending-approval**. A missing or skipped gate is never marked passed.

| Milestone | Status | Evidence | Unresolved dependencies |
|---|---|---|---|
| M0 Freeze | **passed** | configs/protocol.yaml (SHA-256 5617534f…, commit cecece3), docs/analysis_plan.md, docs/assumptions.md | — |
| M1 Environment & acquisition | **passed** | uv.lock; ISNE/NYIS/ERCO 59-partition API pulls (42,361/42,361 rows each, contracts + overlap re-checks passed); 11 bulk extracts; data/processed/data_manifest_snap_20261011.json | — |
| M2 Quality & availability | **passed** | reports/data_quality_report.md; sql/01–04; region gate ISNE failed, NYIS failed, ERCO passed (selected); registry 1,734/1,734 eligible; 24 tests passed | — |
| M3 Baselines & ridge | **passed** | 3 baselines + 5 ridge configs, 2024 monthly replay; 48-step alignment and feature-lineage tests; metric fixtures (tests/test_metrics.py) | — |
| M4 Harmonic AR(1) | **passed (qualified)** | 9 configs × 12 refits; all MLE converged; 4 near-unit-root fits rejected by the gate and replaced by the logged fallback; locked config had 0 failures | — |
| M5 LightGBM & selection | **passed** | 8-config grid, ctx168 + demand-only ablations; champion LightGBM locked (configs/locked_selection.yaml, docs/selection_record.md) using origins ≤ 2024-12-30 | — |
| M6 MLflow evidence | **passed** | SQLite + local artifacts; 28 child runs; evidence/mlflow_recovery_check_validation2024.json (artifact by run ID, hash, model reload max diff 0.0, DuckDB score = logged metric, shared denominators); UI bound to 127.0.0.1 | — |
| M7 Chronos-2 | **passed** | pinned weights verified; adapter tests (grouping isolation + positive control, native quantiles); pilot gates passed; 396 pretest + 273 test origins (+273 delay-48), 0 failures; docs/pretrained_model_audit.md; evidence/m7/ | — |
| M8 Uncertainty | **passed** | configs/locked_calibration.yaml (lock committed before test); reports/calibration_report.md; tests/test_calibration.py (maturity, support, future-residual invariance, rank rules) | — |
| M9 Reliability & paired inference | **passed** | reports/reliability_report.md; reports/tables/test2026_*; 2,000-replicate paired block bootstrap (7/3/14 days); slices with support flags; delay-48 sensitivity | — |
| M10 Figures; S3 | **passed** (S3 executed; billing and IAM cleanup follow-ups open) | reports/figures/fig1–fig6; approved S3 round trip 12/12 checks (58 objects, 18.9 MB, SHA-256 verified, denial probes, bucket deleted): evidence/aws/ | User: delete IAM user/key; check bill after settlement; console-confirm no bucket remains |
| M11 Tests & clean rebuild | **passed** | 48 tests pass; clean clone + fresh uv env rebuild 91/91 items (max diff 0.0); headline recomputation 135/135 (evidence/) | — |
| M12 Evidence & interview | **passed** | evidence/claim_ledger.md; docs/interview_guide.md (40 Q, 10 hard); docs/resume_bullet_candidates.md; DELIVERABLES.md; dist/ release + SHA256SUMS | — |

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
- 2026-10-11: Phase 2 — 2024 validation executed for 3 baselines, 5 ridge, 9 harmonic-AR, 8 LightGBM
  configs plus ctx168 and demand-only ablations (28 ledgers, 365 origins × 24 targets each). Champion
  LightGBM `lightgbm-0ef50615` (MAE 2,746.7) locked; ridge 2,888.2; harmonic-AR 3,792.4; weekly 4,489.7.
  MLflow recovery checks all passed. **Phase 2 passed.**
- 2026-10-11: M7 preparation — pinned Chronos-2 weights downloaded (13.7 s) and verified
  (SHA-256 ddcda3c7…4f42, 477,930,472 bytes, revision e19c427c…, license apache-2.0). Adapter tests
  passed (native quantile mapping, finite/ordered outputs, solo = batched under later-origin mutation,
  positive control with cross-learning detects sharing). Chronos Datasets contains ERCOT zone load
  2004-01-01..2021-09-01 (possible region overlap; inclusion in Chronos-2 pretraining not confirmed).
- 2026-10-11: Phase 3 — Chronos-2 pilot (8 origins) passed all resource gates (warm 0.045 s/origin,
  +0.87 GB RSS); pretest inference for 396 origins took 17.9 s with 0 failures. Locked classical models and
  LightGBM quantile models replayed for 2024-12-01..2025-12-31 (Dec-2024 refits reproduce validation
  forecasts bit-for-bit). Calibration developed on 2025 (274 assessment origins) and locked:
  LightGBM → quantile + past-only adjustment; Chronos-2 → native + adjustment; others → 90-path residual
  intervals. **Phase 3 gate: passed for M8; M7 pretrained test inference is executed in Phase 4.**
- 2026-10-11: Phase 4 — 2026 test forecasts produced only after both locks were committed: all 8 point
  models and LightGBM quantile models (273/273 origins, 0 failures) and Chronos-2 (273 origins, 12.2 s, 0
  failures). Primary results: LightGBM − weekly naive −37.7% MAE (97.5% interval −45.2% … −29.4%); Chronos-2 −
  LightGBM +3.9% (−2.6% … +10.9%, inconclusive). Locked intervals 81.4%/91.3% (LightGBM) and 81.7%/91.2%
  (Chronos-2). Delay-48 sensitivity executed. Six figures, memo, methods, model cards, reliability and runtime
  reports written. S3 plan written and prices rechecked; **S3 round trip not executed (pending approval)**.
  Phase 4 gate: local parts passed; polished S3 sub-gate pending.
- 2026-10-12 00:00–00:03 UTC: S3 round trip executed after user approval with the non-root `gridwatch-s3` profile;
  12/12 checks passed; estimated cost ≤ $0.0021. Cleanup: objects and bucket deleted via API; the HeadBucket error
  code was not recorded (documented; console confirmation requested). IAM user/key deletion and bill check remain
  user actions.
- 2026-10-12: Phase 5 — required tests extended (fit maturity at month/year boundaries, delay-48 adapter, crossing
  repair, MLflow recovery round trip): 48 passed. Clean rebuild in a fresh clone/env from frozen raw data: 91/91
  comparison items within frozen tolerances (all numeric max diff 0.0) after fixing one table that had been produced
  by an ad-hoc command. Independent DuckDB/Python headline recomputation 135/135. **Completion tier: polished**, with
  open user follow-ups (IAM user/key deletion, bill check, console bucket confirmation).
