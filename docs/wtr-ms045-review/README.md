# WTR MS045 — actual quota, seven-day DEV report and private P3/audit qualification runner

2027-01-01 Asia/Bangkok. Continue
[MS044](../wtr-ms044-review/README.md), not a new audit. Parent review
`f57c3b90cc468b9e6a62c06e2324373e856bfecb`, tree
`618445ef8a4b4e7ddca1d854fa2e3c9656ca5b2a`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b` reverified; active Worker version
at MS040 `8419ff88-8a69-4940-8f34-c92486f04603`, 100% DEV then.
Hosted 1286/1286 and DEV #813 1150/1150 inherited, not re-run. No
deployment, live DDL, external upstream HAR replay, new paid commitment,
or Production action. Production RELEASE HOLD. EA2 401 skipped.

## 1. Current account allowance and workload (actual dashboard)

Authenticated Turso Analytics and Billing (read-only UI, before the single
new report read), Jan 1, 2027 ~12:15 Bangkok. Only sanitized values in
evidence; no private account identifiers, tax information, billing links,
payment details, credentials, sessions or raw business records retained.

| Account metric | Current observed usage | Displayed included allowance |
| --- | ---: | ---: |
| Rows Read | 6.96M | 2.50B |
| Rows Written | 2.56K | 25M |
| Syncs | 2.16 GB | 10 GB |
| Storage | 7.98 GB | 9 GB |

Developer monthly, billing cycle Jan 1–Feb 1 2027, existing current spending
and next invoice displayed USD 5.99; Overages OFF, no setting change.
Rounded arithmetic residuals: ~7.84 GB sync and ~1.02 GB storage, not a
guarantee of allowance at a different time or exact synchronized billing.
Existing DB ~2.16 GB still exceeds storage headroom for a full cloud clone.
Do not create DB/branch. Other account resource usage remains unchanged by
this work; do not spend or alter billing.

Account Top Databases Today (UTC), visible DEV: 7.62K queries, 74.8ms
average time, 913.70 avg reads, 0.34 avg writes, 59.42 MB inbound,
2.92 GB outbound, 2.16 GB synced. Top Queries Today (UTC), average
ranking, asynchronously observed and rounded:

| Query family | Calls | Avg query time | Avg read | Avg write |
| --- | ---: | ---: | ---: | ---: |
| canonical latest-pointer P3-like prefix | 52 | 10.82 s | 126.75K | 0 |
| audit MAX timestamp by HUB/action | 2 | 2.58 s | 195.80K | 0 |
| routes + latest history payload | 81 | 54.4 ms | 1.93K | 0 |
| HUB union | 9 | 20.4 ms | 1.63K | 0 |
| valid live cache by HUB | 948 | 2.48 ms | 1 | 0 |

Canonical prefix matches MS042's target; full provider fingerprint was
not captured. Approx 6.591M read units from 52 * 126.75K rounded average
(not exact provider total, not additive with other asynchronous scope).
MS041 observed 34 calls/12.53s/124.69K average; MS045 observed 52 calls/
10.82s/126.75K. Not a controlled before/after improvement, demonstrates
heavy P3 query remains a priority. Audit point query remains second high
average read priority. Live cache query observed light; do not replace
approved live polling in response to history/P3 bottleneck.

Export unresolved: documented shared downloads directory was unavailable,
prior completion path not verified. Browser download manager was blocked
by browser URL policy; no attempt to circumvent it. Current account sync
headroom establishes current quota snapshot, not first-export completion
or permission to duplicate. No new export click, token, cloud clone, raw
backup upload, or disclosure. Need previous completed main/WAL/metadata,
independent receipt/authority, or conclusively failed/unrecoverable
transfer and explicitly bounded zero-incremental-cost authorized alternate
private route (MS044). Do not use the existing narrow metadata token
as export authority. Current source copy remains **NOT_RECEIVED**.

## 2. Actual one-scope DEV report, fresh previous seven Bangkok dates

Existing authenticated DEV daily summary page, one search action, no
extra origin request deliberately triggered. Budget verified above.
Selected NE1, 2026-12-25 00:00 through 2026-12-31 23:59 Asia/Bangkok,
all attendance/vehicle/region/route/character/supplier filters. Actual
UI, cleared previous state when date inputs changed; one click and
read-only diagnostics from the existing MS030 whitelisted evidence field.
No direct raw SQL, customer rows, barcode/driver/phone payload in evidence.
No reload, no second search, no warm-repeat attempt. No export-file
download or table-capture attempt.

| BKK date | Completed trips visible |
| --- | ---: |
| Dec 25 | 246 |
| Dec 26 | 250 |
| Dec 27 | 226 |
| Dec 28 | 216 |
| Dec 29 | 239 |
| Dec 30 | 227 |
| Dec 31 | 175 |
| Total | 1,579 |

Seven nonempty date sections, all counts sum exactly to 1,579, header
"พร้อมใช้งาน", note confirmed separate seven days/no across-day totals,
Export Excel control enabled. Actual browser read 6379 ms, render-to-ready
6476 ms; browser role NETWORK, one browser request, Worker cache MISS /
OWNER, LEGACY_LATEST_POINTER, four origin statements. Adapter source
load 5530 ms; reported 171,108 read units:

| Family | Statements | Adapter elapsed | Adapter read units |
| --- | ---: | ---: | ---: |
| READINESS_INDEX | 1 | 116 ms | 70 |
| HISTORY_LOOKUP | 1 | 3062 ms | 146,077 |
| COMPLETION_PROOF | 2 | 2352 ms | 24,961 |

Adapter metadata is **not Turso billing**. Four known read metadata
values, no ambiguous read zeros; four ambiguous write zeros, zero
write-meta count; actual provider billed rows written for this report
unknown, not a claim of zero. No application write requested. History
lookup ~85.37% of these reported read units; still a costly cold path.
Prior MS031 sample 16.661 s cold / 0.087 s warm, 172,002 adapter units
was different dates/time/cache workload; now 6.379 s read in one sample,
not a controlled performance improvement or SLA. No repeat cold probe.

Local UI filter: all three attendance options initially selected; unchecked
only "ต้นทาง" and observed 727 trips with 7 date sections and Export
enabled; restored the exact option to full 1,579 / seven sections,
all attendance options selected again, report read evidence unchanged
6379ms. Existing pinned frontend handler rerenders locally; no second
search initiated, not an exhaustive network traffic trace. Export control
readiness ≠ actual workbook or PNG parity. This demonstrates the requested
day-one seven preceding days appear for ONE HUB and report type, NOT
proof of all-HUB/route/Proof/KIT/TBR relationship completeness vs real
source. 4s status polling and other cards not requalified here and not
modified.

## 3. Private real-copy P3 and audit execution runner

`qualify_private_p3.py` bridges the remaining MS042 and MS041 actual-copy
verification. No modification to runtime or prior fixture-only guards.
Exact SHA256-pins prior MS034, MS033, MS042 and audit candidate; original
P3 SQL and audit lookup are pinned against exact runtime Git blobs.
It operates on a verified private local normalized standalone snapshot,
not a provider API or DB URL. Explicit independently supplied expected
authority and normalized-receipt hashes; require MS034 receipt fields,
source DEV identity, generation, source receipt hash, exact normalization
integrity/input-unchanged record. Re-run exact MS033 local gate. This
checks bindings; independent provenance must still be established outside
tool and is never claimed by tool.

Run in isolated POSIX/WSL owner-owned mode-0700 filesystem outside Git.
Input must be frozen, regular, non-hardlinked, no sidecars; output
directory empty, exclusive and private. Size 4 GiB local ceiling and
available workspace >= 4*size + 576 MiB after input. It duplicates exact
source bytes into private output file, rechecks SHA256, opens original
immutable read-only and query_only, use exact original schema and index
fingerprint for P3. Clone only: pinned P3 DDL + two-way projection parity
then ready; separately the exact partial audit index. SQLite authorizer
blocks original-table DML and noncandidate schema operations (including
ATTACH, DROP, ALTER); it permits unavoidable SQLite catalog operations
and candidate-specific index build/reindex. No general arbitrary SQL
interface. Known pinned SQL only; original table/row data compared after.

- For each actual distinct HUB (bounded at 128), compute P3's true
  -8..-2 Bangkok window and previous seven -7..-1 relative to capture
  date, separate scopes. Compare exact legacy vs indexed first/repeat;
  use one ordered unbounded local legacy oracle cursor instead of
  repeatedly querying prior pages, compare **every** indexed 25-item
  page including exact typed row values, scope/day/order, cursor progression
  and explicit terminal empty. Count all 7 days including zero counts.
  Max 2M rows per window; not a report completeness claim.
- Compare exact audit MAX(timestamp) per actual nonnull record ID vs
  grouped source oracle (max 5000), first three point comparisons and
  EXPLAIN index use, plus NULL key. No raw IDs/payloads returned.
- Physical page-count/freelist size before, after P3, after audit:
  local SQLite logical file growth, may reuse free pages and differ
  from Turso billing/storage. Local first observed vs immediate repeat
  times and approximate VM steps, OS cache uncontrolled, not a strict
  hardware cold benchmark or provider latency.
- Compare every original ordinary table including original rowids or
  WITHOUT ROWID primary-key order and exact value/storage type (including
  blobs), original schema objects and allowed candidate additions only,
  clone integrity, original byte hash and metadata pins unchanged.
  Unsupported virtual/shadow tables fail closed rather than silently omit.
- Deadline default 1800s (30..7200s allowed) for qualification SQL/loops;
  initial MS033 preflight/hash/copy, SQLite statement preparation and final
  hash/close may take additional time. Max SQLite value/row length 16 MiB,
  conservative private capacity and no simultaneous writers. A blocked
  run may retain private clone; do not reuse as qualified. Output only
  aggregate counts/metrics, never upload actual private data, receipts or
  hashes. No write workload replay or live trigger qualification; not a
  proof of actual provider write overhead, report/cross-day link closure
  or D1 capacity.

After MS044 local acceptance and separate external provenance verification:
```sh
python3 docs/wtr-ms045-review/qualify_private_p3.py \
  --snapshot "$WORK/out/normalized.sqlite" \
  --normalized-receipt "$WORK/out/normalized-receipt.json" \
  --authority-manifest "$WORK/input/authority.json" \
  --out-dir "$WORK/qualification" \
  --expected-authority-sha256 "$INDEPENDENT_AUTHORITY_SHA256" \
  --expected-normalized-receipt-sha256 "$VERIFIED_NORMALIZED_RECEIPT_SHA256"
