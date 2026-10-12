# AWS S3 round trip: execution, cost and cleanup ledger

**Approval:** the user approved `docs/aws_resource_plan.md` on 2026-10-11 and created the non-root profile
`gridwatch-s3` (IAM user `gridwatch-s3-operator`, scoped inline policy `configs/aws/gridwatch_s3_operator_policy.json`).
No secrets were shared in chat, and the root `CIVICLENS` profile was not used. The first attempt stopped before any AWS
call because the profile did not exist yet; nothing was created then.

**Execution:** 2026-10-12 00:00:47 → 00:03:16 UTC (`scripts/s3_roundtrip.py --approved`;
`evidence/aws/s3_roundtrip_ledger.json`).

| Check | Result |
|---|---|
| Caller is not root (ARN recorded with account ID redacted) | passed |
| Bundle within caps: 58 objects, 18,871,295 bytes (cap 200 objects / 0.5 GB) | passed |
| Bucket `gridwatch-artifacts-<random>` in us-east-1: all four Block Public Access settings on (read back) | passed |
| Object Ownership BucketOwnerEnforced, ACLs disabled (read back) | passed |
| Default SSE-S3, HTTPS-only bucket policy, abort-incomplete-multipart lifecycle rule | applied (API success) |
| Listed objects equal uploaded objects (58) | passed |
| All 58 downloaded objects match local SHA-256 | passed |
| Anonymous HTTPS GET → 403 | passed |
| Plain-HTTP request denied by bucket policy | passed |
| PUT outside `gridwatch/v1/` → AccessDenied | passed |
| LIST outside `gridwatch/v1/` → AccessDenied | passed |
| No incomplete multipart uploads remain | passed |
| All objects deleted; `DeleteBucket` returned success; `HeadBucket` afterwards failed | passed (see note) |

**Cleanup verification note:** in this run, the `HeadBucket` failure code was not recorded, and the random bucket name
was redacted and not kept, so the deleted name cannot be re-probed. Supporting evidence:
- `DeleteBucket` succeeded; the script raises on any API error.
- A follow-up probe with the same identity showed a non-existent `gridwatch-artifacts-*` bucket returns
  `404` / `NoSuchBucket`, not 403. A failed `HeadBucket` is therefore consistent with deletion.

The script now records both error codes and keeps the bucket name in a git-ignored local file for any future run.
**User check:** confirm in the S3 console that no `gridwatch-artifacts-*` bucket exists.

## Requests, volume and estimated cost (list prices rechecked 2026-10-11)

| Component | Usage | Estimated USD |
|---|---|---:|
| Tier-1 requests (PUT/LIST/config) | 69 | 0.000345 |
| Tier-2 requests (GET/HEAD-class) | 63 | 0.000025 |
| Storage (18.9 MB for under 1 hour) | ≈ 0.019 GB × 2.5 min | < 0.000001 |
| Internet egress (download of 18.9 MB), only if no free allowance remains | 0.0189 GB | ≤ 0.0017 |
| DELETE requests | 58 objects + bucket | 0 (free) |
| **Total estimate** | | **≤ $0.0021** |

The estimate is not the bill, and it excludes taxes and credits. The $1 activity ceiling was an agent-enforced limit,
not an AWS hard cap. **Actual gross charge, credits and net charge are still pending**: check the Bills page after
settlement (24–48 hours). Free-plan status was not inspected by the agent.

## Remaining resources and user follow-ups

- AWS bucket and objects: deleted (above).
- **IAM user `gridwatch-s3-operator` and its access key still exist.** The agent has no IAM permissions and did not
  delete them. Delete the access key and the user in the IAM console, then remove the `gridwatch-s3` section from
  `~/.aws/credentials` and `~/.aws/config`.
- Billing follow-up as above.
