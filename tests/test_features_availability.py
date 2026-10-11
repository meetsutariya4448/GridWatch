import numpy as np
import pandas as pd
import pytest

from gridwatch import features as F
from gridwatch.timeline import HOUR

U = lambda s: pd.Timestamp(s, tz="UTC")
CRITICAL = [U("2024-03-10"), U("2024-03-11"), U("2024-11-03"), U("2024-11-04"), U("2024-02-29"), U("2024-03-01"),
            U("2026-01-01")]


@pytest.fixture(scope="module")
def fb(proto):
    return F.FeatureBuilder(proto, "America/Chicago")


@pytest.mark.parametrize("variant", ["ctx504", "ctx168"])
def test_future_value_invariance(fb, synth, tl, variant):
    base = fb.build(synth, CRITICAL, variant=variant)
    for o in CRITICAL:
        c = tl.anchor(o)
        mutated = synth.copy()
        mutated[mutated.index > c] = mutated[mutated.index > c] * 3 + 12345   # incl. bridge (c, o] and targets
        after = fb.build(mutated, [o], variant=variant)
        pd.testing.assert_frame_equal(base[base["origin_utc"] == o].reset_index(drop=True), after)
        # a change at c itself must change features (sanity: the test can detect dependence)
        m2 = synth.copy()
        m2[c] += 1000
        assert not fb.build(m2, [o], variant=variant).equals(after)


def test_lineage_and_hand_worked_values(fb, synth, tl):
    o = U("2024-03-11")
    c = tl.anchor(o)
    df = fb.build(synth, [o]).set_index("step")
    lvl = synth[c - 167 * HOUR: c].mean()
    assert np.isclose(df.loc[1, "level"], lvl)
    assert np.isclose(df.loc[1, "lag_0"], synth[c] - lvl)
    assert np.isclose(df.loc[1, "lag_336"], synth[c - 336 * HOUR] - lvl)
    assert np.isclose(df.loc[1, "roll24_max"], synth[c - 23 * HOUR: c].max() - lvl)
    assert np.isclose(df.loc[1, "chg_24"], synth[c] - synth[c - 24 * HOUR])
    for k in range(25, 49):
        t = c + k * HOUR
        assert df.loc[k, "target_end_utc"] == t
        assert np.isclose(df.loc[k, "seas_daily"] + lvl, synth[t - 48 * HOUR])   # delay-adjusted daily
        assert np.isclose(df.loc[k, "seas_weekly"] + lvl, synth[t - 168 * HOUR])
    for k in range(1, 25):
        assert np.isclose(df.loc[k, "seas_daily"] + lvl, synth[c + k * HOUR - 24 * HOUR])
    assert (df["max_source_time_utc"] <= df["anchor_utc"]).all() and (df["available_at_utc"] <= o).all()


def test_forbidden_features_fail():
    W = np.arange(504, dtype=float)[None, :]
    with pytest.raises(F.AvailabilityError):
        F.seasonal_value(W, step=25, lag_from_target=24)      # literal y[target-24h] at scored lead
    with pytest.raises(F.AvailabilityError):
        F.window_value(W, -1)                                  # negative shift / value after anchor
    with pytest.raises(F.AvailabilityError):
        F.window_slice(W, 24, end_steps_back=-12)              # centered rolling window
    with pytest.raises(F.AvailabilityError):
        F.window_value(W, 504)                                 # outside 504-slot context
    assert F.seasonal_value(W, step=24, lag_from_target=24)[0] == 503  # y[c] itself is allowed


def test_labels_align_to_targets(fb, synth, tl):
    o = U("2024-11-03")
    lab = fb.labels(synth, [o], steps=range(25, 49))
    assert lab["target_end_utc"].tolist() == [o + h * HOUR for h in range(1, 25)]
    assert np.allclose(lab["actual"], synth.reindex(lab["target_end_utc"]).to_numpy())