```
Use fresh empty 0700 qualification output, never source/actual online DB.
Local synthetic tool qualification **9/9 PASS**, 2 syntax checks; one
initial DDL authorizer denial exposed necessary SQLite CREATE INDEX
internal REINDEX, fixed by allowing only pinned candidate index scope
and rerun passed. Tiny artificially generated SQLite fixture (58 rows),
multi-page same-generation comparison, two calendar windows, original
rows unchanged, audit parity, exact typed row tamper detection,
missing/wrong pin, stale pointer, unresolved sidecar, forbidden original
DML, nonempty output and Bangkok midnight. No real source file received
and no actual copy index execution/size/cold/warm measured. No new
generic audit. Actual dashboard/report evidence is separate.

## 4. Next gate MS046 / release constraints

Obtain verified private frozen source, run MS044 then MS045 real-copy
qualification, report same-generation authoritative source-vs-report
membership and open/cross-day Proof/KIT/TBR/status closure, real seed
size and index write overhead, MS043 report snapshot candidate exact
qualification, bounded provider protocol and temporary delay endurance.
Current DEV report observed but actual all-HUB/history source completeness
unresolved. D1/R2 account-plan/current restore admission still unresolved.
Preserve 4s status, approved cards, source/Proof/ordering/cross-day rules,
filters, Excel/PNG, history and daily report. Initial dates Dec31/Jan1/Jan2
BKK plus older necessary open/linked rows; full seven preceding Dec25–31
through retained Turso fallback for uncovered dates; tomorrow separate;
D1 rolling seven with backup/archive unchanged. No actual migration,
data deletion, schema activation, cutover, paid commitment or Production
release allowed by this review.
