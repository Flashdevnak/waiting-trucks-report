# WTR MS035–MS038 — integrated offline migration, rolling coverage, recovery and report-completeness review

2026-12-31 Asia/Bangkok. Project Brain continuation from MS034 PR #132 comment
8257525132 and evidence commit `3792f6b75f0acaac2d755655aef99a3487379472`.
DEV remains exact MS030 `28d3c2259fb27325523dc4495194e02fb4715659` (prior
Hosted 1286/1286, DEV deployment #813 1150/1150, Worker
`8419ff88-8a69-4940-8f34-c92486f04603`). Review-only work. Production RELEASE
HOLD. ZERO PAID; no chargeable operation initiated; actual remaining account
quota not verified. No EA2 401/HAR re-investigation, live provider SQL/data
requests, credentials mint/extraction, DDL, D1 binding, deployment, migration,
cutover or data deletion on any source. No new audit.

## Executive results

| Stage | Actual executed result | Admission |
|---|---|---|
| MS035 source/seed/closure | 36/36 synthetic tests; 27 repository application tables classified | real source NOT_RUN |
| MS036 hybrid day-one and asOf | 19/19 synthetic tests, includes MS038 overflow/full-spool case | real coverage NOT_RUN |
| MS037 archive/restore and catch-up | 33/33 synthetic tests | real CDC and Backup/R2 NOT_RUN |
| MS038 report limit | exact generated-runtime function returns 5000/5001 and complete=true; bounded local candidate reads all 5001 | actual affected live scopes NOT_RUN; runtime fix not deployed |

88/88 new cases; 87/87 targeted pre-existing local Node tests on a clean
archive extraction of the pin, plus MS034 34/34 and MS033 14/14 prior gate
cases re-run. These 223 local cases are distinct from prior Hosted/DEV
qualification. Node v24.24.0; Python 3.12.16 / SQLite 3.55.0. No actual
source rows, current source speed, billed Rows Read/Write or capacity were
measured this batch.

## Exact repository schema and locally composed DEV

`schema-contract.json` pins hashes of 23 files from the exact parent tree
`08d9bd80bf4414cac94e0ac9658a1de112ae486d` (identical runtime paths to
MS030); checked their bytes against Git before fixture use. Replayed all
13 SQL migrations in SQLite fixture and extracted actual runtime CREATE
TABLE/INDEX statements from Proof modules. Ran exact existing
`.github/dev-tools/build-exact-dev-runtime.mjs` locally on an isolated
archive extraction (no deploy). Generated runtime tree SHA-256
`856050787802465955c4ce55c557414c4746391ba39d1daa82c9c7008c6d8a9b`
(27 files); index SHA-256
`3aba6bdb995e67a9789ab4745ad16dd8d688e50d9d2477fbc39850760028a7b0`.
Generated history-pointer, operational-truth and three Proof modules
byte-identical to pinned source. Literal CREATE TABLE names in generated JS
were eight Proof tables, included here; no literal ALTER TABLE match.
This is not proof of every actual current Turso schema/change or remote
deployed bytes. Any extra/missing actual table or unexpected DDL is an
admission blocker, never silently ignored.

27 application tables + SQLite internal sqlite_sequence. All classified:

- 12 business tables: active_trucks, truck_history, ms_routes,
  ms_route_history, ms_route_cancellations, ms_proof_snapshots,
  ms_proof_events, ms_proof_print_log, ms_proof_seen_v2,
  ms_proof_details_v2, ms_proof_acknowledgements_v2, ms_proof_route_meta_v15.
- ms_route_registry: preserve exact original IDs/rowids for selected route
  dependencies; global lifetime count remains authoritative on retained
  source until separately verified. Do not present partial count as global.
- ms_route_latest and ms_route_latest_meta: recompute local pointer using
  exact trigger, verify independent latest (snapshot_at,rowid), mark
  partial fixture meta ready=0. Legacy estimate-derived business_day pointer
  is not canonical historical-day authority.
