"""Download the pinned Chronos-2 revision (never `main`) into model_cache/ and verify its SHA-256."""
import json

from gridwatch.chronos_adapter import download_pinned
from gridwatch.config import EVIDENCE, protocol

path, meta = download_pinned(protocol()["models"]["chronos2"])
(EVIDENCE / "m7" / "chronos2_weight_verification.json").write_text(json.dumps(meta, indent=1))
print("verified", meta["weight_sha256_local"], path)
