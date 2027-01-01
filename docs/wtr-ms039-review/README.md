# WTR Main Brain — MS039: truthful daily-history boundary candidate

**2027-01-01 (Asia/Bangkok)** — continuation of MS035–038, not a new audit.
**Disposition:** exact offline staged candidate and reproduction PASS; not
installed, not Hosted-qualified, not DEV-deployed, not Production-approved.
Production RELEASE HOLD. EA2 401/HAR probe skipped per Owner instruction.
No paid operation, provider request, live DDL, token mint, migration or cutover.

## Exact parent and authority

- PR #132, DEV `codex/dev-recovery-contract-v2`:
  `28d3c2259fb27325523dc4495194e02fb4715659` (MS030; previously recorded
  Hosted 1,286/1,286, DEV #813 1,150/1,150, active Worker
  `8419ff88-8a69-4940-8f34-c92486f04603`). These counts are prior
  checkpoint results, not current MS039 Hosted/live results.
- Review branch `docs/wtr-ms032-index-rehearsal`, parent
  `026603570f7f642a1764de92bdeb41da023a150c`, tree
  `b7917fede8b6a1c87e300df5a64322543e354b95`.
- Previous checkpoint PR #132 comment 8259450446.
- main at read checkpoint `39df260b214526c398e92e12444b5e144510812b`.
- This publication adds only review files; deliberately does not modify
  deployed runtime, permanent staging scripts, workflows, schema or bindings.
  Exact review applier is not an activation tool.

## Defect and targeted fix

The composed history pointer and core fallback both use a 5,000-row query
limit then unconditionally advertise complete success. A real local SQLite
fixture under the actual composed source reproduced 5,001 input rows ->
5,000 returned with complete=true in each original path (not a measurement
of real Turso row counts). Both candidate paths use LIMIT 5001 as a
sentinel, return a typed 413 HISTORY_RESULT_LIMIT instead of presenting
a partial prefix; no extra count SQL or automatic fan-out. Exactly 5,000
returns complete subject to the same checks. Missing query arrays, lost
projection rows, repeated route IDs and wrong HUB reject rather than
silently presenting a false success. A sentinel does not prove the source
itself has every row; upstream completeness still must be measured.

**Correction to initial inspection:** the pointer already accepts seven
inclusive Bangkok dates; the fallback alone had the seven-day range
arithmetic bug (using the end-of-day timestamp against six days),
the final 999 ms boundary loss, and dropped an explicit asOf. Both
candidate paths validate calendar dates and seven-day inclusive bounds.
Fallback now forwards asOf, uses 23:59:59.999 Bangkok when absent, and
stops before its separate completion-history read on overflow. Existing
pointer semantics otherwise retained.

The historical frontend accepts only matching successful scoped data
(branch, dates, total, marker, point-in-time mode, parseable asOf,
unique IDs and HUB). Historical export reuses the exact accepted array;
a live card array cannot be substituted for that receipt. Explicit new
range/export coalesces a same-scope in-flight read; changed account, token,
HUB, input range, or archive reset will reject stale results. A failed
refresh retains prior displayed data but invalidates the corresponding
historical export receipt. Invalid date ranges stop before the report API.
No new 4-second status/poll or upstream-source calls introduced. Historical
export remains the existing CSV workflow; the separately existing report
XLSX/visible export/capture code is unchanged. **Card and summary behavior
in a real browser is not certified:** shared archive hydration interacts
with some card filters, so exact full DEV card/filter regression is mandatory.

Scope deliberately limited: this is a **fail-closed safeguard**, not a
pagination implementation or a solution for a period with more than 5,000
rows. A shorter date range may allow the query; if one day exceeds 5,000,
the report is held rather than lying about completeness. Actual source
capacity, full large-result delivery, cross-provider historical coverage,
latency, and row consumption still require actual provider qualification.
Previous MS038 offline 5,001-row spool (21 pages) is not a deployed path.

## Reproduce without network (Node 24.24.0, Python 3 + Git + tar)

```sh
python3 docs/wtr-ms039-review/qualify_review.py
```

Uses exact parent tree via git archive in private temporary directories,
copies original workflow assets plus three ancillary HTML files, runs the
original stage composition with candidate identity (not wtr010), then the
original origin-manifest session transform. No workflow or remote provider
runs. Rebuilds and applies the review delta against all three SHA-256 pins
in candidate-contract.json; rejects drift or second application. Only
three staged source files change (assets/ms.js, src/index.js,
src/ms-history-pointer-v1.js); all other staged files are byte-identical.
Test suite invokes actual staged pointer handler with in-memory SQLite
migrations and extracted composed fallback in a VM against the same SQL
fixture; frontend tests invoke extracted composed functions in a VM with
controlled responses (not a real browser). Provider auth/transport are
not contacted. The applier is explicitly limited to review temp path and
does not push or deploy. Reproduction requires the pinned tree be present
locally. See evidence.json for observed counts and individual test names.

- Candidate qualification: **30/30 PASS**, 0 fail/skip.
- Original pinned-parent targeted regressions: **87/87 PASS**, 0 fail/skip.
  These are separate parent regressions, not a claim of 117 candidate
  tests or of passing Hosted / live DEV.
- Syntax verification: **3/3 PASS**; exact changed-file scope verified.
- Actual Turso/D1 provider reads/writes measured: **NOT_RUN**.
- Real browser, data/history completeness, XLSX/PNG rendering, deployment:
  **NOT_RUN**. No actual provider cost or quota estimate inferred.

## Next executable work order (MS040 real admission, no activation)

Do not run another synthetic audit cycle merely to increase test counts.
Acquire independently authorized current frozen DEV Turso copy (source
authority, main+WAL/log lineage, export receipt and schema/provenance);
current non-read-only CLI token is outside old GET-only usage authority,
per MS034; no credential expansion or raw DB in GitHub. Establish current
free-plan admission with remaining quotas, egress, storage and isolated
private target. Without the exact current copy or verified budget, record
BLOCKED rather than testing against a stale archive or using paid services.

With admission met, execute exact index/query comparison, full actual
per-HUB per-day manifest and linked-open/cross-day closure, real Rows
Read/Write and cold/warm latency/temporary response recovery. If actual
scope can exceed 5,000, implement and qualify provider-backed bounded
pagination/complete export rather than shipping only the sentinel.
Qualify MS039 integrated staging + Hosted before actual DEV approval and
real DEV tests; retain current Worker until authorized and qualified.
Do not enable real DDL, Migration or Production due to this review.

Preserve initial three-day seed yesterday/today/tomorrow Bangkok plus
older open and linked dependencies; at Jan 1 the seed dates are Dec 31,
Jan 1, Jan 2. Immediate full seven **previous** historical calendar dates
must remain visible via retained Turso fallback; tomorrow's planned
journeys are separate. Maintain post-migration rolling 7-day D1 online
retention, Turso historical access, R2 backup/archive and exact recovery.
Do not remove source or weaken cross-HUB/Proof authority. Existing 4s
status, accepted not-arrived Proof/release and cross-midnight ordering,
other cards, filters, exports, capture, history and daily summary remain
Owner requirements. Production RELEASE HOLD.
