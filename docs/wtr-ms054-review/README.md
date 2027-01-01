# MS054 — MS052 authorized DEV activation and actual post-release evidence

2027-01-01 Asia/Bangkok. Continuation of [MS053](../wtr-ms053-review/README.md); no new audit.
Owner explicitly approved the pinned MS052 DEV deployment in chat ("อนุมัติ").
No production release, migration, live index, seed, data deletion, cutover,
new paid commitment, or EA2/HAR 401 retry was authorized by that approval.

## Exact release

- Previous DEV: `28d3c2259fb27325523dc4495194e02fb4715659`; prior Worker 674
  `8419ff88-8a69-4940-8f34-c92486f04603` (rollback reference only).
- Approved candidate and new DEV: `8b172437e5fe9be356c6f720be33a5db156f3869`;
  tree `3e2602cefbccf3831122d0a93fc69e445aa56ddb`.
- [Hosted #27](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53147294097):
  1286/1286 PASS. Validation source, identity/scope and stage contract pinned
  in evidence.json, 28 assets unchanged, 57/58 runtime files unchanged.
- DEV-only fast-forward followed by one owner-pinned manual dispatch of
  [Deploy Worker DEV #814](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53166078033).
  Job 164637333980: 45/45 successful steps, 1150/1150 tests PASS, zero
  failures/cancellations/skips/todos. Exact source, Node22, scope, secret metadata,
  runtime/assets, sealed publisher and 5/5 write denial, page smoke and UI audit passed.
- Independently confirmed Cloudflare active deployment
  `f1260162-3ac4-4750-87ca-cf7cafcf2d9f`, Worker #675
  `db4ef095-c9c6-48b6-a040-a016884b5e59` (100% DEV traffic),
  activated 2027-01-01 23:30:13 Bangkok. Turso remains in use; no D1 binding
  or D1 writes. Workflow reports PRODUCTION_TOUCHED=NO.
  No assertion of natural TBR match: authenticated tail PNO and Central
  samples null, live CSS not observable server-side. Direct HTTP 4s timer count
  zero is not independent measurement of the exact client poll cadence.
- Production main reference `39df260b214526c398e92e12444b5e144510812b`;
  RELEASE HOLD.

## Actual report after activation, NE1 25–31 December 2026 Bangkok

| Metric | Prior MS048 observation | MS054 post-activation |
|---|---:|---:|
| First search elapsed ready | 6399 ms | 9143 ms |
| Repeat search elapsed ready | 84 ms | 605 ms |
| Adapter read units (not provider billed) | 171200 | 171332 |
| Returned rows | 1579 | 1579 |

First search was NETWORK/MISS/OWNER, exactly 1 report request; read 8673 ms,
four origin SQL statements (LEGACY_LATEST_POINTER); adapter read 171332,
SQL elapsed sum 7171 ms. Readiness index: 70 reads/695 ms; history lookup:
146301/3849 ms; completion proof two statements: 24961/2627 ms. Provider
report writes unknown; metadata zeros are not decisive. Repeat CACHE,
0 additional requests or Worker statements, read 47 ms, ready 605 ms
(retained query metrics not counted again). First elapsed ready 2744 ms
slower (+42.9%); uncontrolled single samples, no causal attribution or
performance improvement claimed.

Actual UI filter excluded origin (ต้นทาง), retained 727 and excluded 852,
0 additional report requests in diagnostic. Restoring full view returned
1579 rows. Two actual private exports opened locally and passed CRC,
two worksheets each, day/summary/grid aggregate parity, 99 and 59
groups, 2376 + 1416 = 3792 hourly cells matched detail rows, distinct
nonblank barcodes equal detail counts, exact typed subset. See
[aggregate Excel evidence](excel-evidence.json); no raw rows, IDs, files
or hashes published. Its activation_authorized=false is the export
helper's non-authorizing flag, not a reversal of explicit DEV approval.
This proves this returned report window, not source DB completeness or
all-HUB coverage.

One ordinary live dashboard entry reached ready. Observed queue 22;
pending card 19 Route candidates, TBR matches 0/19, fresh 0/19; Route
latest age 4 seconds displayed. No forced source refresh or EA2 probe.
Actual PNG capture of the visible 22-row queue downloaded and decoded
successfully (1800 x 4643, 1,457,525 bytes, nonblank).
[Capture evidence](capture-evidence.json). Row text parity and maximum
large-table capture stress remain unverified. One live snapshot does
not establish TBR persistence with a matched pair, 4s cadence, or
cross-day live correctness.

## Provider observations, not inferred savings

Turso UI cumulative before/after 24.72M -> 26.74M of 2.50B read units,
12.74K -> 13.34K of 25M writes. Storage 7.99/9 GB, sync 2.16/10 GB,
existing invoice $5.99 unchanged. DEV DB today UTC avg 73.7 ms,
764.42 reads, 0.38 writes, 34.98K queries. P3 today UTC 172 to 186
calls; rounded avg 11.76s -> 11.87s, 129.81K -> 130.07K reads.
Optional route UPDATE 2.54K -> 2.70K calls with 1 read/1 write and
230us avg after. Cumulative windows include time before and after
deployment; no per-version attribution and no proof of actual write
savings. No cloud DB clone: rounded 1.01 GB left vs DB 2.16 GB.

One script-level read-only CF GraphQL comparison: 16:26–16:29 UTC
before, 16 requests/60 subrequests/0 errors, p50 CPU 8550us,
p99 24069us; 16:31–16:34 after, 24/72/0, p50 7585us,
p99 249172us. All success. Adaptive small samples, different workload,
not version-scoped; CPU is not wall-clock latency.

GitHub actual Free-plan billing before $0.02 gross/$0.02 discount;
after $0.05 gross/$0.05 discount/$0 billable, included compute $12,
storage 0/0.5GB. ZERO NEW PAID; existing Turso invoice unchanged.

## Main Brain decision and next gate

MS052 activated on DEV, no deployment failure observed. Post-release
real report/filter/export/PNG scoped acceptance; natural matched-TBR
write effect unproven and first search remains too slow. No claim of
100% operational correctness. Do not rerun audit or replay provider
requests. Prioritize MS049 independent consistent private source-copy
qualification and MS051 combined local real-copy batch for P3/index
parity, measured read/write savings, all-HUB completeness, cross-day
dependencies and restore. No live schema/index or remote copy creation.
Maintain initial seed yesterday/today/tomorrow plus necessary older
open/cross-day links, immediately queryable seven-day history via
retained Turso, rolling 7-day D1, backup and archive. Preserve approved
cards and 4s status, filters, Excel, capture, daily/history and
temporary-response safety. Production RELEASE HOLD.
