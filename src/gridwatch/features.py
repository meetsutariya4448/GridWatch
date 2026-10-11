"""Past-only feature construction.

Feature functions receive only the context window W (shape n_origins x 504) ending at the anchor
c (W[:, -1] = y[c]). Nothing after c is ever passed in, so future-value invariance is structural;
helpers additionally raise if a requested source time would fall after the anchor or outside W.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .calendar_features import interval_calendar
from .timeline import HOUR, Timeline

CALENDAR_COLS = ["local_start_hour", "local_weekday", "local_month", "doy_sin", "doy_cos",
                 "weekend", "holiday", "utc_offset_hours"]


class AvailabilityError(ValueError):
    """Raised when a feature would use demand after the available anchor."""


def window_value(W: np.ndarray, steps_back: int) -> np.ndarray:
    """y[c - steps_back]; steps_back must be >= 0 and inside the window."""
    if steps_back < 0:
        raise AvailabilityError(f"value {-steps_back}h after anchor is unavailable")
    if steps_back >= W.shape[1]:
        raise AvailabilityError(f"lag {steps_back} outside {W.shape[1]}-slot context")
    return W[:, W.shape[1] - 1 - steps_back]


def seasonal_value(W: np.ndarray, step: int, lag_from_target: int) -> np.ndarray:
    """y[target - lag] for target = c + step. Raises if target - lag > c."""
    return window_value(W, lag_from_target - step)


def daily_pattern_value(W: np.ndarray, step: int) -> np.ndarray:
    """Latest available value at the same UTC hour of day as target c+step (recursive daily naive)."""
    lag = 24 * int(np.ceil(step / 24))
    return seasonal_value(W, step, lag)


def window_slice(W: np.ndarray, length: int, end_steps_back: int = 0) -> np.ndarray:
    """Trailing window of `length` values ending `end_steps_back` hours before the anchor."""
    if end_steps_back < 0:
        raise AvailabilityError("window extends beyond the anchor (centered/forward window)")
    end = W.shape[1] - end_steps_back
    if length > end:
        raise AvailabilityError("window longer than available context")
    return W[:, end - length:end]


def context_windows(values: np.ndarray, anchor_pos: np.ndarray, length: int) -> np.ndarray:
    """Copy of y[a-length+1 .. a] for each anchor position a (positions into `values`)."""
    idx = anchor_pos[:, None] + np.arange(-length + 1, 1)[None, :]
    if idx.min() < 0:
        raise AvailabilityError("context starts before the acquired grid")
    return values[idx].copy()


VARIANTS = {
    "ctx504": {"context": 504, "lags": [0, 1, 2, 24, 48, 168, 336], "rolls": [24, 168, 504],
               "changes": [1, 24, 168], "seasonal": {"daily": None, "weekly": 168, "biweekly": 336}},
    "ctx168": {"context": 168, "lags": [0, 1, 2, 24, 48], "rolls": [24, 168],
               "changes": [1, 24], "seasonal": {"daily": None, "weekly": 168}},
}


def origin_features(W: np.ndarray, variant: str) -> pd.DataFrame:
    """Per-origin demand features from the context window only (de-levelled by 168 h mean)."""
    v = VARIANTS[variant]
    W = window_slice(W, v["context"])  # restrict to the variant's context length
    level = window_slice(W, 168).mean(axis=1)
    f = {"level": level}
    for lag in v["lags"]:
        f[f"lag_{lag}"] = window_value(W, lag) - level
    for r in v["rolls"]:
        s = window_slice(W, r)
        f[f"roll{r}_mean"] = s.mean(axis=1) - level
        f[f"roll{r}_std"] = s.std(axis=1)
        f[f"roll{r}_min"] = s.min(axis=1) - level
        f[f"roll{r}_max"] = s.max(axis=1) - level
    for ch in v["changes"]:
        f[f"chg_{ch}"] = window_value(W, 0) - window_value(W, ch)
    return pd.DataFrame(f)


def step_features(W: np.ndarray, step: int, variant: str, level: np.ndarray) -> dict:
    v = VARIANTS[variant]
    W = window_slice(W, v["context"])
    out = {}
    for name, lag in v["seasonal"].items():
        val = daily_pattern_value(W, step) if name == "daily" else seasonal_value(W, step, lag)
        out[f"seas_{name}"] = val - level
    return out


class FeatureBuilder:
    def __init__(self, proto: dict, tz: str):
        self.tl = Timeline(proto)
        self.tz = tz
        hc = proto["region"]["holiday_calendar"]
        grid = self.tl.grid()
        self.calendar = interval_calendar(grid, tz, hc["country"], hc["subdiv"]).set_index("hour_end_utc")

    def build(self, series: pd.Series, origins, steps=None, variant: str = "ctx504",
              calendar: bool = True) -> pd.DataFrame:
        """Rows (origin, step) with features + lineage. `series` indexed by the full hour-end grid;
        invalid values NaN. Only y[.. anchor] enters any feature (asserted via lineage)."""
        steps = list(range(1, self.tl.horizon + 1)) if steps is None else list(steps)
        grid = self.tl.grid()
        values = series.reindex(grid).to_numpy(dtype=float)
        origins = pd.DatetimeIndex(origins)
        anchors = origins - self.tl.delay * HOUR
        anchor_pos = grid.get_indexer(anchors)
        if (anchor_pos < 0).any():
            raise AvailabilityError("anchor outside grid")
        W = context_windows(values, anchor_pos, self.tl.context)
        of = origin_features(W, variant)
        frames = []
        for k in steps:
            df = of.copy()
            for key, val in step_features(W, k, variant, of["level"].to_numpy()).items():
                df[key] = val
            df.insert(0, "step", k)
            df.insert(0, "origin_utc", origins)
            df["lead"] = k
            df["anchor_utc"] = anchors
            df["target_end_utc"] = anchors + k * HOUR
            df["max_source_time_utc"] = anchors  # all windows end at the anchor by construction
            df["available_at_utc"] = anchors + self.tl.delay * HOUR
            frames.append(df)
        out = pd.concat(frames, ignore_index=True)
        if calendar:
            cal = self.calendar.reindex(pd.DatetimeIndex(out["target_end_utc"]))
            for col in CALENDAR_COLS:
                out[col] = cal[col].to_numpy()
        assert (out["max_source_time_utc"] <= out["anchor_utc"]).all()
        assert (out["available_at_utc"] <= out["origin_utc"]).all()
        return out.sort_values(["origin_utc", "step"], kind="stable").reset_index(drop=True)

    def labels(self, series: pd.Series, origins, steps=None) -> pd.DataFrame:
        steps = list(range(1, self.tl.horizon + 1)) if steps is None else list(steps)
        origins = pd.DatetimeIndex(origins)
        rows = []
        for k in steps:
            t = origins - self.tl.delay * HOUR + k * HOUR
            rows.append(pd.DataFrame({"origin_utc": origins, "step": k, "target_end_utc": t,
                                      "actual": series.reindex(t).to_numpy(dtype=float)}))
        return pd.concat(rows, ignore_index=True).sort_values(["origin_utc", "step"]).reset_index(drop=True)


def feature_columns(variant: str, calendar: bool) -> list[str]:
    v = VARIANTS[variant]
    cols = ["level"] + [f"lag_{l}" for l in v["lags"]]
    for r in v["rolls"]:
        cols += [f"roll{r}_mean", f"roll{r}_std", f"roll{r}_min", f"roll{r}_max"]
    cols += [f"chg_{c}" for c in v["changes"]] + [f"seas_{n}" for n in v["seasonal"]] + ["lead"]
    if calendar:
        cols += CALENDAR_COLS
    return cols
