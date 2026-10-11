"""Prequential rolling-origin backtest with monthly refits on matured paths.

The ledger is append-only: each forecast row records the origin, anchor, step, target end, the fit
cutoff and refit origin of the parameters used, and is never replaced after outcomes are known.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable

import numpy as np
import pandas as pd
import psutil

from .timeline import HOUR, Timeline


class FeatureStore:
    """All feature rows (origin x step 1..48) plus labels, computed once from the frozen snapshot."""

    def __init__(self, fb, series: pd.Series, registry: pd.DataFrame, variants=("ctx504", "ctx168")):
        self.tl: Timeline = fb.tl
        self.series = series
        self.registry = registry.set_index("origin_utc")
        origins = registry.loc[registry["eligible"], "origin_utc"]
        labels = fb.labels(series, origins)
        self.frames = {}
        for v in variants:
            f = fb.build(series, origins, variant=v)
            f = f.merge(labels[["origin_utc", "step", "actual"]], on=["origin_utc", "step"], how="left",
                        validate="one_to_one")
            self.frames[v] = f.set_index(["origin_utc", "step"], drop=False)
        self.calendar = fb.calendar

    def rows(self, variant: str, origins) -> pd.DataFrame:
        f = self.frames[variant]
        return f[f["origin_utc"].isin(pd.DatetimeIndex(origins))]


def monthly_refit_origins(eval_origins: pd.DatetimeIndex) -> dict:
    """Map each eval origin to the refit origin = first calendar day of its month (UTC)."""
    eval_origins = pd.DatetimeIndex(eval_origins)
    first = eval_origins.tz_localize(None).to_period("M").to_timestamp().tz_localize("UTC")
    return dict(zip(eval_origins, first))


def admissible_training_origins(store: FeatureStore, refit_origin, start="2022-01-01") -> pd.DatetimeIndex:
    reg = store.registry
    r = reg.index[(reg["eligible"]) & (reg.index >= pd.Timestamp(start, tz="UTC"))]
    return r[store.tl.admissible_mask(r, refit_origin)]


def run_backtest(factory: Callable, store: FeatureStore, eval_origins, variant: str = "ctx504",
                 stage: str = "", log=print) -> tuple[pd.DataFrame, list[dict]]:
    tl = store.tl
    eval_origins = pd.DatetimeIndex(eval_origins)
    mapping = monthly_refit_origins(eval_origins)
    proc = psutil.Process()
    peak_rss = proc.memory_info().rss
    ledgers, fitlog = [], []
    for refit_origin in sorted(set(mapping.values())):
        month_origins = pd.DatetimeIndex([o for o, r in mapping.items() if r == refit_origin])
        model = factory()
        cutoff = tl.anchor(refit_origin)  # latest information at the refit origin
        rec = {"stage": stage, "config_id": model.config_id, "refit_origin_utc": str(refit_origin),
               "fit_cutoff_utc": str(cutoff), "failure": None}
        t0 = time.perf_counter()
        if model.trainable:
            if getattr(model, "uses_series", False):
                info = model.fit(None, None, {"cutoff": cutoff, "series": store.series[store.series.index <= cutoff]})
                rec["max_label_time_utc"] = info.get("window_end")
            else:
                tr_origins = admissible_training_origins(store, refit_origin)
                Xtr = store.rows(variant, tr_origins)
                Xtr = Xtr[Xtr["actual"].notna()]
                # maturity assertion: every label used is <= the anchor of the refit origin
                assert Xtr["target_end_utc"].max() <= cutoff, "immature label in training rows"
                y = (Xtr["actual"] - Xtr["level"]).to_numpy()
                info = model.fit(Xtr, y, {"cutoff": cutoff})
                rec.update({"train_origins": int(len(tr_origins)), "train_rows": int(len(Xtr)),
                            "first_train_origin_utc": str(tr_origins.min()), "last_train_origin_utc": str(tr_origins.max()),
                            "max_label_time_utc": str(Xtr["target_end_utc"].max())})
            rec.update({k: v for k, v in info.items() if k != "failure"})
            rec["failure"] = info.get("failure")
        rec["fit_seconds_total"] = time.perf_counter() - t0
        Xev = store.rows(variant, month_origins)
        t1 = time.perf_counter()
        pred = model.predict(Xev)
        rec["predict_seconds"] = time.perf_counter() - t1
        rec["n_pred_rows"] = int(len(Xev))
        rec["n_nonfinite"] = int((~np.isfinite(pred)).sum())
        assert (pd.Timestamp(rec["fit_cutoff_utc"]) <= Xev["anchor_utc"]).all()
        led = pd.DataFrame({
            "model": model.family, "config_id": model.config_id,
            "origin_utc": Xev["origin_utc"].to_numpy(), "anchor_utc": Xev["anchor_utc"].to_numpy(),
            "step": Xev["step"].to_numpy(), "target_end_utc": Xev["target_end_utc"].to_numpy(),
            "point": pred, "fit_cutoff_utc": cutoff, "refit_origin_utc": refit_origin,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        })
        ledgers.append(led)
        peak_rss = max(peak_rss, proc.memory_info().rss)
        rec["model_obj"] = model
        fitlog.append(rec)
        log(f"  {stage} {model.config_id} refit {refit_origin.date()} rows={rec.get('train_rows', '-')} "
            f"fit={rec['fit_seconds_total']:.1f}s fail={rec['failure']}")
    ledger = pd.concat(ledgers, ignore_index=True).sort_values(["origin_utc", "step"]).reset_index(drop=True)
    for r in fitlog:
        r["peak_rss_bytes"] = peak_rss
    return ledger, fitlog


def score_ledger(ledger: pd.DataFrame, series: pd.Series, tl: Timeline, steps=None) -> pd.DataFrame:
    """Join scored steps with actuals (labels only used here, after forecasting)."""
    s0, s1 = (tl.s0, tl.s1) if steps is None else steps
    sc = ledger[(ledger["step"] >= s0) & (ledger["step"] <= s1)].copy()
    sc["actual"] = series.reindex(pd.DatetimeIndex(sc["target_end_utc"])).to_numpy()
    return sc
