# WTR MS048 — actual DEV report/cache and Excel acceptance evidence

2027-01-01 Asia/Bangkok. Continuation of MS047, no new generic audit.
Review parent `24d250feb6220699ea238552bc5831089f3c9d73`, tree
`9e97cd10b9a7e3b1399a9a302e9f0abb13c392e2`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`; main
`39df260b214526c398e92e12444b5e144510812b` verified before work.
No runtime changes, no new deployment/CI/DDL/migration/production writes,
paid commitment, upstream refresh or EA2 probe. Production RELEASE HOLD.
Actual previous current source snapshot still not received, so prioritize
one controlled bounded actual browser read plus true workbook parity, not
another synthetic index rehearsal or misleading live migration claim.

## 1. Actual dashboard snapshot before report actions

Authenticated existing Turso account Analytics read-only UI, existing
Developer label and $5.99 next invoice, same rounded values as displayed.
Prior MS045 verified Overages OFF; not re-read Billing or invoice this turn
(no setting change, do not claim a new billing check). No account IDs,
invoice links, tokens, raw personal/business records or credential data in
evidence. Account usage and query rankings are asynchronous observations.

| Metric | Current observed used | Displayed allowance |
| --- | ---: | ---: |
| Rows Read | 14.71M | 2.50B |
| Rows Written | 5.04K | 25M |
| Syncs | 2.16 GB | 10 GB |
| Storage | 7.98 GB | 9 GB |

Account top DEV DB Today (UTC): 15.75K queries, 79.4 ms avg, 933.92 avg
reads, 0.32 avg writes, 176.85 MB inbound, 3.69 GB outbound, 2.16 GB
synced, 2.16 GB storage. Top-query observed family ranking:

| Query family | Calls | Avg time | Avg read | Avg write |
| --- | ---: | ---: | ---: | ---: |
| audit MAX timestamp point | 3 | 2.57 s | 195.82K | 0 |
| latest finish-time daily report | 1 | 1.94 s | 146.08K | 0 |
| canonical P3-like prefix | 106 | 10.98 s | 128.57K | 0 |
| completion proof ordered | 2 | 996 ms | 12.48K | 0 |
| live cache by HUB | 1.40K | 318 us | 1 | 0 |

This is before new report action; exact same-generation individual
provider billing is not inferred. P3 ~13.628M read units from rounded
106*128.57K, not an exact total or additive with account metrics.
The daily report top prefix matches MS045 history family and the P3
prefix remains the highest observed volume among listed expensive
queries. Keep 4s status/live cache instead of overfetching.
No storage headroom for a 2.16GB cloud clone (rounded ~1.02 GB account
storage remaining); sync headroom ~7.84 GB arithmetic only. No new export
of the DB, no cloud clone, no invoice/setting access.

## 2. Actual controlled report first/repeat

Existing authenticated DEV daily report, same NE1 scope, all filters,
Dec25 00:00 through Dec31 23:59 Bangkok. On observation page showed
ready-to-search/no results. One deliberate search, then one same-scope
repeat. Whitelisted MS030 DOM evidence field (no source row payloads).

| Metric | First search | Same-scope repeat |
| --- | ---: | ---: |
| Browser role | NETWORK | CACHE |
| Read ms | 6,302 | 8 |
| Elapsed to ready ms | 6,399 | 84 |
| Browser requests started | 1 | 0 |
| Worker origin statements started | 4 | 0 |
| Worker cache/origin role | MISS/OWNER | not invoked |
| Trips and date sections | 1,579 / 7 | 1,579 / 7 |

Single observed absolute first-to-repeat difference 6,315 ms in
ready time (~76x ratio), due to browser cache, NOT a release improvement
or a provider P95/controlled hardware cold benchmark. Exact cold family
read units on adapter metadata: readiness 70 (106 ms), history lookup
146,169 (2,552 ms), completion proof 24,961 (3,013 ms), sum 171,200 over
4 statements, adapter elapsed 5,671 ms. Readiness/lookup/proof elapsed
sum agrees. Four read meta known, four write metadata ambiguous zero,
no reliable write-count data; no application write requested and
no per-report provider billing claim. Repeat metadata retains prior
source-load costs; do not count 171,200 again. No extra search after
repeat. Actual 7 visible day headings, same counts as MS045 one HUB.
No claim of every HUB or source completeness.

## 3. Actual exported XLSX, visible table and detail reconciliation

Clicked full-scope Export Excel, one local attendance filter (exclude
Origin), clicked Export Excel once more. Restored ALL attendance
selections. Report note went 1,579 -> 727 -> 1,579, seven sections
throughout. Existing read evidence remained CACHE / 0 requests. Not a
full browser network trace or cadence/retry test. Both download events
returned completed paths; **both exact files readable in the executor**.
No file uploaded or copied into Git, chat Library or public storage;
contains barcode, route and potentially driver/telephone data. Do not
publish workbook, paths, hashes, raw rows or personal data.

| Metric | Full | Excluding Origin |
| --- | ---: | ---: |
| XLSX file actual bytes | 1,213,906 | 571,752 |
| Sheets/ZIP CRC | 2 / PASS | 2 / PASS |
| Detail rows | 1,579 | 727 |
| Unique nonblank barcodes | 1,579 | 727 |
| Hourly summary groups | 99 | 59 |
| Hourly cells compared to actual detail | 2,376 | 1,416 |
| Hourly cells + group keys and totals compared to visible DOM | 2,376 PASS | 1,416 PASS |
| Total counts / row sums / day totals | 1,579 PASS | 727 PASS |

| BKK date | Full | Excluding Origin |
| --- | ---: | ---: |
| 2026-12-25 | 246 | 115 |
| 2026-12-26 | 250 | 120 |
| 2026-12-27 | 226 | 99 |
| 2026-12-28 | 216 | 103 |
| 2026-12-29 | 239 | 112 |
| 2026-12-30 | 227 | 101 |
| 2026-12-31 | 175 | 77 |
| Total | **1,579** | **727** |

Actual local `openpyxl` read-only parser (no file mutation) confirms
both sheet structures and known headers; 99+59 summary groups,
3,792 hourly cells, row totals and all seven date subtotals separately
reconstructed from detail date/time, vehicle/attendance. No duplicate
barcodes, blank or invalid detail timestamps; no unexpected formulas,
embedded external-link parts or VBA project detected (not a complete
workbook security scanner). Re-read visible DOM for full and locally
filtered report, normalize '-' to 0 and Buddhist dates to ISO, compare
all group keys, hours and totals via SHA256 of canonical sorted aggregate
grid. Full and filtered both exact match independently read workbook.
No raw UI rows transmitted. Exact typed filtered detail multiset equals
full workbook minus excluded Origin records, 852 excluded; no changed
fields, merged or phantom row in the observed export. Re-restored original
UI full scope and recorded 1,579 / CACHE / 0 requests.

New private review-only `verify_excel.py` executes exact checks using
bounded XLSX zip decompression and row count, explicit sheet/columns,
date scope, independent aggregate grid pins, no raw output; no network.
Actual positive pair PASS, 4 targeted rejection checks PASS using same
existing actual files read-only (wrong DOM grid pin, count, excluded
attendance, same file) and 1 syntax check PASS. No synthetic fixture
results substituted. Header mismatch, unsupported date format, malformed
numeric or formula cells fail closed. This is verified one-HUB
seven-day daily-summary UI/Excel parity, not source DB parity, all filters,
history page, PNG/table capture, mobile, all HUBs, 4s cadence or report
after migration. Other filters and status cards unchanged.

## 4. Critical continuation, no repeated blind transfer

Same scratch workspace had no verified current normalized Turso DB
and no shared downloads directory. Unlike the prior DB export timeout,
the **two new small Excel events returned exact completed executor-readable
paths**; this establishes a supported route for completed report
downloads only, not that the older multi-GB export completed or that
its path is recoverable. No new DB export initiated or current source
receipt/provenance claimed. Prior MS044+MS045+MS047 remain the exact
private qualification work order. First resolve the previous transfer
and independent authority/receipt; no substitute from XLSX or historical
R2 archive. D1 current plan unverified (MS047 official dashboard sign-in
and earlier account billing-read 403), no D1 SQL/import or plan change.
No new paid commitment. Need actual private copy and current D1 allowance
rather than repeated synthetic tests. Authorized plan/index/migration
remain staged review-only, no DDL/cutover/delete prior to acceptance.
Initial seed Dec31/Jan1/Jan2 Bangkok + older needed open/cross-day/link
dependencies, full preceding Dec25–31 immediately via retained Turso
hybrid fallback, tomorrow separate, rolling 7-day D1 + backup/archive.
Production RELEASE HOLD.