- Nine control tables (users, hub_settings, audit_log, ms_connections,
  ms_preentry_connections, ms_bus_connections, ms_hbi_connections,
  ms_pairings, ms_connector_tokens): retained in authority lane; NEVER
  bulk-copied with report data. Their eventual routing/identity/access
  preservation must be explicitly verified, not dropped.
- Three ephemeral tables (ms_live_cache, ms_sync_claims,
  ms_proof_meta_lease_v15): do not copy live lease/cache/token state;
  separately qualify rebuilding/coordination.
- SQLite internal sqlite_sequence is not transferable business data.

## MS035 — seed, exact data closure and idempotency

Owner initial window (Dec 31 example): Dec 30, Dec 31, Jan 1 BKK. Recalculate
calendar days at real capture actual date/time, not at fixed fixture date.
Root seed by trip planned/observed relevant dates, proof business day,
truck arrival/action or cancellations, and explicitly unresolved/current
open operations. Estimates are planning roots only (including tomorrow),
not history business authority. scheduleKitArrivalAt retained as metadata,
never KIT/TBR admission. Inbound open or missing KIT/TBR retained even if
state 2 (completeness independent of lifecycle); origin requires actual
departure; unknown attendance conservatively unresolved. Active truck rows
and old linked truck history preserved. Older terminal complete, unrelated
current and historical rows retained at source rather than purged. Actual
open/trip linking semantics need real qualification.

Preserve all history snapshots of selected route identity (including older
dependency rows); exact raw payload bytes-as-text, typed values, original
rowid and keys. Require valid JSON and canonical UTC observation timestamp;
detect mismatched hub/IDs, missing registry, malformed dates, unknown
schema. Proof closure through scoped normalized (hub, proof ID), event/
print/snapshot line group (hub, business_day,line_id); preserve candidate
groups when multiple, never collapse ambiguity or synthesize a verified
match. Same proof other HUB not merged; candidate cross-HUB ambiguity counted
and must be resolved with independent evidence if required. Copy a required
whole Proof snapshot byte-for-byte; incidental other line within snapshot
does not by itself certify all unrelated details/day completeness. No
plate/name inference or hidden date widening. Track dependency rows
separately. No independent real linkage or cross-HUB/ambiguous proof claim.

Fixture 93 transferable rows (not all source-control table rows), 56 seed
and 37 retained, partition exactly equals all 93 by typed full-row digest;
8 scoped route identities. 1 ambiguous Proof candidate key and 1 cross-HUB
candidate key deliberately exercised. Seed SQLite writes were 56 business/
registry inserts plus 12 local trigger/meta changes = 68 local changes;
repeat exactly 0 inserts and 0 local changes. Includes old unresolved and
cross-day trip, rowid holes/ties, KIT/TBR metadata and late update, proof
links, cancellation, same proof different HUB, older unrelated route,
missing registry and mismatch rejection, whole transaction rollback on
conflict. No control/ephemeral copied; source input hashes unchanged. Local
counts are not provider billed Rows Written.

## MS036 — day-one seven historical days and time consistency

Seven previous calendar dates Dec 24–30 (not today/tomorrow); initial seed
does not replace historical retention. Model after initial migration: online
rolling seven historical dates plus current/tomorrow operational planning
and explicitly required older dependencies; account/DB capacity must include
the operational and dependency overhead separately. This is a review model,
not a new retention deletion policy. Older data remains queryable/exportable
from retained Turso or qualified archive path.

