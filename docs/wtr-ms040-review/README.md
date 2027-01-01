# WTR Main Brain — MS040 real provider telemetry / admission checkpoint

2027-01-01 Asia/Bangkok. Continues MS039 / PR #132 comment 8270285701.
No new synthetic audit. **Actual provider observations obtained; current
consistent source copy and zero-paid migration admission still BLOCKED.**
No migration, real index DDL, deployment, source SQL, token creation,
upstream refresh or source data deletion. Production RELEASE HOLD.
EA2 401/HAR skipped per Owner.

## Exact live and repo identity

- Review parent `7be2895f4e2d4603f55d83c432ee60fc1984c443`,
  tree `0a6ee035997f7f04188e5b87ab842a1113469746`.
- DEV `codex/dev-recovery-contract-v2` at
  `28d3c2259fb27325523dc4495194e02fb4715659`. Main at
  `39df260b214526c398e92e12444b5e144510812b`.
- **Independent current Cloudflare management API read**: latest DEV
  deployment `dc1fba4b-cf53-4926-bfb0-bb2bd400a6c4`, created
  Dec 31 13:20:21 UTC (20:20:21 Bangkok), Worker version
  `8419ff88-8a69-4940-8f34-c92486f04603` traffic 100%. The exact version
  in MS031 is still active at MS040 observation. Previously recorded Hosted
  1286/1286 and DEV #813 1150/1150; not rerun for this evidence note.

## New actual Turso DEV usage

GitHub Billing Overview on account owner displayed GitHub Free, January
1–31 2027, Actions billable spend USD 0, total included compute USD 12,
compute consumed USD 0, storage 0/0.5 GB, prior to dispatch. This admits
one existing bounded standard Ubuntu workflow within included usage;
provider plan/remaining budget is separate. No post-run invoice check,
paid purchase or account setting change.

