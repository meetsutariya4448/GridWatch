import json

import pytest

from gridwatch import acquire


def test_month_partitions_cover_inclusive_grid(proto):
    parts = acquire.month_partitions(proto["source"]["first_hour_end_utc"], proto["source"]["last_hour_end_utc"])
    assert len(parts) == 59
    assert sum(p["expected_rows"] for p in parts) == proto["source"]["expected_slots"] == 42361
    assert parts[0]["start"] == "2021-12-01T00" and parts[-1] == {"label": "2026-10", "start": "2026-10-01T00",
                                                                  "end": "2026-10-01T00", "expected_rows": 1}
    assert {p["label"]: p["expected_rows"] for p in parts}["2024-02"] == 696  # leap February


def _rows(periods, resp="ERCO", typ="D"):
    return [{"period": p, "respondent": resp, "type": typ, "value": "1"} for p in periods]


PART = {"label": "2024-01", "start": "2024-01-01T00", "end": "2024-01-01T03", "expected_rows": 4}
FULL = ["2024-01-01T00", "2024-01-01T01", "2024-01-01T02", "2024-01-01T03"]


def test_partition_contract_accepts_complete():
    assert acquire.validate_partition(_rows(FULL), PART, "ERCO", "D", "4")["contract_ok"]


@pytest.mark.parametrize("rows,total,why", [
    (_rows(FULL[:3]), "4", "truncated page"),
    (_rows(FULL + ["2024-01-01T03"]), "5", "repeated key"),
    (_rows(FULL[:3] + ["2024-01-01T05"]), "4", "outside grid"),
    (_rows(FULL, resp="ERCOT_AGG"), "4", "aggregate respondent mixed in"),
    (_rows(FULL[::-1]), "4", "non-deterministic ordering"),
])
def test_partition_contract_rejects(rows, total, why):
    assert not acquire.validate_partition(rows, PART, "ERCO", "D", total)["contract_ok"], why


class FakeResp:
    def __init__(self, payload, status=200, headers=None):
        self.content = json.dumps(payload).encode()
        self.status_code = status
        self.headers = headers or {}
        self.url = "https://api.eia.gov/x?api_key=SECRET123&frequency=hourly"


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


def test_fetch_partition_detects_truncation_and_redacts(tmp_path):
    payload = {"response": {"total": "4", "data": _rows(FULL[:3])}}
    sess = FakeSession([FakeResp(payload), FakeResp({"response": {"total": "4", "data": []}})])
    client = acquire.ApiClient("SECRET123", "https://api.eia.gov/x", min_interval=0, backoff=(), session=sess)
    man = acquire.fetch_partition(client, "ERCO", "D", PART, 5000, tmp_path)
    assert not man["contract_ok"]
    blob = "".join(p.read_text() for p in tmp_path.glob("*.json"))
    assert "SECRET123" not in blob and "REDACTED" in man["pages"][0]["url"]


def test_retries_are_capped_and_quota_stops(tmp_path):
    sess = FakeSession([FakeResp({}, 500)] * 3)
    client = acquire.ApiClient("k", "https://x", min_interval=0, backoff=(0, 0), session=sess)
    with pytest.raises(acquire.AcquisitionError):
        client.get({})
    assert sess.calls == 3  # 1 + 2 retries, no unbounded loop
    sess = FakeSession([FakeResp({}, 429, {"retry-after": "20000"})])
    client = acquire.ApiClient("k", "https://x", min_interval=0, backoff=(0, 0), session=sess)
    with pytest.raises(acquire.QuotaExhausted):
        client.get({})
    assert sess.calls == 1