Fixture observed-day matrix in evidence: five older dates have source rows
not in seed, one truly empty fixture date, yesterday identical for tested
asOf. All seven report scopes route to retained-source fixture without
an explicit exact-scope certificate. Full Dec 24–30 query at exact end-
of-range asOf returns seven rows on source vs only two on seed. Never mix
day-by-day partial results or sum duplicate source totals. D1 eligible only
for identical complete scope (HUB, range, asOf, snapshot watermark,
authoritative result digest) with independent coverage evidence; otherwise
whole request falls back to retained Turso. Empty from authoritative
complete read is distinct from unavailable. Failure returns explicit
unavailable or stale exact-scope cache with incomplete status, not fake zero.
A late change invalidates watermark/cert; historical report asOf cutoff
still uses latest snapshot at/before cutoff, not latest current truth.
Cancellation applies only when observed at/before asOf; historical
supersession of a mutable cancellation needs actual audit/change history.
KIT vs TBR and origin canonical day from exact existing SQL/module, no
ETA/scheduleKit substitution.

Actual existing `queryMsDailyArchivePointer` JS function exercised with
read-only Node SQLite adapter (no fetch, local only) on six fixture scopes:
four exact output matches, two need fallback, two true-empty scopes.
24 local SQLite read calls across both sides (two per invocation), no
network. Actual runtime still has one database backend selector; hybrid
routing functions here are review-only models, not runtime integration.
Existing UI cards, 4s status polling, filters/Excel/table image/daily report
code unchanged. 87 existing local tests include history pointer, first
paint, transient-empty, session, source realtime, sync policy, mobile export
layout, proof service date, unloading/drop, quota guards and Turso adapter.
Not an actual browser, XLSX, PNG, network-latency or DEV acceptance run.

## MS037 — no-loss archive, recovery and catch-up

Review rolling window recomputation on same frozen fixture: 73 selected
transferable rows, following day Jan 1 model 71; two rows become candidates
for preservation outside the window (never delete), old open still selected.
Use complete coverage plus closure; no blind snapshot_at range purge. Row
hash/typed codec including NULL, integer/real, text, binary, exact rowids;
deterministic gzip manifest binds contract, compressed/raw byte counts and
SHA, per-table exact counts/checksums and types. Fixture 37 retained rows
16,647 JSON bytes -> 2,486 gzip bytes; source+archive restored all 93
transferable rows, identical table hashes, repeat inserts zero. This is
tiny synthetic compression, not provider storage saving. On copy only,
verified byte-identical local backup/restore into NEW path, no overwrite
of original; corruption, wrong scope/hash/schema, unresolved sidecar,
duplicate rowid/conflict all rejected. No R2 write, no real archive deletion
or restore. Existing R2 metadata evidence MS033 57/57 object names/sizes
and two content hashes remains prior evidence only.

Two synthetic ledgers: append-only sequence/hash idempotency; transaction
envelope before/after CAS for explicitly mutable tables, grouped late
history/link inserts, exact primary key/rowid, zero new writes for identical
replay, reject gaps/conflicts/corruption/orphan registry, atomic rollback
on second operation error. Synthetic current-row removal possible only
with matching new durable REMOVED/truck history in same transaction;
append-only mutation/delete and unauthorized control-table operations
rejected. Fixture only; actual source CDC, change transaction identity,
mutation order, deletion semantics, monotonic checkpoint, backlog and
exact remote rollback authority NOT qualified. No delete on live DB.

Capacity check demonstrates fail-closed arithmetic using fully verified
measured quota envelopes (synthetic values only): target peak physical DB
bytes including indexes/build/recovery, account additional peak and
remaining free bytes, peak read/write per day and actual remaining, archive
and egress budget. Ten percent reserve is a proposed review assumption, not
owner-approved provider limits. No inferred billing from SQLite changes,
query count or compressed fixture. All real quota measures unknown, so
real admission BLOCKED.

## MS038 — concrete limit defect reproduced, bounded offline complete report

Existing exact generated-runtime history function queries LIMIT 5000 and
returns complete:true without over-limit sentinel. With 5,001 actual SQLite
synthetic route rows in one HUB/day, it returned 5,000 and complete:true.
This is a reproducible code-level truncation risk, NOT proof a live HUB has
over 5,000 matching rows. No deployed behavior changed.

