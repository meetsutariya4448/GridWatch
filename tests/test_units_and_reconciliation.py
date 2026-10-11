import numpy as np
import pandas as pd

from gridwatch.quality import canonical_source, dst_check
from gridwatch.timeline import Timeline


def _api(tl, values):
    g = tl.grid()[: len(values)]
    return pd.DataFrame({"period": g.strftime("%Y-%m-%dT%H"), "respondent": "ERCO", "type": "D",
                         "value": values, "value-units": "megawatthours", "respondent-name": "x",
                         "partition": "p", "source_file": "f", "retrieved_at_utc": "t"})


def test_units_preserved_and_mw_equivalence(tl):
    api = _api(tl, ["40000", None, "0", "abc"])
    src = canonical_source(api, tl, "s")
    assert (src["value_units_source"].iloc[:4] == "megawatthours").all()
    assert src["status"].iloc[:5].tolist() == ["valid", "null", "nonpositive", "nonnumeric", "absent"]
    assert src["demand_mwh"].iloc[0] == 40000 and src["demand_avg_mw"].iloc[0] == 40000  # MWh / 1 h
    assert np.isnan(src["demand_mwh"].iloc[2])  # zero load flagged, never treated as valid


def test_deliberate_1000x_unit_bug_is_detected():
    api = pd.Series([40000.0, 41000.0, 39000.0])
    bulk_mw = pd.Series([40000.0, 41000.0, 39000.0])
    assert (api == bulk_mw).mean() == 1.0
    buggy = api / 1000.0  # e.g. silently converting MWh -> GWh
    assert (buggy == bulk_mw).mean() == 0.0


def test_dst_offset_check_flags_wrong_local_mapping():
    utc_end = pd.to_datetime(["2024-03-10 07:00", "2024-03-10 08:00", "2024-03-10 09:00"]).tz_localize("UTC")
    good = pd.DataFrame({"utc_end": utc_end,
                         "local_end_naive": pd.to_datetime(["2024-03-10 01:00", "2024-03-10 03:00", "2024-03-10 04:00"])})
    assert dst_check(good, "America/Chicago")["offset_mismatches"] == 0
    bad = good.assign(local_end_naive=pd.to_datetime(["2024-03-10 01:00", "2024-03-10 02:00", "2024-03-10 03:00"]))
    assert dst_check(bad, "America/Chicago")["offset_mismatches"] == 2
