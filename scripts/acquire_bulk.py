"""Download EIA-930 six-month bulk files transiently and keep one respondent's rows."""
import json
import sys

from gridwatch.acquire import fetch_bulk_extract
from gridwatch.config import DATA_RAW, protocol

respondent = sys.argv[1] if len(sys.argv) > 1 else protocol()["region"]["provisional"]
b = protocol()["source"]["bulk_reconciliation"]
out = DATA_RAW / "eia_bulk"
res = []
for year, half in b["files"]:
    url = b["url_template"].format(year=year, half=half)
    m = fetch_bulk_extract(url, respondent, out)
    print(url.rsplit("/", 1)[-1], m["national_bytes"], m["extract_rows"], m["resumed"], flush=True)
    res.append({k: m[k] for k in ("url", "retrieved_at_utc", "last_modified", "national_sha256",
                                  "national_bytes", "extract_rows", "extract_sha256", "resumed")})
(out / f"{respondent}_bulk_summary.json").write_text(json.dumps(res, indent=1))
