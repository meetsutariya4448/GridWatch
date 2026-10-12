# Evidence claim ledger

Every public or resume claim must appear here with its exact source table / run ID, denominator,
date range, computation and limitations. Status: **supported** (verified from saved outputs),
**qualified** (supported with stated limits), **unsupported** (do not claim), **pending**.

| ID | Claim | Status | Evidence | Denominator / range | Limitations |
|---|---|---|---|---|---|
| C1 | Acquired 42,361 hourly ERCOT demand values (Dec 2021–Oct 1 2026, UTC hour-ending) in 59 month partitions with zero missing, null, duplicate or non-positive keys | supported | data/processed/data_manifest_snap_20261011.json; quality_report_ERCO_snap_20261011.json | 42,361 slots | Revised snapshot; 24 h delay assumed |
| C2 | Outcome-blind region gate rejected ISNE and NYIS before any forecast; ERCO selected by fixed order | supported | reports/data_quality_report.md | 4 pretest years | Gate thresholds are design choices |
| C3 | API values equal official bulk adjusted demand on 99.05% of hours; differing hours are not timing shifts | supported | quality_report_ERCO (api_vs_bulk) | 41,960 / 42,361 h | Cannot determine which product is correct for 401 h |
| C4 | Pretest-locked champion: LightGBM, chosen from ≤ 25 bounded configurations using only matured 2024 validation origins | supported | configs/locked_selection.yaml; docs/selection_record.md; MLflow parent run in lock | 365 origins / 8,760 targets | Validation-only; not a test result |
| C5 | MLflow run recovery: artifact by run ID, model reload reproduces predictions exactly, independent DuckDB score equals logged metric | supported | evidence/mlflow_recovery_check_validation2024.json | 2 models | Local tracking only |
| C6 | Pinned Chronos-2 weights verified by local SHA-256 | supported | evidence/m7/chronos2_weight_verification.json | 1 file | Pretraining overlap unknown |
| C7 | On 273 daily origins (Jan–Sep 2026, 6,552 hourly targets) the pretest-locked LightGBM reduced daily-path MAE by 37.7% vs weekly seasonal naive (2,670 vs 4,288 MWh; 97.5% paired 7-day block-bootstrap interval −45.2% … −29.4%) | supported | reports/tables/test2026_contrasts.csv; test2026_point_metrics.csv; MLflow test-lightgbm 8faa3c89…, test-weekly f0390af7… | 273 origins | Revised data; assumed 24 h delay; one region; partial year |
| C8 | Pinned Chronos-2 (zero-shot, CPU) was 3.9% worse than LightGBM in MAE, with an inconclusive interval (−2.6% … +10.9%) | supported (inconclusive) | test2026_contrasts.csv; MLflow b226722c… | 273 origins | Not evidence of equality; possible ERCOT pretraining overlap |
| C9 | Locked past-only adjusted quantile intervals covered 81.4% (80% nominal) and 91.3% (90%) of test hours; raw quantiles covered 70.2% / 82.0% | qualified | test2026_locked_interval_metrics.csv; test2026_interval_summary_all_variants.csv | 6,552 targets | Marginal hourly; whole-day 80% coverage 42%; no exchangeability guarantee |
| C10 | Chronos-2 CPU inference: 0.045 s per origin warm, ≈1 GiB peak RSS, 12.2 s for 273 origins on an M1 Pro | supported | evidence/m7/runtime_test.json | 273 origins | Hardware-specific |
| C11 | Verified a bounded private S3 artifact round trip (58 objects, 18.9 MB, SHA-256 match on download, public/HTTP/out-of-prefix access denied, bucket deleted) with a least-privilege non-root identity | qualified | evidence/aws/s3_roundtrip_ledger.json; evidence/aws/aws_cost_cleanup_ledger.md | 58 objects | Storage demo only, no cloud compute; bill pending settlement; HeadBucket code after deletion not recorded |
| C12 | Business impact, savings, prevented outages, production deployment | **unsupported** | — | — | Retrospective benchmark only |
