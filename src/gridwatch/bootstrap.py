"""Paired moving-block bootstrap over daily origins.

Blocks are contiguous calendar-day runs of eligible origins and never bridge a missing date. The
same sampled blocks are applied to every model, so contrasts are paired. This approximates
uncertainty under dependence; it does not establish stationarity or exact coverage.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def contiguous_runs(origins: pd.DatetimeIndex) -> list[np.ndarray]:
    """Positions of runs of consecutive calendar days."""
    o = pd.DatetimeIndex(origins)
    if len(o) == 0:
        return []
    days = ((o - o[0]) / pd.Timedelta(days=1)).to_numpy()  # resolution-independent (ns/us)
    gaps = np.where(np.diff(days) != 1.0)[0]
    bounds = np.concatenate([[0], gaps + 1, [len(o)]])
    return [np.arange(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


def block_start_pool(runs: list[np.ndarray], L: int) -> np.ndarray:
    starts = [r[: len(r) - L + 1] for r in runs if len(r) >= L]
    return np.concatenate(starts) if starts else np.array([], dtype=int)


def draw_indices(origins: pd.DatetimeIndex, L: int, B: int, seed: int) -> np.ndarray | None:
    """B x N matrix of resampled origin positions (moving blocks of length L). None if unsupported."""
    origins = pd.DatetimeIndex(origins).sort_values()
    N = len(origins)
    pool = block_start_pool(contiguous_runs(origins), L)
    if len(pool) == 0:
        return None
    rng = np.random.default_rng(seed)
    nb = math.ceil(N / L)
    starts = rng.choice(pool, size=(B, nb), replace=True)
    idx = (starts[:, :, None] + np.arange(L)[None, None, :]).reshape(B, nb * L)[:, :N]
    return idx


def paired_contrast(loss_a: np.ndarray, loss_b: np.ndarray, idx: np.ndarray, level: float) -> dict:
    """Mean(A) - mean(B) and relative change mean(A)/mean(B) - 1 with percentile intervals."""
    lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
    a, b = np.asarray(loss_a, float), np.asarray(loss_b, float)
    ma, mb = a[idx].mean(axis=1), b[idx].mean(axis=1)
    diff, rel = ma - mb, ma / mb - 1
    half = len(diff) // 2

    def ci(x):
        return float(np.quantile(x, lo_q)), float(np.quantile(x, hi_q))

    d_lo, d_hi = ci(diff)
    h1, h2 = ci(diff[:half]), ci(diff[half:])
    return {"estimate_diff": float(a.mean() - b.mean()), "estimate_rel": float(a.mean() / b.mean() - 1),
            "ci_diff_low": d_lo, "ci_diff_high": d_hi, "ci_rel_low": ci(rel)[0], "ci_rel_high": ci(rel)[1],
            "boot_se_diff": float(diff.std(ddof=1)), "replicates": int(len(diff)),
            "mc_endpoint_shift_low": abs(h1[0] - h2[0]), "mc_endpoint_shift_high": abs(h1[1] - h2[1])}


def practical_call(rel_low: float, rel_high: float, threshold: float) -> str:
    """Classify a relative-MAE contrast (negative favours the first model) against a practical threshold."""
    if rel_high < -threshold:
        return f"improvement > {threshold:.0%} supported"
    if rel_low > threshold:
        return f"deterioration > {threshold:.0%} supported"
    if rel_high < 0:
        return "improvement supported, size vs threshold inconclusive"
    if rel_low > 0:
        return "deterioration supported, size vs threshold inconclusive"
    return "inconclusive (interval spans zero)"
