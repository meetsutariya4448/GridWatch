"""Approved-only S3 artifact round trip with permission probes and verified cleanup.

Requires: explicit user approval of docs/aws_resource_plan.md and a non-root AWS CLI profile `gridwatch-s3`
scoped by configs/aws/gridwatch_s3_operator_policy.json. Never prints or stores credentials.

usage: s3_roundtrip.py --approved
"""
import hashlib
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE, REGION, PREFIX = "gridwatch-s3", "us-east-1", "gridwatch/v1"
MAX_BYTES, MAX_OBJECTS = 500 * 10**6, 200
BUNDLE = ["data/processed/data_manifest_snap_20261011.json", "data/processed/quality_report_ERCO_snap_20261011.json",
          "configs/protocol.yaml", "configs/locked_selection.yaml", "configs/locked_calibration.yaml",
          "reports/tables", "reports/figures", "reports/model_cards.md", "reports/executive_memo.md",
          "evidence/mlflow_run_index.csv", "artifacts/forecasts/test", "artifacts/intervals/intervals_test2026.parquet"]
COUNT = {"tier1": 0, "tier2": 0}


def aws(*args, tier=None, check=True):
    if tier:
        COUNT[tier] += 1
    r = subprocess.run(["aws", "--profile", PROFILE, "--region", REGION, "--output", "json", *args],
                       capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {r.stderr.strip()[:300]}")
    return r


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def files():
    out = []
    for item in BUNDLE:
        p = ROOT / item
        out += sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p]
    return out


