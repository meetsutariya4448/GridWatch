"""Log a Chronos-2 inference stage to MLflow (weights are cached separately, not uploaded).

usage: log_chronos_mlflow.py <stage>   (pilot2025 | pretest | test)
"""
import json
import os
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow
import pandas as pd

from gridwatch import data, tracking
from gridwatch.backtest import score_ledger
from gridwatch.config import ARTIFACTS, EVIDENCE, protocol
from gridwatch.metrics import aggregate_point, daily_point_scores, mase_scale
from gridwatch.timeline import Timeline

P = protocol()
CFG = P["models"]["chronos2"]


def main():
    stage = sys.argv[1]
    rt = json.loads((EVIDENCE / "m7" / f"runtime_{stage}.json").read_text())
    led = pd.read_parquet(ARTIFACTS.parent / rt["ledger"])
    tl = Timeline(P)
    tags_extra = {}
    if stage == "sensitivity_delay48":
        import copy
        p48 = copy.deepcopy(P)
        p48["timeline"].update({"delay_hours": 48, "horizon_steps": 72, "scored_steps": [49, 72]})
        tl = Timeline(p48)
        tags_extra = {"assumed_delay_hours": 48, "prediction_steps": 72, "scored_steps": "49-72", "bridge_steps": 48}
    s = data.load_series()
    scale = mase_scale(s, "2022-01-01T00:00Z", "2024-01-01T00:00Z")["scale"]
    sc = score_ledger(led, s, tl)
    agg = aggregate_point(daily_point_scores(sc), scale)
    tracking.setup(data.region())
    with mlflow.start_run(run_name=f"{stage}-chronos2-{CFG['revision'][:8]}-{data.snapshot_hash()[:8]}"):
        mlflow.set_tags({**tracking.common_tags(tags_extra), "stage": stage, "model_family": "chronos2",
                         "config_id": f"chronos2-{CFG['revision'][:8]}", "role": "pretrained",
                         "forecasts_sha256": rt["ledger_sha256"], "weight_sha256": rt["env"]["weight_sha256"]})
        mlflow.log_params({"model_id": CFG["model_id"], "revision": CFG["revision"], "device": rt["env"]["device"],
                           "dtype": rt["env"]["dtype"], "torch_threads": rt["env"]["torch_threads"],
                           "batch_size": rt["env"]["batch_size"], "context": CFG["context"],
                           "prediction_length": rt["env"]["prediction_length"], "quantiles": str(CFG["quantiles"]),
                           "point": "native median", "cross_learning": False, "torch": rt["env"]["torch"],
                           "first_origin": rt["first_origin"], "last_origin": rt["last_origin"]})
        m = {f"{stage}_{k}": v for k, v in agg.items() if isinstance(v, (int, float))}
        m.update({k: float(rt[k]) for k in ["load_seconds", "first_call_seconds", "warm_mean_seconds",
                                            "warm_p95_seconds", "warm_max_seconds", "total_inference_seconds",
                                            "peak_rss_sampled_bytes", "ru_maxrss_bytes", "additional_rss_bytes"]})
        m["failures"] = len(rt["failures"])
        m["cache_bytes"] = rt["env"]["cache_bytes"]
        mlflow.log_metrics(m)
        mlflow.log_artifact(str(ARTIFACTS.parent / rt["ledger"]), artifact_path="forecasts")
        mlflow.log_artifact(str(EVIDENCE / "m7" / f"runtime_{stage}.json"))
        for f in ["chronos2_weight_verification.json", "chronos2_model_card_README.md", "chronos2_config.json",
                  "chronos_datasets_ercot_coverage.json"]:
            if (EVIDENCE / "m7" / f).exists():
                mlflow.log_artifact(str(EVIDENCE / "m7" / f), artifact_path="model_provenance")
        print(stage, mlflow.active_run().info.run_id, json.dumps({k: round(v, 3) for k, v in agg.items()}))


if __name__ == "__main__":
    main()
