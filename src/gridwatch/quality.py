"""Canonical source table, DuckDB quality audit, bulk reconciliation, region gate, origin registry."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .acquire import load_api_rows, load_bulk_extracts
from .config import ROOT, file_sha256
from .timeline import Timeline

SQL = ROOT / "sql"


def run_sql(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    return con.execute((SQL / name).read_text()).df()


def canonical_source(api: pd.DataFrame, tl: Timeline, snapshot_id: str) -> pd.DataFrame:
    """One row per expected UTC hour end; absent keys kept distinct from explicit nulls."""
    df = api.copy()
    df["hour_end_utc"] = pd.to_datetime(df["period"], format="%Y-%m-%dT%H").dt.tz_localize("UTC")
    num = pd.to_numeric(df["value"], errors="coerce")
    status = np.where(df["value"].isna(), "null",
                      np.where(num.isna(), "nonnumeric",
                               np.where(~np.isfinite(num.fillna(0)), "nonfinite",
                                        np.where(num <= 0, "nonpositive", "valid"))))
    df["status"] = status
    df["value_source"] = num
    grid = pd.DataFrame({"hour_end_utc": tl.grid()})
    out = grid.merge(df, on="hour_end_utc", how="left", validate="one_to_one")
    out["status"] = out["status"].fillna("absent")
    out["snapshot_id"] = snapshot_id
    out["metric"] = "D"
    out = out.rename(columns={"value-units": "value_units_source", "respondent-name": "respondent_name",
                              "value": "value_raw"})
    out["demand_mwh"] = np.where(out["status"] == "valid", out["value_source"], np.nan)
    # One-hour interval: MWh / 1 h = equivalent hourly-average MW (numerically equal, different dimension)
    out["demand_avg_mw"] = out["demand_mwh"] / 1.0
    out["hour_start_utc"] = out["hour_end_utc"] - pd.Timedelta(hours=1)
    cols = ["snapshot_id", "respondent", "metric", "hour_end_utc", "hour_start_utc", "period", "value_raw",
            "value_source", "value_units_source", "status", "demand_mwh", "demand_avg_mw", "respondent_name",
            "partition", "source_file", "retrieved_at_utc"]
    return out[cols]


def parse_bulk(bulk: pd.DataFrame) -> pd.DataFrame:
    fmt = "%m/%d/%Y %I:%M:%S %p"
    b = pd.DataFrame({
        "utc_end": pd.to_datetime(bulk["UTC Time at End of Hour"], format=fmt).dt.tz_localize("UTC"),
        "local_end_naive": pd.to_datetime(bulk["Local Time at End of Hour"], format=fmt),
        "demand_mw": pd.to_numeric(bulk["Demand (MW)"].replace("", np.nan), errors="coerce"),
        "demand_imputed": pd.to_numeric(bulk["Demand (MW) (Imputed)"].replace("", np.nan), errors="coerce"),
        "demand_adjusted": pd.to_numeric(bulk["Demand (MW) (Adjusted)"].replace("", np.nan), errors="coerce"),
        "demand_forecast_mw": pd.to_numeric(bulk["Demand Forecast (MW)"].replace("", np.nan), errors="coerce"),
        "bulk_file": bulk["bulk_file"],
    })
    return b


def dst_check(b: pd.DataFrame, tz: str) -> dict:
    """Bulk local-end minus UTC-end offsets must equal the tz database offset at that instant."""
    expected = b["utc_end"].dt.tz_convert(tz)
    exp_off = expected.apply(lambda t: t.utcoffset().total_seconds() / 3600)
    obs_off = (b["local_end_naive"] - b["utc_end"].dt.tz_localize(None)).dt.total_seconds() / 3600
    mism = b[(exp_off != obs_off)]
    return {"rows": len(b), "offset_mismatches": int(len(mism)),
            "observed_offsets": sorted(obs_off.unique().tolist()),
            "mismatch_examples": mism.head(5).astype(str).to_dict("records")}


def region_gate(src: pd.DataFrame, registry: pd.DataFrame, gates: dict, conflicts: int,
                authority_break: bool) -> dict:
    pre = src[(src["hour_end_utc"] > pd.Timestamp("2022-01-01", tz="UTC")) &
              (src["hour_end_utc"] <= pd.Timestamp("2026-01-01", tz="UTC"))]
    valid_frac = float((pre["status"] == "valid").mean())
    reg = registry.copy()
    reg["year"] = reg["origin_utc"].dt.year
    by_year = reg[reg["split"].isin(["train", "validation", "calibration"])].groupby("year")["eligible"].mean()
    checks = {
        "pretest_valid_hourly_fraction": valid_frac,
        "pretest_valid_hourly_fraction_ok": valid_frac >= gates["min_valid_hourly_fraction"],
        "unresolved_conflicting_keys": conflicts,
        "conflicts_ok": conflicts <= gates["max_unresolved_conflicting_keys"],
        "unexplained_authority_break": authority_break,
        "authority_ok": (not authority_break) or gates["allow_unexplained_authority_break"],
        "eligible_origin_fraction_by_pretest_year": {int(k): float(v) for k, v in by_year.items()},
        "eligible_origins_ok": bool((by_year >= gates["min_eligible_origin_fraction_per_pretest_year"]).all()),
    }
    checks["passed"] = all(checks[k] for k in ["pretest_valid_hourly_fraction_ok", "conflicts_ok", "authority_ok",
                                               "eligible_origins_ok"])
    return checks


def audit(proto: dict, respondent: str, snapshot_id: str, out_dir: Path) -> dict:
    tl = Timeline(proto)
    tz = proto["region"]["local_timezone"][respondent]
    api = load_api_rows(snapshot_id, respondent)
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    api_sql = api.rename(columns={"value-units": "value_units", "respondent-name": "respondent_name"})
    con.register("api", api_sql)
    con.register("grid", pd.DataFrame({"hour_end_utc": tl.grid()}))
    grid_keys = run_sql(con, "01_grid_and_keys.sql").iloc[0].to_dict()
    monthly = run_sql(con, "03_monthly_domains.sql")
    src = canonical_source(api, tl, snapshot_id)
    con.register("src", src[["hour_end_utc", "status"]])
    gaps = run_sql(con, "02_gap_runs.sql")
    bulk_raw = load_bulk_extracts(respondent)
    bulk = parse_bulk(bulk_raw)
    bulk_dups = int(bulk["utc_end"].duplicated().sum())
    con.register("bulk", bulk)
    recon = run_sql(con, "04_api_vs_bulk.sql").iloc[0].to_dict()
    j = src.merge(bulk, left_on="hour_end_utc", right_on="utc_end", how="left")
    diff = j[(j["value_source"].notna() | j["demand_adjusted"].notna()) &
             ~(j["value_source"] == j["demand_adjusted"])]
    dst = dst_check(bulk[(bulk["utc_end"] >= tl.grid_start) & (bulk["utc_end"] <= tl.grid_end)], tz)
    unit_break = bool((monthly["n_unit_strings"] > 1).any() or monthly["unit"].nunique() > 1)
    name_break = bool((monthly["n_names"] > 1).any() or monthly["respondent_name"].nunique() > 1)
    registry = tl.origin_registry(src.set_index("hour_end_utc")["status"].eq("valid"))
    gate = region_gate(src, registry, proto["region"]["quality_gates"],
                       int(grid_keys["conflicting_duplicate_keys"]), unit_break or name_break)
    # descriptive anomaly screen (NOT an exclusion rule): large deviation from trailing 168 h median
    s = src.set_index("hour_end_utc")["demand_mwh"]
    med = s.shift(1).rolling(168, min_periods=100).median()
    ratio = s / med
    anomalies = src.loc[(ratio < 0.6).to_numpy() | (ratio > 1.6).to_numpy(),
                        ["hour_end_utc", "value_source", "status"]].assign(
        trailing_168h_median=med[(ratio < 0.6) | (ratio > 1.6)].to_numpy())
    out_dir.mkdir(parents=True, exist_ok=True)
    src_path = out_dir / f"source_demand_{respondent}_{snapshot_id}.parquet"
    src.to_parquet(src_path, index=False)
    reg_path = out_dir / f"origins_{respondent}_{snapshot_id}.parquet"
    registry.to_parquet(reg_path, index=False)
    status_counts = src["status"].value_counts().to_dict()
    report = {
        "respondent": respondent, "snapshot_id": snapshot_id, "local_timezone": tz,
        "grid_and_keys": {k: int(v) for k, v in grid_keys.items()},
        "status_counts": {k: int(v) for k, v in status_counts.items()},
        "invalid_runs": gaps.astype(str).to_dict("records"),
        "unit_strings": sorted(api["value-units"].dropna().unique().tolist()),
        "respondent_names": sorted(api["respondent-name"].dropna().unique().tolist()),
        "unit_or_authority_break": unit_break or name_break,
        "bulk": {"rows": len(bulk), "duplicate_utc_keys": bulk_dups,
                 "files": sorted(bulk["bulk_file"].unique().tolist())},
        "api_vs_bulk": {k: (None if pd.isna(v) else float(v)) for k, v in recon.items()},
        "api_vs_bulk_differences": diff[["hour_end_utc", "value_source", "demand_mw", "demand_adjusted",
                                         "demand_imputed", "bulk_file"]].astype(str).to_dict("records"),
        "dst_offset_check": dst,
        "anomaly_screen_descriptive": {"rule": "value/trailing-168h-median < 0.6 or > 1.6 (descriptive, not excluded)",
                                       "count": int(len(anomalies)),
                                       "rows": anomalies.astype(str).to_dict("records")},
        "region_gate": gate,
        "registry": {
            "origins": int(len(registry)), "eligible": int(registry["eligible"].sum()),
            "by_split": registry.groupby("split")["eligible"].agg(["size", "sum"]).astype(int).to_dict("index"),
            "exclusions": registry.loc[~registry["eligible"], ["origin_utc", "split", "exclusion_reason",
                                                                "context_valid_slots", "target_valid_slots"]]
            .astype(str).to_dict("records"),
        },
        "artifacts": {src_path.name: file_sha256(src_path), reg_path.name: file_sha256(reg_path)},
    }
    monthly.to_csv(out_dir / f"monthly_domains_{respondent}.csv", index=False)
    return report
