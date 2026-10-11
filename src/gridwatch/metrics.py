"""Point, quantile and interval scoring. Error convention: e = forecast - actual."""
from __future__ import annotations

import numpy as np
import pandas as pd


def pinball(y, q, tau):
    d = np.asarray(y, float) - np.asarray(q, float)
    return np.maximum(tau * d, (tau - 1) * d)


def interval_score(lower, upper, y, alpha):
    l, u, y = (np.asarray(a, float) for a in (lower, upper, y))
    return (u - l) + (2 / alpha) * (l - y) * (y < l) + (2 / alpha) * (y - u) * (y > u)


def wis(y, median, intervals: dict):
    """Weighted interval score: (1/(K+1/2)) * (0.5*|y-m| + sum_k alpha_k/2 * IS_alpha_k).

    intervals: {alpha: (lower, upper)}; K = len(intervals). Not the exact CRPS."""
    y = np.asarray(y, float)
    total = 0.5 * np.abs(y - np.asarray(median, float))
    for alpha, (l, u) in intervals.items():
        total = total + (alpha / 2) * interval_score(l, u, y, alpha)
    return total / (len(intervals) + 0.5)


def daily_point_scores(df: pd.DataFrame, pred_col: str = "point", actual_col: str = "actual") -> pd.DataFrame:
    """Per-origin complete-path scores. df: rows (origin_utc, step) restricted to scored steps."""
    e = df[pred_col] - df[actual_col]
    g = df.assign(_e=e, _ae=e.abs(), _se=e ** 2, _aa=df[actual_col].abs()).groupby("origin_utc", sort=True)
    out = pd.DataFrame({
        "n": g.size(),
        "mae": g["_ae"].mean(),
        "sse": g["_se"].sum(),
        "abs_err_sum": g["_ae"].sum(),
        "abs_actual_sum": g["_aa"].sum(),
        "bias": g["_e"].mean(),
        "peak_error": g[pred_col].max() - g[actual_col].max(),
        "n_nonfinite_pred": g[pred_col].apply(lambda s: int((~np.isfinite(s)).sum())),
    })
    return out.reset_index()


def aggregate_point(daily: pd.DataFrame, mase_scale: float | None = None) -> dict:
    """Origin-equal-weight MAE (primary) and pooled secondary metrics over identical targets."""
    n = daily["n"].sum()
    mae = float(daily["mae"].mean())
    wape_den = daily["abs_actual_sum"].sum()
    return {
        "origins": int(len(daily)),
        "targets": int(n),
        "mae": mae,
        "rmse": float(np.sqrt(daily["sse"].sum() / n)),
        "wape": float(daily["abs_err_sum"].sum() / wape_den) if wape_den > 0 else float("nan"),
        "mase": float(mae / mase_scale) if mase_scale and mase_scale > 0 else float("nan"),
        "bias": float(daily["bias"].mean()),
        "peak_error_mean": float(daily["peak_error"].mean()),
        "peak_abs_error_mean": float(daily["peak_error"].abs().mean()),
    }


def mase_scale(series: pd.Series, start_end_excl: str, end_incl: str, season: int = 168) -> dict:
    """Mean |y[t] - y[t-168h]| over valid pairs with t in (start, end] hour ends."""
    s = series
    lagged = s.shift(season, freq="h").reindex(s.index)
    d = (s - lagged).abs()
    sel = d[(d.index > pd.Timestamp(start_end_excl, tz="UTC")) & (d.index <= pd.Timestamp(end_incl, tz="UTC"))]
    valid = sel.dropna()
    return {"scale": float(valid.mean()), "pairs": int(len(valid)), "invalid_pairs": int(sel.isna().sum())}
