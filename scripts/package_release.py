"""Build a clean release ZIP + SHA256SUMS from committed sources and generated evidence.

Excluded: credentials (.env), environments (.venv), git internals, caches, model weights (model_cache/, separate
redistribution review), local MLflow store (tracking/, artifacts/mlruns — contains machine-specific paths), unused
candidate extracts (PJM), scratch outputs. Included files are scanned for the EIA key and absolute home paths.
"""
import hashlib
import os
import subprocess
import zipfile
from pathlib import Path

from gridwatch.config import ROOT, read_dotenv

DIST = ROOT / "dist"
NAME = "GridWatch_release_v1.0.0"
INCLUDE_DIRS = ["configs", "docs", "evidence", "reports", "scripts", "sql", "src", "tests", "data/processed",
                "data/raw/eia_api", "data/raw/eia_bulk", "artifacts/forecasts", "artifacts/intervals"]
INCLUDE_FILES = ["README.md", "DELIVERABLES.md", "pyproject.toml", "uv.lock", ".gitignore", ".env.example"]
EXCLUDE_PARTS = {".venv", "__pycache__", ".pytest_cache", "model_cache", "tracking", "mlruns", ".git", "dist", "private"}


def excluded(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    if set(rel.parts) & EXCLUDE_PARTS or p.name in (".env", ".DS_Store"):
        return True
    return "eia_bulk" in rel.parts and p.name.startswith("PJM_")


def main():
    files = [ROOT / f for f in INCLUDE_FILES if (ROOT / f).exists()]
    for d in INCLUDE_DIRS:
        files += sorted(p for p in (ROOT / d).rglob("*") if p.is_file() and not excluded(p))
    key = read_dotenv().get("EIA_API_KEY")
    home = str(Path.home())
    flagged = []
    for p in files:
        try:
            txt = p.read_text(errors="ignore")
        except Exception:
            continue
        if (key and key in txt) or home in txt:
            flagged.append(str(p.relative_to(ROOT)))
    if flagged:
        raise SystemExit(f"refusing to package; secret or machine path found in: {flagged}")
    DIST.mkdir(exist_ok=True)
    zp = DIST / f"{NAME}.zip"
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    sums = []
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            z.write(p, f"{NAME}/{rel}")
            sums.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {rel}")
        z.writestr(f"{NAME}/RELEASE_INFO.txt", f"git commit: {commit}\nfiles: {len(files)}\n"
                   "Model weights are not included: run scripts/download_model.py (pinned revision, SHA-256 verified).\n"
                   "MLflow store is not included (machine-specific); rebuild with scripts/rebuild_all.sh.\n")
        z.writestr(f"{NAME}/SHA256SUMS_contents.txt", "\n".join(sums) + "\n")
    zsha = hashlib.sha256(zp.read_bytes()).hexdigest()
    (DIST / "SHA256SUMS").write_text(f"{zsha}  {zp.name}\n")
    print(f"{zp} files={len(files)} bytes={zp.stat().st_size} sha256={zsha}")


if __name__ == "__main__":
    main()
