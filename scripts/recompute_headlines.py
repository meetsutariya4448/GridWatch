"""Independently recompute every headline number from saved ledgers/tables (DuckDB) and reconcile with the
Python outputs and the numbers quoted in the executive memo."""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import duckdb
import numpy as np
import pandas as pd

from gridwatch import bootstrap as BS
from gridwatch import data
from gridwatch.config import ARTIFACTS, DATA_PROCESSED, EVIDENCE, REPORTS, protocol

P = protocol()
TAB = REPORTS / "tables"
FILES = {"last_value": "last_value", "daily_seasonal": "daily_seasonal", "weekly_seasonal": "weekly_seasonal",
         "ridge": "ridge", "harmonic_ar1": "harmonic_ar1", "lightgbm": "lightgbm",
         "lightgbm_demand_only": "lightgbm_demand_only", "chronos2": "chronos2-e19c427c"}
out = {"checks": []}


def check(name, a, b, tol=1e-9):
    ok = (abs(a - b) <= tol * max(1.0, abs(b))) if isinstance(a, (int, float, np.floating)) else a == b
    out["checks"].append({"check": name, "duckdb_or_recomputed": a, "reported": b, "passed": bool(ok)})
    return ok


con = duckdb.connect()
con.execute("SET TimeZone='UTC'")
src = DATA_PROCESSED / f"source_demand_{data.region()}_{data.SNAP}.parquet"
reg = DATA_PROCESSED / f"origins_{data.region()}_{data.SNAP}.parquet"
con.execute(f"CREATE VIEW actuals AS SELECT hour_end_utc, demand_mwh FROM '{src}'")
con.execute(f"CREATE VIEW origins_sel AS SELECT origin_utc FROM '{reg}' WHERE split = 'test' AND eligible")
pm = pd.read_csv(TAB / "test2026_point_metrics.csv").set_index("model")
daily = {}
for m, f in FILES.items():
    con.execute(f"CREATE OR REPLACE VIEW ledger AS SELECT '{m}' AS config_id, * EXCLUDE (config_id) FROM "
                f"'{ARTIFACTS / 'forecasts' / 'test' / (f + '.parquet')}'")
    r = con.execute((REPORTS.parent / "sql" / "06_daily_errors.sql").read_text()).df().iloc[0]
    for k in ["mae", "rmse", "wape", "bias"]:
        check(f"{m} {k}", float(r[k]), float(pm.loc[m, k]))
    check(f"{m} origins", int(r["origins"]), int(pm.loc[m, "origins"]))
    check(f"{m} targets", int(r["targets"]), int(pm.loc[m, "targets"]))
    daily[m] = con.execute("""SELECT l.origin_utc, avg(abs(l.point - a.demand_mwh)) AS mae FROM ledger l
        JOIN actuals a ON a.hour_end_utc = l.target_end_utc WHERE l.step BETWEEN 25 AND 48
        AND l.origin_utc IN (SELECT origin_utc FROM origins_sel) GROUP BY 1 ORDER BY 1""").df().set_index("origin_utc")["mae"]
# bootstrap contrasts recomputed from DuckDB daily losses with the frozen seed
ct = pd.read_csv(TAB / "test2026_contrasts.csv")
origins = pd.DatetimeIndex(daily["lightgbm"].index)
for L in [7, 3, 14]:
    idx = BS.draw_indices(origins, L, P["bootstrap"]["replicates"], P["bootstrap"]["seed"])
    for a, b in [("lightgbm", "weekly_seasonal"), ("chronos2", "lightgbm")]:
        r = BS.paired_contrast(daily[a].to_numpy(), daily[b].to_numpy(), idx, P["contrasts"]["interval_level"])
        rep = ct[(ct.contrast == f"{a} - {b}") & (ct.block_days == L) & (ct.metric == "daily_path_MAE")].iloc[0]
        for k in ["estimate_diff", "estimate_rel", "ci_rel_low", "ci_rel_high", "ci_diff_low", "ci_diff_high"]:
            check(f"{a}-{b} block{L} {k}", float(r[k]), float(rep[k]), 1e-7)
# locked interval coverage/WIS recomputed in DuckDB
ivm = pd.read_csv(TAB / "test2026_locked_interval_metrics.csv").set_index("model_family")
ivp = ARTIFACTS / "intervals" / "intervals_test2026.parquet"
for fam, row in ivm.iterrows():
    mm, vv = row["locked"].split(":")
    r = con.execute(f"""SELECT avg(CASE WHEN actual BETWEEN l80 AND u80 THEN 1 ELSE 0 END) c80,
        avg(CASE WHEN actual BETWEEN l90 AND u90 THEN 1 ELSE 0 END) c90, avg(u80 - l80) w80, avg(wis) wis, count(*) n
        FROM '{ivp}' WHERE model = '{mm}' AND variant = '{vv}'""").df().iloc[0]
    check(f"{fam} coverage80", float(r.c80), float(row.coverage80))
    check(f"{fam} coverage90", float(r.c90), float(row.coverage90))
    check(f"{fam} width80", float(r.w80), float(row.mean_width80))
    check(f"{fam} wis", float(r.wis), float(row.wis))
    check(f"{fam} targets", int(r.n), int(row.targets))
# memo quotes
memo = (REPORTS / "executive_memo.md").read_text()
lg_w = ct[(ct.contrast == "lightgbm - weekly_seasonal") & (ct.block_days == 7) & (ct.metric == "daily_path_MAE")].iloc[0]
ch_l = ct[(ct.contrast == "chronos2 - lightgbm") & (ct.block_days == 7) & (ct.metric == "daily_path_MAE")].iloc[0]
quotes = [f"{pm.loc['lightgbm', 'mae']:,.0f}", f"{pm.loc['weekly_seasonal', 'mae']:,.0f}", f"{pm.loc['chronos2', 'mae']:,.0f}",
          f"{-lg_w.estimate_rel * 100:.1f}%", f"{-lg_w.ci_rel_high * 100:.1f}%", f"{-lg_w.ci_rel_low * 100:.1f}%",
          f"{ch_l.estimate_rel * 100:.1f}%", f"{ch_l.ci_rel_low * 100:.1f}%".replace("-", "−"), f"{ch_l.ci_rel_high * 100:.1f}%",
          f"{ivm.loc['lightgbm', 'coverage80'] * 100:.1f}%", f"{ivm.loc['lightgbm', 'coverage90'] * 100:.1f}%"]
for q in quotes:
    check(f"memo quotes {q}", q in memo, True)
out["all_passed"] = all(c["passed"] for c in out["checks"])
out["n_checks"] = len(out["checks"])
(EVIDENCE / "headline_recompute.json").write_text(json.dumps(out, indent=1, default=str))
bad = [c for c in out["checks"] if not c["passed"]]
for c in bad:
    print("MISMATCH", c)
print(f"{len(out['checks'])} checks; " + ("ALL MATCH" if not bad else f"{len(bad)} MISMATCHES"))
