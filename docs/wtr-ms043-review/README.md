# WTR Main Brain — MS043 consistent bounded daily-history snapshot candidate

2027-01-01 Asia/Bangkok, continuation of MS042 PR #132 comment 8272823287.
**Concrete staged review implementation and local qualification PASS;
provider compatibility, actual data completeness, budget, Hosted and DEV
qualification NOT_RUN.** Production RELEASE HOLD. No new audit, no paid
commitment, new provider request, CI dispatch, live SQL/DDL, resource/token,
upstream/HAR (EA2 excluded), data deletion, cutover or deployment.

Review parent `780a96a3be47b67b5392302d38267df506d931fa` tree
`3d982e0540ba8156e524e293c389415c1d9f2357`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b` reverified before work.
No verified Export file in accessible local workspace, so MS041
DOWNLOAD_ATTEMPT_TIMEOUT / NO_VERIFIED_BYTES remains unresolved.
No new attempt or raw DB in GitHub; do not assume provider did or did not
finish prior click. MS034/MS033 input receipt, WAL consistency and space
gates remain mandatory.

## New implementation, not another repeat rehearsal

MS039 sentinel fixes false complete at >5,000 but cannot return larger
reports. Independent API requests with only an asOf value are not a
snapshot: a later inserted/backdated history row, corrected route, or
cancellation between pages can change the membership. Existing Turso
D1 adapter _execute closes its pipeline per call; existing batch uses
BEGIN IMMEDIATE (write reservation), not suitable for this read path.

Official references:
- [libSQL HTTP v2 specification](https://github.com/tursodatabase/libsql/blob/main/docs/HTTP_V2_SPEC.md)
  documents serialized stateful requests with updated baton and closure.
- [Turso SDK TypeScript transaction modes](https://github.com/tursodatabase/turso-docs/blob/main/sdk/ts/reference.mdx#transaction-modes)
  describes read-mode BEGIN TRANSACTION READONLY.
These establish documented semantics, not actual installed service/region
capability. The new transport is locally tested against a deterministic
Hrana-v2 mock backed by two actual SQLite WAL connections; the mock maps
BEGIN TRANSACTION READONLY to local BEGIN with query_only=ON. No real
provider transaction or cost claim.

### Read-only snapshot and keyset

- `archive-snapshot.mjs` uses exact existing canonical business-day SQL
  and JS projector; scans **registry keys** in SQLite BINARY order, a
  bounded MATERIALIZED registry keyset (HUB, route_id). This avoids
  rescanning all routes and sorting the entire history result per page.
  For each registry key choose the original latest snapshot <= exact asOf,
  with snapshot_at then history rowid DESC tie-break; filter canonical
  Bangkok actual day, keep origin actual departure / earliest KIT/TBR,
  no planned day shortcut. Latest invalid JSON is excluded, not replaced
  with older valid history. Ineligible keys advance the scan, including
  missing/nonmatching snapshots. Scoped cancellation overlay in same page
  statement; no extra global cancellation query. Reassemble original SQL
  sort order (business day, snapshot, route ID descending, UTF-8 BINARY).
  Distinct IDs and HUB validated, exact full JSON output compared.
- Page tally over only the bounded registry page, repeated on all rows,
  plus explicit terminal zero sentinel prevents truncation relative to
  the returned count. No false success on missing rows, wrong HUB,
  nonprogress, oversized row/result or changed page count. Exact range,
  selected dates and asOf retained. No exposed browser cursor or partial
  report; complete data released only after confirmed rollback/close.
  This does not independently prove every source row/registry entry exists.
- Core fallback when explicitly invoked in candidate mode computes the
  original composed verifiedCompletionRouteIds SQL once on the same
  snapshot with selected result IDs only at FINAL verified-set filter,
  retaining the HUB-wide history window / LAG / pre-2026-09-08 legacy
  burst rule across unselected routes. Do not filter the input by selected
  IDs (changes global burst semantics). Full legacy completion scan can
  remain expensive and is subject to same quota budget; no extra probe
  or cost bypass. Pointer mode retains exact existing pointer parser
  (no invented new completion field). Opted-in pointer unavailable or
  dirty returns explicit error, not expensive auto-fallback; existing
  default pointer/core fallback logic retained when mode unset.
- `transport.mjs` uses one BEGIN TRANSACTION READONLY and same Hrana v2
  stream, serialized fresh baton per response. No BEGIN IMMEDIATE or
  write statement. Only fixed allowlisted queries accepted internally;
  bound args and result column/type checks. Source readiness read is
  inside snapshot, not unsynchronized preliminary query. Reject different
  credential destination, HTTP redirect, invalid/missing/stale baton,
  malformed result, unknown read/write metadata or unexpected writes.
  Always require rollback+close proof before returning full result.
  If failure and latest valid baton known, attempt rollback+close once;
  if HTTP failure, timeout, lost/oversized/unreadable response or changed
  host has unknown stream state, do not reuse stale baton or open another
  session for recovery. Server idle expiry may be required; real behavior
  and WAL/lease pressure are provider qualification gates. No partial
  success, automatic retry or repeated heavy fallback.
- Existing adapter per-statement guard, provider-limit breaker and
  counters integrated; **aggregate guard** keyed to whole snapshot stops
  after measured 100,000+ reads, even if each individual page under
  original 100,000 threshold, uses existing 5-minute heavy guard state.
  Cap is observed after each completed statement and cannot guarantee an
  instantaneous provider hard bound; in-flight failure may spend unknown
  reads. No proof of globally enforced budget across isolates.
- Feature flag only proposed: WTR_HISTORY_SNAPSHOT_MODE =
  QUALIFIED_HISTORY_SNAPSHOT_V1. Default no change: MS039 limit sentinel
  maintained. New marker SNAPSHOT_KEYSET_V1 with explicit frontend cap
  10,000; previous LIMIT_SENTINEL_V1 remains <=5,000. Existing MS039
  scoped in-flight/receipt/export validation and stale-result protection
  remains. No changes to P3, 4-second status or 12-second hot lane,
  cards or source refresh; actual browser/UI regression not done.

### Bounds (review choices, not provider guarantees)

| Limit | Value |
|---|---:|
| Registry keys per query | 1,024 |
| Max page queries | 32 |
| Registry scan cap | 32,768 keys (exact full-cap with no end proof fails) |
| Report rows | 10,000 |
| Raw eligible payload per row | 128 KiB |
| Wire response per pipeline | 4 MiB |
| Whole report UTF-8 | 12 MiB |
| Input binding JSON | 1 MiB |
| Aggregate known read cutoff | 100,000 |
| Main deadline / one close attempt | 20s / 2s |

Max 35 snapshot pipeline calls (begin + readiness OR completion + 32
pages + release), excluding existing authorization and other Worker
subrequests. Explicit 413 or 503 when bounded or unavailable; an
over-10k report or dense high-byte/large-registry/slow scope may still
fail closed. No blanket claim of unlimited coverage. Actual provider
response limit, supported read-only transaction, fresh baton destination,
replica/write contention, snapshot retention, actual quotas, Worker
subrequests/CPU/memory and network latency must be qualified before
selection. Keep existing inexpensive path default; do not probe costly
legacy then automatically rescan with this candidate. If actual scopes
exceed limits, evaluate a verified immutable-generation or provider cursor
method with own bounded admission rather than increasing caps blindly.

## Exact local qualification (synthetic SQLite source; mock wire)

Rebuild exact MS039 parent staging using existing recipe:
`python3 docs/wtr-ms043-review/qualify_review.py`. No network or provider
credentials; isolation temp tree, apply previous pinned MS039 patch then
new hash-guarded MS043 review patch; compare exact input/output SHA256
against candidate-contract.json. Four staged files edited, three new;
all other staged files byte-identical. Seven whole-file Node syntax checks
PASS. **15/15 named implementation cases PASS** (see evidence.json),
not old-parent audit count or Hosted. No real source/actual rows read or
written measured by this run.

- 6,003 returned synthetic rows (same exact ordered output and
  cancellations against unbounded local oracle from original pinned
  history query/projector; old 5,000 sentinel correctly rejects). 6
  registry page statements, 9 mock pipeline calls, 1,963,413 UTF-8 response
  bytes. UTF-8 supplementary/BMP ordering, invalid latest JSON,
  out-of-range/future/unregistered/other HUB, equal timestamp and
  cancellation asOf cases included.
- Actual local EXPLAIN: first page registry covering PK HUB seek, next
  HUB+route_id range seek; per-key covering history snapshot index
  and cancellation scoped PK, bounded temp sorts. This validates local
  query shape without inferring actual Turso reads/billing.
- WAL concurrent writer inserts backdated new route, correction and
  cancellation after first page; same snapshot result byte-equivalent to
  pre-mutation oracle, subsequent independent fresh read sees all three
  changes. Core exact completion projection parity, including global
  unselected legacy burst and preserved fallback default.
- Exact page boundary/true empty, truncated wire, oversized payload,
  missing provider metrics, forbidden/not-ready, fresh recovery after
  middle-page failure, 10,001 overflow, different endpoint/stale baton,
  HTTP error and no retry, failed close with no result, wire cap,
  simulated slow provider abort, mocked aggregate quota guard. Mock 60k
  per page -> abort at 120,004 observed simulated read units including
  readiness; 5-minute existing heavy guard triggered and next request
  blocked before transport. Not actual cost, not provider performance.
- One local unbounded oracle measured **100.039 ms** vs candidate
  **271.185 ms** (includes mock request JSON encoding/decoding, snapshot,
  checks, assembly). Candidate was slower in this local scenario; it adds
  consistency/completeness and a bounded access plan, not a proven
  latency win. Real provider first/continuation/total read & write cost,
  cold/warm response and transient recovery still NOT_RUN. Do not
  promote based on that comparison. No change to MS042 P3 review-only
  candidate or MS041 optional audit index.

## Next execution gates

MS044: obtain verified private consistent source snapshot (MS041 export
not confirmed, MS034 normalizer cap 2 GiB, actual rounded DB 2.16 GB);
safe local capacity, SHA256/receipt, checkpoint disposition and MS033
real preflight. Actual indexed P3/report/audit and new bounded snapshot
qualification on same generation, exact membership/payload/links by
HUB/day, actual provider protocol admission on authorized isolated DEV
scope, storage/read/write/latency/temporary-delay measurements, old
cards/4s/status/order/filter/Excel/PNG/history/daily summary browser
regression, integrated Hosted and owner DEV acceptance. No real DDL
without separate approval; D1/R2 account plan/cost and restore gates
remain unresolved. Avoid generic synthetic work merely to increase count.
Seed Dec31/Jan1/Jan2 Bangkok plus older needed cross-day/open linked
records; immediately full preceding Dec25–31 via retained Turso fallback
for uncovered days. Tomorrow separate; rolling D1 7 days + backup/archive
unchanged. No source deletion, new paid service or release. Production
RELEASE HOLD.
