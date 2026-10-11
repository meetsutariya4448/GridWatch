"""Bounded, resumable EIA acquisition.

API: one respondent, metric D, hourly UTC, month partitions, deterministic period ordering,
bounded pages, capped retries, redacted credentials, raw bytes + SHA-256 + retrieval time.
Bulk: EIA-930 six-month BALANCE CSV files for independent reconciliation; the national file
is downloaded transiently (server ignores byte ranges), hashed, filtered to one respondent.
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

from .config import DATA_RAW, canonical_hash, file_sha256, read_dotenv

REDACTED = "REDACTED"


class AcquisitionError(RuntimeError):
    pass


class QuotaExhausted(AcquisitionError):
    pass


def redact(url: str) -> str:
    return re.sub(r"(api_key=)[^&]+", r"\1" + REDACTED, url)


def month_partitions(first_hour_end: str, last_hour_end: str) -> list[dict]:
    """Partition the inclusive UTC hour-end range by period month.

    Returns dicts with label, API start/end period strings and the expected hourly slot count.
    """
    start = pd.Timestamp(first_hour_end).tz_convert("UTC") if pd.Timestamp(first_hour_end).tzinfo else pd.Timestamp(first_hour_end, tz="UTC")
    end = pd.Timestamp(last_hour_end).tz_convert("UTC") if pd.Timestamp(last_hour_end).tzinfo else pd.Timestamp(last_hour_end, tz="UTC")
    parts = []
    cur = start
    while cur <= end:
        month_end = (cur + pd.offsets.MonthBegin(1)).normalize() - pd.Timedelta(hours=1)
        p_end = min(month_end, end)
        n = int((p_end - cur) / pd.Timedelta(hours=1)) + 1
        parts.append({
            "label": cur.strftime("%Y-%m"),
            "start": cur.strftime("%Y-%m-%dT%H"),
            "end": p_end.strftime("%Y-%m-%dT%H"),
            "expected_rows": n,
        })
        cur = p_end + pd.Timedelta(hours=1)
    return parts


@dataclass
class ApiClient:
    api_key: str
    route: str
    min_interval: float = 1.0
    backoff: tuple = (5, 20, 60)
    max_retry_after: float = 300
    session: requests.Session | None = None
    _last: float = 0.0

    def __post_init__(self):
        self.session = self.session or requests.Session()

    def get(self, params: dict) -> tuple[bytes, dict]:
        """GET with pacing and a capped retry schedule. Returns (raw bytes, request record)."""
        attempts = []
        for attempt in range(len(self.backoff) + 1):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            t0 = datetime.now(timezone.utc)
            try:
                resp = self.session.get(self.route, params={**params, "api_key": self.api_key}, timeout=60)
                status, body, headers = resp.status_code, resp.content, resp.headers
                url = redact(resp.url)
            except requests.RequestException as exc:  # network error
                status, body, headers, url = None, b"", {}, redact(self.route)
                attempts.append({"attempt": attempt, "error": type(exc).__name__, "at": t0.isoformat()})
            else:
                attempts.append({"attempt": attempt, "status": status, "at": t0.isoformat(),
                                 "ratelimit_remaining": headers.get("x-ratelimit-remaining")})
                if status == 200:
                    return body, {"url": url, "status": status, "retrieved_at_utc": t0.isoformat(),
                                  "bytes": len(body), "attempts": attempts}
                if status == 429:
                    ra = float(headers.get("retry-after", 0) or 0)
                    if ra > self.max_retry_after:
                        raise QuotaExhausted(f"rate limit exhausted; retry-after {ra:.0f}s exceeds cap")
                elif status is not None and status < 500:
                    raise AcquisitionError(f"HTTP {status} for {url}: {body[:300]!r}")
            if attempt < len(self.backoff):
                time.sleep(self.backoff[attempt])
        raise AcquisitionError(f"retries exhausted: {attempts}")


def api_params(respondent: str, metric: str, start: str, end: str, offset: int, length: int) -> dict:
    return {
        "frequency": "hourly",
        "data[0]": "value",
        "facets[respondent][]": respondent,
        "facets[type][]": metric,
        "start": start,
        "end": end,
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "offset": offset,
        "length": length,
    }


def parse_api_payload(raw: bytes) -> tuple[list[dict], dict]:
    payload = json.loads(raw)
    if "response" not in payload:
        raise AcquisitionError(f"unexpected payload keys {list(payload)}")
    r = payload["response"]
    return r.get("data", []), {"total": r.get("total"), "warnings": payload.get("response", {}).get("warnings")
                                or payload.get("warnings"), "apiVersion": payload.get("apiVersion"),
                                "dateFormat": r.get("dateFormat"), "frequency": r.get("frequency")}


def validate_partition(rows: list[dict], part: dict, respondent: str, metric: str, reported_total) -> dict:
    """Acquisition contract: reported count, returned rows, keys and grid must reconcile."""
    issues = []
    if reported_total is None or int(reported_total) != len(rows):
        issues.append(f"reported_total={reported_total} != returned={len(rows)}")
    periods = [r.get("period") for r in rows]
    if len(set(periods)) != len(periods):
        issues.append("duplicate period keys within partition")
    bad = [r for r in rows if r.get("respondent") != respondent or r.get("type") != metric]
    if bad:
        issues.append(f"{len(bad)} rows with unexpected respondent/type")
    if periods != sorted(periods):
        issues.append("periods not in ascending order")
    grid = pd.date_range(pd.Timestamp(part["start"] + ":00", tz="UTC"), pd.Timestamp(part["end"] + ":00", tz="UTC"), freq="h")
    expected = {t.strftime("%Y-%m-%dT%H") for t in grid}
    got = set(periods)
    missing = sorted(expected - got)
    extra = sorted(got - expected)
    if extra:
        issues.append(f"{len(extra)} periods outside partition grid")
    return {"returned_rows": len(rows), "reported_total": reported_total, "expected_slots": len(grid),
            "missing_slots": missing, "extra_periods": extra, "issues": issues,
            "contract_ok": not issues}


def fetch_partition(client: ApiClient, respondent: str, metric: str, part: dict, page_length: int,
                    out_dir: Path) -> dict:
    """Fetch one month partition (paged), persist raw bytes and a manifest. Resumable."""
    out_dir.mkdir(parents=True, exist_ok=True)
    man_path = out_dir / f"part_{part['label']}.manifest.json"
    if man_path.exists():
        man = json.loads(man_path.read_text())
        if man.get("contract_ok") and all((out_dir / p["file"]).exists() and file_sha256(out_dir / p["file"]) == p["sha256"]
                                          for p in man["pages"]):
            man["resumed"] = True
            return man
    rows: list[dict] = []
    pages = []
    offset, reported = 0, None
    while True:
        params = api_params(respondent, metric, part["start"], part["end"], offset, page_length)
        raw, rec = client.get(params)
        data, meta = parse_api_payload(raw)
        fname = f"part_{part['label']}_off{offset}.json"
        (out_dir / fname).write_bytes(raw)
        pages.append({**rec, "file": fname, "sha256": file_sha256(out_dir / fname), "offset": offset,
                      "returned": len(data), "meta": meta})
        reported = meta["total"]
        rows.extend(data)
        offset += len(data)
        if len(data) == 0 or offset >= int(reported or 0):
            break
        if len(pages) > 10:
            raise AcquisitionError("page cap exceeded")
    check = validate_partition(rows, part, respondent, metric, reported)
    man = {"partition": part, "respondent": respondent, "metric": metric, "pages": pages, **check,
           "rows_sha256": canonical_hash(rows), "resumed": False}
    man_path.write_text(json.dumps(man, indent=1))
    return man


def acquire_api(proto: dict, respondent: str, snapshot_id: str, api_key: str | None = None,
                session: requests.Session | None = None, log=print) -> dict:
    src = proto["source"]
    key = api_key or read_dotenv().get("EIA_API_KEY")
    if not key:
        raise AcquisitionError("EIA_API_KEY missing: put it in GridWatch/.env (ignored by git)")
    client = ApiClient(key, src["api_route"], src["min_request_interval_seconds"],
                       tuple(src["retry_backoff_seconds"]), src["max_retry_after_seconds"], session)
    out_dir = DATA_RAW / "eia_api" / snapshot_id / respondent
    parts = month_partitions(src["first_hour_end_utc"], src["last_hour_end_utc"])
    manifests = []
    for p in parts:
        m = fetch_partition(client, respondent, src["metric"], p, src["page_length"], out_dir)
        log(f"{p['label']}: rows={m['returned_rows']}/{m['expected_slots']} ok={m['contract_ok']} resumed={m['resumed']}")
        manifests.append(m)
    # source-mutation overlap re-check: refetch selected partitions and compare row hashes
    overlap = []
    for label in src["overlap_recheck_partitions"]:
        p = next(x for x in parts if x["label"] == label)
        rows = []
        off = 0
        while True:
            raw, rec = client.get(api_params(respondent, src["metric"], p["start"], p["end"], off, src["page_length"]))
            data, meta = parse_api_payload(raw)
            rows.extend(data)
            off += len(data)
            if not data or off >= int(meta["total"] or 0):
                break
        orig = next(m for m in manifests if m["partition"]["label"] == label)
        overlap.append({"label": label, "recheck_at_utc": rec["retrieved_at_utc"],
                        "original_rows_sha256": orig["rows_sha256"], "recheck_rows_sha256": canonical_hash(rows),
                        "identical": orig["rows_sha256"] == canonical_hash(rows)})
    summary = {"snapshot_id": snapshot_id, "respondent": respondent, "partitions": len(manifests),
               "returned_rows": sum(m["returned_rows"] for m in manifests),
               "expected_slots": sum(m["expected_slots"] for m in manifests),
               "all_contract_ok": all(m["contract_ok"] for m in manifests),
               "overlap_recheck": overlap,
               "raw_bytes": sum(p["bytes"] for m in manifests for p in m["pages"]),
               "requests": sum(len(m["pages"]) for m in manifests if not m["resumed"]) + len(overlap)}
    (out_dir / "acquisition_summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def load_api_rows(snapshot_id: str, respondent: str) -> pd.DataFrame:
    """Load persisted raw API pages (in deterministic partition/offset order) into a DataFrame."""
    d = DATA_RAW / "eia_api" / snapshot_id / respondent
    recs = []
    for man_path in sorted(d.glob("part_*.manifest.json")):
        man = json.loads(man_path.read_text())
        for p in sorted(man["pages"], key=lambda x: x["offset"]):
            raw = (d / p["file"]).read_bytes()
            if file_sha256(d / p["file"]) != p["sha256"]:
                raise AcquisitionError(f"checksum mismatch {p['file']}")
            data, _ = parse_api_payload(raw)
            for r in data:
                recs.append({**r, "partition": man["partition"]["label"], "source_file": p["file"],
                             "retrieved_at_utc": p["retrieved_at_utc"]})
    return pd.DataFrame(recs)


# ----------------------------------------------------------------------------- bulk CSV
BULK_COLS = ["Balancing Authority", "Data Date", "Hour Number", "Local Time at End of Hour",
             "UTC Time at End of Hour", "Demand Forecast (MW)", "Demand (MW)", "Demand (MW) (Imputed)",
             "Demand (MW) (Adjusted)"]


def fetch_bulk_extract(url: str, respondents, out_dir: Path, keep_national: bool = False) -> dict:
    """Stream one national six-month CSV, hash it, keep only the given respondents' rows.

    Returns {respondent: manifest}. Existing verified extracts are resumed."""
    if isinstance(respondents, str):
        respondents = [respondents]
    out_dir.mkdir(parents=True, exist_ok=True)
    name = url.rsplit("/", 1)[-1]
    result, todo = {}, []
    for resp in respondents:
        ext_path, man_path = out_dir / f"{resp}_{name}", out_dir / f"{resp}_{name}.manifest.json"
        if man_path.exists() and ext_path.exists():
            man = json.loads(man_path.read_text())
            if file_sha256(ext_path) == man["extract_sha256"]:
                result[resp] = {**man, "resumed": True}
                continue
        todo.append(resp)
    if not todo:
        return result
    t0 = datetime.now(timezone.utc)
    tmp = out_dir / (name + ".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        last_mod = r.headers.get("Last-Modified")
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    national_sha = file_sha256(tmp)
    national_bytes = tmp.stat().st_size
    kept = {resp: [] for resp in todo}
    with open(tmp, newline="", encoding="utf-8-sig") as fh:
        reader = csv.reader(fh)
        header = next(reader)
        idx = header.index("Balancing Authority")
        for row in reader:
            if row and row[idx] in kept:
                kept[row[idx]].append(row)
    if keep_national:
        tmp.rename(out_dir / name)
    else:
        tmp.unlink()
    for resp in todo:
        ext_path, man_path = out_dir / f"{resp}_{name}", out_dir / f"{resp}_{name}.manifest.json"
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header)
        w.writerows(kept[resp])
        ext_path.write_text(buf.getvalue())
        man = {"url": url, "retrieved_at_utc": t0.isoformat(), "last_modified": last_mod,
               "national_sha256": national_sha, "national_bytes": national_bytes,
               "national_retained": keep_national, "respondent": resp, "extract_rows": len(kept[resp]),
               "extract_file": ext_path.name, "extract_sha256": file_sha256(ext_path), "header": header,
               "resumed": False}
        man_path.write_text(json.dumps(man, indent=1))
        result[resp] = man
    return result


def load_bulk_extracts(respondent: str) -> pd.DataFrame:
    d = DATA_RAW / "eia_bulk"
    frames = []
    for man_path in sorted(d.glob(f"{respondent}_*.manifest.json")):
        man = json.loads(man_path.read_text())
        df = pd.read_csv(d / man["extract_file"], dtype=str, keep_default_na=False)
        df["bulk_file"] = man["url"].rsplit("/", 1)[-1]
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
