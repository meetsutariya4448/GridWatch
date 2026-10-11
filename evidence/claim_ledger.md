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
