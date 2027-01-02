# MS056 — actual archive integrity, live provider usage and DEV telemetry

2027-01-02 Asia/Bangkok. Continues [MS055](../wtr-ms055-review/README.md),
not another audit. Parent be8f638e08bacca08c3f1736b9362241e96f17ca.
DEV and validation remain 8b172437e5fe9be356c6f720be33a5db156f3869;
main remains 39df260b214526c398e92e12444b5e144510812b. Production
RELEASE HOLD. This checkpoint changes evidence/tooling documentation only.

## 1. Actual archived data integrity, not a fixture

Read the existing historical R2 archive, pinned to its independently
observed manifest. No new bucket, object, source export, or SQL. Check
the exact manifest, all 57 referenced compressed parts and their decoded
bytes against the manifest's sizes and SHA-256 values. All objects are
Standard storage. Existing archive: 58 objects, 182899921 bytes including
16477-byte manifest. The part payload total is 182883444 compressed bytes
and 1281851348 uncompressed bytes. The manifest and full private object
locator are kept private; no raw values, source file hashes, identifiers,
SQL literals containing business data, or credentials published.

All 57 parts were scanned, not sampled. Strict UTF-8, final LF, JSON row
array shape and exact column width; explicit NULL, canonical signed int64
integer decimal, UTF-8 text without isolated surrogates; check rowid and
declared primary-key tuple uniqueness within each part. In each known
embedded JSON field, validate parsing per record. Check route payload is
an object and nonempty route/hub fields agree when present; proof event
snapshot is an object and nonempty line/proof fields agree when those
comparisons apply; proof snapshot is an array and total_count equals
array length.

| Actual archive table | Parts | Rows |
|---|---:|---:|
| ms_route_history | 39 | 785186 |
| ms_proof_events | 3 | 46233 |
| ms_proof_details_v2 | 3 | 3938 |
| ms_proof_snapshots | 3 | 129 |
| ms_proof_route_meta_v15 | 3 | 2147 |
| ms_proof_seen_v2 | 3 | 4828 |
| ms_proof_print_log | 1 | 16 |
| ms_proof_acknowledgements_v2 | 1 | 3 |
| truck_history | 1 | 4 |
| **Total** | **57** | **842484** |

- 6920092 typed cells: 929381 signed integer decimals, 5977133 text,
  13578 explicit NULL; all part hashes, counts and column widths matched.
- 835486 known embedded JSON fields parsed successfully; no conditional
  route/event scope mismatches, non-object route/event payloads or
  snapshot count mismatches.
- No invalid type or duplicate rowid/PK within any individual part.
- Cross-part key uniqueness, complete logical foreign links and restoring
  the archive to an actual database are **not** established by this scan.
  Historical archive is not a current consistent provider source, nor
  evidence of full current seven-day report membership.
- Published scanner is a locator-redacted equivalent of the executed
  tool-side code. It uses an already authorized read-only Cloudflare
  tool, with the private verified manifest and bucket supplied separately.
  Result files include per-part aggregate receipts numbered by scan order,
  not private object locators. The source data stays inside the private
  provider tool call; only aggregate values leave it.
- Account adaptive R2 operations for Jan 1 UTC: 60 GetObject, 721
  ListObjects, one each HeadBucket/ListBuckets/GetBucketLifecycleConfiguration.
  MS056 bounded one list and 59 GETs (two manifest reads and 57 parts).
  Observed Standard usage is compatible with the documented 10M
  Class B and 1M Class A monthly free request allowances; added storage
  zero, no new paid commitment. This is admission based on observed
  usage, not an independent invoice or a guarantee of total actual bill.

## 2. Real active DEV and script telemetry

Cloudflare management read at 2027-01-02 00:06:04 UTC confirms existing
deployment f1260162-3ac4-4750-87ca-cf7cafcf2d9f, active version
db4ef095-c9c6-48b6-a040-a016884b5e59, 100% traffic; activated
Jan 1 16:30:13 UTC. No new deploy. Script aggregate adaptive telemetry
for equal contiguous-size six-hour windows before and after, excluding
activation interval:

