# MS055 — private five-stage cold-search, P3 and migration qualification

2027-01-02 Asia/Bangkok. Continuation of [MS054](../wtr-ms054-review/README.md)
(PR #132 checkpoint 8285850990), not a new audit.
Review parent 94fc9458931de64462f4bcb2c83a6ede71838e17,
tree 884adc0816cf1af26a474b0d96f063be9da6eb18.
DEV and validation branch both 8b172437e5fe9be356c6f720be33a5db156f3869;
main 39df260b214526c398e92e12444b5e144510812b reverified.
Prior Hosted 1286/1286 and DEV #814 1150/1150 are MS054 evidence,
not new runs. No runtime, asset, workflow, live DDL, seed, deletion,
cloud resource, provider request, EA2 retry, login, or paid commitment.
Production RELEASE HOLD.

## New work addresses the actual MS054 bottleneck

Prior real NE1 report Dec25–31: first search ready 9143ms, repeat 605ms,
4 SQL statements, adapter history lookup 146301 of 171332 read units
(not billed rows), actual provider report writes unknown; P3 UTC-today
186 calls averaging 11.87s and 130.07K read units. No repeated live
search to produce new synthetic counts. Previous MS032 finish-index
experiment regressed at adversarial high duplicate density, and MS042 P3
projection had read benefit with extra write work. Neither is authorized
for activation. MS055 adds the missing private-copy comparison and restore
route, not a new speculative runtime rewrite.

### 1. Exact cold history query and restore gate

`cold-plan.json` extracted from the exact active candidate tree's stage
contract 5318878ee170e223ca93c7dae551cf0e836fed7a6935d5d70be01946d864f21f
and final index.js b0f9164b5a482df92018c9b3e12830f7206ccc97483e1f3054bc2e52b2bebac1.
Includes unchanged legacy and existing reviewed indexed history lookup
SQL with LIMIT 5001 overflow sentinel, exact business completion timestamp,
HUB, latest-pointer/rowid join, JSON validity, deterministic order; only
the already-reviewed finish expression index. Plan hash
5399ba6615645ca78ab12be159e6c8eab822351eaa0416b7af869e72add573c2.
No planned-date shortcut or new live schema.

New `qualify_cold_restore.py`: takes independently authenticated
MS044/MS033 normalized frozen SQLite input and three independent pins.
Requires exact previous gate, private mode 0700 outside Git, regular
owner-only nonaliased inputs, no sidecars (even dangling links), 4GiB
local image ceiling, 5x input size + 576MiB free upon admission.
Existing MS034 raw 2GiB ceiling NOT relaxed. Source immutable/read-only;
two newly created 0600 local files only. Actual SQLite backup from
source then actual restore from backup; compare exact original schema,
rowids and typed values, user_version/application_id/encoding, integrity
and foreign keys. Create only the pinned finish index on the restored
clone under MS045 authorizer. Compare exact ordered raw candidates,
first/repeat seven prior BKK days, each individual day, and preceding
31 days, for every distinct HUB present in source history/registry/latest
(max128; not a claim of all configured/authorized HUBs). No extra
provider statement. Stream exact typed rows and per-HUB day partition
counts if the seven-day query isn't capped; 5001 correctly marks overflow,
not completeness. Record aggregate local active SQLite timings and VM
steps, index build and file growth, per-HUB regression and overflow
counts; no sensitive IDs or payloads printed.

On the restored clone only, repeat an identical bounded artificial insert
workload (max64 existing latest payloads, new test IDs, same timestamps)
before and after index; rollback each, verify full original row parity.
Measure local VM/logical changes; not actual live write rate/billing.
Drop only newly created finish index on that same local clone, verify
exact original schema/typed rows again. Backup file privately rehashed,
original snapshot/receipt/authority unchanged. No actual Turso/D1/R2
restore proven, no provider quota/savings inferred. Raw history SQL is
before application Proof/cancellation processing; complete final report,
filters and full link closure remain separate acceptance gates.
The SQL phase has bounded deadline and disk checkpoints; input hashing,
prior preflight, backup close/final verification may add time.

### 2. P3/audit and write amplification, reuse existing copies

Run unchanged pinned MS045 first: exact P3 canonical day, 25-row cursor,
every page for each actual source HUB in two historical windows,
audit point parity, added index bytes and original-table parity.

New `qualify_p3_replay.py` consumes only the two named private clone
outputs from stages 1 and 2 in the same batch; no additional full DB copy.
Require three source pins, exact original schema and typed parity,
exact P3/audit additions from pinned definitions, bidirectional projection
parity, exact original latest pointer trigger and ready. Two transactions
on those dedicated clones only, identical up to64 artificial same-time
history inserts using frozen latest payloads and new IDs; authorizer
restricts writes to the exact history insert and known latest/projection
trigger-maintained tables. Measure only insert statements (separate
from parity verification). Check latest winner, matching original table
changes in transaction and P3 derived parity before rollback. Rollback
both, verify original data, exact candidate additions, ready, derived
parity and integrity again, source rehashed. Local workload is not full
syncMs, audit write stream, real arrival/correction incidence, provider
trigger compatibility, actual cost or end-to-end runtime acceptance.

### 3. One command, five executable offline stages

`run_private_qualification.py` uses fixed pinned runners:
1. cold report index + local backup/restore/rollback;
2. MS045 P3/audit exact page and original-table parity;
3. P3 write amplification and in-transaction/rollback parity using
   those same two clones;
4. MS047 initial 3-day seed plus dependency closure and capacity;
5. MS047 rolling model with seven prior days, today and tomorrow separate.

Child stdout/stderr stay in private directory, credentials not inherited,
exact receipt and original data rehashed per child; subprocess timeout
3h per child, individual runner bounds can be tighter. Stage admission
checks free space (5x for cold/seed, 4x P3, 3x P3 write replay plus
576MiB), includes retained prior outputs, not a guarantee of total
multi-GB space/time. Earlier output preserved if a later stage blocks.
No automatic retry, cleanup, activation or copy of raw data to GitHub,
Library, CI, chat or cloud. Atomic state checkpoint and explicit false
provider, history and activation claims. One pending real-source gate,
not five repeated owner approvals.

Use only after independent source terminal/provenance acceptance under
MS049 and MS044 normalization (prior real export unresolved):
```sh
python3 docs/wtr-ms055-review/run_private_qualification.py \
  --snapshot "$WORK/normalized.sqlite" \
  --receipt "$WORK/normalized-receipt.json" \
  --authority "$WORK/authority.json" \
  --out "$WORK/new-private-0700-qualification" \
  --expected-authority "$INDEPENDENT_AUTHORITY_SHA256" \
  --expected-receipt "$VERIFIED_NORMALIZED_RECEIPT_SHA256" \
  --expected-source-receipt "$INDEPENDENT_SOURCE_RECEIPT_SHA256"
```
Output must already exist, empty owner-mode-0700, outside Git. Do not
generate purported independent pins from untrusted files; no new token,
source export, or live DB operation from this tool. All five passing
still does not authorize DDL/migration or prove final historical
report coverage/provider costs.

## Executed local tests (artificial ONLY)

SQLite 3.55.0. New focused tests 12 cold restore + 7 orchestration + 1
actual five-child subprocess integration = **20/20 PASS**, six Python
syntax checks PASS. Integration uses existing 93-transfer-row synthetic
fixture, actual SQLite files and exact existing source gates (artificial
receipt ONLY to exercise the orchestration, no provider authenticity).
All five actual local child processes returned accepted local status.
A deliberately modified projection with unchanged row count was denied
before replay; source, baseline and tampered synthetic image remained
byte-unchanged during denial. Initial run uncovered a mistyped batch pin
and later prior parity's temp SQLite schema causing candidate authorizer
denial; corrected exact pin using verified parent blob, then re-opened
same private clone to preserve (not weaken) exclusive-main authorizer.
Final tests all passed.

| Actual local test measurement (synthetic fixture) | Legacy | Candidate |
|---|---:|---:|
| Finish index: artificial inserts | 18 | 18 |
| Finish index: SQLite VM steps floor-to-100 | 2300 | 2800 |
| Finish index: SQLite logical changes | 36 | 36 |
| P3: artificial inserts | 18 | 18 |
| P3: insert VM steps floor-to-100 | 2200 | 5700 |
| P3: logical changes before rollback | 36 | 54 |

P3 +159.09% local insert VM work, +50% logical changes in this tiny
fixture. Finish +21.74% local VM work. Floor100 counters approximate
work only, not reads/writes billed, nor representative of actual rates.
Backup and restore each 282624 bytes, raw seven-day check 1 row
across 2 synthetic HUBs, projection 18 pointers; initial seed 56 selected
+37 retained=93, rolling 73 selected+20 retained=93. These are the
existing synthetic fixture, not NE1 or actual DEV totals.
`evidence.json` has aggregate execution result. Reproduce the three
test files explicitly with Python; no new Hosted run or cloud bill.

## Critical gates remaining and Main Brain decision

No admitted independently verified current source file is present in
this project workspace; prior shared scratch is unavailable following
workspace maintenance, previously no independently verified full export.
No evidence that an actual complete provider snapshot has been destroyed
or that prior export succeeded. Do not blindly retry export or create
a cloud clone (MS054 storage 7.99/9GB, DEV DB 2.16GB, headroom ~1.01GB).
MS049 terminal/authority and MS044 normalized copy are the next
indispensable input; provider plan/actual D1 capacity unresolved.
No remote restore, actual provider Rows Read/Write savings, actual
first-search improvement, all-HUB final report membership/corrections,
natural TBR matched behavior or sustained 4s live cadence proven today.

Next: obtain independently authenticated consistent source through an
authorized private local operator without sharing raw files or secrets
in chat/GitHub/Library. Run the five-stage batch once; assess actual
local file growth, read and write tradeoffs, overflow and dependency
closure. Separately verify provider compatibility/admission and exact
all-HUB final report output and archive restore, then seek scoped
authorization only for material live changes. Initial seed at actual
Bangkok migration date yesterday/today/tomorrow plus older required
links; e.g. Jan2 date seed Jan1–3 and immediately available previous
7 days Dec26–Jan1 via retained Turso fallback. Rolling 7-day D1 and
backup/archive unchanged, tomorrow separate. No purge, migration,
cutover or live index approval. Keep 4s polls, approved cards,
Proof/KIT/TBR, cross-day, filters, Excel, PNG, history/daily and
temporary-response behavior unchanged. Production RELEASE HOLD.
