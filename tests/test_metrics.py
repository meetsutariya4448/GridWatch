import numpy as np
import pandas as pd
import pytest

from gridwatch.metrics import aggregate_point, daily_point_scores, interval_score, mase_scale, pinball, wis


def test_hand_scored_point_metrics():
    # two origins x 2 targets, errors (forecast-actual): o1: +10, -20 ; o2: 0, +30
    df = pd.DataFrame({"origin_utc": [1, 1, 2, 2], "point": [110, 80, 100, 130], "actual": [100, 100, 100, 100]})
    d = daily_point_scores(df)
    assert d["mae"].tolist() == [15.0, 15.0]
    assert d["bias"].tolist() == [-5.0, 15.0]
    assert d["peak_error"].tolist() == [10.0, 30.0]
    a = aggregate_point(d, mase_scale=30.0)
    assert a["mae"] == 15.0 and a["targets"] == 4 and a["origins"] == 2
    assert a["rmse"] == pytest.approx(np.sqrt((100 + 400 + 0 + 900) / 4))
    assert a["wape"] == pytest.approx(60 / 400)
    assert a["mase"] == pytest.approx(0.5)
    assert a["bias"] == pytest.approx(5.0)  # positive = overprediction on average


def test_undefined_scaled_metrics_not_faked():
    d = daily_point_scores(pd.DataFrame({"origin_utc": [1], "point": [1.0], "actual": [0.0]}))
    a = aggregate_point(d, mase_scale=0.0)
    assert np.isnan(a["mase"])
    d0 = daily_point_scores(pd.DataFrame({"origin_utc": [1, 1], "point": [1.0, 2.0], "actual": [0.0, 0.0]}))
    assert np.isnan(aggregate_point(d0)["wape"])


def test_mase_scale_uses_only_window_pairs():
    idx = pd.date_range("2021-12-01", periods=24 * 60, freq="h", tz="UTC")
    s = pd.Series(np.arange(len(idx), dtype=float), index=idx)   # |y_t - y_{t-168}| = 168 everywhere
    out = mase_scale(s, "2021-12-10T00:00Z", "2021-12-20T00:00Z")
    assert out["scale"] == 168.0 and out["pairs"] == 240


def test_pinball_interval_and_wis_hand_values():
    assert pinball(10, 8, 0.9) == pytest.approx(1.8) and pinball(10, 12, 0.9) == pytest.approx(0.2)
    # interval [90,110], alpha=0.2: inside -> width 20; below by 5 -> 20 + (2/0.2)*5 = 70
    assert interval_score(90, 110, 100, 0.2) == 20
    assert interval_score(90, 110, 85, 0.2) == pytest.approx(70)
    assert interval_score(90, 110, 115, 0.1) == pytest.approx(20 + 20 * 5)
    # WIS with median 100, y=104, I80=[95,105], I90=[93,107]
    w = wis(104, 100, {0.2: (95, 105), 0.1: (93, 107)})
    assert w == pytest.approx((0.5 * 4 + 0.1 * 10 + 0.05 * 14) / 2.5)
    # identity: WIS equals mean pinball loss over quantiles (x2) for symmetric quantile sets
    qs = {0.05: 93, 0.1: 95, 0.5: 100, 0.9: 105, 0.95: 107}
    mean_pin = np.mean([pinball(104, v, t) for t, v in qs.items()])
    assert w == pytest.approx(2 * mean_pin * len(qs) / (2 * 2 + 1))
