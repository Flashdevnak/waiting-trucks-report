# MS059 — actual account D1 usage and migration admission

2027-01-02 Asia/Bangkok. Continue MS058 (#8296835254), not a new audit. Review-only parent 6e7aa1d0331e52b7a022f3586b8bbd372a8f16cd; DEV and validation 8b172437e5fe9be356c6f720be33a5db156f3869, main 39df260b214526c398e92e12444b5e144510812b. Prior Hosted 1286/1286 and DEV #814 1150/1150 preserved as previous evidence, not new runs.

## New actual evidence

One read-only GraphQL analytics request (not SQL) using the connected Cloudflare account. Query account-level `d1AnalyticsAdaptiveGroups`, grouped **only** by UTC date, whole account not filtered to WTR, Dec30–Jan1 inclusive. Zero GraphQL errors, one account, two date groups. No account identifier or database records published. See `evidence.json` for query shape and aggregate response. No returned group for Jan1; distinguish unknown/not returned from zero. Adaptive analytics are historical observations, not authoritative billing or a guarantee of complete unsampled data, future usage or remaining quota on Jan2.

| UTC date | Read queries | Rows read | Write queries | Rows written |
|---|---:|---:|---:|---:|
| 2026-12-30 | 228 | 74,304 | 8 | 32 |
| 2026-12-31 | 12 | 5,694 | 0 | 0 |
| 2027-01-01 | not returned | not returned | not returned | not returned |

Conditional Free-plan reference: 5,000,000 rows read/day and 100,000 written/day, 500 MB per database, 5 GB account storage and 10 databases; daily reset 00:00 UTC (07:00 Bangkok). Cloudflare reports Free-tier SQL daily limits are enforced since 2026-09-01. Official [pricing](https://developers.cloudflare.com/d1/platform/pricing/), [limits](https://developers.cloudflare.com/d1/platform/limits/), [enforcement](https://developers.cloudflare.com/changelog/post/2026-09-01-d1-free-tier-limit-enforcement/), [analytics](https://developers.cloudflare.com/d1/observability/metrics-analytics/), consulted this checkpoint. Index maintenance may add billed writes; DDL may contribute both read and write rows. Do not equate local SQLite logical changes or transfer rows with D1 billable writes.

Conditional retrospective headroom (not current admission): Dec30 4,925,696 reads and 99,968 writes, Dec31 4,994,306 reads and 100,000 writes. Earlier MS056 inventory 5 DBs totaling 2,474,639,360 bytes is carried, not re-queried: conditional decimal 5 GB account headroom 2,525,360,640 bytes, 5 database slots. Per-database cap independent; account headroom is not one DB's permitted size. Earlier subscription API 403 and failed interactive verification remain unresolved; no re-login, fee/plan changes, or entitlement assertion.

## Fail-closed next admission

No actual independently authenticated current snapshot in this executor; previously unresolved private export not presumed complete, no retry. Existing MS047 seed/rolling model and MS055 five-stage batch already implement the offline capacity and parity work; do not add a duplicate synthetic gate. MS057 and MS058 require actual private archive/independent source when authorized. The analytics closes only the historical account usage observation, not zero-paid admission. Save these new aggregates without live SQL, CI or deployment.

Run only on authorized private operator with independently verified source receipt, terminal evidence and authority (MS049/MS044). No raw DB, private evidence, keys, credentials or private hashes shared in GitHub/CI/chat/Library. Use exact existing scripts and capture aggregate stage evidence:
1. MS055 five stages (cold restore/history, P3, write replay, initial seed, rolling capacity).
2. MS057 actual private archive restore and MS058 typed reconciliation; separate historical vs current source.
3. Confirm actual D1 plan/entitlement with authorized operator (no upgrade). Verify actual destination DB size and account capacity, exact source selection + existing indexes + candidate index overhead, real provider compatibility, write/read estimates including indexes/DDL, background usage reserve, bounded rollback/retry overhead. Do not extrapolate from two historical date groups; obtain recent account usage at future decision time and use UTC reset boundary. Do not claim free import merely because 3 calendar dates or the prior historical maximum fits. Missing plan/forecast/authority or nonpositive safe budget blocks all cloud writes; no implicit paid admission. No live trial without separate scoped approval.
4. Exact all-HUB report/links and rollback verification remain mandatory. No purge or cutover without approval.

Initial seed yesterday/today/tomorrow at actual Bangkok migration date + older open/cross-day linked data; full seven historical dates immediately from retained Turso, tomorrow separate; rolling seven + backup/archive. Preserve 4s status and 60s freshness, cards, Proof/KIT/TBR, filters, Excel/PNG/history. Do not repeat EA2 401/HAR or historical R2 scans. No new source SQL, live D1 SQL, R2 reads, provider mutation, paid commitment, test, CI dispatch or deployment. Production **RELEASE HOLD**.
