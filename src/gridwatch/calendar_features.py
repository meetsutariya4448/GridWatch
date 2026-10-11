"""Known calendar features derived from the interval START of each UTC hour-end key."""
from __future__ import annotations

import holidays
import numpy as np
import pandas as pd


def interval_calendar(hour_end_utc: pd.DatetimeIndex | pd.Series, tz: str,
                      holiday_country: str = "US", subdiv: str | None = None) -> pd.DataFrame:
    """Local calendar for the interval (end-1h, end]. The interval ending 00:00 UTC belongs to the
    preceding civil hour. Repeated fall-back local hours remain distinct (fold retained)."""
    end = pd.DatetimeIndex(hour_end_utc)
    if end.tz is None:
        raise ValueError("hour_end_utc must be timezone-aware UTC")
    start_utc = end - pd.Timedelta(hours=1)
    loc = start_utc.tz_convert(tz)
    offset_h = np.array([t.utcoffset().total_seconds() / 3600 for t in loc])
    local_date = loc.tz_localize(None).normalize()
    years = sorted(set(local_date.year))
    hol = holidays.country_holidays(holiday_country, subdiv=subdiv, years=years, observed=True)
    is_hol = np.array([d.date() in hol for d in local_date])
    doy = loc.dayofyear.to_numpy()
    ndays = np.where(loc.is_leap_year, 366, 365)
    # fold: second occurrence of a repeated local wall-clock hour
    wall = loc.tz_localize(None)
    s = pd.Series(np.arange(len(wall)), index=wall)
    fold = s.groupby(level=0).cumcount().to_numpy()
    return pd.DataFrame({
        "hour_end_utc": end,
        "hour_start_utc": start_utc,
        "local_start": loc,
        "local_start_hour": loc.hour.to_numpy(),
        "local_weekday": loc.dayofweek.to_numpy(),
        "local_month": loc.month.to_numpy(),
        "local_date": local_date,
        "doy_sin": np.sin(2 * np.pi * (doy - 1) / ndays),
        "doy_cos": np.cos(2 * np.pi * (doy - 1) / ndays),
        "weekend": (loc.dayofweek >= 5).astype(int),
        "holiday": is_hol.astype(int),
        "utc_offset_hours": offset_h,
        "fold": fold,
        "season": pd.Series(loc.month).map({12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
                                            6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}).to_numpy(),
    })
