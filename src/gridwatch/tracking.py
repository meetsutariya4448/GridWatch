"""Local MLflow tracking: explicit SQLite metadata backend and local artifact directory."""
from __future__ import annotations

import os
import platform
import subprocess
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

import mlflow  # noqa: E402

from .config import ROOT, file_sha256, protocol, protocol_hash  # noqa: E402

TRACKING_DB = ROOT / "tracking" / "mlflow.db"
ARTIFACT_ROOT = ROOT / "artifacts" / "mlruns"


def tracking_uri() -> str:
    return f"sqlite:///{TRACKING_DB}"


def setup(region: str) -> str:
    TRACKING_DB.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(tracking_uri())
    name = protocol()["experiment_name_template"].format(region=region)
    exp = mlflow.get_experiment_by_name(name)
    if exp is None:
        mlflow.create_experiment(name, artifact_location=ARTIFACT_ROOT.as_uri())
    mlflow.set_experiment(name)
    return name


def git_commit() -> str:
    try:
        sha = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        dirty = subprocess.call(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", "src", "configs", "scripts"]) != 0
        return sha + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"


def common_tags(extra: dict | None = None) -> dict:
    from . import data

    p = protocol()
    tags = {
        "region": data.region(),
        "local_timezone": data.tz(),
        "snapshot_id": data.SNAP,
        "source_demand_sha256": data.snapshot_hash(),
        "origin_registry_sha256": data.registry_hash(),
        "protocol_sha256": protocol_hash(),
        "protocol_id": p["protocol_id"],
        "assumed_delay_hours": p["timeline"]["delay_hours"],
        "context_hours": p["timeline"]["context_hours"],
        "bridge_steps": p["timeline"]["delay_hours"],
        "prediction_steps": p["timeline"]["horizon_steps"],
        "scored_steps": "25-48",
        "uv_lock_sha256": file_sha256(ROOT / "uv.lock"),
        "git_commit": git_commit(),
        "python": sys.version.split()[0],
        "platform": f"{platform.system()}-{platform.machine()}",
        "device": "cpu",
        "seed": p["seed"],
    }
    tags.update(extra or {})
    return {k: str(v) for k, v in tags.items()}