def main():
    if "--approved" not in sys.argv:
        sys.exit("refusing: run only after explicit approval of docs/aws_resource_plan.md")
    ledger = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "region": REGION, "checks": []}

    def check(name, ok, **d):
        ledger["checks"].append({"check": name, "passed": bool(ok), **d})
        print(("PASS " if ok else "FAIL ") + name, flush=True)

    ident = json.loads(aws("sts", "get-caller-identity").stdout)
    arn = ident["Arn"]
    check("caller is not root", not arn.endswith(":root"), arn_redacted=arn.replace(ident["Account"], "<account>"))
    if arn.endswith(":root"):
        sys.exit("root credentials refused")
    src = files()
    total = sum(p.stat().st_size for p in src)
    check("bundle within caps", total <= MAX_BYTES and len(src) <= MAX_OBJECTS, objects=len(src), bytes=total)
    bucket = f"gridwatch-artifacts-{secrets.token_hex(4)}"
    ledger["bucket_redacted"] = bucket[:-8] + "<suffix>"
    created = False
    try:
        aws("s3api", "create-bucket", "--bucket", bucket, tier="tier1")
        created = True
        aws("s3api", "put-public-access-block", "--bucket", bucket, "--public-access-block-configuration",
            "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true", tier="tier1")
        aws("s3api", "put-bucket-ownership-controls", "--bucket", bucket, "--ownership-controls",
            '{"Rules":[{"ObjectOwnership":"BucketOwnerEnforced"}]}', tier="tier1")
        aws("s3api", "put-bucket-encryption", "--bucket", bucket, "--server-side-encryption-configuration",
            '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}', tier="tier1")
        policy = {"Version": "2012-10-17", "Statement": [{"Sid": "DenyInsecureTransport", "Effect": "Deny", "Principal": "*",
                  "Action": "s3:*", "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
                  "Condition": {"Bool": {"aws:SecureTransport": "false"}}}]}
        aws("s3api", "put-bucket-policy", "--bucket", bucket, "--policy", json.dumps(policy), tier="tier1")
        aws("s3api", "put-bucket-lifecycle-configuration", "--bucket", bucket, "--lifecycle-configuration",
            '{"Rules":[{"ID":"abort-mpu","Status":"Enabled","Filter":{"Prefix":""},"AbortIncompleteMultipartUpload":{"DaysAfterInitiation":1}}]}',
            tier="tier1")
        pab = json.loads(aws("s3api", "get-public-access-block", "--bucket", bucket, tier="tier2").stdout)
        check("all Block Public Access settings on", all(pab["PublicAccessBlockConfiguration"].values()))
        own = json.loads(aws("s3api", "get-bucket-ownership-controls", "--bucket", bucket, tier="tier2").stdout)
        check("ACLs disabled (BucketOwnerEnforced)", own["OwnershipControls"]["Rules"][0]["ObjectOwnership"] == "BucketOwnerEnforced")
        # upload
        keymap = {}
        t0 = time.perf_counter()
        for p in src:
            rel = p.relative_to(ROOT).as_posix()
            key = f"{PREFIX}/{rel}"
            aws("s3api", "put-object", "--bucket", bucket, "--key", key, "--body", str(p),
                "--metadata", f"sha256={sha(p)}", tier="tier1")
            keymap[key] = (p, sha(p))
        ledger["upload_seconds"] = time.perf_counter() - t0
        listed = json.loads(aws("s3api", "list-objects-v2", "--bucket", bucket, "--prefix", f"{PREFIX}/", tier="tier1").stdout)
        lkeys = {o["Key"]: o["Size"] for o in listed.get("Contents", [])}
        check("listed objects equal uploaded objects", set(lkeys) == set(keymap), objects=len(lkeys), bytes=sum(lkeys.values()))
        # download and verify
        dl = Path(tempfile.mkdtemp(prefix="gridwatch_s3_dl_"))
        t0 = time.perf_counter()
        bad = []
        for key, (p, h) in keymap.items():
            out = dl / key
            out.parent.mkdir(parents=True, exist_ok=True)
            aws("s3api", "get-object", "--bucket", bucket, "--key", key, str(out), tier="tier2")
            if sha(out) != h:
                bad.append(key)
        ledger["download_seconds"] = time.perf_counter() - t0
        check("every downloaded object matches local SHA-256", not bad, verified=len(keymap) - len(bad), mismatches=bad)
        shutil.rmtree(dl)
        # denial probes
        some_key = next(iter(keymap))
        try:
            urllib.request.urlopen(f"https://{bucket}.s3.amazonaws.com/{some_key}", timeout=20)
            anon = False
        except urllib.error.HTTPError as e:
            anon = e.code == 403
        COUNT["tier2"] += 1
        check("anonymous HTTPS GET denied (403)", anon)
        r = aws("s3api", "get-object", "--bucket", bucket, "--key", some_key, "/dev/null",
                "--endpoint-url", "http://s3.us-east-1.amazonaws.com", check=False, tier="tier2")
        check("plain-HTTP request denied by bucket policy", r.returncode != 0 and "AccessDenied" in r.stderr)
        r = aws("s3api", "put-object", "--bucket", bucket, "--key", "outside/probe.txt", "--body", str(src[0]), check=False, tier="tier1")
        check("PUT outside project prefix denied", r.returncode != 0 and "AccessDenied" in r.stderr)
        r = aws("s3api", "list-objects-v2", "--bucket", bucket, "--prefix", "outside/", check=False, tier="tier1")
        check("LIST outside project prefix denied", r.returncode != 0 and "AccessDenied" in r.stderr)
    finally:
        if created:
            for key in json.loads(aws("s3api", "list-objects-v2", "--bucket", bucket, "--prefix", f"{PREFIX}/", tier="tier1").stdout
                                  or "{}").get("Contents", []):
                aws("s3api", "delete-object", "--bucket", bucket, "--key", key["Key"])
            mpu = json.loads(aws("s3api", "list-multipart-uploads", "--bucket", bucket, tier="tier1").stdout or "{}")
            check("no incomplete multipart uploads remain", not mpu.get("Uploads"))
            aws("s3api", "delete-bucket", "--bucket", bucket)
            r = aws("s3api", "head-bucket", "--bucket", bucket, check=False, tier="tier2")
            g = aws("s3api", "get-bucket-location", "--bucket", bucket, check=False, tier="tier2")
            check("bucket deleted (HeadBucket 404 and NoSuchBucket)", r.returncode != 0 and "404" in r.stderr
                  and "NoSuchBucket" in g.stderr, head_bucket_error=r.stderr.strip()[-80:], location_error=g.stderr.strip()[-80:])
            priv = ROOT / "evidence" / "aws" / "private"
            priv.mkdir(parents=True, exist_ok=True)
            (priv / "bucket_name.txt").write_text(bucket + "\n")  # local only; evidence/aws/private is git-ignored
    gb = sum(p.stat().st_size for p in src) / 1e9
    ledger.update({"requests": COUNT, "objects": len(src), "bytes": sum(p.stat().st_size for p in src),
                   "estimated_usd": {"storage": gb * 0.023 / 30 / 24, "tier1": COUNT["tier1"] * 0.005 / 1000,
                                     "tier2": COUNT["tier2"] * 0.0004 / 1000, "egress_if_no_free_allowance": gb * 0.09},
                   "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                   "billing_follow_up": "check Bills page for gross usage, credits and net charge after settlement",
                   "all_passed": all(c["passed"] for c in ledger["checks"])})
    (ROOT / "evidence" / "aws").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "aws" / "s3_roundtrip_ledger.json").write_text(json.dumps(ledger, indent=1))
    print("ALL PASSED" if ledger["all_passed"] else "SOME CHECKS FAILED")


if __name__ == "__main__":
    main()
