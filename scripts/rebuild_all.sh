#!/usr/bin/env bash
# One-command local reproduction from the frozen raw snapshot (no network acquisition, no AWS).
# Prerequisites: `uv sync --frozen`; data/raw/ from the frozen snapshot; pinned Chronos-2 weights in
# model_cache/ (download instructions in README; checksum verified by scripts/download_model.py).
set -euo pipefail
cd "$(dirname "$0")/.."
export MLFLOW_DISABLE_AGENT_HINT=1
PY=.venv/bin/python
step() { echo "=== $(date -u +%H:%M:%S) $*"; }
step "M2 quality audits + frozen registry"
for r in ISNE NYIS ERCO; do $PY scripts/quality_audit.py "$r" snap_20261011 > /dev/null; done
$PY scripts/freeze_data.py > /dev/null
step "tests"; $PY -m pytest -q
step "M3-M6 validation + lock"; $PY scripts/run_validation.py | grep -v "refit 20" | tail -3
$PY scripts/verify_mlflow.py validation2024 | tail -1
step "M7 Chronos-2 pilot + pretest"
$PY scripts/run_chronos.py pilot > /dev/null; $PY scripts/log_chronos_mlflow.py pilot2025 > /dev/null
$PY scripts/run_chronos.py pretest 2024-12-01 2025-12-31 > /dev/null; $PY scripts/log_chronos_mlflow.py pretest > /dev/null
step "M8 pretest prequential + calibration lock"
$PY scripts/run_prequential.py pretest 2024-12-01 2025-12-31 | grep -v "refit 20" | tail -2
$PY scripts/run_calibration.py develop > /dev/null
step "M9 final test"
$PY scripts/run_chronos.py test 2026-01-01 2026-09-30 > /dev/null; $PY scripts/log_chronos_mlflow.py test > /dev/null
$PY scripts/run_prequential.py test 2026-01-01 2026-09-30 | grep -v "refit 20" | tail -2
$PY scripts/run_calibration.py test > /dev/null
$PY scripts/evaluate_test.py > /dev/null
step "delay-48 sensitivity"
$PY scripts/run_chronos.py delay48 2026-01-01 2026-09-30 > /dev/null
$PY scripts/score_chronos_delay48.py; $PY scripts/log_chronos_mlflow.py sensitivity_delay48 > /dev/null
$PY scripts/run_delay48.py | grep "^delay48"
step "M10 figures + reports"
$PY scripts/make_figures.py > /dev/null
$PY scripts/verify_mlflow.py validation2024 | tail -1
$PY scripts/build_reports.py
$PY scripts/recompute_headlines.py | tail -1
step "done"
