"""M3-M5: 2024 monthly-refit validation, bounded tuning, context choice and champion lock.

Selection uses only 2024 origins whose complete paths are mature at the 2025-01-01 lock
(origins <= 2024-12-30). No 2025 or 2026 outcome is read.
"""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import pandas as pd
import yaml

from gridwatch import data, tracking
from gridwatch.backtest import run_backtest
from gridwatch.config import CONFIG_DIR, REPORTS, protocol, protocol_hash
from gridwatch.experiment import build_store, evaluate, log_run, save_ledger, timed
from gridwatch.models import (DailySeasonalRecursive, HarmonicAR1, LastValue, LightGBMDirect, RidgeDirect,
                              WeeklySeasonal, lightgbm_grid)

P = protocol()
STAGE = "validation2024"
LOCK = pd.Timestamp(P["splits"]["champion_lock_origin"], tz="UTC")


def main():
    store, series, scale = build_store()
    tl = store.tl
    reg = store.registry
    eval_origins = reg.index[(reg["split"] == "validation") & reg["eligible"]]
    sel_origins = eval_origins[tl.admissible_mask(eval_origins, LOCK)]
    assert sel_origins.max() == pd.Timestamp("2024-12-30", tz="UTC")
    exp = tracking.setup(data.region())
    tags = tracking.common_tags({"mase_scale": scale["scale"], "selection_origins": len(sel_origins)})
    lg = P["models"]["lightgbm"]
    results = []

    def run(factory, variant="ctx504", role="candidate"):
        (ledger, fitlog), wall = timed(run_backtest, factory, store, eval_origins, variant=variant, stage=STAGE)
        daily, agg = evaluate(ledger, store, sel_origins, scale["scale"])
        m = fitlog[0]["model_obj"]
        name = f"{m.config_id}"
        save_ledger(ledger, STAGE, name)
        rid = log_run(mlflow, STAGE, m, ledger, fitlog, {f"val_{k}": v for k, v in agg.items()}, daily, tags,
                      extra_params={"role": role, "variant": variant}, wall_seconds=wall)
        rec = {"family": m.family, "config_id": m.config_id, "config": m.config, "variant": variant, "role": role,
               "run_id": rid, "fit_failures": sum(1 for r in fitlog if r.get("failure")),
               "best_iterations": [r.get("best_iteration") for r in fitlog if "best_iteration" in r] or None,
               "hit_tree_cap": any(r.get("hit_tree_cap") for r in fitlog), "wall_seconds": wall, **agg}
        if m.family == "harmonic_ar1":
            rec["phi"] = [round(r.get("phi", float("nan")), 4) for r in fitlog]
            rec["converged"] = [r.get("converged") for r in fitlog]
            rec["ljungbox_lag24"] = [round(r.get("ljungbox_lag24_stat", float("nan")), 1) for r in fitlog]
        results.append(rec)
        print(f"{m.config_id:28s} {variant} MAE={agg['mae']:.1f} fails={rec['fit_failures']} wall={wall:.0f}s", flush=True)
        return rec

    with mlflow.start_run(run_name=f"{STAGE}-parent-{data.snapshot_hash()[:8]}") as parent:
        mlflow.set_tags({**tags, "stage": STAGE, "role": "parent"})
        src = pd.DataFrame({"hour_end_utc": series.index, "demand_mwh": series.to_numpy()})
        ds = mlflow.data.from_pandas(src, name=f"EIA930_{data.region()}_D_{data.SNAP}",
                                     source=("https://api.eia.gov/v2/electricity/rto/region-data/data/?frequency=hourly"
                                             f"&facets[respondent][]={data.region()}&facets[type][]=D"),
                                     digest=data.snapshot_hash()[:16])
        mlflow.log_input(ds, context="training+validation")
        mlflow.log_artifact(str(CONFIG_DIR / "protocol.yaml"))
        # M3 baselines and ridge
        for cls in (LastValue, DailySeasonalRecursive, WeeklySeasonal):
            run(lambda cls=cls: cls(), role="baseline")
        for a in P["models"]["ridge"]["alphas"]:
            run(lambda a=a: RidgeDirect(a))
        # M4 harmonic regression with AR(1) errors
        h = P["models"]["harmonic_ar1"]
        for kd in h["k_daily"]:
            for kw in h["k_weekly"]:
                run(lambda kd=kd, kw=kw: HarmonicAR1(kd, kw, h["fit_window_days"], store.calendar))
        # M5 LightGBM grid (8 enumerated configurations)
        for g in lightgbm_grid(P):
            run(lambda g=g: LightGBMDirect(**g, max_trees=lg["max_trees"][g["learning_rate"]],
                                           early_stopping_rounds=lg["early_stopping_rounds"],
                                           es_window_origins=lg["early_stopping_window_origins"],
                                           fixed=lg["fixed"], seed=P["seed"], threads=P["threads"]))

        df = pd.DataFrame(results)

        def pick(fam, key):
            c = df[(df["family"] == fam) & (df["variant"] == "ctx504")].copy()
            best = c["mae"].min()
            near = c[c["mae"] <= best * 1.01].copy()
            near["_k"] = near["config"].apply(key)
            return near.sort_values("_k").iloc[0], c.sort_values("mae").iloc[0]

        r_sel, r_min = pick("ridge", lambda c: -c["alpha"])
        h_sel, h_min = pick("harmonic_ar1", lambda c: (c["k_daily"] + c["k_weekly"], c["k_daily"]))
        l_sel, l_min = pick("lightgbm", lambda c: (c["num_leaves"], -c["min_data_in_leaf"], -c["learning_rate"]))

        # context ablation (168 vs 504) for the selected ridge and LightGBM configurations
        rc = r_sel["config"]
        r168 = run(lambda: RidgeDirect(rc["alpha"], "ctx168"), variant="ctx168", role="context_ablation")
        lc = {k: l_sel["config"][k] for k in ["num_leaves", "min_data_in_leaf", "learning_rate"]}
        mk = lambda variant="ctx504", calendar=True: (lambda: LightGBMDirect(
            **lc, variant=variant, calendar=calendar, max_trees=lg["max_trees"][lc["learning_rate"]],
            early_stopping_rounds=lg["early_stopping_rounds"], es_window_origins=lg["early_stopping_window_origins"],
            fixed=lg["fixed"], seed=P["seed"], threads=P["threads"]))
        l168 = run(mk("ctx168"), variant="ctx168", role="context_ablation")
        # demand-only ablation (no known-calendar features except lead)
        ldo = run(mk("ctx504", calendar=False), role="demand_only_ablation")

        def ctx_choice(sel504, sel168):
            return "ctx168" if sel168["mae"] < sel504["mae"] * 0.99 else "ctx504"

        ridge_ctx = ctx_choice(r_sel, r168)
        lgb_ctx = ctx_choice(l_sel, l168)
        fam_best = {
            "ridge": {"config_id": r_sel["config_id"] if ridge_ctx == "ctx504" else r168["config_id"],
                      "variant": ridge_ctx, "mae": r_sel["mae"] if ridge_ctx == "ctx504" else r168["mae"],
                      "config": dict(rc, variant=ridge_ctx)},
            "harmonic_ar1": {"config_id": h_sel["config_id"], "variant": "n/a", "mae": h_sel["mae"],
                             "config": h_sel["config"]},
            "lightgbm": {"config_id": l_sel["config_id"] if lgb_ctx == "ctx504" else l168["config_id"],
                         "variant": lgb_ctx, "mae": l_sel["mae"] if lgb_ctx == "ctx504" else l168["mae"],
                         "config": dict(lc, variant=lgb_ctx)},
        }
        order = P["selection"]["complexity_order"]
        best_mae = min(v["mae"] for v in fam_best.values())
        champion = next(f for f in order if fam_best[f]["mae"] <= best_mae * 1.01)
        lock = {
            "locked_at_origin": str(LOCK.date()), "protocol_sha256": protocol_hash(),
            "selection_origins": {"first": str(sel_origins.min()), "last": str(sel_origins.max()), "n": len(sel_origins)},
            "mase_scale": scale,
            "family_selected": fam_best,
            "family_min_mae_config": {"ridge": r_min["config_id"], "harmonic_ar1": h_min["config_id"],
                                      "lightgbm": l_min["config_id"]},
            "context_choice": {"ridge": ridge_ctx, "lightgbm": lgb_ctx,
                               "ridge_ctx504_mae": r_sel["mae"], "ridge_ctx168_mae": r168["mae"],
                               "lightgbm_ctx504_mae": l_sel["mae"], "lightgbm_ctx168_mae": l168["mae"]},
            "demand_only_ablation": {"config_id": ldo["config_id"], "mae": ldo["mae"]},
            "champion": champion,
            "champion_config": fam_best[champion],
            "reference": "weekly_seasonal",
            "parent_run_id": parent.info.run_id,
            "experiment": exp,
        }
        mlflow.log_dict(lock, "selection_lock.json")
        mlflow.set_tag("champion", champion)
    out = REPORTS / "tables"
    df.drop(columns=["config"]).assign(config=df["config"].apply(json.dumps)).to_csv(
        out / "validation2024_candidates.csv", index=False)
    (CONFIG_DIR / "locked_selection.yaml").write_text(
        "# Locked at the 2025-01-01 champion lock using only matured 2024 validation outcomes.\n"
        "# Generated by scripts/run_validation.py; do not edit by hand.\n" + yaml.safe_dump(json.loads(json.dumps(lock, default=str)), sort_keys=False))
    print(json.dumps({k: lock[k] for k in ["family_selected", "context_choice", "champion"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
