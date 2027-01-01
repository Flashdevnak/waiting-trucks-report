# WTR MS051 — actual Turso usage, scoped completion seek rejection, TBR persistence fix, private batch

2027-01-01 Bangkok. Continue MS050 checkpoint 8280467629,
review parent e79a60cd5174a0c8e0a7be4e3b327e3192e1f365,
tree c220d8492ed12168a99546bacb13cfc9a85bd617. Verified DEV
28d3c2259fb27325523dc4495194e02fb4715659 and main
39df260b214526c398e92e12444b5e144510812b. Review-only, no CI dispatch,
deploy, actual application requests, upstream refresh, EA2, real DDL,
cloud clone, token mint, new paid commitment, data deletion or cutover.
Cloudflare sign-in not retried. Production RELEASE HOLD.

## 1. New actual Turso observation (existing signed-in Analytics UI)

Account Developer displayed. Read-only observation; existing next invoice
$5.99, not a new cost; no billing/overage change. Last prior Overages OFF
MS045 (not remeasured). Asynchronous rounded account counters shown:

| Metric | Used | Allowance |
| --- | ---: | ---: |
| Rows Read | 19.94M | 2.50B |
| Rows Written | 9.35K | 25M |
| Syncs | 2.16 GB | 10 GB |
| Storage | 7.98 GB | 9 GB |

Approximate displayed storage remaining 1.02GB (88.67% used). No room for
an additional 2.16GB cloud database at this observed allowance. Today UTC
top DEV database: query time avg 80.3ms, avg rows read 838.12, avg rows
written 0.39, queries 23.79K, synced 2.16GB, inbound 384.92MB, outbound
4.34GB, storage 2.16GB.

| Query family (Today UTC) | Calls | Avg latency | Avg rows read | Avg writes |
| --- | ---: | ---: | ---: | ---: |
| audit MAX timestamp | 3 | 2.57s | 195.82K | 0 |
| latest completion report | 2 | 1.88s | 146.12K | 0 |
| P3 canonical | 140 | 11.49s | 129.36K | 0 |
| modern scoped completion proof | 4 | 1.07s | 12.48K | 0 |
| current route + latest history payload | 528 | 74.5ms | 1.93K | 0 |
| hub union | 17 | 11.9ms | 1.64K | 0 |
| current routes | 3 | 38.4ms | 813 | 0 |
| active cancellations | 531 | 1.13ms | 46.91 | 0 |

P3 displayed calls * rounded average ~18.1104M read units, not an exact
provider billing count or additive with total usage. Previous MS048
14.71M/5.04K account read/write, but these rounded snapshots do not isolate
any action's cost. Current 19.94M and 9.35K are actual displayed usage;
no new application query to produce this observation. No invoice link,
account ID, credential, source rows or private records in evidence.

## 2. Modern completion proof — actual exact-query local candidate assessment

Source-pinned staged index.js SHA256
af4540ef2c8edad3e52eaff23e07558c8abdbd1933d124b96c5c6645a39de161.
Original scoped modern report SQL is extracted exactly, including CAST,
json_valid, LAG ordering snapshot_at,rowid, 2026-09-08 boundary, source
SCHEDULE or permitted observed transition. Keep legacy/non-report global
burst qualification unchanged. New seek_sql uses EXISTS per exact string
ID, candidate witness predicate, immediate prior *valid* history row
ordered by snapshot_at,rowid; same cutoff, no planned-date shortcut.
Two reviewed alternatives: use existing index only, or optional native
partial witness index. No new runtime mode/DDL activation. Invalid JSON
safe CASE predicate; no external raw data. Existing index read pinned.

Actual local SQLite 3.55.0 directed cases and 150 deterministic random
scope/cutoff comparisons (6,000 patterned mixed/malformed records);
identical result sets for legacy and both candidates. 11 directed
assertion groups as reported by runner. Additional four 500-selected-ID
benchmark workloads including 100 other-HUB routes; exact typed source
row parity after candidate build and same insert/update/delete workload,
drop-index rollback exclusively on synthetic clone, integrity PASS.
No claim of equivalent behavior outside exact supported modern string
ID scope or of real billed Reads/Writes.

| Synthetic workload | Rows | Legacy VM steps floor100 | Seek existing | Seek partial |
| --- | ---: | ---: | ---: | ---: |
| mixed 24 snapshots | 14,400 | 1,017,900 | 692,800 | 483,200 |
| mixed 128 snapshots | 76,800 | 5,201,900 | 3,549,100 | 2,475,100 |
| no witness 128 | 76,800 | 5,483,000 | 9,079,000 | 6,645,000 |
| dense schedule 128 | 76,800 | 5,422,500 | 35,000 | 15,000 |

Sparse/no-witness seeks regress +65.58% (existing) and +21.19% (partial).
Dense schedule improves local VM by 99.35% / 99.72%; mixed 128 reduces
31.77% / 52.42%. Single sample local time also significantly regresses
for no-witness. Added partial-index allocated file bytes 274,432 to
3,047,424 on synthetic copies. Write progress counters floor-to-100
**per statement**, 602 calls, coarse 21,600 vs 52,100 VM units; undercount
absolute work, no provider metric. Both seek variants rejected for general
replacement. Do NOT enable an extra index or run the expensive alternative
after legacy fails. Need actual distribution and safe query choice on
admitted private copy; prioritize previously prepared MS042 P3 projection
and MS041 audit index. More candidate testing is not a live improvement.

Reproduce: python3 docs/wtr-ms051-review/qualify_completion.py.
Raw local aggregate in completion-evidence.json; no actual source data.

## 3. New exact staged TBR persistence defect and fix candidate

