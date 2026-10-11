"""Download EIA-930 six-month bulk files transiently and keep the given respondents' rows."""
import json
import sys

from gridwatch.acquire import fetch_bulk_extract
from gridwatch.config import DATA_RAW, protocol

respondents = sys.argv[1].split(",") if len(sys.argv) > 1 else [protocol()["region"]["provisional"]]
b = protocol()["source"]["bulk_reconciliation"]
out = DATA_RAW / "eia_bulk"
summary = {r: [] for r in respondents}
for year, half in b["files"]:
    url = b["url_template"].format(year=year, half=half)
    res = fetch_bulk_extract(url, respondents, out)
    for r, m in res.items():
        print(r, url.rsplit("/", 1)[-1], m["national_bytes"], m["extract_rows"], m["resumed"], flush=True)
        summary[r].append({k: m[k] for k in ("url", "retrieved_at_utc", "last_modified", "national_sha256",
                                             "national_bytes", "extract_rows", "extract_sha256", "resumed")})
for r, items in summary.items():
    (out / f"{r}_bulk_summary.json").write_text(json.dumps(items, indent=1))
