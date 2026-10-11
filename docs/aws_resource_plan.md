# AWS S3 resource plan (polished gate) — awaiting separate approval

Status: **pending approval**. No AWS resource has been created and no AWS credential has been used by this
project. The earlier CivicLens approval does not cover this; the root-authenticated `CIVICLENS` profile will
not be used.

## Purpose

Demonstrate bounded, verifiable artifact preservation: upload a small bundle of GridWatch evidence, download it
again, verify SHA-256 for every object, verify access denials, then delete everything. No compute, training,
endpoint, website or public object. Local reproduction never depends on AWS.

## Resources (exactly one bucket)

| Item | Plan |
|---|---|
| Region | us-east-1 |
| Bucket | `gridwatch-artifacts-<8 random hex>` (S3 Standard), prefix `gridwatch/v1/` |
| Volume | ≤ 0.5 GB total (expected ≈ 10–20 MB), ≤ 200 objects |
| Requests | ≤ 1,000 PUT/COPY/POST/LIST-class, ≤ 2,000 GET/HEAD-class |
| Retention | Deleted in the same session after verification (target < 1 hour; never > 7 days) |
| Contents | data manifest + quality report, configs/locks, score tables, test forecast ledgers (Parquet), interval table, figures, model cards, MLflow run index; **no** credentials, account evidence, model weights or raw API keys |

## Security configuration

All four Block Public Access settings on; Object Ownership `BucketOwnerEnforced` (ACLs disabled); default SSE-S3;
bucket policy denying any request with `aws:SecureTransport = false`; lifecycle rule aborting incomplete multipart
uploads after 1 day; versioning off (content-addressed keys give application-level immutability — not WORM/Object
Lock); no replication, acceleration, CloudTrail data events, inventory or KMS.

## Identity (non-root, least privilege)

The user creates, in the AWS console (I never see or request secrets):
1. IAM user `gridwatch-s3-operator`, **no console password**, attached inline policy
   [configs/aws/gridwatch_s3_operator_policy.json](../configs/aws/gridwatch_s3_operator_policy.json): bucket-level
   actions only on `gridwatch-artifacts-*`, `ListBucket` only for prefix `gridwatch/v1/`, object actions only under
   `gridwatch/v1/*`. No IAM, billing or other-service permissions. (Short-lived federation/SSO is preferred if the
   account has IAM Identity Center; the IAM-user route is the documented fallback.)
2. One access key, stored only via `aws configure --profile gridwatch-s3` on this Mac (`~/.aws/credentials`, outside
   the repository).
The script refuses to run if the caller ARN ends in `:root` or the profile is not `gridwatch-s3`.

## Verification steps (scripts/s3_roundtrip.py)

1. Caller identity check (ARN recorded with the account ID redacted).
2. Create bucket + security configuration above; read each setting back.
3. Upload the bundle under `gridwatch/v1/<sha256-prefix>/…`; record object count and bytes.
4. List and download every object to a fresh local directory; SHA-256 must equal the local source for every object.
5. Denial probes: anonymous HTTPS GET of an object → 403; HTTP (non-TLS) request → denied by bucket policy;
   PUT outside `gridwatch/v1/` → AccessDenied; listing outside the prefix → AccessDenied.
6. Cleanup: delete all objects, confirm no multipart uploads remain, delete the bucket, confirm `HeadBucket` → 404.
7. Write `evidence/aws/s3_roundtrip_ledger.json` (redacted) with requests, bytes, timings and the estimate below.

After the run, the user deletes the access key and the IAM user (or disables the key immediately) and later checks
the Bills page for gross usage, credits and net charge once billing settles (typically within 24–48 hours).

## Cost (prices rechecked 2026-10-11; `evidence/aws/aws_price_recheck.json`)

Live us-east-1 offer files: S3 version 20260928230416 — Standard storage $0.023/GB-month (first 50 TB), Tier-1
requests $0.005 per 1,000, Tier-2 $0.0004 per 1,000; data transfer version 20260916132208 — internet egress $0.09/GB
beyond the account-wide free allowance.

| Component | Worst case at the caps | Expected |
|---|---:|---:|
| Storage 0.5 GB × 7 days | $0.0027 | < $0.0001 (20 MB × 1 h) |
| Tier-1 requests (1,000) | $0.0050 | ≈ $0.0005 |
| Tier-2 requests (2,000) | $0.0008 | ≈ $0.0001 |
| Egress 0.5 GB if no free allowance remains | $0.0450 | ≈ $0.0018 |
| **Total** | **≈ $0.054** | **< $0.01** |

Proposed activity ceiling: **$1** (agent-enforced via the caps above; not an AWS hard spending cap — AWS Budgets
alerts are notifications only). Free-plan status and remaining credits cannot be checked without account access; the
user should confirm them in the Billing console without upgrading the plan. Taxes and account-specific credits are
excluded from the estimate.
