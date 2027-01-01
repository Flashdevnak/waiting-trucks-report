# WTR Main Brain — MS042 targeted P3 indexed candidate

2027-01-01 Asia/Bangkok. Continue MS041 PR #132 comment 8272460573.
**A new implementation candidate is ready for isolated real-copy qualification,
not for DEV/Production activation.** Not a restarted audit. Production
RELEASE HOLD; source authority/DEV untouched. ZERO new paid commitment.
EA2 401/HAR excluded per Owner.

## Starting identity and unresolved export

Review parent `715eb31667e0654d81ef7ecf8a5e3355119e61ac`, tree
`297a84d7d4b445bd92543e9a9869aa80a37be620`. Reverified DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b`. MS041 authenticated
Turso observations remain historical observations; no new metered workload
or billing check. Existing authenticated DB overview still displays the
Export Database button, no visible completion receipt. No verified file in
the documented shared download location accessible from local workspace;
no new download click, token, provider app SQL, resource, CI dispatch,
deployment, live DDL, source deletion or paid operation. Original
DOWNLOAD_ATTEMPT_TIMEOUT / NO_VERIFIED_BYTES still unresolved. Cannot infer
whether provider completed earlier click. Do not blindly retry or upload
raw DB to GitHub/Library. The MS034 receipt, consistency, capacity and MS033
real preflight gates remain mandatory.

## P3 workload problem and implementation

MS041 Top Queries UTC-today showed a visible prefix matching
readP3Candidates: 34 calls, avg 12.53s, 124.69K avg Rows Read and 4.24M
total Rows Read, zero writes in sampled view. The complete provider SQL
fingerprint was not captured, and the report cold query remains separate.
The existing P3 query joins every latest pointer in the HUB to its payload,
derives actual business day, sorts, then bounds output to 25. It uses
legacy estimate-derived pointer business_day index for HUB only, not
canonical-day range. Do not substitute the estimate-derived day.

`p3_projection.py` extracts the EXACT pinned P3 business-day SQL and
original page query from source blob
`c2cd26ba5e5aed86142758f616a39989403f5bb6`; pins five actual migrations
including latest-pointer blob `a548e2c9f9ed9cec7461bdbd26b66319c17b6c16`.
It defines a **review-only** side table keyed by original latest rowid,
scoped route key and actual history rowid, with range/seek index
(hub,business_day DESC,latest_rowid DESC). Origin actual departure,
Destination/Drop earliest KIT/TBR, Bangkok day, exclusion of invalid JSON
and missing day, original cursor/range ordering and exact payload remain
unchanged. No ETA/legacy planned-day shortcut. Existing history and
pointer schema/rows unchanged. The derived table keeps NULL day distinct.

The projected query reads readiness of original pointer + new projection
and the page within one SQLite statement. Exact same 25 maximum and
descending cursor (business_day, latest_rowid). An internal count of
that bounded page, not a whole table COUNT, rejects a wire response that
omits rows relative to the count. A missing/dirty projection is explicit
unavailable; genuine zero is a valid single ready sentinel only. The
candidate SQL joins the underlying original pointer/history rows and does
not return a cached raw payload. No source query when projection is dirty
beyond the one guarded statement; no automatic expensive fallback.

The projection is initially dirty. Offline build checks all pointers
have a valid joined history, directional row parity, then marks ready.
Dirty is committed before a rebuild so a failed rebuild never restores
previous readiness. Updates/inserts/deletes to latest pointers maintain
derived rows inside the same SQLite transaction. Normal newer-pointer
updates use one keyed upsert rather than delete/reinsert; planned-day-only
changes do not touch the side table. Pointer rekey/delete handled; history
in-place repair/delete and conflicting history INSERT/REPLACE invalidate
readiness conservatively (including when recursive_triggers=OFF). No
automatic rearm. Actual provider trigger behavior, transaction semantics,
all external writer/restore paths, direct side-table tampering, import,
resource bounds and continued readiness under sustained writes remain real
gates. This candidate is not a replacement for actual data reconciliation.

`runtime_review.py` creates a local in-memory exact-source JS candidate
by inserting only an opt-in branch into readP3Candidates; the rest of the
runtime and existing legacy function body are byte-identical. Default
mode remains legacy. Proposed activation key WTR_P3_PROJECTION_MODE is
not configured anywhere; the candidate is neither installed nor staged
in DEV. New branch uses same original JS parser and one guarded statement
instead of separate ready/read calls. On projection error existing P3
QUERY_ERROR/cooldown lane handles it; no P3 source call changes, no
automatic heavy-query fallback. No modification to 4-second status, 12s
KIT/TBR lane, rate limit, claim, source provider cursor, card logic or
historical report API. Full stage, real provider transport, business
outputs, test-suite update and Hosted qualification still necessary.

## Actual local implementation qualification (NOT actual provider)

Reproduce from checkout with pinned source files:
`python3 docs/wtr-ms042-review/qualify_p3.py` and
`node --test docs/wtr-ms042-review/test_runtime.mjs`.
No provider/credentials/network or input DB argument. Only isolated
in-memory SQLite test fixture; base DDL and query parsed from exact source.
No executable migration in a live migration directory.

| Measurement | Legacy | Indexed candidate |
|---|---:|---:|
| First P3 page SQLite VM steps (floor to 100) | 306,900 | 1,600 |
| Local first-page time, one sample | 13.497 ms | 0.082 ms |
| Write 200 history inserts incl 100 accepted newer / 100 older VM steps | 21,000 | 40,200 |
| SQLite total_changes for that write workload | 300 | 400 |
| Local write time, one sample | 2.878 ms | 3.760 ms |

12,000 intentionally older synthetic routes, 104 in-range HUB A results
returned identically across bounded pages (plus one other HUB and empty
HUB checks), 12,107 initial projection rows. Actual provider density not
known; no claim of Turso reads/writes, quota or user-visible speedup.
**99.48% less local first-page VM work; +91.43% write VM work and +33.33%
SQLite logical changes.** Auxiliary pages after mutations 1,200,128 bytes
(dbstat includes relevant tables/indexes, not real provider GB).
Earlier pre-count proof-of-concept delete/reinsert write VM 39,600;
the optimized same-key upsert avoids unnecessary source-side *derived*
row delete/insert and metadata-only changes but its observed VM count was
not lower than that preliminary result. Trade-off remains; no recommendation
to deploy solely on read reduction. Need real write rate and actual build/
index bytes; account storage only about 1.02GB headroom at MS041.
Do not claim a reduction in billed writes from local results.

- SQLite: **16/16 named implementation checks**, including exact source row
  and rowid parity, full ordered pages, authority/cross-BKK-day, tie and
  late/older corrections, projection-only metadata update avoidance,
  rekey/delete and rollback, dirty interlocks, in-place repair, REPLACE,
  dangling pointer/rebuild failure and integrity.
- Node: **4/4** exact-source function tests, default mode unchanged, 61 rows
  continuation parity with original parser and single candidate statement
  per page, readiness error with no heavy fallback, true empty vs malformed/
  partial-count response. Full generated runtime syntax check PASS. Not
  whole Worker integration, Hosted, real provider or full acceptance.
- `evidence.json` and `runtime-evidence.json` contain local measurements
  and candidate hash. No secret, actual business data or bill identifiers.

## Real-copy next work and acceptance gates

Do not run generic synthetic audits merely to increase numbers. Recover
an independently authorized complete current private DB export incl
verified WAL disposition/generation/watermark and exact file bytes; MS034
2 GiB input bound remains in effect until actual bytes and safe local
capacity justify a reviewed change (dashboard 2.16 GB rounded). No source
restore/purge. Apply review candidate **only to isolated copy** after
MS034/MS033 preflight and exact real schema check. Real-copy compare same
source generation, per HUB/date both first and deep continuation pages,
identity/payload and cursor, actual correction/import paths, sustained
write load, source table content+rowid equality, build/downtime, rollback
(OFF first, drop only specifically approved derived objects on copy),
actual provider-compatible rows-read/write and latency where admitted.
Projection maintenance may be unsuitable with real repair/import rate;
prove no permanent false not-ready, missing rows or stale results.
Check provider syntax and transaction/trigger support on authorized
isolated environment before any real DDL. Never treat local progress VM
counts as billed rows. Actual cloud quota and full-storage/copy/restore
budget remain unresolved; no new cloud copy.

MS039 historical report >5,000 sentinel is separate. Do not replace it with
ungated multi-request pagination: current Turso adapter _execute closes
each pipeline; independent page requests cannot promise a consistent
snapshot under concurrent writes. A transactional read-only, bounded
snapshot protocol (provider compatibility, quota/circuit breaker,
response bytes, page bounds, abort rollback/close and no retries on
provider limit) or verified immutable-generation source is required.
Historical report cold path and partial audit index MS041 remain distinct.
No false data completeness. Keep temporary response recovery and full
daily/history/filters/export/capture/card behavior.

Initial seed Dec31/Jan1/Jan2 BKK plus needed prior open/cross-day/
linked Route, Proof, KIT/TBR, status records. Full preceding Dec25–31
immediately via retained Turso hybrid fallback where needed, tomorrow
separate; rolling 7-day D1 and backup/archive plan unchanged. Real
seven-day membership/content/links, data migration, backup and restore,
D1 account eligibility not qualified. No live DDL or authority switch.
