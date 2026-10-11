"""M8: past-only interval construction, 2025 development/lock, and locked application to the test.

usage: run_calibration.py develop   -> assessment on 2025-04-01..2025-12-30, writes configs/locked_calibration.yaml
       run_calibration.py test      -> applies locked recipes to 2026 origins (requires the lock)
"""
import json
import os
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import numpy as np
import pandas as pd
import yaml

from gridwatch import calibration as C
from gridwatch import data, tracking
from gridwatch.config import ARTIFACTS, CONFIG_DIR, REPORTS, file_sha256, protocol
from gridwatch.timeline import Timeline

P = protocol()
U = P["uncertainty"]
STEPS = list(range(25, 49))
POINT_MODELS = ["last_value", "daily_seasonal", "weekly_seasonal", "ridge", "harmonic_ar1", "lightgbm",
                "lightgbm_demand_only", "chronos2"]
NATIVE = {"lightgbm_quantile": "lightgbm_quantile", "chronos2": "chronos2-e19c427c"}
FAMILY = {"lightgbm": [("lightgbm", "resid90"), ("lightgbm_quantile", "native_raw"), ("lightgbm_quantile", "native_adj90")],
          "chronos2": [("chronos2", "native_raw"), ("chronos2", "native_adj90"), ("chronos2", "resid90")]}


def load(stage, name):
    p = ARTIFACTS / "forecasts" / stage / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def ledger(name, stages):
    file = {"chronos2": "chronos2-e19c427c"}.get(name, name)
    frames = [f for f in (load(s, file) for s in stages) if f is not None]
    df = pd.concat(frames, ignore_index=True)
    assert not df.duplicated(["origin_utc", "step"]).any(), f"{name}: duplicate forecasts across stages"
    return df


def build(mode):
    tl = Timeline(P)
    series = data.load_series()
    stages = ["pretest"] if mode == "develop" else ["pretest", "test"]
    if mode == "develop":
        eval_origins = pd.date_range("2025-01-01", "2025-12-31", freq="D", tz="UTC")
    else:
        eval_origins = pd.date_range(P["splits"]["test"][0], P["splits"]["test"][1], freq="D", tz="UTC")
    reg = data.load_registry().set_index("origin_utc")
    eval_origins = eval_origins[reg.loc[eval_origins, "eligible"].to_numpy()]
    tables, windows = [], []
    for win, tag in [(U["residual_window_paths"], "90"), (U["residual_window_sensitivity"], "180")]:
        for name in POINT_MODELS:
            led = ledger(name, stages)
            pt = C.wide(led, "point", STEPS)
            act = C.actual_matrix(pt.index, STEPS, series, tl)
            iv = C.residual_intervals(pt, act, eval_origins, tl, win, U["min_support_paths"])
            df = C.score_intervals(name, f"resid{tag}", eval_origins, STEPS, pt.loc[eval_origins].to_numpy(), iv,
                                   act.loc[eval_origins].to_numpy(), tl)
            tables.append(df)
            windows.append(iv["window"].assign(model=name, variant=f"resid{tag}"))
        for name in NATIVE:
            led = ledger(name, stages)
            med = C.wide(led, "q0.50", STEPS)
            act = C.actual_matrix(med.index, STEPS, series, tl)
            lower = {0.80: C.wide(led, "q0.10", STEPS), 0.90: C.wide(led, "q0.05", STEPS)}
            upper = {0.80: C.wide(led, "q0.90", STEPS), 0.90: C.wide(led, "q0.95", STEPS)}
            if tag == "90":
                raw = {lvl: {"lower": lower[lvl].loc[eval_origins].to_numpy(), "upper": upper[lvl].loc[eval_origins].to_numpy()}
                       for lvl in C.ALPHAS}
                tables.append(C.score_intervals(name, "native_raw", eval_origins, STEPS, med.loc[eval_origins].to_numpy(),
                                                raw, act.loc[eval_origins].to_numpy(), tl))
            adj = C.adjusted_intervals(lower, upper, act, eval_origins, tl, win, U["min_support_paths"])
            tables.append(C.score_intervals(name, f"native_adj{tag}", eval_origins, STEPS, med.loc[eval_origins].to_numpy(),
                                            adj, act.loc[eval_origins].to_numpy(), tl))
            windows.append(adj["window"].assign(model=name, variant=f"native_adj{tag}"))
    return pd.concat(tables, ignore_index=True), pd.concat(windows, ignore_index=True), eval_origins


