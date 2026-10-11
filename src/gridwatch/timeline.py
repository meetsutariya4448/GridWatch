"""Origin registry, information-availability contract, splits and label maturity.

All timestamps are UTC hour-END keys. Origin o (00:00 UTC), anchor c = o - delay, context
c-(context-1)h .. c, output steps 1..H after c, scored steps s0..s1.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HOUR = pd.Timedelta(hours=1)


def utc(ts) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


class Timeline:
    def __init__(self, proto: dict):
        tl = proto["timeline"]
        self.delay = int(tl["delay_hours"])
        self.context = int(tl["context_hours"])
        self.horizon = int(tl["horizon_steps"])
        self.s0, self.s1 = (int(x) for x in tl["scored_steps"])
        self.splits = {k: (utc(v[0]), utc(v[1])) for k, v in proto["splits"].items()
                       if isinstance(v, list)}
        src = proto["source"]
        self.grid_start = utc(src["first_hour_end_utc"])
        self.grid_end = utc(src["last_hour_end_utc"])
        assert self.s1 - self.s0 + 1 == 24 and self.s0 == self.delay + 1, "scored window must be next 24h after origin"

    # --- core mapping ----------------------------------------------------
    def anchor(self, origin) -> pd.Timestamp:
        return utc(origin) - self.delay * HOUR

    def target_end(self, origin, step: int) -> pd.Timestamp:
        if not 1 <= step <= self.horizon:
            raise ValueError("step outside model horizon")
        return self.anchor(origin) + step * HOUR

    def scored_steps(self) -> np.ndarray:
        return np.arange(self.s0, self.s1 + 1)

    def grid(self) -> pd.DatetimeIndex:
        return pd.date_range(self.grid_start, self.grid_end, freq="h", name="hour_end_utc")

    def split_of(self, origin) -> str | None:
        d = utc(origin).normalize()
        for name, (a, b) in self.splits.items():
            if a <= d <= b:
                return name
        return None

    # --- maturity ----------------------------------------------------------
    def path_last_label(self, origin) -> pd.Timestamp:
        """Last label of a complete *scored* path from origin r (= r + 24h)."""
        return utc(origin) + (self.s1 - self.delay) * HOUR

    def admissible(self, r, o) -> bool:
        """A complete path from origin r may be used at origin o iff r+24h <= o-24h."""
        return self.path_last_label(r) <= self.anchor(o)

    def admissible_mask(self, origins: pd.Series | pd.DatetimeIndex, o) -> np.ndarray:
        r = pd.DatetimeIndex(origins)
        return np.asarray(r + (self.s1 - self.delay) * HOUR <= self.anchor(o))

    # --- registry ----------------------------------------------------------
    def origin_registry(self, valid: pd.Series) -> pd.DataFrame:
        """valid: boolean Series indexed by full hour-end grid (True = valid demand value)."""
        first = min(a for a, _ in self.splits.values())
        last = max(b for _, b in self.splits.values())
        origins = pd.date_range(first, last, freq="D")
        v = valid.reindex(self.grid(), fill_value=False).to_numpy()
        pos = {t: i for i, t in enumerate(self.grid())}
        cs = np.concatenate([[0], np.cumsum(v.astype(int))])
        rows = []
        for o in origins:
            c = self.anchor(o)
            ci = pos.get(c)
            ctx_start = c - (self.context - 1) * HOUR
            t0, t1 = c + self.s0 * HOUR, c + self.s1 * HOUR
            si, ei = pos.get(ctx_start), pos.get(t1)
            if ci is None or si is None or ei is None:
                ctx_valid = tgt_valid = bridge_valid = None
            else:
                ctx_valid = int(cs[ci + 1] - cs[si])
                tgt_valid = int(cs[ei + 1] - cs[ci + self.s0])
                bridge_valid = int(cs[ci + self.s0] - cs[ci + 1])
            reasons = []
            if ctx_valid is None:
                reasons.append("outside_grid")
            else:
                if ctx_valid < self.context:
                    reasons.append("incomplete_context")
                if tgt_valid < (self.s1 - self.s0 + 1):
                    reasons.append("incomplete_targets")
            rows.append({
                "origin_utc": o, "anchor_utc": c, "context_start_utc": ctx_start,
                "first_target_end_utc": t0, "last_target_end_utc": t1,
                "split": self.split_of(o), "context_valid_slots": ctx_valid,
                "target_valid_slots": tgt_valid, "bridge_valid_slots": bridge_valid,
                "eligible": not reasons, "exclusion_reason": ";".join(reasons) or None,
            })
        return pd.DataFrame(rows)
