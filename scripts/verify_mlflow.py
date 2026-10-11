"""M6 gate: recover artifacts by run ID, reload fitted models, independently recompute scores (DuckDB),
check shared denominators, and write a redacted MLflow run index."""
import json
import os
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import duckdb
import mlflow
import numpy as np
import pandas as pd
import yaml

from gridwatch import data, tracking
from gridwatch.config import ARTIFACTS, CONFIG_DIR, EVIDENCE, ROOT, file_sha256, protocol
from gridwatch.experiment import build_store

STAGE = sys.argv[1] if len(sys.argv) > 1 else "validation2024"


def main():
    tracking.setup(data.region())
    lock = yaml.safe_load((CONFIG_DIR / "locked_selection.yaml").read_text())
    store, series, scale = build_store()
    out = {"stage": STAGE, "checks": []}

    def check(name, ok, **detail):
        out["checks"].append({"check": name, "passed": bool(ok), **detail})
        print(("PASS " if ok else "FAIL ") + name, json.dumps(detail, default=str)[:300], flush=True)

    runs = mlflow.search_runs(search_all_experiments=True, filter_string=f"tags.stage = '{STAGE}'")
    runs = runs[runs["tags.role"].isna() | (runs["tags.role"] != "parent")]
    champ_id = lock["champion_config"]["config_id"]
    sel = pd.DatetimeIndex(pd.date_range(lock["selection_origins"]["first"], lock["selection_origins"]["last"], freq="D"))
    actuals = pd.DataFrame({"hour_end_utc": series.index, "demand_mwh": series.to_numpy()})
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.register("actuals", actuals)
    con.register("origins_sel", pd.DataFrame({"origin_utc": sel}))

    for cfg_id, loader in [(champ_id, "lightgbm"), (lock["family_selected"]["ridge"]["config_id"], "sklearn")]:
        r = runs[runs["tags.config_id"] == cfg_id].sort_values("start_time").iloc[-1]
        rid = r["run_id"]
        # 1. recover the prediction artifact by run ID and verify its hash
        path = mlflow.artifacts.download_artifacts(run_id=rid, artifact_path="forecasts/forecasts.parquet")
        sha = file_sha256(path)
        check(f"{cfg_id}: forecast artifact recovered by run id, sha256 matches tag", sha == r["tags.forecasts_sha256"],
              run_id=rid, sha256=sha)
        led = pd.read_parquet(path)
        local = pd.read_parquet(ARTIFACTS / "forecasts" / STAGE / f"{cfg_id}.parquet")
        check(f"{cfg_id}: recovered ledger equals local ledger", led.equals(local), rows=len(led))
        # 2. reload the fitted model (last monthly refit) and reproduce its predictions
        uri = r["tags.model_uri_last_refit"]
        refit_origin = pd.Timestamp(r["tags.model_last_refit_origin_utc"])
        origins = led.loc[led["refit_origin_utc"] == refit_origin, "origin_utc"].unique()
        if loader == "lightgbm":
            booster = mlflow.lightgbm.load_model(uri)
            from gridwatch.models import LightGBMDirect
            m = LightGBMDirect(**{k: lock["champion_config"]["config"][k] for k in ["num_leaves", "min_data_in_leaf", "learning_rate"]})
            X = store.rows("ctx504", origins)
            pred = X["level"].to_numpy() + booster.predict(X[m.cols()])
        else:
            pipe = mlflow.sklearn.load_model(uri)
            from gridwatch.models import RidgeDirect
            m = RidgeDirect(lock["family_selected"]["ridge"]["config"]["alpha"])
            num, cat = m._cols()
            X = store.rows("ctx504", origins)
            pred = X["level"].to_numpy() + pipe.predict(X[num + cat])
        ref = led[led["origin_utc"].isin(origins)].sort_values(["origin_utc", "step"])["point"].to_numpy()
        diff = float(np.max(np.abs(pred - ref)))
        check(f"{cfg_id}: reloaded model reproduces stored predictions", diff <= 1e-6, model_uri=uri,
              refit_origin=str(refit_origin), rows=len(ref), max_abs_diff=diff)
        # 3. independent DuckDB recomputation of the logged validation score
        con.register("ledger", led)
        sql = (ROOT / "sql" / "06_daily_errors.sql").read_text()
        agg = con.execute(sql).df().iloc[0]
        logged = float(r["metrics.val_mae"])
        check(f"{cfg_id}: DuckDB recomputed MAE equals logged MLflow metric", abs(agg["mae"] - logged) <= 1e-6 * logged,
              duckdb_mae=float(agg["mae"]), mlflow_val_mae=logged, origins=int(agg["origins"]), targets=int(agg["targets"]),
              duckdb_rmse=float(agg["rmse"]), mlflow_val_rmse=float(r["metrics.val_rmse"]))

    # 4. shared denominators across every ledger of this stage
    frames = [pd.read_parquet(p, columns=["config_id", "origin_utc", "step", "target_end_utc"])
              for p in sorted((ARTIFACTS / "forecasts" / STAGE).glob("*.parquet"))]
    con.register("ledgers", pd.concat(frames))
    mism = con.execute((ROOT / "sql" / "05_shared_denominators.sql").read_text()).df()
    check("all ledgers share identical scored (origin, target) keys", mism.empty, ledgers=len(frames),
          mismatches=mism.to_dict("records"))
    # 5. redacted run index
    idx = mlflow.search_runs(search_all_experiments=True)
    cols = ["run_id", "tags.mlflow.runName", "status", "tags.stage", "tags.model_family", "tags.config_id",
            "tags.role", "metrics.val_mae", "metrics.fit_failures", "metrics.wall_seconds", "tags.forecasts_sha256",
            "tags.git_commit", "start_time"]
    idx = idx[[c for c in cols if c in idx.columns]].sort_values("start_time")
    idx.to_csv(EVIDENCE / "mlflow_run_index.csv", index=False)
    out["run_index_rows"] = len(idx)
    out["all_passed"] = all(c["passed"] for c in out["checks"])
    (EVIDENCE / f"mlflow_recovery_check_{STAGE}.json").write_text(json.dumps(out, indent=1, default=str))
    print("ALL PASSED" if out["all_passed"] else "SOME CHECKS FAILED")


if __name__ == "__main__":
    main()
