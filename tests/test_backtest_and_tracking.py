import copy
import subprocess
import sys
import textwrap

import numpy as np
import pandas as pd
import pytest

from gridwatch.backtest import FeatureStore, admissible_training_origins, run_backtest
from gridwatch.calibration import repair_crossing
from gridwatch.features import FeatureBuilder
from gridwatch.models import BaseModel, WeeklySeasonal
from gridwatch.timeline import HOUR, Timeline

U = lambda s: pd.Timestamp(s, tz="UTC")


class Recorder(BaseModel):
    """Trainable stub that records exactly which labels it was given."""
    family = "recorder"
    trainable = True
    seen = []

    def fit(self, X, y, ctx):
        Recorder.seen.append({"cutoff": ctx["cutoff"], "max_target": X["target_end_utc"].max(),
                              "max_origin": X["origin_utc"].max(), "n": len(X)})
        return {}

    def predict(self, X):
        return (X["level"] + X["seas_weekly"]).to_numpy()


@pytest.fixture(scope="module")
def store(proto, synth, tl):
    reg = tl.origin_registry(synth.notna())
    return FeatureStore(FeatureBuilder(proto, "America/Chicago"), synth, reg, variants=("ctx504",))


def test_fit_maturity_at_monthly_and_year_boundaries(store, tl):
    Recorder.seen = []
    ev = pd.date_range("2025-12-30", "2026-01-02", freq="D", tz="UTC")
    led, fitlog = run_backtest(lambda: Recorder(), store, ev, stage="t", log=lambda m: None)
    jan = [s for s in Recorder.seen if s["cutoff"] == tl.anchor(U("2026-01-01"))][0]
    assert jan["max_origin"] == U("2025-12-30")           # Dec 31 path immature at the Jan 1 refit
    assert jan["max_target"] <= tl.anchor(U("2026-01-01"))
    dec = [s for s in Recorder.seen if s["cutoff"] == tl.anchor(U("2025-12-01"))][0]
    assert dec["max_origin"] == U("2025-11-29")
    # forecasts for Jan 2 still use the Jan 1 parameters (monthly schedule) and never later labels
    assert (led.loc[led.origin_utc == U("2026-01-02"), "refit_origin_utc"] == U("2026-01-01")).all()
    tr = admissible_training_origins(store, U("2024-03-01"))
    assert tr.min() == U("2022-01-01") and tr.max() == U("2024-02-28")


def test_delay48_adapter_requests_72_steps_and_scores_49_72(proto, synth):
    p = copy.deepcopy(proto)
    p["timeline"].update({"delay_hours": 48, "horizon_steps": 72, "scored_steps": [49, 72]})
    tl48 = Timeline(p)
    o = U("2026-03-08")  # spring-forward Sunday
    assert tl48.anchor(o) == o - 48 * HOUR
    assert tl48.target_end(o, 49) == o + HOUR and tl48.target_end(o, 72) == o + 24 * HOUR
    st = FeatureStore(FeatureBuilder(p, "America/Chicago"), synth, tl48.origin_registry(synth.notna()), variants=("ctx504",))
    led, _ = run_backtest(lambda: WeeklySeasonal(), st, [o], stage="t", log=lambda m: None)
    assert led["step"].max() == 72 and len(led) == 72
    sc = led[led.step >= 49]
    assert np.allclose(sc["point"], synth.reindex(pd.DatetimeIndex(sc["target_end_utc"]) - 168 * HOUR))


def test_quantile_crossing_repair():
    raw = np.array([[1.0, 2.0, 3.0, 4.0, 5.0], [1.0, 3.0, 2.0, 4.0, 5.0], [np.nan, 1, 2, 3, 4]])
    rep, crossed = repair_crossing(raw[:2])
    assert crossed.tolist() == [False, True]
    assert (np.diff(rep, axis=1) >= 0).all() and sorted(raw[1]) == rep[1].tolist()


def test_mlflow_artifact_recovery_roundtrip(tmp_path):
    """Log a fitted LightGBM model + forecast artifact to a temp SQLite store, recover both by run ID,
    and recompute predictions and score. Runs in a subprocess (LightGBM and torch must not share a process)."""
    code = textwrap.dedent(f"""
        import os, hashlib, numpy as np, pandas as pd
        os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
        import lightgbm as lgb, mlflow
        mlflow.set_tracking_uri("sqlite:///{tmp_path}/m.db")
        exp = mlflow.create_experiment("t", artifact_location="{(tmp_path / 'art').as_uri()}")
        rng = np.random.default_rng(0); X = rng.normal(size=(500, 4)); y = X[:, 0] * 3 + rng.normal(size=500)
        b = lgb.train({{"objective": "regression_l1", "verbose": -1, "num_threads": 1, "deterministic": True}}, lgb.Dataset(X, y), 30)
        pred = b.predict(X)
        pd.DataFrame({{"pred": pred, "y": y}}).to_parquet("{tmp_path}/f.parquet")
        with mlflow.start_run(experiment_id=exp) as r:
            mlflow.log_artifact("{tmp_path}/f.parquet", artifact_path="forecasts")
            mlflow.log_metric("mae", float(np.abs(pred - y).mean()))
            uri = mlflow.lightgbm.log_model(b, name="model").model_uri
        rid = r.info.run_id
        p = mlflow.artifacts.download_artifacts(run_id=rid, artifact_path="forecasts/f.parquet")
        assert hashlib.sha256(open(p, "rb").read()).hexdigest() == hashlib.sha256(open("{tmp_path}/f.parquet", "rb").read()).hexdigest()
        rec = pd.read_parquet(p)
        reloaded = mlflow.lightgbm.load_model(uri).predict(X)
        assert np.array_equal(reloaded, rec["pred"].to_numpy())
        logged = mlflow.get_run(rid).data.metrics["mae"]
        assert abs(np.abs(rec["pred"] - rec["y"]).mean() - logged) < 1e-9
        print("RECOVERY_OK")
    """)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300)
    assert "RECOVERY_OK" in r.stdout, r.stderr[-2000:]
