"""Freeze the region selection, data manifest and origin registry after the outcome-blind gate."""
import json

import pandas as pd

from gridwatch.config import DATA_PROCESSED, DATA_RAW, ROOT, file_sha256, protocol, protocol_hash

SNAP = "snap_20261011"
proto = protocol()
decisions = []
selected = None
for cand in proto["region"]["fixed_preference"]:
    p = DATA_PROCESSED / f"quality_report_{cand}_{SNAP}.json"
    if not p.exists():
        decisions.append({"candidate": cand, "audited": False, "reason": "not needed: earlier candidate passed"})
        continue
    r = json.loads(p.read_text())
    g = r["region_gate"]
    decisions.append({"candidate": cand, "audited": True, "passed": g["passed"],
                      "eligible_origin_fraction_by_pretest_year": g["eligible_origin_fraction_by_pretest_year"],
                      "pretest_valid_hourly_fraction": g["pretest_valid_hourly_fraction"],
                      "invalid_hours": {k: v for k, v in r["status_counts"].items() if k != "valid"}})
    if g["passed"] and selected is None:
        selected = cand
        break
assert selected, "no candidate passed: stop for a revised data plan"
rep = json.loads((DATA_PROCESSED / f"quality_report_{selected}_{SNAP}.json").read_text())
api_dir = DATA_RAW / "eia_api" / SNAP / selected
raw_files = sorted(api_dir.glob("part_*.json"))
reg = pd.read_parquet(DATA_PROCESSED / f"origins_{selected}_{SNAP}.parquet")
reg.to_csv(DATA_PROCESSED / f"origins_{selected}_{SNAP}.csv", index=False)
(ROOT / "reports" / "tables").mkdir(parents=True, exist_ok=True)
pd.read_csv(DATA_PROCESSED / f"monthly_domains_{selected}.csv").to_csv(
    ROOT / "reports" / "tables" / f"{selected.lower()}_monthly_source_domains.csv", index=False)
manifest = {
    "protocol_sha256": protocol_hash(),
    "snapshot_id": SNAP,
    "selected_region": selected,
    "local_timezone": proto["region"]["local_timezone"][selected],
    "selection_rule": "first candidate in fixed preference ISNE, NYIS, ERCO, PJM passing the pretest gate; no forecast computed",
    "candidate_decisions": decisions,
    "api_acquisition": json.loads((api_dir / "acquisition_summary.json").read_text()),
    "api_raw_files": {f.name: file_sha256(f) for f in raw_files},
    "bulk_extracts": json.loads((DATA_RAW / "eia_bulk" / f"{selected}_bulk_summary.json").read_text()),
    "processed": rep["artifacts"] | {f"origins_{selected}_{SNAP}.csv": file_sha256(DATA_PROCESSED / f"origins_{selected}_{SNAP}.csv"),
                                     f"quality_report_{selected}_{SNAP}.json": file_sha256(DATA_PROCESSED / f"quality_report_{selected}_{SNAP}.json")},
    "counts": {"expected_slots": rep["grid_and_keys"]["expected_slots"], "valid_hours": rep["status_counts"].get("valid", 0),
               "origins": rep["registry"]["origins"], "eligible_origins": rep["registry"]["eligible"],
               "by_split": rep["registry"]["by_split"]},
}
(DATA_PROCESSED / f"data_manifest_{SNAP}.json").write_text(json.dumps(manifest, indent=1))
print(json.dumps({k: manifest[k] for k in ["selected_region", "candidate_decisions", "counts"]}, indent=1))
