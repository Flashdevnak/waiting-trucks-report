# WTR MS047 — Disk-backed private seed capacity model

Checkpoint 2027-01-01 Asia/Bangkok. Continues MS046, not a new audit.
Review branch only; DEV/production code, deployment and schema unchanged.
Parent `45e2f3b0eb8f1295b7a15621e7d6e908bbe1d6e8`; DEV
`28d3c2259fb27325523dc4495194e02fb4715659`; main
`39df260b214526c398e92e12444b5e144510812b`. Production RELEASE HOLD.
No new paid commitment or provider writes.

## Current inputs, not extrapolated

- MS045 actual DEV NE1 preceding 7 days Dec25–31: 1,579 trips, cold
  ready 6.476 s, adapter units 171,108 (not provider billing).
- MS046 historical actual R2 byte/hash/line parity 57/57, 842,484
  archived rows; 4 current + 1 historical D1 bookmark returned. Neither
  is a current complete export or proof of successful restore.
- Rechecked available local workspace: no completed private exact current
  source or independent receipt surfaced. Previous download was not
  admitted. No repeat transfer/EA2 probe. Local workspace free observed
  18,935,664,640 B before receiving a source image.
- Previous account subscriptions endpoint returned 403. Browser fallback
  to official Cloudflare dashboard redirected to sign-in; no sign-in attempt,
  account permission change or new resource. Active D1 plan and actual
  quota remain unverified. Earlier documented Free reference 500 MB/DB,
  5 GB/account and 100k daily rows written is not proof this account is Free.

## Implementation

The previous exact MS035–038 fixture planner materializes every source row
and has a hard 50,000-row / 64 MiB fixture ceiling. That is not a real
2.16 GB snapshot workflow. Add `seed_capacity.py` (independent review
tool, no runtime wiring) to use private local SQLite disk-backed graph,
indexed normalized Proof+HUB keys and cycle-safe recursive UNION over
bidirectional edges. It reads each row individually and stores only
identity/edges, root-row IDs and membership in a separate private ledger;
no full payload collection, new cloud resources, or network calls.

- Pins original MS035 semantics/schema + MS034 normalizer and MS033
  preflight code. Strict source table inventory and transfer column
  schema; any unexpected table or transfer-column drift blocks.
- Root date from snapshot capture Bangkok date, not host clock. Initial
  dates Dec31 / Jan1 / Jan2 for a Jan1 snapshot. The seven historical
  dates are Dec25–31 from retained Turso when uncovered; tomorrow is
  separate. Rolling MODE models seven preceding dates plus today and
  tomorrow, not nine historical days and not a deletion schedule.
- Preserve older active/open/unknown and cross-day routes, all exact
  same-HUB route/Proof line closure including multiple hops, selected
  registry and history rowids, all linked Proof tables, whole required
  snapshots. Co-resident unrelated snapshot rows do not root their
  unrelated details. Ambiguous candidates remain distinct; report
  cross-HUB reuse instead of linking across HUBs.
- Select 13 eligible tables; source retained partition is never deleted.
  9 control/credential and 3 ephemeral tables stay empty in model.
  Latest pointer rebuilt by exact pinned DDL, compare winner including
  same timestamp rowid tie and business_day independently; ready=0.
- Selected typed source and local model read-back use deterministic
  length-prefixed canonical per-row SHA256 plus counts for each table;
  source selected+retained count partition checks; retained digest
  recorded privately, not reconstructed/exported and not separate
  archive parity. Exact byte semantics checked for SQLite values, not
  physical-page equality to source. Source untouched and rehashed.
- Run target integrity and foreign-key checks, count actual local image
  bytes from page geometry and filesystem, local SQLite change counts
  including triggers, and screen against conservative decimal 500 MB
  reference. No D1 storage/writes estimate substituted for provider
  import/billing. Current indexes are included; candidate added indexes,
  provider-specific overhead, query and import quota still separate.
