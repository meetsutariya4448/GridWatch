"""Shared helpers: build the feature store, score ledgers and log MLflow runs with artifacts."""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import data
from .backtest import FeatureStore, score_ledger
from .config import ARTIFACTS, canonical_hash, file_sha256, protocol
from .features import FeatureBuilder
from .metrics import aggregate_point, daily_point_scores, mase_scale

FORECASTS = ARTIFACTS / "forecasts"


def build_store() -> tuple[FeatureStore, pd.Series, dict]:
    p = protocol()
    fb = FeatureBuilder(p, data.tz())
    s = data.load_series()
    store = FeatureStore(fb, s, data.load_registry())
    scale = mase_scale(s, "2022-01-01T00:00Z", "2024-01-01T00:00Z")
    return store, s, scale


def evaluate(ledger: pd.DataFrame, store: FeatureStore, origins, scale: float, col: str = "point"):
    sc = score_ledger(ledger, store.series, store.tl)
    sc = sc[sc["origin_utc"].isin(pd.DatetimeIndex(origins))]
    daily = daily_point_scores(sc, pred_col=col)
    return daily, aggregate_point(daily, scale)


def save_ledger(ledger: pd.DataFrame, stage: str, name: str) -> Path:
    d = FORECASTS / stage
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{name}.parquet"
    ledger.to_parquet(path, index=False)
    return path


def fitlog_records(fitlog: list[dict]) -> list[dict]:
    return [{k: (v if isinstance(v, (int, float, str, bool, type(None))) else str(v))
             for k, v in r.items() if k != "model_obj"} for r in fitlog]


def log_model_artifact(mlflow, model, name: str = "model"):
    """Log the fitted model with an MLflow flavor where one exists; return the model URI."""
    fam = model.family
    if fam.startswith("lightgbm"):
        info = mlflow.lightgbm.log_model(model.booster, name=name)
        return info.model_uri
    if fam == "ridge":
        info = mlflow.sklearn.log_model(model.pipe, name=name, serialization_format="cloudpickle")
        return info.model_uri
    if fam == "harmonic_ar1":
        with tempfile.TemporaryDirectory() as td:
            pth = Path(td) / "harmonic_ar1_params.json"
            pth.write_text(json.dumps({"config": model.config, "beta": model.beta.tolist(), "phi": model.phi}))
            mlflow.log_artifact(str(pth), artifact_path=name)
        return f"runs:/{mlflow.active_run().info.run_id}/{name}/harmonic_ar1_params.json"
    return None


def log_run(mlflow, stage: str, model, ledger: pd.DataFrame, fitlog: list[dict], metrics: dict,
            daily: pd.DataFrame | None, tags: dict, extra_params: dict | None = None,
            log_model: bool = True, wall_seconds: float | None = None) -> str:
    snap8 = data.snapshot_hash()[:8]
    run_name = f"{stage}-{model.family}-{canonical_hash(model.config)[:8]}-{snap8}"
    with mlflow.start_run(run_name=run_name, nested=True) as run:
        mlflow.set_tags({**tags, "stage": stage, "model_family": model.family, "config_id": model.config_id})
        params = {f"cfg.{k}": v for k, v in model.config.items() if k != "fixed"}
        if "fixed" in model.config:
            params.update({f"cfg.fixed.{k}": v for k, v in model.config["fixed"].items()})
        params.update(extra_params or {})
        params.update({"threads": getattr(model, "threads", os.environ.get("OMP_NUM_THREADS", "na")),
                       "refits": len(fitlog),
                       "first_fit_cutoff_utc": fitlog[0]["fit_cutoff_utc"],
                       "last_fit_cutoff_utc": fitlog[-1]["fit_cutoff_utc"]})
        mlflow.log_params({k: str(v)[:500] for k, v in params.items()})
        fails = sum(1 for r in fitlog if r.get("failure"))
        nonfinite = int((~np.isfinite(ledger["point"])).sum()) if "point" in ledger else 0
        m = {**{k: v for k, v in metrics.items() if isinstance(v, (int, float)) and np.isfinite(v)},
             "fit_failures": fails, "nonfinite_predictions": nonfinite,
             "fit_seconds_total": float(sum(r.get("fit_seconds_total", 0) for r in fitlog)),
             "predict_seconds_total": float(sum(r.get("predict_seconds", 0) for r in fitlog)),
             "peak_rss_bytes": float(max(r.get("peak_rss_bytes", 0) for r in fitlog))}
        if wall_seconds is not None:
            m["wall_seconds"] = wall_seconds
        mlflow.log_metrics(m)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            lp = td / "forecasts.parquet"
            ledger.to_parquet(lp, index=False)
            mlflow.log_artifact(str(lp), artifact_path="forecasts")
            mlflow.set_tag("forecasts_sha256", file_sha256(lp))
            (td / "fit_log.json").write_text(json.dumps(fitlog_records(fitlog), indent=1))
            mlflow.log_artifact(str(td / "fit_log.json"))
            (td / "config.json").write_text(json.dumps({"family": model.family, "config_id": model.config_id,
                                                        **model.config}, indent=1, default=str))
            mlflow.log_artifact(str(td / "config.json"))
            if daily is not None:
                daily.to_csv(td / "daily_scores.csv", index=False)
                mlflow.log_artifact(str(td / "daily_scores.csv"), artifact_path="scores")
        if log_model and fitlog and fitlog[-1].get("model_obj") is not None and fitlog[-1]["model_obj"].trainable:
            uri = log_model_artifact(mlflow, fitlog[-1]["model_obj"], name="model_last_refit")
            if uri:
                mlflow.set_tag("model_uri_last_refit", uri)
                mlflow.set_tag("model_last_refit_origin_utc", fitlog[-1]["refit_origin_utc"])
        return run.info.run_id


def timed(fn, *a, **k):
    t0 = time.perf_counter()
    out = fn(*a, **k)
    return out, time.perf_counter() - t0
