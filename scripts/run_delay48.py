"""Robustness: assumed 48 h demand delay (72-step forecasts, score steps 49-72 = the same next-24h
targets), same calendar test origins, independently constructed common mask, locked configurations.

Classical models here; Chronos-2 72-step runs via `run_chronos.py delay48 ...` in its own process.
"""
import copy
import json
import os

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import pandas as pd
import yaml

from gridwatch import data, tracking
from gridwatch.backtest import FeatureStore, run_backtest, score_ledger
from gridwatch.config import ARTIFACTS, CONFIG_DIR, REPORTS, protocol
from gridwatch.experiment import log_run, save_ledger, timed
from gridwatch.features import FeatureBuilder
from gridwatch.metrics import aggregate_point, daily_point_scores, mase_scale
from gridwatch.models import DailySeasonalRecursive, LightGBMDirect, WeeklySeasonal
from gridwatch.timeline import Timeline


def proto48():
    p = copy.deepcopy(protocol())
    d = p["timeline"]["sensitivity_delay_hours"]
    p["timeline"].update({"delay_hours": d, "horizon_steps": d + 24, "scored_steps": [d + 1, d + 24]})
    return p


def main():
    P48 = proto48()
    P = protocol()
    lock = yaml.safe_load((CONFIG_DIR / "locked_selection.yaml").read_text())
    tl = Timeline(P48)
    s = data.load_series()
    reg = tl.origin_registry(s.notna())
    store = FeatureStore(FeatureBuilder(P48, data.tz()), s, reg, variants=("ctx504",))
    test = reg[(reg["split"] == "test")]
    origins = pd.DatetimeIndex(test.loc[test["eligible"], "origin_utc"])
    lg = P["models"]["lightgbm"]
    lgc = {k: lock["family_selected"]["lightgbm"]["config"][k] for k in ["num_leaves", "min_data_in_leaf", "learning_rate"]}
    models = {"weekly_seasonal": lambda: WeeklySeasonal(), "daily_seasonal": lambda: DailySeasonalRecursive(),
              "lightgbm": lambda: LightGBMDirect(**lgc, max_trees=lg["max_trees"][lgc["learning_rate"]],
                                                 early_stopping_rounds=lg["early_stopping_rounds"],
                                                 es_window_origins=lg["early_stopping_window_origins"],
                                                 fixed=lg["fixed"], seed=P["seed"], threads=P["threads"])}
    scale = mase_scale(s, "2022-01-01T00:00Z", "2024-01-01T00:00Z")["scale"]
    tracking.setup(data.region())
    res = {"delay_hours": 48, "scheduled_test_origins": int(len(test)), "eligible_test_origins": int(len(origins)),
           "models": {}}
    with mlflow.start_run(run_name=f"sensitivity_delay48-parent-{data.snapshot_hash()[:8]}"):
        mlflow.set_tags({**tracking.common_tags({"assumed_delay_hours": 48, "prediction_steps": 72,
                                                 "scored_steps": "49-72", "bridge_steps": 48}),
                         "stage": "sensitivity_delay48", "role": "parent"})
        for name, f in models.items():
            (led, fitlog), wall = timed(run_backtest, f, store, origins, variant="ctx504", stage="sensitivity_delay48")
            assert (led.groupby("origin_utc")["step"].max() == 72).all()
            sc = score_ledger(led, s, tl)
            assert (sc["target_end_utc"] == sc["origin_utc"] + (sc["step"] - 48) * pd.Timedelta(hours=1)).all()
            agg = aggregate_point(daily_point_scores(sc), scale)
            save_ledger(led, "sensitivity_delay48", name)
            log_run(mlflow, "sensitivity_delay48", fitlog[0]["model_obj"], led, fitlog,
                    {f"d48_{k}": v for k, v in agg.items()}, None,
                    tracking.common_tags({"assumed_delay_hours": 48, "prediction_steps": 72, "scored_steps": "49-72"}),
                    extra_params={"role": "sensitivity"}, wall_seconds=wall, log_model=False)
            res["models"][name] = {**agg, "fit_failures": sum(1 for r in fitlog if r.get("failure"))}
            print(f"delay48 {name}: MAE={agg['mae']:.1f} origins={agg['origins']}", flush=True)
    (REPORTS / "tables" / "sensitivity_delay48_classical.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
