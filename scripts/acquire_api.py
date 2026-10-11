"""Acquire EIA region-data D for one respondent in month partitions (resumable)."""
import json
import sys

from gridwatch.acquire import acquire_api
from gridwatch.config import protocol

respondent = sys.argv[1] if len(sys.argv) > 1 else protocol()["region"]["provisional"]
snapshot = sys.argv[2] if len(sys.argv) > 2 else "snap_20261011"
summary = acquire_api(protocol(), respondent, snapshot, log=lambda m: print(m, flush=True))
print(json.dumps(summary, indent=1))
