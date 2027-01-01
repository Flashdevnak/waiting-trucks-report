# WTR MS050 — actual DEV Worker observation + large-table capture geometry review

2027-01-01 Asia/Bangkok. Continue MS049 without restarting the audit.
Review parent 5c8950e9ddfbb4d14d6c1986da696e7f4a6bc0c8, tree
295429c55fdccd8635d6c67ed199732654f9ec93; DEV
28d3c2259fb27325523dc4495194e02fb4715659, main
39df260b214526c398e92e12444b5e144510812b checked.
MS049 comment 8280179617 and 8280191296 verification blocker retained.
No Cloudflare dashboard retry, EA2, new paid commitment, application request,
upstream refresh, DDL, database write, source export, deployment or CI
dispatch. Production RELEASE HOLD.

## 1. New actual DEV observation

One read-only Cloudflare deployment GET and one analytics GraphQL read
(no mutation). Verified active deployment version
8419ff88-8a69-4940-8f34-c92486f04603, traffic 100%, deployment
created 2026-12-31T13:20:21.213519Z. Same deployment as MS040/MS030.
DEV script only, UTC 2027-01-01 00:00 to 11:45 (exclusive),
Bangkok 07:00–18:45; not a per-version filter. Adaptive metrics may be
sampled/delayed, observation is not a load test.

| Metric | Actual reported |
| --- | ---: |
| Worker invocations | 3,934 |
| Subrequests | 13,859 |
| Runtime errors | 0 |
| success status | 3,919 |
| clientDisconnected | 12 |
| responseStreamDisconnected | 3 |
| CPU p50 / p99 (raw API units) | 7,525 / 23,291 |

Status totals reconcile to 3,934 invocations and 13,859 subrequests;
15 disconnects, 0.3813% of invocations. No inference about individual
HTTP responses, SQL latency, root causes, upstream reliability or user
experience. Prior MS040 post-switch 3,674 invocations, one runtime
exception, 18 disconnects, raw CPU p50/p99 7,526/30,060. Today reported
p99 lower by 22.52%, different window/workload, not a code-change
improvement or statistically controlled benchmark. MS048 cold report
6.399s ready, repeat 84ms ready (browser cache), 1,579 actual NE1
trips over seven days and Excel verification still stand. Turso quota
not re-read; account plan for Cloudflare unverified.

## 2. Capture quality issue and bounded new review candidate

Inspected locally staged DEV asset worker/.dev-assets/ms.js
captureVisibleTable; 1800px width, full filtered deduplicated rows, body count
guard, cloned header, computed height, scale=min(1,8192/max(width,height),
sqrt(16000000/(width*height))). That is intentionally canvas-bounded,
but scaling one image with many rows can reduce text size substantially.
This is a source-derived quality risk, NOT a verified live clipping defect.
Do not alter existing user-visible capture, filters, card definitions or
polling in this round.

New pure helper capture-page-plan.mjs: stable contiguous half-open
row index ranges, conservative ceiling of measured heights, repeated header
budget, max canvas dimension/pixel budget, scale=1; refuses oversized
indivisible row, invalid dimensions, excessive rows or pages instead of
silently dropping content. Independently validate actual rendered geometry
before drawing; header/table reflow and page measurement may differ from
additive estimates. Candidate only, not wired into app or deploy. New
browser UX decision needed at integration: preserve single PNG when it fits;
for large PNG capture consider clearly labeled images inside one downloadable
bundle (no automatic multiple browser downloads), repeated headers, no data
loss, no change in selection or ordering. Do not promise a bundle until
implemented and checked. Freeze one deduped selected dataset once, never
refetch for each page. Any actual layout overrun must split/re-measure or
fail atomically. No partial output called success.

Node v24.24.0 executed node --test docs/wtr-ms050-review/capture-page-plan.test.mjs:
**16/16 PASS**. Pure synthetic geometry only, not actual data:

| Synthetic rows | Pages (42.5/58/91.2px repeated rows; 100px header) |
| ---: | ---: |
| 0 | 0 |
| 2 | 1 |
| 175 | 2 |
| 727 | 6 |
| 1,579 | 13 |

Exact ordered row coverage, no gap/duplicate, immutable output, boundary
rounding, canvas pixel limits, oversized row/header, invalid dimensions,
bounded generation, atomic rejection, actual-layout revalidation.
Counts chosen from prior MS048 bounded real report magnitudes, not actual
tracking data, row heights or page counts. No claimed output PNG or actual
text legibility from these tests.

Prepared capture-stress.mjs based on prior MS023B isolated Chromium
harness; intended local-only cases 2/175/727/1579 rows desktop, 175 mobile,
real PNG decode, compare serialized proof order to selected synthetic rows,
size/text-scale estimates, zero local app API calls. Syntax check PASS.
Actual Chromium process failed EXIT 127: wrapper present but underlying
browser executable absent in this environment. **No stress case executed**.
Do not call that a test pass. Live tracking navigation avoided because
loadInitialData/restartRealtimeTransport/realtimeTick can send shared
refresh and msRoutes path can call refreshMsIfStale. Do not introduce
additional source calls for capture proof. Existing live Excel MS048
remains the actual export evidence, actual PNG remains NOT_RUN.

## 3. Next gate / Project Brain

1. Continue existing MS049 private current export admission only with an
   independently verified source terminal and current receipt. No CLI mint,
   export retry, cloud clone or live index/DDL while authority/budget missing.
2. Current real source integrity, real index rehearsal/space, exact all-seven-day
   source reconciliation and migration readiness are NOT_RUN, not replaced
   by earlier archive verification or partial single-HUB report evidence.
3. Run the isolated large-capture baseline when a working local Chromium
   exists; then integrate candidate only on a review branch, verify actual
   page layouts, header repeat, frozen rows, first/last, full ordered
   coverage, image readability, mobile and one-download flow before hosted
   gate/DEV authorization. Existing small PNG behavior must be preserved.
4. Maintain 4-second live status, no unnecessary upstream refetch, approved
   card rules incl. Proof/KIT/TBR and cross-day, filters, Excel and report.
   Initial seed yesterday/today/tomorrow Bangkok + required older linked/open
   rows; day-one historical lookback seven days through preserved Turso
   fallback; tomorrow separate; D1 rolling seven days with backup/archive.
   No data deletion, binding switch, real index creation or migration
   activation. Production HOLD. Zero new paid commitment.