Exactly one dispatch of the previously authorized GET-only workflow
`Turso Live State Readonly`, branch `evidence/wtr-ms027-turso-usage-readonly`
head `127a558805c719ce22e3f8999df8c72201ff5c3b`, workflow blob
`139c74cb658f29ef4b8967cfeb85ae34658eb4c1`, timeout 2 minutes.
[Run #13](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53079565391)
and [job](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53079565391/job/164365810034)
confirmed success via browser and GitHub connector; workflow output read
from the actual expanded step in browser. HTTP 200, read start 03:02:43.745
UTC, response finished 03:02:44.161 UTC (10:02:44.161 Bangkok).
The 416 ms covers the metadata endpoint observation, not report/DB latency.

| Metric | Current DEV database | Prior Dec 31 20:04:45 Bangkok (MS029) |
|---|---:|---:|
| Rows Read | 3,453,306 | 1,329,755,014 |
| Rows Written | 2,027 | 1,657,085 |

All four numeric paths in current provider response agree; one instance.
Report the total once, do not sum the mirrored paths. Official API
[Retrieve Database Usage](https://docs.turso.tech/api-reference/databases/usage)
states omitted date parameters query the current calendar month.
The two samples span the month boundary; **do not subtract them or claim
the decline is a performance improvement**. This is database-scoped
cumulative period usage, not per-report cost or all-organization usage.
No storage-byte value in the emitted whitelist, only field presence.
No application SQL; one provider metadata GET, zero app writes, upstream
calls, token mint, Production touch. No retries/second dispatch.

Last prior org snapshot in MS027 reported Developer plan on Dec 31.
Current account plan, account-wide quota, current DB bytes and actual
export egress/capacity not verified. Current dashboard sign-in page
requires authentication. No login attempt, scope expansion or secret
exposure. Public [Turso pricing](https://turso.tech/pricing) Free plan
reference 500 million read and 10 million written monthly, 5 GB storage;
not evidence of user plan or remaining allowance. Historical December
DEV alone had more than the public Free read allowance; cannot infer the
billing amount or current plan from that fact. Do not switch the plan or
commit any paid cost. An account-level verified budget is still required.

## New existing Cloudflare observations

Read-only management API and historical GraphQL analytics (not direct Worker
traffic, SQL queries or application requests). GraphQL POST is a read-only
query, no mutation. Data and dates below are as returned. Adaptive/dataset
aggregates can be sampled or delayed. Full UTC day includes older DEV versions.

| Worker window (UTC) | Invocations | Subrequests | Runtime errors | CPU p50/p99 (raw API units) |
|---|---:|---:|---:|---:|
| 2026-12-31 00:00–23:59:59 | 9,186 | 30,920 | 4 | 7117 / 30185 |
| 2026-12-31 13:21–23:59:59 | 3,674 | 12,904 | 1 | 7526 / 30060 |

Second window begins after the verified switch, not a per-version
filter. First status breakdown: success 9,133; script exception 4;
client disconnected 42; response stream disconnected 7. Second: success
3,655; script exception 1; client disconnected 16; stream disconnected 2.
Totals reconcile. Runtime exception count is not end-user HTTP/report
success, no root cause attributed, CPU is not wall-clock DB/report latency.
No claim of 100% reliability. No new origin diagnostic query; prior MS031
actual NE1 sample remains cold 16.661s / warm 0.087s, 172,002 adapter-reported
rows read including 145,665 history lookup rows (13.110s), not provider billing.
Prior 1,653 trips across seven headings is UI observation only, not full
actual source reconciliation. Jan 1 seven-day coverage not measured.

D1 account inventory: five databases, aggregate 2,474,639,360 bytes
(2.475 decimal GB / 2.305 GiB). Existing MS033 restore and qualification
copies 310,341,632 and 310,329,344 bytes; old hybrid pilot 1,782,689,792;
existing WTR dev DB 66,830,336; one other account D1 4,448,256. All five
provider num_tables values were 0 in list metadata; do not infer empty
DBs or restore validity. No direct queries, no D1 changes. Public Free
[limits](https://developers.cloudflare.com/d1/platform/limits/) and
[pricing](https://developers.cloudflare.com/d1/platform/pricing/) cite
500 MB per DB / 5 GB total and 5M read / 100k written per day. Conditional
difference 2,525,360,640 bytes to 5 GB is arithmetic only, not available
capacity: plan not verified, old pilot itself exceeds current public
Free per-DB limit, actual new source/indices/temp/backup/catch-up unknown.
No deletion of old pilot/restore/qual or other resource.

D1 analytics date filter Dec 31 to Jan 1 returned only one group for
other-account D1 (Dec 31 5,694 rows read, 0 rows written, 12 read queries,
0 write queries). No Jan 1 group; absence is unknown, not zero. These are
D1 metrics, not current DEV Turso rows or definite billing headroom.

Existing project R2 archive bucket `wtr-dev-7day-archive-20261201`,
account has two buckets, project bucket at Dec 31 23:50 UTC:
58 objects, 182,899,921 payload bytes and 2,494 metadata bytes,
0 upload count. Dec 31 operations 3 ListObjects and 6 GetObject,
historical only. These numbers are metadata and aggregation, not evidence
of a current backup, all seven days, retention compliance or restore.
No object read/list initiated. Account subscription GET returned **HTTP
403** with Billing Read permission absent; account plan/cost not established.

## Exit criteria / next work (MS041)

**New facts**: actual live version, current month Turso DEV counters, current
D1 inventory, observed prior UTC Worker/D1/R2 analytics, and current
GitHub included-runner budget. Actual project account quota and real current
source copy unresolved. No repeated synthetic tests simply to increase counts.

1. For the remaining gate, obtain authorized independent current DEV frozen
   copy with exact provenance and consistent main/WAL/log/receipt or supported
   equivalent, then use MS034 normalization and MS033 preflight locally. An
   authenticated provider dashboard/account-level usage receipt is required
   for current Turso plan/remaining read-write/storage/egress; Cloudflare
   account plan/usage or owner-provided private receipt (do not grant broader
   write permissions) required for admission. Do not place raw DB, credentials,
   personal data, account identifiers or billing profile in GitHub.
   Existing narrow GET meter is not export/token authority.
2. Compare full actual per-HUB/day manifests and open/cross-date dependencies,
   exact source row IDs and content, candidate indexes + source writes/storage
   overhead; measure actual cold/warm latency and Rows Read/Write for
   constrained workload if budget proven. Resolve MS039 >5000 through
   provider-bounded exact pagination when needed; do not ship sentinel-only as
   final complete report. Keep MS039 review-only until integrated,
   Hosted-qualified and separately DEV-accepted.
3. Jan 1 initial seed Dec31/Jan1/Jan2 BKK plus necessary older open/linked
   dependencies. Seven previous calendar days Dec25–31 immediately available
   via retained Turso read path from day one, tomorrow separate, D1 rolling
   7 plus backup/R2 archive. No real schema/migration/cutover before real gates
   and Owner approval. Preserve 4s status, accepted cards/Proof/ordering,
   filters, Excel/table capture, daily summary and historical report.
4. Production RELEASE HOLD. Do not use old snapshot or account-level analytics
   to falsely attest real parity. No new paid service; one included workflow
   runner only; this is not a guarantee of account invoices.
