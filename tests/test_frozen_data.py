"""Checks on the frozen real snapshot (skipped when the ignored data files are absent)."""
import json

import pandas as pd
import pytest

from gridwatch.config import DATA_PROCESSED, file_sha256
from gridwatch.timeline import HOUR

SNAP = "snap_20261011"
MAN = DATA_PROCESSED / f"data_manifest_{SNAP}.json"
pytestmark = pytest.mark.skipif(not MAN.exists(), reason="frozen data not present")


@pytest.fixture(scope="module")
def man():
    return json.loads(MAN.read_text())


def test_processed_hashes_match_manifest(man):
    for name, sha in man["processed"].items():
        assert file_sha256(DATA_PROCESSED / name) == sha, name


def test_registry_and_target_keys_reconcile(man, tl):
    r = man["selected_region"]
    src = pd.read_parquet(DATA_PROCESSED / f"source_demand_{r}_{SNAP}.parquet").set_index("hour_end_utc")
    reg = pd.read_parquet(DATA_PROCESSED / f"origins_{r}_{SNAP}.parquet")
    assert len(src) == 42361 and src.index.is_unique and src.index.is_monotonic_increasing
    assert (src.index == tl.grid()).all()
    assert len(reg) == 1734 and reg["origin_utc"].is_unique
    elig = reg[reg["eligible"]]
    valid = src["status"].eq("valid")
    for o in elig["origin_utc"].iloc[::37]:
        c = tl.anchor(o)
        assert valid[c - 503 * HOUR: c].sum() == 504
        assert valid[o + HOUR: o + 24 * HOUR].sum() == 24
    assert set(reg["split"]) == {"train", "validation", "calibration", "test"}
    assert reg.groupby("split").size().to_dict() == {"calibration": 365, "test": 273, "train": 730, "validation": 366}
    assert reg["last_target_end_utc"].max() == pd.Timestamp("2026-10-01", tz="UTC")
