import numpy as np
import pandas as pd

from gridwatch import bootstrap as B


def test_identical_models_give_zero_difference():
    o = pd.date_range("2026-01-01", periods=60, freq="D", tz="UTC")
    x = np.random.default_rng(0).gamma(2, 1000, 60)
    idx = B.draw_indices(o, 7, 500, 1)
    r = B.paired_contrast(x, x, idx, 0.975)
    assert r["estimate_diff"] == 0 and r["ci_diff_low"] == 0 and r["ci_diff_high"] == 0


def test_constant_loss_difference_preserved():
    o = pd.date_range("2026-01-01", periods=60, freq="D", tz="UTC")
    x = np.random.default_rng(1).gamma(2, 1000, 60)
    r = B.paired_contrast(x - 100, x, B.draw_indices(o, 7, 500, 2), 0.975)
    assert np.isclose(r["ci_diff_low"], -100) and np.isclose(r["ci_diff_high"], -100)


def test_blocks_never_bridge_gaps_and_pairing_uses_same_blocks():
    o = pd.date_range("2026-01-01", periods=40, freq="D", tz="UTC")
    o = o.delete(list(range(15, 18)))  # three excluded dates
    runs = B.contiguous_runs(o)
    assert [len(r) for r in runs] == [15, 22]
    idx = B.draw_indices(o, 7, 300, 3)
    blocks = idx[:, :35].reshape(300, 5, 7)
    days = ((o - o[0]) / pd.Timedelta(days=1)).to_numpy()[blocks]
    assert (np.diff(days, axis=2) == 1.0).all()  # every block is consecutive calendar days
    # seeded draws are reproducible and shared across contrasts
    assert (B.draw_indices(o, 7, 300, 3) == idx).all()


def test_too_short_runs_withhold():
    o = pd.DatetimeIndex(pd.to_datetime(["2026-01-01", "2026-01-03", "2026-01-05"]).tz_localize("UTC"))
    assert B.draw_indices(o, 7, 10, 0) is None


def test_practical_call():
    assert B.practical_call(-0.10, -0.05, 0.02).startswith("improvement > 2%")
    assert B.practical_call(-0.03, 0.01, 0.02).startswith("inconclusive")
    assert B.practical_call(-0.03, -0.01, 0.02) == "improvement supported, size vs threshold inconclusive"


def test_microsecond_resolution_index_is_handled():
    o = pd.date_range("2026-01-01", periods=30, freq="D", tz="UTC").as_unit("us")
    assert [len(r) for r in B.contiguous_runs(o)] == [30]
    o = pd.date_range("2026-01-01", periods=30, freq="D", tz="UTC").as_unit("ns")
    assert [len(r) for r in B.contiguous_runs(o)] == [30]
