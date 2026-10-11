"""Compare a clean rebuild with the original outputs using exact checks for data/keys/locks and the
tolerances frozen in evidence/rebuild_tolerances.json for numeric predictions and scores.

usage: compare_rebuild.py <rebuild_root>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ORIG = Path(__file__).resolve().parents[1]
REB = Path(sys.argv[1]).resolve()
TOL = json.loads((ORIG / "evidence" / "rebuild_tolerances.json").read_text())["frozen_rebuild_tolerance"]
rows = []


def rec(kind, name, passed, **d):
    rows.append({"kind": kind, "item": name, "passed": bool(passed), **d})


def sha(p):
    import hashlib
    return hashlib.sha256(p.read_bytes()).hexdigest()


# 1. frozen data products: byte-exact
for p in sorted((ORIG / "data" / "processed").glob("*.parquet")):
    q = REB / "data" / "processed" / p.name
    rec("data", p.name, q.exists() and sha(p) == sha(q), method="sha256 exact")
for name in ["origins_ERCO_snap_20261011.csv"]:
    rec("data", name, sha(ORIG / "data/processed" / name) == sha(REB / "data/processed" / name), method="sha256 exact")
mo = json.loads((ORIG / "data/processed/data_manifest_snap_20261011.json").read_text())
mr = json.loads((REB / "data/processed/data_manifest_snap_20261011.json").read_text())
rec("data", "data manifest selection/counts/hashes", all(mo[k] == mr[k] for k in ["selected_region", "counts", "processed",
                                                                                   "api_raw_files", "candidate_decisions"]),
    method="exact fields")

# 2. locks: decisions exact (run IDs differ by construction)
for f, keys in [("locked_selection.yaml", ["champion", "champion_config", "family_selected", "context_choice", "selection_origins"]),
                ("locked_calibration.yaml", ["choices", "assessment_origins"])]:
    a, b = yaml.safe_load((ORIG / "configs" / f).read_text()), yaml.safe_load((REB / "configs" / f).read_text())
    rec("lock", f, all(a[k] == b[k] for k in keys), method="exact decision fields")

# 3. forecast ledgers: keys exact, values within frozen tolerance
num_cols = ["point", "q0.05", "q0.10", "q0.50", "q0.90", "q0.95", "q0.05_raw", "q0.10_raw", "q0.50_raw", "q0.90_raw", "q0.95_raw"]
for p in sorted((ORIG / "artifacts" / "forecasts").rglob("*.parquet")):
    rel = p.relative_to(ORIG)
    q = REB / rel
    if not q.exists():
        rec("forecast", str(rel), False, reason="missing in rebuild")
        continue
    a, b = pd.read_parquet(p), pd.read_parquet(q)
    keys = ["origin_utc", "step", "target_end_utc"]
    a, b = a.sort_values(keys).reset_index(drop=True), b.sort_values(keys).reset_index(drop=True)
    keys_ok = len(a) == len(b) and a[keys].equals(b[keys])
    chronos = "chronos2" in p.name
    worst = 0.0
    ok = keys_ok
    for c in [c for c in num_cols if c in a.columns]:
        d = np.abs(a[c].to_numpy() - b[c].to_numpy())
        worst = max(worst, float(np.nanmax(d)) if len(d) else 0.0)
        if chronos:
            ok &= bool(np.all(d <= TOL["chronos2_abs_mwh"]))
        else:
            ok &= bool(np.allclose(a[c], b[c], rtol=TOL["classical_rel"], atol=TOL["classical_abs"], equal_nan=True))
    rec("forecast", str(rel), ok, rows=len(a), keys_exact=keys_ok, max_abs_diff=worst)

# 4. interval tables
for p in sorted((ORIG / "artifacts" / "intervals").glob("*.parquet")):
    a, b = pd.read_parquet(p), pd.read_parquet(REB / "artifacts" / "intervals" / p.name)
    k = ["model", "variant", "origin_utc", "step"]
    a, b = a.sort_values(k).reset_index(drop=True), b.sort_values(k).reset_index(drop=True)
    cols = [c for c in a.columns if a[c].dtype.kind == "f"]
    worst = max(float(np.nanmax(np.abs(a[c] - b[c]))) for c in cols)
    ok = a[k].equals(b[k]) and all(np.allclose(a[c], b[c], rtol=TOL["scores_rel"], atol=TOL["scores_abs"], equal_nan=True)
                                   for c in cols)
    rec("intervals", p.name, ok, rows=len(a), max_abs_diff=worst)

# 5. score tables (CSV): non-numeric exact, numeric within tolerance
for p in sorted((ORIG / "reports" / "tables").glob("*.csv")):
    q = REB / "reports" / "tables" / p.name
    if not q.exists():
        rec("table", p.name, False, reason="missing in rebuild")
        continue
    a, b = pd.read_csv(p), pd.read_csv(q)
    drop = [c for c in a.columns if "seconds" in c or c in ("run_id", "wall_seconds")]
    a, b = a.drop(columns=drop, errors="ignore"), b.drop(columns=drop, errors="ignore")
    ok = a.shape == b.shape and list(a.columns) == list(b.columns)
    worst = 0.0
    if ok:
        for c in a.columns:
            if a[c].dtype.kind in "fi":
                ok &= bool(np.allclose(a[c], b[c], rtol=TOL["scores_rel"], atol=TOL["scores_abs"], equal_nan=True))
                worst = max(worst, float(np.nanmax(np.abs(a[c] - b[c]))) if len(a) else 0.0)
            else:
                ok &= bool(a[c].fillna("").astype(str).equals(b[c].fillna("").astype(str)))
    rec("table", p.name, ok, shape=list(a.shape), max_abs_diff=worst,
        excluded_columns="runtime/run-id columns" if drop else None)

df = pd.DataFrame(rows)
summary = {"rebuild_root": "scratchpad clone (fresh uv env from uv.lock, frozen data/raw, pinned weight cache, no .env/AWS)",
           "tolerances": TOL, "items": len(df), "passed": int(df["passed"].sum()), "failed": df.loc[~df["passed"]].to_dict("records"),
           "by_kind": df.groupby("kind")["passed"].agg(["size", "sum"]).astype(int).to_dict("index")}
(ORIG / "evidence" / "rebuild_comparison.json").write_text(json.dumps({"summary": summary, "items": rows}, indent=1, default=str))
print(json.dumps(summary, indent=1, default=str))
