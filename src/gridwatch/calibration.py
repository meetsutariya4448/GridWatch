"""Past-only interval construction from stored prequential forecasts.

At origin o only paths from origins r with r + 24h <= o - 24h (fully matured) may enter, and every
residual comes from a stored forecast issued at r (never a fitted/in-sample residual).
No exchangeability-based coverage guarantee is claimed for this dependent, drifting series.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .metrics import interval_score, pinball, wis
from .timeline import Timeline

ALPHAS = {0.80: 0.20, 0.90: 0.10}


def order_stat(sorted_vals: np.ndarray, k: int) -> float:
    """k-th smallest (1-indexed)."""
    return float(sorted_vals[k - 1])


def residual_ranks(n: int, alpha: float) -> tuple[int, int]:
    return math.floor((n + 1) * alpha / 2), math.ceil((n + 1) * (1 - alpha / 2))


def adjust_rank(n: int, alpha: float) -> int:
    return math.ceil((n + 1) * (1 - alpha))


def wide(ledger: pd.DataFrame, col: str, steps) -> pd.DataFrame:
    """origin x scored-step matrix of a ledger column."""
    sub = ledger[ledger["step"].isin(steps)]
    return sub.pivot(index="origin_utc", columns="step", values=col).sort_index()


def actual_matrix(index, steps, series: pd.Series, tl: Timeline) -> pd.DataFrame:
    out = {}
    for k in steps:
        t = pd.DatetimeIndex(index) - tl.delay * pd.Timedelta(hours=1) + k * pd.Timedelta(hours=1)
        out[k] = series.reindex(t).to_numpy()
    return pd.DataFrame(out, index=index)


def window_origins(o, available: pd.DatetimeIndex, tl: Timeline, n: int) -> pd.DatetimeIndex:
    adm = available[tl.admissible_mask(available, o)]
    return adm[-n:]


def residual_intervals(point: pd.DataFrame, actual: pd.DataFrame, eval_origins, tl: Timeline, n: int,
                       min_support: int) -> dict:
    """Signed-residual (y - yhat) quantiles per step from the last n matured paths."""
    res = actual - point
    avail = res.dropna(how="any").index
    out = {lvl: {"lower": [], "upper": []} for lvl in ALPHAS}
    nwin, rows = [], []
    for o in eval_origins:
        win = window_origins(o, avail, tl, n)
        R = np.sort(res.loc[win].to_numpy(), axis=0)  # (m, steps)
        m = len(win)
        nwin.append(m)
        for lvl, a in ALPHAS.items():
            klo, khi = residual_ranks(m, a)
            if m < min_support or klo < 1 or khi > m:
                lo = hi = np.full(point.shape[1], np.nan)
            else:
                lo, hi = R[klo - 1], R[khi - 1]
            out[lvl]["lower"].append(point.loc[o].to_numpy() + lo)
            out[lvl]["upper"].append(point.loc[o].to_numpy() + hi)
        rows.append({"origin_utc": o, "window_first": win.min() if m else pd.NaT,
                     "window_last": win.max() if m else pd.NaT, "n": m})
    return {lvl: {k: np.array(v) for k, v in d.items()} for lvl, d in out.items()} | {"window": pd.DataFrame(rows)}


def adjusted_intervals(lower: dict, upper: dict, actual: pd.DataFrame, eval_origins, tl: Timeline, n: int,
                       min_support: int) -> dict:
    """Widen native intervals by the past-only nonconformity quantile E=max(l-y, y-u, 0) per step.

    lower/upper: {level: origin x step DataFrame} of the raw intervals for ALL stored origins."""
    out, rows = {}, []
    for lvl, a in ALPHAS.items():
        E = np.maximum(np.maximum(lower[lvl] - actual, actual - upper[lvl]), 0.0)
        avail = E.dropna(how="any").index
        lo_list, hi_list = [], []
        for o in eval_origins:
            win = window_origins(o, avail, tl, n)
            m = len(win)
            r = adjust_rank(m, a)
            if m < min_support or r > m:
                q = np.full(E.shape[1], np.nan)
            else:
                q = np.sort(E.loc[win].to_numpy(), axis=0)[r - 1]
            lo_list.append(lower[lvl].loc[o].to_numpy() - q)
            hi_list.append(upper[lvl].loc[o].to_numpy() + q)
            if lvl == 0.80:
                rows.append({"origin_utc": o, "n": m})
        out[lvl] = {"lower": np.array(lo_list), "upper": np.array(hi_list)}
    out["window"] = pd.DataFrame(rows)
    return out


def score_intervals(model: str, variant: str, eval_origins, steps, median: np.ndarray, iv: dict,
                    actual: np.ndarray, tl: Timeline) -> pd.DataFrame:
    """Long table (origin, step) of interval outputs and scores."""
    n_o, n_s = median.shape
    o_idx = np.repeat(pd.DatetimeIndex(eval_origins), n_s)
    s_idx = np.tile(np.asarray(steps), n_o)
    df = pd.DataFrame({"model": model, "variant": variant, "origin_utc": o_idx, "step": s_idx,
                       "actual": actual.ravel(), "median": median.ravel()})
    df["target_end_utc"] = df["origin_utc"] - tl.delay * pd.Timedelta(hours=1) + df["step"] * pd.Timedelta(hours=1)
    for lvl, a in ALPHAS.items():
        tag = int(lvl * 100)
        l, u = iv[lvl]["lower"].ravel(), iv[lvl]["upper"].ravel()
        df[f"l{tag}"], df[f"u{tag}"] = l, u
        sup = np.isfinite(l) & np.isfinite(u)
        df[f"supported{tag}"] = sup
        y = df["actual"].to_numpy()
        df[f"cover{tag}"] = np.where(sup, (y >= l) & (y <= u), np.nan)
        df[f"below{tag}"] = np.where(sup, y < l, np.nan)
        df[f"above{tag}"] = np.where(sup, y > u, np.nan)
        df[f"width{tag}"] = np.where(sup, u - l, np.nan)
        df[f"is{tag}"] = np.where(sup, interval_score(l, u, y, a), np.nan)
        df[f"crossed{tag}"] = sup & (l > u)
    both = df["supported80"] & df["supported90"]
    y = df["actual"].to_numpy()
    w = wis(y, df["median"].to_numpy(), {0.2: (df["l80"], df["u80"]), 0.1: (df["l90"], df["u90"])})
    df["wis"] = np.where(both, w, np.nan)
    qmap = {0.05: "l90", 0.10: "l80", 0.50: "median", 0.90: "u80", 0.95: "u90"}
    pins = np.column_stack([pinball(y, df[c].to_numpy(), q) for q, c in qmap.items()])
    df["pinball_mean5"] = np.where(both, pins.mean(axis=1), np.nan)
    return df


def summarize(df: pd.DataFrame, by=None) -> pd.DataFrame:
    keys = ["model", "variant"] + (by or [])
    g = df.groupby(keys, observed=True)
    out = g.agg(targets=("actual", "size"), origins=("origin_utc", "nunique"),
                supported80=("supported80", "mean"), supported90=("supported90", "mean"),
                coverage80=("cover80", "mean"), coverage90=("cover90", "mean"),
                below80=("below80", "mean"), above80=("above80", "mean"),
                below90=("below90", "mean"), above90=("above90", "mean"),
                mean_width80=("width80", "mean"), median_width80=("width80", "median"),
                mean_width90=("width90", "mean"), median_width90=("width90", "median"),
                interval_score80=("is80", "mean"), interval_score90=("is90", "mean"),
                wis=("wis", "mean"), pinball_mean5=("pinball_mean5", "mean"),
                crossed80=("crossed80", "sum"), crossed90=("crossed90", "sum")).reset_index()
    return out


def lock_choice(summary: pd.DataFrame, tol: float = 0.05) -> str:
    """Lowest WIS among variants with 80% and 90% coverage within tol of nominal; else smallest
    maximum absolute coverage error."""
    s = summary.copy()
    s["err80"] = (s["coverage80"] - 0.80).abs()
    s["err90"] = (s["coverage90"] - 0.90).abs()
    ok = s[(s["err80"] <= tol) & (s["err90"] <= tol) & s["wis"].notna()]
    if len(ok):
        return ok.sort_values("wis").iloc[0]["variant"]
    s["maxerr"] = s[["err80", "err90"]].max(axis=1)
    return s.sort_values(["maxerr", "wis"]).iloc[0]["variant"]


def repair_crossing(raw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Frozen monotone rearrangement: sort quantiles per row; returns (repaired, crossed_row_mask)."""
    raw = np.asarray(raw, float)
    crossed = (np.diff(raw, axis=1) < 0).any(axis=1)
    return np.sort(raw, axis=1), crossed
