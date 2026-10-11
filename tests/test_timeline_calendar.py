import numpy as np
import pandas as pd
import pytest

from gridwatch.calendar_features import interval_calendar
from gridwatch.timeline import HOUR

U = lambda s: pd.Timestamp(s, tz="UTC")


def test_bridge_alignment(tl):
    o = U("2026-01-01")
    assert tl.anchor(o) == U("2025-12-31")
    assert tl.target_end(o, 1) == U("2025-12-31 01:00")
    assert tl.target_end(o, 24) == U("2026-01-01 00:00") == o  # end of bridge
    assert tl.target_end(o, 25) == o + HOUR                     # first scored = o+1h
    assert tl.target_end(o, 48) == o + 24 * HOUR                # last scored = o+24h
    assert list(tl.scored_steps()) == list(range(25, 49))
    with pytest.raises(ValueError):
        tl.target_end(o, 49)


def test_label_maturity_boundaries(tl):
    o = U("2026-01-01")
    assert tl.admissible(U("2025-12-30"), o)
    assert not tl.admissible(U("2025-12-31"), o)       # its path ends 2026-01-01 00:00 > c
    assert tl.admissible(U("2024-12-30"), U("2025-01-01"))
    assert not tl.admissible(U("2024-12-31"), U("2025-01-01"))
    r = pd.date_range("2025-12-25", "2026-01-01", freq="D", tz="UTC")
    assert tl.admissible_mask(r, o).tolist() == [True] * 6 + [False] * 2


def test_registry_single_invalid_hour_excludes_contexts(tl):
    valid = pd.Series(True, index=tl.grid())
    bad = U("2024-06-27 05:00")
    valid[bad] = False
    reg = tl.origin_registry(valid).set_index("origin_utc")
    # targets o+1..o+24 contain `bad` for o = 2024-06-27 00:00; contexts c-503..c contain it for later origins
    assert reg.loc[U("2024-06-27"), "exclusion_reason"] == "incomplete_targets"
    affected = reg[~reg["eligible"]]
    ctx = affected[affected["exclusion_reason"] == "incomplete_context"].index
    for o in ctx:
        c = tl.anchor(o)
        assert c - 503 * HOUR <= bad <= c
    assert reg.loc[U("2024-06-26"), "eligible"] and reg.loc[U("2024-07-20"), "eligible"]
    assert len(reg) == 1734


def test_calendar_dst_and_midnight(tl):
    # America/Chicago spring-forward 2024-03-10: local 02:00 does not exist
    ends = pd.date_range(U("2024-03-10 06:00"), U("2024-03-10 10:00"), freq="h")
    cal = interval_calendar(ends, "America/Chicago")
    assert cal["local_start_hour"].tolist() == [23, 0, 1, 3, 4]
    assert cal["utc_offset_hours"].tolist() == [-6, -6, -6, -5, -5]
    # fall-back 2024-11-03: local 01:00 occurs twice; both kept, distinguished by fold/offset
    ends = pd.date_range(U("2024-11-03 06:00"), U("2024-11-03 09:00"), freq="h")
    cal = interval_calendar(ends, "America/Chicago")
    assert cal["local_start_hour"].tolist() == [0, 1, 1, 2]
    assert cal["fold"].tolist() == [0, 0, 1, 0]
    assert cal["utc_offset_hours"].tolist() == [-5, -5, -6, -6]
    # interval ending 00:00 UTC starts 23:00 UTC previous day
    cal = interval_calendar(pd.DatetimeIndex([U("2024-03-01 00:00")]), "UTC")
    assert cal["local_start_hour"].iloc[0] == 23 and cal["local_date"].iloc[0] == pd.Timestamp("2024-02-29")
    # a UTC origin always has exactly 24 scored targets even on 23/25-hour local days
    for o in [U("2024-03-10"), U("2024-11-03")]:
        t = [tl.target_end(o, k) for k in tl.scored_steps()]
        assert len(t) == 24 and len(set(t)) == 24 and np.all(np.diff(t) == HOUR)


def test_holidays_observed(tl):
    cal = interval_calendar(pd.DatetimeIndex([U("2021-12-24 18:00"), U("2022-07-04 18:00"), U("2022-07-05 18:00")]),
                            "America/Chicago")
    assert cal["holiday"].tolist() == [1, 1, 0]  # Christmas 2021 observed on Friday Dec 24
