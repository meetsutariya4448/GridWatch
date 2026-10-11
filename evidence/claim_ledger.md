# Evidence claim ledger

Every public or resume claim must appear here with its exact source table / run ID, denominator,
date range, computation and limitations. Status: **supported** (verified from saved outputs),
**qualified** (supported with stated limits), **unsupported** (do not claim), **pending**.

| ID | Claim | Status | Evidence | Denominator / range | Limitations |
|---|---|---|---|---|---|
| C0 | No forecast results exist yet | supported | — | — | Updated as milestones execute |
| C1 | Acquired 42,361 hourly ERCOT demand values (Dec 2021–Oct 1 2026, UTC hour-ending) in 59 month partitions with zero missing, null, duplicate or non-positive keys | supported | data/processed/data_manifest_snap_20261011.json; quality_report_ERCO_snap_20261011.json | 42,361 slots | Revised snapshot; 24 h delay assumed |
| C2 | Outcome-blind region gate rejected ISNE and NYIS before any forecast; ERCO selected by fixed order | supported | reports/data_quality_report.md | 4 pretest years | Gate thresholds are design choices |
| C3 | API values equal official bulk adjusted demand on 99.05% of hours; differing hours are not timing shifts | supported | quality_report_ERCO (api_vs_bulk) | 41,960 / 42,361 h | Cannot determine which product is correct for 401 h |
| C4 | Pretest-locked champion: LightGBM, chosen from ≤ 25 bounded configurations using only matured 2024 validation origins | supported | configs/locked_selection.yaml; docs/selection_record.md; MLflow parent run in lock | 365 origins / 8,760 targets | Validation-only; not a test result |
| C5 | MLflow run recovery: artifact by run ID, model reload reproduces predictions exactly, independent DuckDB score equals logged metric | supported | evidence/mlflow_recovery_check_validation2024.json | 2 models | Local tracking only |
| C6 | Pinned Chronos-2 weights verified by local SHA-256 | supported | evidence/m7/chronos2_weight_verification.json | 1 file | Pretraining overlap unknown |