Review fallback SQL changes only limit to 5001; exact 5000 accepted,
5001 overflow explicitly blocked (not reported complete, not silently
truncated). `offline_report.mjs` additionally uses exact existing projector
and scoped local read-only adapter with bounded one-time extended query,
result and byte guards, stable scope/asOf, unique rows, digest-bound pages,
reassemble exact ordered data. 5,001 rows complete on frozen synthetic DB,
21 pages (20x250+1), ordered first 5,000 exactly match old function;
2 local report read statements total (history and cancellations) rather
than requery per local page. 5,000 bound and 1-byte bound reject rather than
publish partial output; fixture DB unchanged. Local cap 20,000 rows, 64 MiB
result / 128 MiB fixture file, not actual Turso/D1 allowed result size.
Not remote keyset pagination: provider result size, billing, row caps,
large-table performance, memory, actual app pagination/API/XLSX/table
capture must be qualified before implementing a DEV integration. Do not
fix cap by blindly raising production LIMIT. Preserve result ordering,
auth/HUB, snapshot/watermark, cancellations, canonical truth and no
extra upstream pulls.

## Real migration run order / gate (no activation in this batch)

1. Independently establish authorized exact current frozen Turso DEV
   main+WAL/log export and receipt; MS034 found official CLI may mint a
   non-read-only one-hour token outside existing GET-only usage authority.
   No token mint or sign-in bypass; no current export bytes received.
   Verify current free plan, quotas, egress and private destination.
2. MS034 normalize + MS033 preflight, all independent provenance and
   schema/rowid/latest/cancellation/open-trip evidence gates. Actual DB
   must match inventoried table contract or reconcile new schema; planner
   is bounded synthetic fixture code (50k rows/64 MiB typed fixture), not a
   scale-qualified real snapshot migration executable. Implement/qualify
   bounded streaming planner on authorized actual copy; no raw DB/secret
   in GitHub/CI/Library logs.
3. Run exact query/index/projection on same actual snapshot per MS032/033;
   quantify size/index peaks, source and destination Rows Read/Write,
   first-search/runtime latency, exact count and complete scope, all linked
   records (unknown/multiple/cross-HUB evidence adjudicated), asOf, empty
   scopes; report truncation fix candidate must be qualified where needed.
   Decide index by actual results, not synthetic model.
4. Build isolated authorized DEV D1 shadow only after verified zero-paid
   plan and separate activation approval. Seed three dates + dependencies,
   ledger exact source watermark then catch-up, report per-scope parity;
   held source remains authoritative. No auth/credential/control or
   lease-copy; test correct separate authority routing and lifetime totals.
5. Verify current DEV live acceptance (all original cards, accepted Proof
   rule, sorting/ETA across midnight, 4s status with no extra upstream
   fetches, transient delay, UI mobile desktop, report filters/export XLSX
   and table capture, daily summary and archived reports), complete
   per-HUB actual seven historical days with retained-source fallback,
   actual usage, data/catch-up/rollback, archive backup integrity and
   coverage. Preserve source; no purge. Separate owner approval required
   before any real migration/cutover. Production RELEASE HOLD throughout.

Commands from review root after publication:
```
python3 docs/wtr-ms035-038-review/test_rehearsal.py
python3 docs/wtr-ms034-review/test_normalize_export.py
python3 docs/wtr-ms033-review/preflight_normalized_copy.py --self-test
```

Disposition: MS035–038 offline preparation and reproductions PASS. Actual
current snapshot, provenance, provider admission, real linked closure,
live first-query and quota qualification, DEV migration and production
remain BLOCKED/NOT_RUN. No release claim. Next meaningful action is the
independently authorized current-copy/budget gate rather than another
synthetic audit cycle; pending live evidence can then be applied using this
work order. Production RELEASE HOLD.
