"""M9: final January-September 2026 evaluation under the locked protocol.

Reads only stored forecasts/intervals; never refits or reselects anything.
"""
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import numpy as np
import pandas as pd
import yaml

from gridwatch import bootstrap as BS
from gridwatch import data, tracking
from gridwatch.calendar_features import interval_calendar
from gridwatch.config import ARTIFACTS, CONFIG_DIR, REPORTS, file_sha256, protocol
from gridwatch.metrics import aggregate_point, daily_point_scores, mase_scale
from gridwatch.timeline import HOUR, Timeline

P = protocol()
OUT = REPORTS / "tables"
MODELS = ["last_value", "daily_seasonal", "weekly_seasonal", "ridge", "harmonic_ar1", "lightgbm",
          "lightgbm_demand_only", "chronos2"]
FILE = {"chronos2": "chronos2-e19c427c"}
PRIMARY = [("lightgbm", "weekly_seasonal"), ("chronos2", "lightgbm")]
SECONDARY = [("ridge", "weekly_seasonal"), ("harmonic_ar1", "weekly_seasonal"), ("daily_seasonal", "weekly_seasonal"),
             ("chronos2", "weekly_seasonal"), ("lightgbm", "ridge"), ("chronos2", "lightgbm_demand_only"),
             ("lightgbm", "lightgbm_demand_only")]


