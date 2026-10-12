# GridWatch deliverables

Completion tier: **polished** — core gates M0–M6 and M8–M12 passed, the pinned Chronos-2 comparison (M7) executed, and
the approved S3 round trip executed. Open user follow-ups: delete IAM user `gridwatch-s3-operator` and its key; check the
AWS bill after settlement; confirm in the S3 console that no `gridwatch-artifacts-*` bucket remains.

| Deliverable | Location | Evidence status |
|---|---|---|
| Frozen protocol and analysis plan | configs/protocol.yaml, docs/analysis_plan.md | Committed before data (commit cecece3) |
| Frozen input manifests | data/processed/data_manifest_snap_20261011.json, data/raw/ (release) | SHA-256 per page; rebuild byte-exact |
| Data dictionary | docs/data_dictionary.md | — |
| Quality / exclusion / region-gate report | reports/data_quality_report.md, data/processed/quality_report_*.json | ISNE, NYIS failed; ERCO passed |
| Annotated SQL | sql/01–06 | Used by quality audit and reconciliation |
| Availability/leakage tests | tests/ (48 tests) | All pass (main repo and clean rebuild) |
| Baseline, ridge, harmonic-AR, LightGBM adapters | src/gridwatch/models.py | — |
| Immutable prequential forecasts | artifacts/forecasts/{validation2024,pilot2025,pretest,test,sensitivity_delay48}/ | 61 ledgers; rebuild max diff 0.0 |
| Selection record and lock | docs/selection_record.md, configs/locked_selection.yaml (tag champion-lock-2025-01-01) | Lock committed before 2025/2026 outputs |
| Calibration lock | configs/locked_calibration.yaml, reports/calibration_report.md (tag calibration-lock-2026-01-01) | Committed before any 2026 forecast |
| Pretrained model audit | docs/pretrained_model_audit.md, evidence/m7/ | Weight SHA-256 verified; contamination disclosed |
| Uncertainty and reliability tables | reports/tables/test2026_*.csv, reports/reliability_report.md | Recomputed independently (135/135) |
| Six figures | reports/figures/fig1–fig6 (.png, .svg) | Built from stored tables; rendered and inspected |
| Executive memo | reports/executive_memo.md | Quoted numbers checked automatically |
| Methods report | reports/methods_report.md | — |
| Model and dataset cards | reports/model_cards.md | — |
| MLflow run/evidence index | evidence/mlflow_evidence_index.md, evidence/mlflow_run_index.csv | Recovery gate passed |
| Runtime/resource ledger | reports/runtime_resource_ledger.md | Measured on M1 Pro CPU |
| Deviations | docs/deviations.md | D1–D5 |
| Implementation status | docs/implementation_status.md | M0–M12 |
| Sources, licenses, assumptions | docs/sources_licenses_assumptions.md, docs/assumptions.md | — |
| AWS plan, cost and cleanup ledger | docs/aws_resource_plan.md, evidence/aws/ | Executed after approval; bill pending |
| Clean rebuild evidence | evidence/rebuild_report.md, evidence/rebuild_comparison.json, evidence/rebuild_tolerances.json | 91/91 |
| Headline recomputation (Python vs DuckDB) | evidence/headline_recompute.json | 135/135 |
| Evidence claim ledger | evidence/claim_ledger.md | C1–C12 |
| Resume bullet candidates | docs/resume_bullet_candidates.md | Not applied to any resume |
| Interview guide (40 questions, 10 hard) | docs/interview_guide.md | — |
| Release ZIP and checksums | dist/GridWatch_release_v1.0.0.zip, dist/SHA256SUMS | Excludes weights, credentials, envs, MLflow store |

Deferred by instruction: portfolio website and Jupyter presentation walkthrough. Not done (optional, out of scope):
TimesFM comparator, weather extension, second region, forecast-error risk classifier.