def main():
    mode = sys.argv[1]
    if mode == "test":
        assert (CONFIG_DIR / "locked_calibration.yaml").exists()
    tbl, win, eval_origins = build(mode)
    out = REPORTS / "tables"
    stage = "calibration2025" if mode == "develop" else "test2026"
    (ARTIFACTS / "intervals").mkdir(parents=True, exist_ok=True)
    ip = ARTIFACTS / "intervals" / f"intervals_{stage}.parquet"
    tbl.to_parquet(ip, index=False)
    win.to_csv(out / f"interval_windows_{stage}.csv", index=False)
    if mode == "develop":
        burn = tbl["origin_utc"] <= pd.Timestamp(U["burn_in"][1], tz="UTC")
        assess = (tbl["origin_utc"] >= pd.Timestamp(U["assessment"][0], tz="UTC")) & \
                 (tbl["origin_utc"] <= pd.Timestamp(U["assessment"][1], tz="UTC"))
        summ = C.summarize(tbl[assess])
        summ.to_csv(out / "calibration2025_assessment_summary.csv", index=False)
        C.summarize(tbl[burn]).to_csv(out / "calibration2025_burnin_summary.csv", index=False)
        C.summarize(tbl[assess], by=["step"]).to_csv(out / "calibration2025_assessment_by_step.csv", index=False)
        primary = summ[~summ["variant"].str.endswith("180")]
        lock = {"locked_at_origin": P["splits"]["calibration_lock_origin"],
                "assessment_origins": {"first": U["assessment"][0], "last": U["assessment"][1],
                                       "n": int(tbl[assess]["origin_utc"].nunique())},
                "window_paths": U["residual_window_paths"], "rule": U["lock_rule"], "choices": {}}
        for fam, cands in FAMILY.items():
            s = pd.concat([primary[(primary["model"] == m) & (primary["variant"] == v)] for m, v in cands])
            s = s.assign(variant=s["model"] + ":" + s["variant"])
            lock["choices"][fam] = C.lock_choice(s)
        for m in POINT_MODELS:
            if m not in FAMILY:
                lock["choices"][m] = f"{m}:resid90"
        lock["assessment"] = json.loads(primary.round(6).to_json(orient="records"))
        lock["sensitivity_180_exploratory"] = json.loads(summ[summ["variant"].str.endswith("180")].round(6).to_json(orient="records"))
        lock["pretest_ledger_sha256"] = {p.name: file_sha256(p) for p in sorted((ARTIFACTS / "forecasts" / "pretest").glob("*.parquet"))}
        (CONFIG_DIR / "locked_calibration.yaml").write_text(
            "# Calibration recipes locked at the 2026-01-01 calibration lock using only 2025 prequential\n"
            "# forecasts matured by 2025-12-30. Generated by scripts/run_calibration.py develop.\n"
            + yaml.safe_dump(lock, sort_keys=False))
        print(json.dumps(lock["choices"], indent=1))
        show = primary[["model", "variant", "origins", "coverage80", "coverage90", "mean_width80", "mean_width90", "wis"]]
        print(show.round(3).to_string())
    else:
        lock = yaml.safe_load((CONFIG_DIR / "locked_calibration.yaml").read_text())
        summ = C.summarize(tbl)
        summ.to_csv(out / "test2026_interval_summary_all_variants.csv", index=False)
        C.summarize(tbl, by=["step"]).to_csv(out / "test2026_interval_by_step.csv", index=False)
        tbl.assign(month=tbl["origin_utc"].dt.month).pipe(C.summarize, by=["month"]).to_csv(
            out / "test2026_interval_by_month.csv", index=False)
        print(summ[["model", "variant", "origins", "coverage80", "coverage90", "mean_width80", "wis"]].round(3).to_string())
    tracking.setup(data.region())
    with mlflow.start_run(run_name=f"{stage}-intervals-{data.snapshot_hash()[:8]}"):
        mlflow.set_tags({**tracking.common_tags(), "stage": stage, "role": "intervals"})
        mlflow.log_artifact(str(ip), artifact_path="intervals")
        mlflow.log_artifact(str(out / ("calibration2025_assessment_summary.csv" if mode == "develop" else
                                       "test2026_interval_summary_all_variants.csv")))
        if mode == "develop":
            mlflow.log_artifact(str(CONFIG_DIR / "locked_calibration.yaml"))
        for _, r in summ.iterrows():
            key = f"{r['model']}.{r['variant']}"
            for mname in ["coverage80", "coverage90", "mean_width80", "mean_width90", "wis"]:
                if np.isfinite(r[mname]):
                    mlflow.log_metric(f"{key}.{mname}", float(r[mname]))


if __name__ == "__main__":
    main()
