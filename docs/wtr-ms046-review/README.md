# MS046 — actual exhaustive R2 archive integrity and D1 recovery bookmarks

2027-01-01 Asia/Bangkok. Continuation of
[MS045](../wtr-ms045-review/README.md), not a new audit. Review parent
`9c63d2ae934c383a923b706471686bb94daba9b9`, tree
`cc0bd85b6bb3f97c4a08fa60964074f0590d8bd4`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b`; inherited Hosted
1286/1286 and DEV #813 1150/1150, Worker version at MS040
`8419ff88-8a69-4940-8f34-c92486f04603` 100% DEV then, not re-run or deployed.
Production RELEASE HOLD. EA2 401 skipped. No current export/cutover/live
DDL, restore, resource creation, payment, or account setting change.

## 1. Real R2 readiness and quota admission

Read-only Cloudflare management API, account-adaptive analytics (not
billing receipt), and exact existing project bucket. No new Turso SQL,
MS source replay, data transfer out of private Cloudflare tool result,
or repeat attempt at unresolved browser Export. No raw business data,
account identity, credentials or D1 bookmarks output/published.

- Bucket `wtr-dev-7day-archive-20261201`: APAC, Standard, default
  jurisdiction; all 58 returned existing objects individually marked
  Standard. Object list total 182,899,921 B (57 parts + 16,477 B manifest),
  largest object 5,230,596 B. Existing resource, no new object.
- Enabled lifecycle rule only aborts *incomplete multipart uploads*
  after 604,800 seconds (7 days); no completed-object expiration or
  storage-class transition in returned rules. Bucket Lock rules **0**.
  Managed public domain disabled; custom domain count 0. This is not
  proof of every possible permission/Worker-mediated route. Archive is
  not protected against all authorized deletions; retain no-delete
  interlock, review explicit retention/lock policy and cost separately;
  no unilateral or irreversible lock setting.
- Actual account-wide R2 adaptive analytics Dec 2 2026 00:00 UTC through
  Jan 1 2027 05:20 UTC (about 30 days): ListObjects 21,775; GetObject 69;
  PutObject 59; DeleteObject 59; HeadBucket 10; ListBuckets 11;
  PutBucket 2; DeleteBucket 1. These are provider-reported historical
  activity, not actions initiated here; not exact monthly billing or
  classification of all possible operations. No causation inferred.
- Current official [R2 pricing](https://developers.cloudflare.com/r2/pricing/)
  Standard free tier 10M Class B/month, 1M Class A/month, 10 GB-month,
  egress free; Infrequent Access excluded. All listed objects Standard,
  observed account ops many orders below included request ceilings.
  Bounded 60 object GETs (three manifest, 57 parts) + one ListObjects
  admitted under observed standard-request allowance; no new storage,
  writes/egress fees/new payment or paid commitment. Exact billing
  invoice/plan cannot be independently attested by adaptive analytics.
  No unlimited paid budget inferred.

## 2. Actual 57/57 R2 archive parts verified

MS033 had manifest + listing parity and **2** sampled object bodies,
including actual local replay of one old part. MS046 now checked
**all 57/57** current object bodies from the exact same historical
manifest, never wrote or exposed the bodies. The exact bytes of
manifest.json (16,477 B) hashed to
`57ada191f09613a9ae4ba7c625cb15b8468e37cea8b6618fdd7f2ad514fc52b1`,
matching content-addressed snapshot key. Internal original-source SHA256
`a452e7c4e23e0adbc1d8798a9ea758ffcbb0f3fd3ec8452b7fca15bb35b0b70b`
matches prior MS033. The first comparison mistakenly used the
internal source hash for manifest body and stopped without reading parts;
corrected the distinction with an explicit exact body hash + internal
source hash recheck, then read the bounded manifest part metadata.
No actual manifest drift: these are different objects' hashes.

For each manifest part (unique exact key), inside authorized provider
tool process: GET bytes only for that key, require exact compressed
byte length and SHA256, then decompress gzip and check raw byte length
and SHA256, count LF-delimited rows and require final LF and exact line
count. Bounds max compressed 6 MiB, raw 34 MiB; actual largest raw
33,554,377 B. One first large object and 3-object sequential batches,
stop on first failure, no raw payload/line values transmitted to chat or
GitHub. 57 unique successful part receipts, no failures, all sums exact.
Subsequent batch loop elapsed 134.745s (excludes initial part and
manifest/list/admission calls; not restore or end-user latency).
Archive JSONL compressed 182,883,444 B (~182.88 MB decimal) from
1,281,851,348 B (~1.282 GB decimal), reduction **85.73%**;
not a measure of current Turso SQLite file, D1 capacity or performance.

| Archive table | Parts | Actual hash-verified rows |
| --- | ---: | ---: |
| ms_route_history | 39 | 785,186 |
| ms_proof_events | 3 | 46,233 |
| ms_proof_details_v2 | 3 | 3,938 |
| ms_proof_route_meta_v15 | 3 | 2,147 |
| ms_proof_seen_v2 | 3 | 4,828 |
| ms_proof_snapshots | 3 | 129 |
| ms_proof_acknowledgements_v2 | 1 | 3 |
| ms_proof_print_log | 1 | 16 |
| truck_history | 1 | 4 |
| **Total** | **57** | **842,484** |

Reconciled actual line counts to each of nine archived table counts and
historical source=hot+archive in manifest for all 9 tables. Total manifest
source 936,487, hot 94,003, archive 842,484. Hot/source totals are
manifest claims, not newly verified current source/hot bytes.
Full sanitized receipt in `archive-verification.json` (no row data).
`python3 docs/wtr-ms046-review/verify_receipt.py` consistency checks
actual receipt; PASS, 4 targeted in-memory corruption cases (duplicate
key, raw hash failure, wrong row count, false activation) fail closed,
one syntax check PASS. Receipt checker does not authenticate a provider
signature or re-fetch data.

**Accepted scope:** exact historical archive compressed/raw byte hashes
and line counts 57/57, not merely listing metadata. Not full typed
JSON decoding/replay across 57 objects, independent original source
reconciliation, current snapshot, full recovery of excluded nine
control/credential tables, live rolling retention, or successful database
restore. Prior archived-part actual local replay remains limited to its
own sample. Do not delete source/hot data based on this evidence.

## 3. Actual D1 recovery bookmark readiness, without restore

Current read-only D1 management inventory (5 account DBs, 2,474,639,360
file bytes, one unrelated account DB redacted; same total as MS040).
Metadata-only, no D1 SQL. Retrieved current Time Travel bookmark for
each of four existing project DBs (nonempty 59-char opaque values,
not retained in GitHub/chat); no restore POST. For restore DB, also
requested nearest available bookmark at or before 2026-12-31 00:00 UTC
and provider returned a nonempty bookmark. Exact historical bookmark
timestamp or contents not independently restored.

| Existing project DB | File bytes | Current bookmark |
| --- | ---: | --- |
| wtr-dev-7day-restore-20261201 | 310,341,632 | RETURNED |
| wtr-dev-7day-qual-20261201 | 310,329,344 | RETURNED |
| wtr-d1-hybrid-pilot-20261124 | 1,782,689,792 | RETURNED |
| waiting-trucks-report-dev-db | 66,830,336 | RETURNED |

4/4 current plus 1 historical bookmark returned. Metadata num_tables=0
does not establish true table inventory/content. "Bookmark returned"
is recoverability metadata, NOT a successful restore, restore-time SLA,
or evidence the database holds current complete DEV source.

Public [D1 limits](https://developers.cloudflare.com/d1/platform/limits/)
[pricing](https://developers.cloudflare.com/d1/platform/pricing/) currently
show Free DB max 500 MB / account 5 GB / 10 DBs, 5M read and 100k written
per day; Time Travel 7 days Free vs 30 days Paid. Conditional 5 GB
minus actual aggregate file bytes = 2,525,360,640 B; 5 existing DBs.
Existing pilot > public current Free per-DB max; do not infer active
plan or downgrade/delete from this. Account subscription/billing
permission remained unresolved after prior 403; did not reattempt
same denied endpoint or expand permissions. Actual current D1 quota
admission, three-date seed size + index growth/write budget still unknown.
Neither old 310 MB DB nor archive compression ratio qualifies now.
No D1 creation/import/restore/delete, no new paid service.

## 4. Main Brain continuation gate MS047

MS046 closes historical archive byte-integrity gap and verifies actual
existing recovery bookmarks. Current source export still NOT_RECEIVED;
browser download manager policy-blocked per MS045, no new export click.
Obtain independently authorized private current receipt, frozen main/WAL
or verified equivalent; run MS044 + MS045. Do not upload raw DB,
private receipt or credentials, do not use old R2 archive as current
source or invent current seed size. Next: real exact seed membership and
cross-day/open/linked Route/Proof/KIT/TBR/status closure, actual selective
D1 image/index/write/burst estimates, all-HUB source-vs-report parity,
MS043 report candidate, qualified private restore and actual provider
protocol/temporary-delay checks. Confirm current D1/R2 allowance (not
prior denied subscription endpoint) before creating anything. Consider
explicit archive immutability and verified recovery interlock, no
destructive or permanent setting without separate Owner approval.

Keep accepted 4-second status polling and cards, filters, Excel/PNG,
history and daily summary; initial seed Dec31/Jan1/Jan2 BKK plus older
necessary open/linked dependency records. Immediately full preceding
Dec25–31 retained source hybrid fallback (MS045 actual NE1 UI 7/7 days
1,579 trips only), tomorrow separate, rolling D1 seven + Backup/R2 Archive.
No source deletion, migration, cutover, production release or paid
commitment. Production RELEASE HOLD.
