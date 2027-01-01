# WTR Main Brain — MS052 full candidate qualification and migration decision

2027-01-01 Asia/Bangkok. Continue MS051, no new audit.
Parent review `9e08f440ae9a05ee05dd1990b03ba114983f9264`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b`. Review-only work and the
existing NO DEPLOY validation branch. Production RELEASE HOLD.

## 1. Exact Candidate and why

MS051 reproduced the TBR schedule persistence bug in actual staged SQL
using SQLite: old canonical JavaScript route record exposes camelCase
`scheduleTbrArrivalAt`, but repeat-sync fallback referenced snake_case.
One final-stage hunk preserves the stored value when the new payload
omits it, including Bangkok midnight. Explicit newer data remains legal.
MS051 also observed an unnecessary optional UPDATE before/after 1/0 in
the local fixture; this is not a measured cloud Writes reduction.

MS052 derived a complete candidate from the exact 517-file inventory,
excluding 88 review-only files; original pinned source, baseline, final
stage, scope, artifact trees and served projection verified. Source
tree `9045a974a41f6f6df8e306868ddface87c3d6d19`; candidate tree
`3e2602cefbccf3831122d0a93fc69e445aa56ddb`. GitHub create-tree returned
that exact tree and commit diff contained precisely these three files:

- .github/dev-tools/wtr010-ms008/stage-contract.json
- .github/dev-tools/wtr010-ms009-dev-identity.json
- .github/dev-tools/wtr010-ms009-dev-scope.json

514/517 source files unchanged; final staged files 57/58 unchanged,
only runtime index.js changed. All 28 assets unchanged; same script
URL, cache version, exact served projection and 29 other runtime
modules. No legacy source, cards, polling, schema, DDL, retention,
filters, report front-end or publisher-guard changes. Original MS051
review qualification files also unchanged. Candidate build is
reproducible using prepare_candidate.py and candidate-evidence.json;
the derived manifest pins are local review values, NOT owner approval.

**Candidate** `8b172437e5fe9be356c6f720be33a5db156f3869` on
`feature/wtr-010-ms009-dev-candidate`. Parent exact DEV commit.
Fast-forwarded only validation ref with expected parent.
Only matching push workflow was the existing bounded NO DEPLOY validation,
no new workflow or resource. Re-read actual DEV, main and validation
heads. No DEV dispatch or release.

## 2. Actual verification

| Gate | Result |
|---|---|
| Original and derived exact source, stage, scope, served projection | PASS |
| Full local qualification (Node 24.24.0) | 1285/1285, 0 failed/skipped |
| Hosted exact Node 22.16.0 | 1286/1286, 0 failed/skipped |
| Actual Chromium desktop/mobile fixture | PASS, 2 rows/scope, 1 report request each |
| XLSX and PNG actual downloads in Chromium | PASS, both viewports |
| Root-owned sealed publisher read-only snapshot | PASS |
| Unprivileged write denial | 5/5 PASS |
| Publisher upload | NOT_INVOKED |
| Large-table capture stress on actual Chromium (MS050) | NOT_RUN |
| Actual DEV deployment of MS052, live persistence/read/write delta | NOT_RUN |

[Hosted Run #27](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53147294097)
 / [job](https://github.com/Flashdevnak/waiting-trucks-report/actions/runs/53147294097/job/164578324428).
Exact job status + decoded logs checked: npm ci, required Node, qualification,
actual Chromium, root-owned inspection all success. Desktop 1440x900,
mobile 390x844. The two-fixture rows and actual exported files are not
proof for 1,579 real trips or all HUBs. Hosted tests include the existing
full WTR010 regressions, not the 10 separately recorded MS051 targeted
SQLite tests again. No provider/source requests in Hosted qualification.
Billing overview actual post-run gross USD 0.02 and discounts USD 0.02,
Actions billable USD 0, displayed included compute USD 0 of USD 12
(rounding), storage 0/0.5 GB. Pre-run billable USD 0. No new paid
commitment; dashboard does not guarantee future billing.

## 3. Unified next release gate (not authorization)

Exact review values for the existing protected manual DEV workflow:

- branch: `codex/dev-recovery-contract-v2`
- approved_source_sha: `8b172437e5fe9be356c6f720be33a5db156f3869`
- approved_identity_kind: `wtr010`
- approved_identity_sha256: `107e8bfe4d63a43142be4b6a425bd540923f52b69e9a1c33cfb4c4839269941a`
- approved_publisher_scope_sha256: `09dc957479083820a7a2512b7043a0d42c058ec9ac2c365ce168472b3347bbc7`

Requires exact Owner review for this new source/manifest/scope, unchanged
current DEV parent, independently checked remaining budget and successful
manual DEV gates; then only DEV fast-forward and DEV dispatch. Never
treat prior approval or self-derived local pins as independent approval
for these new values, alter the guard, force-update refs, or open
Production. After deployment verify active Worker version/traffic,
approved live TBR truth as naturally observed (no extra origin refresh,
no EA2/HAR), actual report and status behavior, bounded passive
Rows Read/Write metrics, and existing known rollback candidate. No
claim of provider performance gain before those observations.

## 4. Migration / real measurement decision retained

No repeat export, credential mint, provider SQL, index creation, data
import, deletion or cutover. MS049 independent terminal/source admission
still blocked: no independently verified current consistent snapshot.
MS051 batch orchestration + MS044 normalization, MS045 P3/audit and
MS043 history candidate, MS047 seed and rolling sizing remain ready for
the admitted private source, not rerun with synthetic data. Source data
must remain private; never send raw rows or private source hashes to Git.

Actual prior evidence rather than new speculative benchmarks:
- MS048 actual DEV NE1 (single HUB), preceding seven days Dec25–31:
  1,579 trips; first ready 6.399s, repeat 84ms; read units 171,200
  from adapter, not billing. Full same-generation all-HUB parity NOT_RUN.
- MS051 actual Turso Developer UI 19.94M/2.50B reads,
  9.35K/25M writes, storage 7.98/9 GB, sync 2.16/10 GB.
  P3 canonical 140 calls, avg 11.49s / 129.36K read units.
  Rounded estimate ~18.11M; **not** an exact provider per-query total.
  No new Turso branch or extra full scan. Primary source-copy size vs
  remaining org storage is a concern, not a provider quota guarantee.
- MS046 R2 historical actual 57/57 object byte/hash/line parity,
  842,484 rows; not current export or verified restore.
- Cloudflare account plan/D1 capacity unverified; prior verification
  challenge rejected. No retry or bypass. No new EA2 401/HAR probe.

Initial migration seed: only yesterday, today, tomorrow Bangkok dates,
plus necessary older active/open/cross-day and linked Route/Proof/KIT/TBR/
status dependencies. Seven preceding historical dates available from
retained Turso on day one, tomorrow separate from seven-day lookback;
maintain rolling seven days + backups/Archive and query/export older
retained data. Candidate index qualification, complete real same-generation
all-HUB reconciliation, provider plan/writes/storage, real backup/restore,
and separately approved migration/cutover mandatory. No loss or
claims of 100% from local tests.

This is the active Project Brain checkpoint; the next executable
release action is exact new DEV approval, not another audit or another
small synthetic review cycle.