def main():
    tl = Timeline(P)
    s = data.load_series()
    reg = data.load_registry()
    lock_sel = yaml.safe_load((CONFIG_DIR / "locked_selection.yaml").read_text())
    lock_cal = yaml.safe_load((CONFIG_DIR / "locked_calibration.yaml").read_text())
    champion = lock_sel["champion"]
    assert champion == "lightgbm"
    test = reg[reg["split"] == "test"]
    eligible = pd.DatetimeIndex(test.loc[test["eligible"], "origin_utc"]).sort_values()
    scale = mase_scale(s, "2022-01-01T00:00Z", "2024-01-01T00:00Z")["scale"]
    summary = {"scheduled_origins": int(len(test)), "eligible_origins": int(len(eligible)),
               "excluded_origins": test.loc[~test["eligible"], ["origin_utc", "exclusion_reason"]].astype(str).to_dict("records"),
               "restricted_cohort": bool(len(eligible) < P["region"]["test_min_eligible_origin_fraction"] * len(test)),
               "mase_scale": scale, "model_failures": {}}

    # ---------------------------------------------------------------- point forecasts and daily scores
    scored, daily, point_rows, ledger_hashes = {}, {}, [], {}
    for m in MODELS:
        path = ARTIFACTS / "forecasts" / "test" / f"{FILE.get(m, m)}.parquet"
        ledger_hashes[m] = file_sha256(path)
        led = pd.read_parquet(path)
        sc = led[(led["step"] >= tl.s0) & (led["step"] <= tl.s1)].copy()
        missing = eligible.difference(pd.DatetimeIndex(sc["origin_utc"].unique()))
        nonfinite = sc.loc[~np.isfinite(sc["point"]), "origin_utc"].unique()
        summary["model_failures"][m] = {"missing_origins": [str(x) for x in missing],
                                        "nonfinite_origins": [str(x) for x in nonfinite]}
        sc = sc[sc["origin_utc"].isin(eligible)]
        sc["actual"] = s.reindex(pd.DatetimeIndex(sc["target_end_utc"])).to_numpy()
        assert sc["actual"].notna().all() and len(sc) == 24 * len(eligible), m
        scored[m] = sc.sort_values(["origin_utc", "step"]).reset_index(drop=True)
        d = daily_point_scores(scored[m]).set_index("origin_utc")
        daily[m] = d
        agg = aggregate_point(d.reset_index(), scale)
        sec = daily_point_scores(scored[m][scored[m]["step"] <= 36])
        point_rows.append({"model": m, **agg, "secondary_next12h_mae": float(sec["mae"].mean()),
                           "missing_origins": len(missing), "nonfinite_origins": len(nonfinite)})
    keys = {m: scored[m][["origin_utc", "target_end_utc"]].to_records(index=False).tolist() for m in MODELS}
    assert all(keys[m] == keys[MODELS[0]] for m in MODELS), "denominators differ"
    pm = pd.DataFrame(point_rows)
    pm.to_csv(OUT / "test2026_point_metrics.csv", index=False)
    dl = pd.concat([d.assign(model=m) for m, d in daily.items()]).reset_index()
    dl.to_csv(OUT / "test2026_daily_scores.csv", index=False)

    # ---------------------------------------------------------------- locked intervals and daily WIS
    iv = pd.read_parquet(ARTIFACTS / "intervals" / "intervals_test2026.parquet")
    locked = {}
    for fam, choice in lock_cal["choices"].items():
        mm, vv = choice.split(":")
        locked[fam] = iv[(iv["model"] == mm) & (iv["variant"] == vv)].copy()
    iv_rows = []
    for fam, t in locked.items():
        iv_rows.append({"model_family": fam, "locked": lock_cal["choices"][fam], "targets": len(t),
                        "origins": t["origin_utc"].nunique(), "supported_80": t["supported80"].mean(),
                        "supported_90": t["supported90"].mean(), "coverage80": t["cover80"].mean(),
                        "coverage90": t["cover90"].mean(), "below80": t["below80"].mean(), "above80": t["above80"].mean(),
                        "below90": t["below90"].mean(), "above90": t["above90"].mean(),
                        "mean_width80": t["width80"].mean(), "mean_width90": t["width90"].mean(),
                        "wis": t["wis"].mean(), "pinball_mean5": t["pinball_mean5"].mean(),
                        "path_coverage80_all24": t.groupby("origin_utc")["cover80"].min().mean(),
                        "path_coverage90_all24": t.groupby("origin_utc")["cover90"].min().mean()})
    ivm = pd.DataFrame(iv_rows)
    ivm.to_csv(OUT / "test2026_locked_interval_metrics.csv", index=False)
    daily_wis = {fam: t.groupby("origin_utc")["wis"].mean().reindex(eligible) for fam, t in locked.items()}

    # ---------------------------------------------------------------- paired temporal inference
    level = P["contrasts"]["interval_level"]
    B = P["bootstrap"]["replicates"]
    rows = []
    for L in [P["bootstrap"]["block_days"]] + P["bootstrap"]["sensitivity_block_days"]:
        idx = BS.draw_indices(eligible, L, B, P["bootstrap"]["seed"])
        for kind, pairs in [("primary", PRIMARY), ("secondary", SECONDARY)]:
            for a, b in pairs:
                base = {"contrast": f"{a} - {b}", "kind": kind, "block_days": L, "metric": "daily_path_MAE",
                        "origins": len(eligible), "mean_a": daily[a]["mae"].mean(), "mean_b": daily[b]["mae"].mean()}
                if idx is None:
                    rows.append({**base, "withheld": "too few contiguous runs for blocks"})
                    continue
                r = BS.paired_contrast(daily[a]["mae"].reindex(eligible).to_numpy(),
                                       daily[b]["mae"].reindex(eligible).to_numpy(), idx, level)
                for th in [P["contrasts"]["practical_threshold_relative_mae"]] + P["contrasts"]["practical_threshold_sensitivity"]:
                    r[f"call_{int(th * 100)}pct"] = BS.practical_call(r["ci_rel_low"], r["ci_rel_high"], th)
                rows.append({**base, **r})
                # RMSE contrast from resampled squared errors (same blocks)
                sa, sb = daily[a]["sse"].reindex(eligible).to_numpy(), daily[b]["sse"].reindex(eligible).to_numpy()
                ra, rb = np.sqrt(sa[idx].sum(1) / (24 * idx.shape[1])), np.sqrt(sb[idx].sum(1) / (24 * idx.shape[1]))
                lo, hi = np.quantile(ra - rb, [(1 - level) / 2, 1 - (1 - level) / 2])
                rows.append({**base, "metric": "RMSE", "mean_a": float(np.sqrt(sa.sum() / (24 * len(sa)))),
                             "mean_b": float(np.sqrt(sb.sum() / (24 * len(sb)))),
                             "estimate_diff": float(np.sqrt(sa.sum() / (24 * len(sa))) - np.sqrt(sb.sum() / (24 * len(sb)))),
                             "ci_diff_low": float(lo), "ci_diff_high": float(hi), "replicates": B})
        # WIS contrasts with locked interval recipes
        if idx is not None:
            for a, b in [("lightgbm", "weekly_seasonal"), ("chronos2", "lightgbm")]:
                r = BS.paired_contrast(daily_wis[a].to_numpy(), daily_wis[b].to_numpy(), idx, level)
                rows.append({"contrast": f"{a} - {b}", "kind": "primary_wis", "block_days": L,
                             "metric": "daily_mean_WIS (locked intervals)", "origins": len(eligible),
                             "mean_a": daily_wis[a].mean(), "mean_b": daily_wis[b].mean(), **r})
    ct = pd.DataFrame(rows)
    ct.to_csv(OUT / "test2026_contrasts.csv", index=False)

    # ---------------------------------------------------------------- month stratification and LOMO
    month = pd.Series(eligible.month, index=eligible)
    mrows = []
    for m in MODELS:
        for mo, g in daily[m].groupby(month.reindex(daily[m].index)):
            mrows.append({"model": m, "origin_month": int(mo), "origins": len(g), "mae": g["mae"].mean(),
                          "bias": g["bias"].mean()})
    mt = pd.DataFrame(mrows)
    mt.to_csv(OUT / "test2026_monthly_scores.csv", index=False)
    lomo = []
    for a, b in PRIMARY:
        for mo in sorted(month.unique()):
            keep = month[month != mo].index
            lomo.append({"contrast": f"{a} - {b}", "left_out_month": int(mo),
                         "rel_mae_change": daily[a]["mae"].reindex(keep).mean() / daily[b]["mae"].reindex(keep).mean() - 1})
    pd.DataFrame(lomo).to_csv(OUT / "test2026_leave_one_month_out.csv", index=False)

    # ---------------------------------------------------------------- reliability slices
    tr = s[(s.index > pd.Timestamp("2022-01-01", tz="UTC")) & (s.index <= pd.Timestamp("2024-01-01", tz="UTC"))]
    ramp_tr = (s - s.shift(1, freq="h").reindex(s.index)).abs()
    ramp_tr = ramp_tr[(ramp_tr.index > pd.Timestamp("2022-01-01", tz="UTC")) & (ramp_tr.index <= pd.Timestamp("2024-01-01", tz="UTC"))]
    thr = {"high_demand_p95": float(tr.quantile(0.95)), "ramp_abs_p95": float(ramp_tr.quantile(0.95))}
    summary["slice_thresholds_training_2022_2023"] = thr
    base = scored[MODELS[0]][["origin_utc", "step", "target_end_utc", "actual"]].copy()
    cal = interval_calendar(pd.DatetimeIndex(base["target_end_utc"]), data.tz())
    base["lead_hours_after_origin"] = base["step"] - tl.delay
    base["local_start_hour"] = cal["local_start_hour"].to_numpy()
    base["season"] = cal["season"].to_numpy()
    base["holiday"] = cal["holiday"].to_numpy()
    base["origin_month"] = base["origin_utc"].dt.month
    base["high_demand_ex_post"] = base["actual"] > thr["high_demand_p95"]
    prev = s.reindex(pd.DatetimeIndex(base["target_end_utc"]) - HOUR).to_numpy()
    base["large_ramp_ex_post"] = np.abs(base["actual"].to_numpy() - prev) > thr["ramp_abs_p95"]
    anchor_val = s.reindex(pd.DatetimeIndex(base["origin_utc"]) - tl.delay * HOUR).to_numpy()
    base["origin_known_high_anchor"] = anchor_val > thr["high_demand_p95"]
    slice_cols = ["lead_hours_after_origin", "local_start_hour", "origin_month", "season", "holiday",
                  "high_demand_ex_post", "large_ramp_ex_post", "origin_known_high_anchor"]
    srows = []
    fam_of = {m: m for m in MODELS}
    for m in MODELS:
        e = scored[m]["point"].to_numpy() - base["actual"].to_numpy()
        t = base.assign(abs_err=np.abs(e), err=e)
        if fam_of[m] in locked:
            li = locked[fam_of[m]].set_index(["origin_utc", "step"]).reindex(
                pd.MultiIndex.from_frame(base[["origin_utc", "step"]]))
            t["cover80"], t["cover90"], t["width80"] = li["cover80"].to_numpy(), li["cover90"].to_numpy(), li["width80"].to_numpy()
        for col in slice_cols:
            for val, g in t.groupby(col):
                no = g["origin_utc"].nunique()
                srows.append({"model": m, "slice_type": col, "slice_value": str(val), "targets": len(g),
                              "distinct_origins": no, "mae": g["abs_err"].mean(), "bias": g["err"].mean(),
                              "coverage80": g.get("cover80", pd.Series(dtype=float)).mean(),
                              "coverage90": g.get("cover90", pd.Series(dtype=float)).mean(),
                              "mean_width80": g.get("width80", pd.Series(dtype=float)).mean(),
                              "low_support": no < P["reliability_low_support_distinct_origins"],
                              "ex_post": col in ("high_demand_ex_post", "large_ramp_ex_post")})
    sl = pd.DataFrame(srows)
    sl.to_csv(OUT / "test2026_slices.csv", index=False)

    # ---------------------------------------------------------------- drift / missingness diagnostics
    act = s[(s.index > pd.Timestamp("2022-01-01", tz="UTC")) & (s.index <= pd.Timestamp("2026-10-01", tz="UTC"))]
    dm = act.groupby([act.index.year.rename("year"), act.index.month.rename("month")]).mean()
    dm = dm.rename("mean_demand").reset_index()
    dm.to_csv(OUT / "drift_monthly_mean_demand.csv", index=False)

    summary.update({"locked_selection_sha256": file_sha256(CONFIG_DIR / "locked_selection.yaml"),
                    "locked_calibration_sha256": file_sha256(CONFIG_DIR / "locked_calibration.yaml"),
                    "test_ledger_sha256": ledger_hashes,
                    "intervals_sha256": file_sha256(ARTIFACTS / "intervals" / "intervals_test2026.parquet"),
                    "point_metrics": pm.set_index("model").round(4).to_dict("index"),
                    "locked_intervals": ivm.set_index("model_family").round(4).to_dict("index"),
                    "primary_contrasts_7d": ct[(ct["kind"].str.startswith("primary")) & (ct["block_days"] == 7)]
                    .round(5).to_dict("records")})
    (OUT / "test2026_summary.json").write_text(json.dumps(summary, indent=1, default=str))
    tracking.setup(data.region())
    with mlflow.start_run(run_name=f"test2026-evaluation-{data.snapshot_hash()[:8]}"):
        mlflow.set_tags({**tracking.common_tags(), "stage": "test2026", "role": "evaluation"})
        for f in ["test2026_point_metrics.csv", "test2026_contrasts.csv", "test2026_locked_interval_metrics.csv",
                  "test2026_slices.csv", "test2026_monthly_scores.csv", "test2026_leave_one_month_out.csv",
                  "test2026_daily_scores.csv", "test2026_summary.json"]:
            mlflow.log_artifact(str(OUT / f), artifact_path="evaluation")
        for _, r in pm.iterrows():
            mlflow.log_metric(f"test_mae.{r['model']}", r["mae"])
    print(pm.round(3).to_string())
    print(ct[ct["block_days"] == 7][["contrast", "kind", "metric", "mean_a", "mean_b", "estimate_diff", "estimate_rel",
                                       "ci_diff_low", "ci_diff_high", "ci_rel_low", "ci_rel_high", "call_2pct"]].round(4).to_string())
    print(ivm.round(4).to_string())


if __name__ == "__main__":
    main()
