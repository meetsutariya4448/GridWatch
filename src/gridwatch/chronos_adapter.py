"""Pinned Chronos-2 adapter: verified download, CPU inference, origin-independent groups.

Run in a process that does not import LightGBM (separate OpenMP runtimes).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .config import ROOT, file_sha256

MODEL_CACHE = ROOT / "model_cache"


class WeightVerificationError(RuntimeError):
    pass


def download_pinned(cfg: dict, cache_dir: Path = MODEL_CACHE) -> tuple[Path, dict]:
    """Download the exact pinned revision (never `main`) and verify the weight SHA-256."""
    from huggingface_hub import HfApi, snapshot_download

    rev = cfg["revision"]
    assert len(rev) == 40 and rev != "main", "revision must be a full commit SHA"
    local = cache_dir / f"{cfg['model_id'].replace('/', '__')}__{rev}"
    t0 = time.perf_counter()
    path = Path(snapshot_download(repo_id=cfg["model_id"], revision=rev, local_dir=local))
    dl_seconds = time.perf_counter() - t0
    weights = path / "model.safetensors"
    t1 = time.perf_counter()
    sha = file_sha256(weights)
    hash_seconds = time.perf_counter() - t1
    size = weights.stat().st_size
    meta = {"model_id": cfg["model_id"], "requested_revision": rev, "local_dir": str(path.relative_to(ROOT)),
            "download_or_cache_seconds": dl_seconds, "sha256_seconds": hash_seconds,
            "weight_sha256_local": sha, "weight_sha256_expected": cfg["weight_sha256"],
            "weight_bytes_local": size, "weight_bytes_expected": cfg["weight_bytes"],
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "files": {p.name: {"bytes": p.stat().st_size, "sha256": file_sha256(p)}
                      for p in sorted(path.iterdir()) if p.is_file()}}
    try:
        info = HfApi().model_info(cfg["model_id"], revision=rev)
        meta["hub_resolved_sha"] = info.sha
        meta["hub_last_modified"] = str(info.last_modified)
        meta["hub_card_license"] = (info.card_data or {}).get("license") if info.card_data else None
    except Exception as exc:  # metadata is supplementary; the checksum is the gate
        meta["hub_metadata_error"] = type(exc).__name__
    if sha != cfg["weight_sha256"] or size != cfg["weight_bytes"]:
        raise WeightVerificationError(json.dumps(meta))
    return path, meta


def load_pipeline(path: Path, threads: int = 4):
    import torch
    from chronos import Chronos2Pipeline

    torch.set_num_threads(threads)
    pipe = Chronos2Pipeline.from_pretrained(str(path), device_map="cpu", torch_dtype=torch.float32)
    return pipe


def native_quantile_indices(pipe, levels) -> list[int]:
    """Indices of requested levels in the model's native quantile grid; refuse interpolation."""
    native = [round(float(q), 6) for q in pipe.quantiles]
    idx = []
    for q in levels:
        q = round(float(q), 6)
        if q not in native:
            raise ValueError(f"quantile {q} is not native to the checkpoint {native}; no fabricated tails")
        idx.append(native.index(q))
    return idx


def forecast(pipe, contexts: np.ndarray, prediction_length: int, levels, batch_size: int = 1) -> np.ndarray:
    """contexts: (n_origins, context_len) float array. Returns (n_origins, prediction_length, len(levels)).

    Each origin is a separate univariate item; cross_learning=False keeps items in separate groups."""
    import torch

    idx = native_quantile_indices(pipe, levels)
    items = [torch.tensor(c, dtype=torch.float32) for c in contexts]
    with torch.inference_mode():
        preds = pipe.predict(items, prediction_length=prediction_length, batch_size=batch_size,
                             cross_learning=False, limit_prediction_length=True)
    out = np.stack([p[0].numpy() for p in preds])  # (n, n_native_q, H)
    out = np.transpose(out[:, idx, :], (0, 2, 1))
    return out