- Inputs private POSIX 0700 outside Git, owned regular nonaliased files,
  sidecars absent, current DEV normalized receipt bound to independently
  authenticated authority, normalized receipt and original source receipt
  SHA256. Up to 4 GiB local image; require 5x input image + 576 MiB free
  after receiving it (MS033 also checks source filesystem separately).
  24 MiB SQLite cache per connection, 16 MiB SQLite value/row limit
  (larger row blocks), temp_store FILE. Graph/materialization has a
  3600-second deadline and periodic disk reserve checks; prior pinned
  source preflight/digest stages need separate time budget. The reserve
  is a guard, not guaranteed total disk/RAM ceiling; a limit/error
  fails closed. Successful result includes private bindings/hashes,
  target, ledger, never shared or uploaded. Failed run's output remains
  private and unaccepted; new empty output directory for another run.

## Local qualification

18/18 targeted unit tests PASS (synthetic, no real provider data). 2 Python
syntax checks PASS. Actual measured synthetic results (not DEV counts):

| Case | Source transferable rows | Selected | Retained | Local model bytes |
|---|---:|---:|---:|---:|
| Original Dec31 initial fixture, exact old parity | 93 | 56 | 37 | 278,528 |
| Original Dec31 rolling model, exact old parity | 93 | 73 | 20 | 282,624 |
| Jan1 boundary initial model, exact old parity | 93 | 53 | 40 | 278,528 |
| Jan1 boundary rolling model, additional local observation | 93 | 71 | 22 | 278,528 |
| 55,000 added history rows, beyond old ceiling | 55,093 | 27,556 | 27,537 | 19,640,320 |
| 2,400-route multi-hop distinct graph, old exact parity | 7,292 | 7,255 | 37 | not separately recorded |

Large fixture local SQLite changes 55,068 incl. triggers (NOT billed D1
rows). Graph fixture 2,408 route keys and 2,403 groups. Large case repeats
two identities; distinct graph case stresses 2,400-route chain. Tests
include exact old selected and retained hashes across 13 tables, BKK
year boundary, older dependencies, HUB reuse and incidental snapshot,
typed BLOB/NULL/text, missing registry, malformed payload and timestamp,
unknown table/column, pointer business-day tamper, excluded controls,
capacity/timeout and independent receipt pins. Private wrapper uses a
fabricated receipt on synthetic data solely to exercise gates; this tool
does not authenticate external provider assertions independently. No
multi-GB real snapshot benchmark or provider migration.

## Exact next executable action

After MS044 normalization + MS033 PASS on an authorized independently
bound private current source, from private POSIX/WSL workspace with
adequate space, run separately in NEW empty 0700 dirs:

```sh
python3 docs/wtr-ms047-review/seed_capacity.py \
  --snapshot "$WORK/normalized.sqlite" --receipt "$WORK/normalized-receipt.json" \
  --authority "$WORK/authority.json" --out "$WORK/seed-initial" \
  --expected-authority "$INDEPENDENT_AUTHORITY_SHA256" \
  --expected-receipt "$INDEPENDENT_NORMALIZED_RECEIPT_SHA256" \
  --expected-source-receipt "$INDEPENDENT_SOURCE_RECEIPT_SHA256"
# Same flags, a distinct empty out directory, add --rolling-model.
```

Do not generate pins from the same untrusted files as a substitute for
independent authority; never upload actual DB, private evidence, receipt,
ledger, private hashes or creds. Preserve original data and verify receipt
and local target; no provider writes. Run MS045 P3/audit index and MS043
exact reports on authorized private copy. Compare real initial and rolling
model sizes, exact seven-day all-HUB parity, selected dependencies, candidate
index growth, query latency and actual quota budget. Account D1 admission
and real export are independent blockers; no use of R2 historical bytes
as current dataset. No assertion of complete 7-day coverage or 100% ready.
No deployment, live migration/DDL, import, destructive archival, or cutover
without separate acceptance. Keep 4-second status and approved UI unchanged.
