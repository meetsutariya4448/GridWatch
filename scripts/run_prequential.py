"""Locked prequential forecasts (monthly refits, matured labels) for a stage.

usage: run_prequential.py <stage> <first_origin> <last_origin>
  pretest: 2024-12-01 .. 2025-12-31   (calibration development; Dec-2024 seeds the rolling window)
  test:    2026-01-01 .. 2026-09-30   (run only after configs/locked_calibration.yaml is committed)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import numpy as np
import pandas as pd
import yaml

from gridwatch import data, tracking
from gridwatch.calibration import repair_crossing
from gridwatch.backtest import run_backtest
from gridwatch.config import CONFIG_DIR, REPORTS, file_sha256, protocol
from gridwatch.experiment import FORECASTS, build_store, evaluate, log_run, save_ledger, timed
from gridwatch.models import (DailySeasonalRecursive, HarmonicAR1, LastValue, LightGBMDirect, RidgeDirect,
                              WeeklySeasonal)

P = protocol()
LG = P["models"]["lightgbm"]


def main():
    stage, first, last = sys.argv[1], sys.argv[2], sys.argv[3]
    lock = yaml.safe_load((CONFIG_DIR / "locked_selection.yaml").read_text())
    if stage == "test":
        assert (CONFIG_DIR / "locked_calibration.yaml").exists(), "calibration must be locked before test"
    store, series, scale = build_store()
    reg = store.registry
    origins = reg.index[reg["eligible"] & (reg.index >= pd.Timestamp(first, tz="UTC")) &
                        (reg.index <= pd.Timestamp(last, tz="UTC"))]
    tracking.setup(data.region())
    tags = tracking.common_tags({"mase_scale": scale["scale"], "locked_selection_sha256": file_sha256(CONFIG_DIR / "locked_selection.yaml")})
    lgc = {k: lock["family_selected"]["lightgbm"]["config"][k] for k in ["num_leaves", "min_data_in_leaf", "learning_rate"]}
    lg_common = dict(max_trees=LG["max_trees"][lgc["learning_rate"]], early_stopping_rounds=LG["early_stopping_rounds"],
                     es_window_origins=LG["early_stopping_window_origins"], fixed=LG["fixed"], seed=P["seed"],
                     threads=P["threads"])
    h = lock["family_selected"]["harmonic_ar1"]["config"]
    models = {
        "last_value": (lambda: LastValue(), "ctx504"),
        "daily_seasonal": (lambda: DailySeasonalRecursive(), "ctx504"),
        "weekly_seasonal": (lambda: WeeklySeasonal(), "ctx504"),
        "ridge": (lambda: RidgeDirect(lock["family_selected"]["ridge"]["config"]["alpha"], "ctx504"), "ctx504"),
        "harmonic_ar1": (lambda: HarmonicAR1(h["k_daily"], h["k_weekly"], h["fit_window_days"], store.calendar), "ctx504"),
        "lightgbm": (lambda: LightGBMDirect(**lgc, **lg_common), "ctx504"),
        "lightgbm_demand_only": (lambda: LightGBMDirect(**lgc, calendar=False, **lg_common), "ctx504"),
    }
    for q in LG["quantiles"]:
        models[f"lightgbm_q{q:.2f}"] = (lambda q=q: LightGBMDirect(**lgc, objective="quantile", alpha=q, **lg_common), "ctx504")
    summary = {}
    score_origins = origins  # descriptive scores over every stage origin
    with mlflow.start_run(run_name=f"{stage}-parent-{data.snapshot_hash()[:8]}") as parent:
        mlflow.set_tags({**tags, "stage": stage, "role": "parent", "first_origin": first, "last_origin": last})
        mlflow.log_artifact(str(CONFIG_DIR / "locked_selection.yaml"))
        if (CONFIG_DIR / "locked_calibration.yaml").exists():
            mlflow.log_artifact(str(CONFIG_DIR / "locked_calibration.yaml"))
        qledgers = {}
        for name, (factory, variant) in models.items():
            (ledger, fitlog), wall = timed(run_backtest, factory, store, origins, variant=variant, stage=stage)
            m = fitlog[0]["model_obj"]
            path = save_ledger(ledger, stage, name)
            daily, agg = evaluate(ledger, store, score_origins, scale["scale"])
            rid = log_run(mlflow, stage, m, ledger, fitlog, {f"{stage}_{k}": v for k, v in agg.items()}, daily, tags,
                          extra_params={"role": "locked", "variant": variant}, wall_seconds=wall)
            if name == "lightgbm":  # every monthly champion model is retained
                with mlflow.start_run(run_id=rid, nested=True):
                    with tempfile.TemporaryDirectory() as td:
                        for r in fitlog:
                            fp = Path(td) / f"booster_refit_{r['refit_origin_utc'][:10]}.txt"
                            r["model_obj"].booster.save_model(str(fp))
                            mlflow.log_artifact(str(fp), artifact_path="monthly_models")
            fails = [r.get("failure") for r in fitlog if r.get("failure")]
            summary[name] = {"run_id": rid, "config_id": m.config_id, "ledger": str(path.name),
                             "ledger_sha256": file_sha256(path), "fit_failures": fails,
                             "nonfinite": int((~np.isfinite(ledger["point"])).sum()), "wall_seconds": wall, **agg}
            if name.startswith("lightgbm_q"):
                qledgers[float(name[len("lightgbm_q"):])] = ledger
            print(f"{stage} {name:22s} MAE={agg['mae']:.1f} origins={agg['origins']} fails={len(fails)} wall={wall:.0f}s", flush=True)
        # combined LightGBM quantile ledger: raw columns + frozen monotone rearrangement (sorted per row)
        base = qledgers[0.5][["model", "origin_utc", "anchor_utc", "step", "target_end_utc", "fit_cutoff_utc",
                              "refit_origin_utc", "created_at_utc"]].copy()
        base["model"] = "lightgbm_quantile"
        base["config_id"] = "lightgbm_quantile-" + summary["lightgbm_q0.50"]["config_id"].split("-")[-1]
        qs = sorted(qledgers)
        raw = np.column_stack([qledgers[q]["point"].to_numpy() for q in qs])
        for j, q in enumerate(qs):
            base[f"q{q:.2f}_raw"] = raw[:, j]
        rep, crossing = repair_crossing(raw)
        for j, q in enumerate(qs):
            base[f"q{q:.2f}"] = rep[:, j]
        base["point"] = base["q0.50"]
        base["crossing_repaired"] = crossing
        qp = save_ledger(base, stage, "lightgbm_quantile")
        summary["lightgbm_quantile"] = {"ledger": qp.name, "ledger_sha256": file_sha256(qp),
                                        "crossing_rows": int(crossing.sum()), "rows": int(len(crossing)),
                                        "crossing_rate": float(crossing.mean())}
        mlflow.log_dict(summary, f"{stage}_summary.json")
    (REPORTS / "tables" / f"{stage}_prequential_summary.json").write_text(json.dumps(summary, indent=1, default=str))
    print(json.dumps(summary["lightgbm_quantile"], indent=1))


if __name__ == "__main__":
    main()
