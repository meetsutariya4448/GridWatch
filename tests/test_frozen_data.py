"""Validate the published snapshot metadata and any local parquet files."""
import json

import pandas as pd
import pytest

from gridwatch.config import DATA_PROCESSED, file_sha256
from gridwatch.timeline import HOUR

SNAP = "snap_20261011"
MAN = DATA_PROCESSED / f"data_manifest_{SNAP}.json"


@pytest.fixture(scope="module")
def man():
    return json.loads(MAN.read_text())


@pytest.fixture(scope="module")
def snapshot_parquets(man):
    region = man["selected_region"]
    return (
        DATA_PROCESSED / f"source_demand_{region}_{SNAP}.parquet",
        DATA_PROCESSED / f"origins_{region}_{SNAP}.parquet",
    )


def test_processed_hashes_match_manifest(man, snapshot_parquets):
    # The public checkout deliberately omits both parquet files. If either
    # is present, require and verify the complete snapshot.
    omitted = {path.name for path in snapshot_parquets} if not any(
        path.exists() for path in snapshot_parquets
    ) else set()
    for name, sha in man["processed"].items():
        if name not in omitted:
            assert file_sha256(DATA_PROCESSED / name) == sha, name


def test_registry_and_target_keys_reconcile(snapshot_parquets, tl):
    source_path, origins_path = snapshot_parquets
    if not any(path.exists() for path in snapshot_parquets):
        pytest.skip("the frozen demand and origin parquet files are absent")
    src = pd.read_parquet(source_path).set_index("hour_end_utc")
    reg = pd.read_parquet(origins_path)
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
