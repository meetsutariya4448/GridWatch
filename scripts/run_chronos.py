"""M7: pinned Chronos-2 CPU inference (pilot or full stage). Never imports LightGBM.

usage: run_chronos.py pilot
       run_chronos.py <stage> <first_origin> <last_origin>
"""
import json
import os
import resource
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from gridwatch import data
from gridwatch.chronos_adapter import MODEL_CACHE, forecast, load_pipeline, native_quantile_indices
from gridwatch.config import ARTIFACTS, EVIDENCE, file_sha256, protocol
from gridwatch.features import context_windows
from gridwatch.timeline import HOUR, Timeline

P = protocol()
CFG = P["models"]["chronos2"]
PATH = MODEL_CACHE / f"{CFG['model_id'].replace('/', '__')}__{CFG['revision']}"
LEVELS = CFG["quantiles"]
THREADS = P["threads"]


def dir_bytes(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def contexts_for(origins, series, tl):
    grid = tl.grid()
    vals = series.reindex(grid).to_numpy(float)
    pos = grid.get_indexer(pd.DatetimeIndex(origins) - tl.delay * HOUR)
    W = context_windows(vals, pos, CFG["context"])
    assert np.isfinite(W).all(), "eligible contexts must be complete"
    return W


def ledger_rows(origins, out, tl, run_tag):
    rows = []
    for i, o in enumerate(pd.DatetimeIndex(origins)):
        c = tl.anchor(o)
        steps = np.arange(1, CFG["prediction_length"] + 1)
        df = pd.DataFrame({"model": "chronos2", "config_id": f"chronos2-{CFG['revision'][:8]}", "origin_utc": o,
                           "anchor_utc": c, "step": steps, "target_end_utc": c + steps * HOUR,
                           "point": out[i, :, LEVELS.index(0.5)]})
        for j, q in enumerate(LEVELS):
            df[f"q{q:.2f}"] = out[i, :, j]
        df["fit_cutoff_utc"] = pd.NaT
        df["refit_origin_utc"] = pd.NaT
        df["created_at_utc"] = datetime.now(timezone.utc).isoformat()
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


def main():
    global CFG
    mode = sys.argv[1]
    tl = Timeline(P)
    if mode == "delay48":
        import copy
        p48 = copy.deepcopy(P)
        d = p48["timeline"]["sensitivity_delay_hours"]
        p48["timeline"].update({"delay_hours": d, "horizon_steps": d + 24, "scored_steps": [d + 1, d + 24]})
        tl = Timeline(p48)
        CFG = dict(CFG, prediction_length=d + 24)
        sys.argv = [sys.argv[0], "sensitivity_delay48", sys.argv[2], sys.argv[3]]
    series = data.load_series()
    reg = data.load_registry()
    proc = psutil.Process()
    rss0 = proc.memory_info().rss
    t0 = time.perf_counter()
    pipe = load_pipeline(PATH, threads=THREADS)
    load_s = time.perf_counter() - t0
    rss_loaded = proc.memory_info().rss
    native_quantile_indices(pipe, LEVELS)
    import torch
    env = {"device": "cpu", "dtype": "float32", "torch_threads": torch.get_num_threads(), "batch_size": 1,
           "torch": torch.__version__, "cache_bytes": dir_bytes(PATH), "weight_sha256": file_sha256(PATH / "model.safetensors"),
           "revision": CFG["revision"], "context": CFG["context"], "prediction_length": CFG["prediction_length"]}
    if sys.argv[1] == "pilot":
        origins = pd.DatetimeIndex(pd.to_datetime(["2025-01-15", "2025-02-15", "2025-04-15", "2025-05-15", "2025-07-15",
                                                   "2025-08-15", "2025-10-15", "2025-11-15"]).tz_localize("UTC"))
        stage = "pilot2025"
    else:
        stage, first, last = sys.argv[1], sys.argv[2], sys.argv[3]
        mode = stage
        r = reg[reg["eligible"]]
        origins = pd.DatetimeIndex(r.loc[(r["origin_utc"] >= pd.Timestamp(first, tz="UTC")) &
                                         (r["origin_utc"] <= pd.Timestamp(last, tz="UTC")), "origin_utc"])
    W = contexts_for(origins, series, tl)
    times, outs, failures = [], [], []
    peak = proc.memory_info().rss
    for i in range(len(origins)):
        t1 = time.perf_counter()
        try:
            out = forecast(pipe, W[i:i + 1], CFG["prediction_length"], LEVELS, batch_size=1)
            if not np.isfinite(out).all():
                failures.append({"origin_utc": str(origins[i]), "reason": "nonfinite"})
        except Exception as exc:  # retained, never silently dropped
            failures.append({"origin_utc": str(origins[i]), "reason": type(exc).__name__})
            out = np.full((1, CFG["prediction_length"], len(LEVELS)), np.nan)
        times.append(time.perf_counter() - t1)
        outs.append(out)
        peak = max(peak, proc.memory_info().rss)
        if (i + 1) % 50 == 0:
            print(f"{stage}: {i + 1}/{len(origins)} warm_mean={np.mean(times[1:]):.3f}s", flush=True)
    out = np.concatenate(outs)
    led = ledger_rows(origins, out, tl, stage)
    (ARTIFACTS / "forecasts" / stage).mkdir(parents=True, exist_ok=True)
    lp = ARTIFACTS / "forecasts" / stage / f"chronos2-{CFG['revision'][:8]}.parquet"
    led.to_parquet(lp, index=False)
    maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # bytes on macOS
    warm = times[1:] if len(times) > 1 else times
    rec = {"stage": stage, "origins": len(origins), "first_origin": str(origins.min()), "last_origin": str(origins.max()),
           "load_seconds": load_s, "first_call_seconds": times[0], "warm_mean_seconds": float(np.mean(warm)),
           "warm_p95_seconds": float(np.percentile(warm, 95)), "warm_max_seconds": float(np.max(warm)),
           "total_inference_seconds": float(np.sum(times)), "rss_before_load_bytes": rss0,
           "rss_after_load_bytes": rss_loaded, "peak_rss_sampled_bytes": peak, "ru_maxrss_bytes": maxrss,
           "additional_rss_bytes": peak - rss0, "failures": failures, "ledger": str(lp.relative_to(ARTIFACTS.parent)),
           "ledger_sha256": file_sha256(lp), "env": env, "finished_at_utc": datetime.now(timezone.utc).isoformat()}
    if mode == "pilot":
        g = CFG["gates"]
        n_full = 31 + 365 + 273  # Dec-2024 calibration seed + 2025 + 2026 test origins
        proj_h = (rec["warm_mean_seconds"] * n_full + rec["load_seconds"]) / 3600
        rec["projection"] = {"origins": n_full, "projected_hours": proj_h,
                             "gate_additional_rss_ok": rec["additional_rss_bytes"] <= g["max_additional_rss_gb"] * 2**30,
                             "gate_warm_seconds_ok": rec["warm_max_seconds"] <= g["max_warm_seconds_per_origin"],
                             "gate_total_hours_ok": proj_h <= g["max_total_inference_hours"]}
        rec["projection"]["all_gates_ok"] = all(v for k, v in rec["projection"].items() if k.startswith("gate"))
    (EVIDENCE / "m7").mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "m7" / f"runtime_{stage}.json").write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps({k: v for k, v in rec.items() if k not in ("env",)}, indent=1, default=str))


if __name__ == "__main__":
    main()
