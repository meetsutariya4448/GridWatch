import numpy as np
import pandas as pd

from gridwatch import calibration as C

U = lambda s: pd.Timestamp(s, tz="UTC")
STEPS = list(range(25, 49))


def _frames(origins, rng, scale=1.0):
    point = pd.DataFrame(rng.normal(50000, 10, (len(origins), 24)), index=origins, columns=STEPS)
    actual = point + rng.normal(0, 100 * scale, point.shape)
    return point, actual


def test_rank_rules():
    assert C.residual_ranks(90, 0.2) == (9, 82) and C.residual_ranks(90, 0.1) == (4, 87)
    assert C.adjust_rank(90, 0.1) == 82 and C.adjust_rank(90, 0.2) == 73
    assert C.adjust_rank(5, 0.1) == 6  # > n -> unsupported, never silently capped


def test_window_excludes_immature_and_first_test_day(tl):
    avail = pd.date_range("2025-09-01", "2025-12-31", freq="D", tz="UTC")
    w = C.window_origins(U("2026-01-01"), avail, tl, 90)
    assert w.max() == U("2025-12-30") and len(w) == 90       # Dec 31 path immature at Jan 1
    w = C.window_origins(U("2025-10-01"), avail, tl, 90)
    assert w.max() == U("2025-09-29") and len(w) == 29


def test_future_residual_cannot_change_interval(tl):
    rng = np.random.default_rng(0)
    origins = pd.date_range("2025-01-01", "2025-06-30", freq="D", tz="UTC")
    point, actual = _frames(origins, rng)
    o = [U("2025-05-01")]
    base = C.residual_intervals(point, actual, o, tl, 90, 30)
    late = actual.copy()
    late.loc[late.index >= U("2025-04-30")] += 1e6   # residuals from paths not yet mature at o
    after = C.residual_intervals(point, late, o, tl, 90, 30)
    for lvl in C.ALPHAS:
        assert np.allclose(base[lvl]["lower"], after[lvl]["lower"])
        assert np.allclose(base[lvl]["upper"], after[lvl]["upper"])
    # an admissible (mature) residual change does move the interval
    early = actual.copy()
    early.loc[U("2025-04-29")] += 1e6
    assert not np.allclose(C.residual_intervals(point, early, o, tl, 90, 30)[0.9]["upper"], base[0.9]["upper"])


def test_support_rule(tl):
    rng = np.random.default_rng(1)
    origins = pd.date_range("2025-01-01", "2025-02-15", freq="D", tz="UTC")
    point, actual = _frames(origins, rng)
    out = C.residual_intervals(point, actual, [U("2025-01-20")], tl, 90, 30)   # only 18 matured paths (Jan 1-18)
    assert np.isnan(out[0.8]["lower"]).all() and out["window"]["n"].iloc[0] == 18
    lower = {lvl: point - 50 for lvl in C.ALPHAS}
    upper = {lvl: point + 50 for lvl in C.ALPHAS}
    adj = C.adjusted_intervals(lower, upper, actual, [U("2025-01-20")], tl, 90, 30)
    assert np.isnan(adj[0.9]["upper"]).all()


def test_adjustment_only_widens_and_scores_consistent(tl):
    rng = np.random.default_rng(2)
    origins = pd.date_range("2025-01-01", "2025-08-31", freq="D", tz="UTC")
    point, actual = _frames(origins, rng)
    lower = {0.8: point - 50, 0.9: point - 80}
    upper = {0.8: point + 50, 0.9: point + 80}
    ev = origins[origins >= U("2025-06-01")]
    adj = C.adjusted_intervals(lower, upper, actual, ev, tl, 90, 30)
    assert (adj[0.8]["lower"] <= lower[0.8].loc[ev].to_numpy()).all()
    assert (adj[0.9]["upper"] >= upper[0.9].loc[ev].to_numpy()).all()
    df = C.score_intervals("m", "adj", ev, STEPS, point.loc[ev].to_numpy(), adj, actual.loc[ev].to_numpy(), tl)
    s = C.summarize(df)
    assert 0.6 < s["coverage80"].iloc[0] <= 1.0 and s["targets"].iloc[0] == len(ev) * 24
    assert (df["target_end_utc"] == df["origin_utc"] + (df["step"] - 24) * pd.Timedelta(hours=1)).all()


def test_lock_rule_prefers_calibrated_then_sharp():
    s = pd.DataFrame({"variant": ["raw", "adj", "resid"], "coverage80": [0.62, 0.79, 0.83],
                      "coverage90": [0.75, 0.89, 0.92], "wis": [100.0, 120.0, 110.0]})
    assert C.lock_choice(s) == "resid"
    s2 = s.assign(coverage80=[0.6, 0.7, 0.72], coverage90=[0.7, 0.8, 0.79])
    assert C.lock_choice(s2) == "adj"
