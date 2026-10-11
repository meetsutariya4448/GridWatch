"""Loaders for the frozen snapshot."""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from .config import DATA_PROCESSED

SNAP = "snap_20261011"


@lru_cache(maxsize=1)
def manifest() -> dict:
    return json.loads((DATA_PROCESSED / f"data_manifest_{SNAP}.json").read_text())


def region() -> str:
    return manifest()["selected_region"]


def tz() -> str:
    return manifest()["local_timezone"]


def load_series() -> pd.Series:
    """Valid demand (MWh per hour) on the full UTC hour-end grid; invalid values NaN."""
    src = pd.read_parquet(DATA_PROCESSED / f"source_demand_{region()}_{SNAP}.parquet")
    return src.set_index("hour_end_utc")["demand_mwh"].astype(float)


def load_registry() -> pd.DataFrame:
    return pd.read_parquet(DATA_PROCESSED / f"origins_{region()}_{SNAP}.parquet")


def snapshot_hash() -> str:
    return manifest()["processed"][f"source_demand_{region()}_{SNAP}.parquet"]


def registry_hash() -> str:
    return manifest()["processed"][f"origins_{region()}_{SNAP}.parquet"]