| Worker telemetry | Jan1 10:30–16:30 UTC | Jan1 16:31–22:31 UTC |
|---|---:|---:|
| Invocations | 2522 | 2008 |
| Subrequests | 7742 | 7327 |
| Errors | 0 | 0 |
| Success | 2519 | 2006 |
| Client disconnected | 3 | 2 |
| CPU time p50 (microseconds) | 6542 | 7937 |
| CPU time p99 (microseconds) | 26990 | 28683 |

Different traffic and endpoint mixes. No per-version or end-user
search latency attribution; zero worker errors does not prove 100%
business correctness, complete history, temporary-response handling
under all conditions, or sustained 4-second polls. CPU quantiles
increased; not an optimization success claim.

D1 account 5 databases, total 2474639360 bytes; four WTR database size
observations 310341632, 310329344, 1782689792 and 66830336 bytes
unchanged from prior. No D1 SQL, clone, write, seed, index or deletion.
Account plan and actual D1 storage entitlement still not verified;
prior billing permission limitation respected, no retry.

## 3. Real Turso observed usage, actual bottleneck persists

Signed-in Analytics observed Jan 2 Bangkok, with Last 30 days usage
view and Today (UTC) top tables. Values displayed by provider,
rounded, not adapter counters.

| Usage gauge | Displayed |
|---|---:|
| Rows Read | 39.19M / 2.50B |
| Rows Written | 21.37K / 25M |
| Syncs | 2.16 GB / 10 GB |
| Storage | 7.99 GB / 9 GB |

DEV DB Today UTC: 292 queries, average 184ms, average 1.20K Rows Read
and 0.14 Rows Written; 2.16 GB DB storage. The top canonical P3 family
in the same partial-day view: 3 queries, mean 17.63s, 115.91K Rows Read
and zero Rows Written per query. This independently shows the high
read/latency query still exists; small, partial-day, uncontrolled sample,
not a causal comparison, not a measured write savings result. Analytics
contains a past-due invoice and existing next-invoice amount; no paid
plan change, overage toggle, payment or account mutation. Storage
headroom approximately 1.01 GB, insufficient to assume a 2.16 GB
provider clone will fit. Exact billing periods/invoice totals not verified.
Do not retry EA2/HAR 401 or Cloudflare login.

MS054 prior actual first report search 9143ms, warm repeat 605ms;
adapter history 146301 of 171332 read units, not billed Rows Read.
MS055 prior 20/20 artificial tests (local five-stage integration),
MS054 prior Hosted 1286/1286 and DEV #814 1150/1150 are historical,
not new test executions.

## 4. Main Brain decision / critical next operational gate

MS056 archive-format integrity passed for the identified historical
manifest. No real current normalized SQLite has been admitted in
workspace. No verified successful fresh export, independent terminal
receipt or source authority yet; no evidence the real source was
destroyed. No more artificial repetitions or speculative indexes.
The next material step remains the independently authenticated consistent
source and MS055 five-stage real-copy batch with MS049/MS044 gates.
Authorized private local operator only, raw data/credentials not in
GitHub, chat, Library or hosted CI. Then reconcile cross-part uniqueness,
actual archive restoration and all-HUB final filtered report membership,
cold/warm latency, real source links and writer tradeoffs against
the real copy; verify provider quota/compatibility before live approval.
Do not use this old R2 manifest as a current-source authority.

Initial seed only yesterday/today/tomorrow in Asia/Bangkok plus older
necessary open/cross-day/Proof/KIT/TBR links. On a Jan2 seed, Jan1–3,
with prior seven days Dec26–Jan1 available from day one through retained
Turso for uncovered days; tomorrow separate. Rolling seven-day online D1,
backup/archive, no deletion or cutover. Preserve 4-second status-only
refresh and approved cards, cross-day, filters, Excel, table capture,
history/daily and temporary slow-response behavior.

No new runtime change, workflow, Hosted run, live DDL/index, seed,
migration, cutover, token, paid commitment or production release.