Existing syncMs maps persisted rows via output(), which maps
schedule_tbr_arrival_at to scheduleTbrArrivalAt. Existing staged fallback
date(r.scheduleTbrArrivalAt) || date(old?.schedule_tbr_arrival_at) thus
looks up wrong property on mapped oldRow. This contradicts existing V29
comment/owner intent to preserve TBR when BusTime no longer returns the
same completed occurrence. An earlier static assertion checked that
incorrect snake_case expression; another mocked old-output behavior did
not reproduce mapped DB shape. Not a change to owner-approved card rules.

Local isolated Node v24.24.0 built-in SQLite (3.54.1), exact 13 pinned
schema migrations and triggers, executed extracted exact staged syncMs,
output, date, normalization, access, completion policy, hash and real
SQLite prepare/batch/rollback. Repair/no-op instrumentation/audit were
stubbed; no full Worker/upstream/cache/actual provider. Reproduced original
defect: absent new optional TBR erases existing persisted timestamp,
one unnecessary enrichment UPDATE (no new Route History). On transition
across BKK midnight original loses TBR in newly written history too.
One-line candidate uses old?.scheduleTbrArrivalAt. Confirmed 10/10 tests
PASS, including original defect reproduction, candidate absent/blank/null
TBR no additional update, new accepted TBR overrides prior, cross-BKK
completion in current/history/latest pointer, same occurrence identity,
different HUB/new planned occurrence no inheritance, committed state
over stale cache/past history, actual failed SQLite transaction rollback
and retry once, preserveMissing/removal and authorization denial. No
source query or changes to Route/Proof/attendance/ETA rules.

TBR correction prevents future unnecessary loss; does NOT backfill or
repair historical already-lost TBR automatically. We did not measure
occurrence rate in actual current source.

### Exact final stage and sealed guard

Initial local build produced intermediate stage hash 3aba6bdb... rather
than final af4540ef...; identified required WTR010 final guarded
composition. No gate was relaxed. Source-generator alternative in
tbr-review-patch.mjs is tested as a one-anchor transformation ONLY,
not the chosen release path: changing legacy generator would break the
pinned WTR010 baseline and owner identity.

Chosen review path: qualify_stage.py extracts exact parent review tree
to private disposable repo, reconstitutes 55-file baseline, uses unchanged
final-stage helper on original contract for exact 58-file final inventory,
then derives a review-only exact single hunk (byte offset 68015) on existing
baseline index.js, adjusts only candidate index hash/size, applies unchanged
guard, compares all 58 final artifacts. 57 identical, one index.js differs,
no frontend asset modified. Candidate final hash b0f9164b5a482df92018c9b3e12830f7206ccc97483e1f3054bc2e52b2bebac1.
Original identity and publisher scope unchanged. New local derived contract
hash 5318878ee170e223ca93c7dae551cf0e836fed7a6935d5d70be01946d864f21f.
No owner pin minted/changed or authorization claimed. Existing local
WTR010 stage test suite with candidate contract and exact inventory
**126/126 PASS**, all staged JS syntax checked. Chromium explicit NOT_RUN
and Hosted NOT_RUN; new authority seal required before CI or DEV publish.
Candidate NOT active, original DEV still running.

## 4. Private batch to avoid manual stop/start for source-copy work

New private_batch.py orchestrates existing exact pinned MS045 private
P3/audit runner, MS047 initial seed, MS047 rolling model sequentially
from an already independently authenticated, MS044-normalized current
source and independently supplied three pins. No new receipt generation,
no external authority inference or source export retry. Rehash frozen
source/authority/normalized receipt, mode-0700 outside Git, nonaliased
owner inputs, no sidecars, verify receipt/source pin, enforce per-stage disk
admission; child runner pins and existing deeper gates remain intact.
Child stdout/stderr private, bounded 2-hour timeout per stage (underlying
checks can be tighter), credentials not inherited, no provider requests,
no external resource creation. Private checkpoint after all stages,
no automatic cleanup or retry, fail closed on failed/missing/overclaiming
attestation. Local PASS is NOT proof of full report source parity,
provider performance/storage quota, D1 import/cost or activation approval.

9/9 orchestration unit tests PASS (synthetic child status only; no
fabricated normalized receipt). Actual current source not available.
No end-to-end batch on real DB. A suitable private POSIX/WSL workspace
must already have enough disk for three retained outputs plus scratch;
per-stage check is not a guarantee of overall admission. Do not place
raw DB or private manifests in GitHub/Library. No paid resources. Execute
only once MS049 independent terminal/source admission + MS044 normalization
passes, using external independently authenticated pins. CLI --help lists
arguments. Receipt capture date determines actual seed dates and lookback.

## 5. Project Brain next executable gate

Preserve 4s status polling, all approved card/Proof/KIT/TBR conditions,
cross-day behavior, filters/Excel/PNG/history/daily.
- TBR candidate exact final-stage delta qualified locally; reissue review
  scope/identity for it and run Hosted gated suite including real browser
  before specifically authorized DEV rollout. No production or live DB
  index changes. Previous MS050 capture test still not completed in Chromium.
- Existing actual MS048 one-HUB seven-day and Excel parity retained;
  full same-generation all-HUB historical membership/content/links and
  actual source/restore/quotas/index qualification remain NOT_RUN.
- Continue MS049 source terminal qualification without mint/export retry;
  after admission MS044 normalized source, then combined private batch.
  Separate full report/links, backup/restore, provider cost/plan and
  migration approval gates are mandatory.
- Initial only yesterday/today/tomorrow BKK plus older necessary open,
  cross-day, linked Route/Proof/KIT/TBR/status; full prior seven days from
  retained Turso on day one; tomorrow separate; rolling seven days with
  backup/archive. No deletion, cutover, source modification or release.
