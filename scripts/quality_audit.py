"""M2: full data-quality audit, bulk reconciliation, region gate and frozen origin registry."""
import json
import sys

from gridwatch.config import DATA_PROCESSED, protocol
from gridwatch.quality import audit

respondent = sys.argv[1] if len(sys.argv) > 1 else "ISNE"
snapshot = sys.argv[2] if len(sys.argv) > 2 else "snap_20261011"
rep = audit(protocol(), respondent, snapshot, DATA_PROCESSED)
(DATA_PROCESSED / f"quality_report_{respondent}_{snapshot}.json").write_text(json.dumps(rep, indent=1, default=str))
short = {k: rep[k] for k in ["grid_and_keys", "status_counts", "unit_strings", "respondent_names",
                             "unit_or_authority_break", "bulk", "api_vs_bulk", "region_gate"]}
short["invalid_runs"] = rep["invalid_runs"]
short["dst"] = {k: rep["dst_offset_check"][k] for k in ["rows", "offset_mismatches", "observed_offsets"]}
short["n_api_bulk_diffs"] = len(rep["api_vs_bulk_differences"])
short["anomalies"] = rep["anomaly_screen_descriptive"]["count"]
short["registry"] = {k: rep["registry"][k] for k in ["origins", "eligible", "by_split"]}
print(json.dumps(short, indent=1, default=str))
