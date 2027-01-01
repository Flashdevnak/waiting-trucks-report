# WTR Main Brain — MS041 authenticated Turso evidence and targeted index checkpoint

2027-01-01 Asia/Bangkok. Continue MS040, PR #132 comment 8271752974.
**Actual dashboard admission evidence obtained; consistent source copy NOT
VERIFIED; real-copy qualification and migration remain BLOCKED.**
Production RELEASE HOLD. No new paid commitment, live DDL, application SQL,
cutover, source deletion, token creation, source refresh or EA2 401/HAR
reinvestigation. Existing subscription untouched. The export click may have
initiated provider work; its result is not verified.

## Identity and actual provider evidence

Review parent `637b45f6b33d90a1ced8a4841f4aacff34e7ebed`, tree
`77ec9514aa2238c6bd4c6d4ff172fac827d46c88`; DEV HEAD
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b` reverified before work.
Last MS040 current Worker version `8419ff88-8a69-4940-8f34-c92486f04603`
100% DEV; not remeasured this turn. Prior Hosted 1286/1286 and DEV #813
1150/1150 are inherited, not newly run.

After Owner completed sign-in, authenticated Turso dashboard displayed
one visible active SQLite DEV database. No billing account identifier,
invoice link, session data, raw source rows or credential in evidence.
Dashboard values are an observed point-in-time UI read, asynchronously
sampled/rounded; not a provider API response captured at a shared timestamp.

| Scope/observation | Read | Write | Storage |
|---|---:|---:|---:|
| DEV database list | 4,537,286 | 2,097 | 2.16 GB |
| DEV overview, subsequent observation | 4,682,883 | 2,100 | 2.16 GB |
| Account analytics usage | 4.54M / 2.50B | 2.10K / 25M | 7.98 GB / 9 GB |

Both database views showed zero sync bytes/embedded sync count respectively;
account sync usage 0 B / 10 GB. Actual existing plan Developer monthly,
Overages OFF. Dashboard displayed current spending and next invoice
USD 5.99 each, cycle Dec 10 2026–Jan 1 2027. This is **existing paid service**,
not a free account or new spending approval. Do not change payment,
subscription or overage settings. Account storage approximately 88.7% of
included cap, rounded headroom ~1.02 GB; database alone ~2.16 GB.
Do not attempt an additional full-size cloud clone on that arithmetic
headroom. Do not infer why account storage exceeds the visible DB size.
Read/write headroom is based on rounded UI values, not a real workload
budget or permission for full scans. No post-export usage/invoice check.
[Official pricing](https://turso.tech/pricing).

## Actual UTC-today workload ranking

Account Top Databases Today (UTC): 5.43K queries; avg query 77.9 ms;
avg reads 835.90, avg writes 0.39; inbound 33.63 MB, outbound 536.21 MB;
storage 2.16 GB and zero sync. The Top Queries view showed:

| Visible query family | Calls | Average time | Average rows read | Total rows read | Total query time |
|---|---:|---:|---:|---:|---:|
| WITH canonical AS (latest_rowid, route_id, payload_json...) | 34 | 12.53 s | 124.69K | 4.24M | 7.1 min |
| SELECT MAX(timestamp) AS synced_at FROM audit_log WHERE action='SYNC_MS_ROUTES' AND record_id=? | 2 | 2.58 s | 195.80K | 391.60K | 5.15 s |
| SELECT r.*, h.payload_json AS route_history_payload FROM ms_routes... | 45 | 56.2 ms | 1.92K | 86.57K | 2.53 s |
| HUB UNION family | 8 | 22.8 ms | 1.63K | 13.03K | not captured |

Top two queries recorded zero rows written. Do not add top-query aggregates
to account totals, calculate exact percentages or assert same sampling/period
as database counters. Not a per-report benchmark or p95. MS031 actual report
cold/warm (16.661s/0.087s) remains distinct; 172,002 adapter reads including
145,665 report-history lookup rows. The dashboard top query is a separate
observed query family, **not evidence that P3 and report history are the same
SQL or that all P3 CPU is attributable to user requests**.

### New source attribution and prioritization

Exact review-tree source hashes independently matched the local files:
`.github/dev-tools/bus-time-hot-lane-v14-runtime.mjs` blob
`c2cd26ba5e5aed86142758f616a39989403f5bb6`;
`worker/src/index.js` blob `cff377eb07d7465ec3674118f62dd4bf60bd799c`.
The visible WITH canonical prefix matches readP3Candidates (lines 944+);
the dashboard displayed a truncated statement, not a full query fingerprint.
It joins current latest pointer history by rowid and HUB, evaluates
authoritative business day from the payload, applies day/cursor range, sorts
business_day DESC and latest_rowid DESC, then limits to 25 candidates.
A small LIMIT does not guarantee a small scan. The existing HUB/day pointer
index uses a legacy estimate-derived business_day; REC-04 uses actual
departure at Origin, earliest KIT/TBR at Destination/Drop. Do NOT replace
this predicate with the legacy planned day or conflate it with the
MS032 report finish-time expression. Preserve invalid-JSON exclusion,
rowid tie-break, readiness, cursor/continuation, correction, same-day/cross-day,
ownership, cooldown and provider call budgets. Next real-copy experiment:
compare exact P3 cursor pages using an authoritative P3-day projection of
accepted latest payloads, maintained atomically with pointer and invalidation
with fail-closed readiness; measure write/build/storage overhead and compare
to baseline. No projection or new P3 schedule enabled. Preserve 4-second
status and 12-second KIT/TBR hot lane, no extra source requests.

Secondary MAX(timestamp) query occurs only if live.syncedAt is absent in
msRoutes. Exact existing schema source `0000_colossal_roland_deschain.sql`
blob `dfd2c0e35416e07ac302579c785a2d14061e97a5`. No matching audit
index DDL found in searched source migrations and runtime tools; real
deployed schema is unverified. Proposed *review only* partial covering
index on (record_id,timestamp) for action='SYNC_MS_ROUTES'. Small local
in-memory check of exact source SQL/schema confirms a covering index plan
where previously SEARCH audit_log had no index named; 7 scope cases
(including duplicates, no match, NULL, mixed action, offsets, empty timestamp),
all 10 fixture source rows unchanged, integrity and rollback parity PASS.
The query intentionally retains lexical MAX timestamp semantics. Not a
provider latency/read/write result or full acceptance. Reproduce with
`python3 docs/wtr-ms041-review/check_audit_lookup.py`. No added executable
migration; do not apply until actual schema/index inventory, real-copy
read/write/build/storage/parity budget and Owner approval. Avoid adding if
equivalent existing index or only marginal benefit. MS039 >5000 page
completeness and MS032 report cold query remain separate unresolved gates.

## Export attempt and exact remaining gate

Authenticated DB Overview offered "Export Database" / "Download SQLite File"
(download a copy). One attempt was made via existing button with download
listener. Browser call exceeded its 30-second runtime and reset. Reopened
same tab, verified Export Database / Download SQLite File still visible; no
success/failure/progress message in that filtered state. No accessible
verified download file/path in shared workspace. **DOWNLOAD_ATTEMPT_TIMEOUT /
NO_VERIFIED_BYTES**; unable to establish if provider initiated or finished
export. No duplicate click, raw DB upload, separate cloud DB/branch or
token creation. The UI does not provide an independent consistent main/WAL
receipt from this observed state. Do not assume a complete download is a
consistent point-in-time backup. No application SQL or real DDL initiated.

An actual complete private copy with provenance (main/WAL or verified
supported equivalent, generation/watermark/receipt), exact file bytes,
SHA256, read-only header, SQLite integrity and independent restore receipt
is needed. MS034 normalizer currently enforces 2 GiB (2,147,483,648 bytes)
per input; dashboard 2.16 GB is rounded and could exceed it. Do not change
bound blindly: inspect actual bytes, reserve local space for input, WAL,
normalization and qualification copies, then explicitly review capacity.
Local free space was ~18.9 GB at observation; not cloud budget, no new
files verified. No invented provenance, no raw DB in repo or shared Library.
Do not claim seven-day actual completeness or real index gains from UI.

Cloudflare D1/R2 account plan and available zero-incremental-cost admission
still unverified (MS040 account subscription API 403). 500 MB per-DB
public D1 Free limit does not admit copying this entire ~2.16 GB source
into one Free D1 DB. Need actual selective-seed size/index overhead, account
plan/quota, backups and sustained rolling capacity. No new cloud resource.

Jan 1 BKK initial seed: Dec31/Jan1/Jan2 plus older necessary open/cross-day
trips and linked Route/Proof/KIT/TBR/status records. Day-one full seven
previous dates Dec25–31 via retained Turso hybrid read for uncovered days;
tomorrow separate. D1 rolling seven days with backup/archive unchanged.
Preserve accepted cards/status polling/ordering, filters, Excel, capture,
historical report and daily summary. No deletion/cutover/live index.
Next work: recover independently verified source copy without duplicate
export or new paid commitment, then MS034 + MS033, actual day/hub
membership/link checks, real P3 and report cold-query and audit-index
comparison, bounded pagination, temporary-response stability, D1 budget
and restore readiness. Real execution gates remain open.
