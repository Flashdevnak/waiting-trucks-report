# WTR Main Brain MS053 — actual pre-release baseline and rollback readiness

2027-01-01 Asia/Bangkok. Continue MS052, not a new audit. Exact candidate
`8b172437e5fe9be356c6f720be33a5db156f3869` still on the isolated validation
branch; previous actual Hosted [#27](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53147294097)
1286/1286 PASS, no rerun. Review parent `679c0b7598cadeebe525d66014edecf21558e259`;
DEV `28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b` verified. Exact new DEV
approval requested in conversation. No self-authorization, branch
change or DEV dispatch in this baseline checkpoint.

## Actual provider pre-deployment observations

- Management GET confirms existing DEV deployment
  `dc1fba4b-cf53-4926-bfb0-bb2bd400a6c4`, version
  `8419ff88-8a69-4940-8f34-c92486f04603` at 100%. Separate GET
  confirms version 674 exists, created 2026-12-31 13:20:20 UTC by
  Wrangler, ASSETS and MS_REFRESH_COORDINATOR bindings present,
  no D1 binding. This proves availability of the old code version,
  not approval, ability to roll back, or restoration of any changed
  data. Code rollback does not restore database rows.
- Read-only Cloudflare adaptive analytics DEV script only,
  2027-01-01 11:45–15:00 UTC (18:45–22:00 Bangkok), no overlap with
  MS050. 1,520 invocations, 4,383 subrequests, 0 reported runtime
  errors; 1,519 success status, 1 client disconnected. CPU p50/p99
  6045/26151 microseconds as reported. This is not provider database
  latency or proof of every HTTP/business result.
- Turso Analytics actual pre-release UI: org metered displays
  24.72M/2.50B read, 12.74K/25M written, 2.16/10 GB sync, 7.99/9 GB
  storage, existing $5.99 next invoice (not new spend).
  Top DEV database Today UTC shows 32.08K queries, avg 74.2 ms,
  770.36 reads / 0.40 writes. Counts shown rounded. Current DB
  storage display 2.16 GB vs org rounded remaining 1.01 GB:
  do not create a new cloud DB clone under ZERO PAID.

| Query family, Today UTC, displayed | Calls | Avg latency | Avg reads | Avg writes |
|---|---:|---:|---:|---:|
| AUDIT_MAX | 3 | 2.57 s | 195.82K | 0 |
| LATEST_FINISH_REPORT | 2 | 1.88 s | 146.12K | 0 |
| P3_CANONICAL | 172 | 11.76 s | 129.81K | 0 |
| MODERN_COMPLETION_PROOF | 4 | 1.07 s | 12.48K | 0 |
| CURRENT_ROUTE_LATEST_PAYLOAD | 804 | 62.9 ms | 1.93K | 0 |
| ACTIVE_CANCELLATION | 807 | 1.17 ms | 46.94 | 0 |
| OPTIONAL_ROUTE_FIELD_UPDATE | 2.54K | 230 us | 1 | 1 |

The last SQL prefix is the exact optional route field UPDATE family
containing expected/entered/pending parcels, schedule KIT/TBR arrival,
arrived parcels and bags. This is a new real provider baseline relevant
to MS051's locally reproduced defect. 2.54K is not a count of incorrect
updates, nor attributable to the TBR issue alone. Never promise all
those writes will disappear. P3 rounded product ~22.33M read units
from 172 * 129.81K; not exact per-query total, not added to org
billing, not attributed to the report search alone.

- Fresh D1 inventory metadata returned all 5 DBs, same aggregate
  2,474,639,360 bytes as MS040; no D1 SQL, imports or writes. Metadata
  num_tables=0 is not evidence of empty DBs. Account plan still
  unverified (previous Billing Read refusal not retried).
- GitHub Actions billing actual overview $0.02 gross / $0.02 included
  discount, billable $0, display included compute $0 of $12, storage
  0/0.5 GB, existing Free plan. No cost commitment or new run in this
  baseline. Recheck at actual dispatch.

## Release comparison contract

After exact owner authorization, re-verify unchanged heads and
candidate Hosted result, fast-forward only DEV, run existing
owner-pinned manual DEV workflow with MS052 exact values, inspect job
steps/logs and provider active version/traffic. Keep previous version
identifier as rollback reference, never perform blind rollback or
data recovery. Confirm Production untouched. In case of failure,
stop release and record exact stage; a version activation does not
prove regression acceptance.

For real after-release comparison, observe a post-activation fixed UTC
window and compare with a non-overlapping pre-activation period with
equivalent workload if available. Provider top-query Today UTC and
metered displays are rolling/cumulative/rounded; first capture the
same named optional UPDATE family and read denominators and show
rounded deltas only if the time window and classification agree.
Do not treat a missing top query as zero or an absolute day total as
a post-release rate; do not infer provider write savings from
synthetic fixture or TBR absence alone. Naturally occurring repeated
route processing and cross-day evidence must be observed, no replay
or extra source refresh. Existing NE1 real report MS048 is one
observed window, not all-HUB baseline. Preserve approved 4s polls,
cards, filters, Excel, capture and daily/history behavior.

Migration gate remains MS049 independently qualified, consistent
private source + MS051 combined local real-copy batch. D1 plan,
real all-HUB membership/links/restore/cost and actual indexed
read/write savings not demonstrated; unchanged retained-Turso
7-day day-one lookback, 3-day initial seed with older necessary
dependencies, rolling 7-day/backup/archive. No synthetic rerun, new
provider application request, EA2/HAR probe, database change,
account change, or new paid commitment. Production RELEASE HOLD.
