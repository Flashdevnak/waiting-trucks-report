# MS044 — Current DEV export recovery / size-aware private intake

2027-01-01 Asia/Bangkok. Continuation of [MS043](../wtr-ms043-review/README.md),
not a new audit, new migration, or deployment. Parent review
`b45b2a437edc97e1a2ec51067cb812ec46e6e466`; exact remote MS043 README,
MS034 normalizer and MS033 preflight blob pins reverified. DEV HEAD
`28d3c2259fb27325523dc4495194e02fb4715659`; main
`39df260b214526c398e92e12444b5e144510812b`. Inherited Worker version
`8419ff88-8a69-4940-8f34-c92486f04603` (100% DEV at MS040), Hosted 1286/1286,
DEV #813 1150/1150, not requalified by MS044. Production RELEASE HOLD.

## Actual dashboard evidence and export disposition

On 2027-01-01 ~12:05 Bangkok, authenticated existing DEV database
overview displayed the following. UI observations are asynchronously sampled,
not a fixed interval benchmark; scope/period reset and billing attribution
are not independently verified. No SQL, token creation or export click was
initiated in MS044. No customer rows, session data, private account identifiers
or raw database uploaded.

| Metric | MS041 observed | MS044 observed | Arithmetic difference |
|---|---:|---:|---:|
| DEV Rows Read | 4,682,883 | 6,666,256 | +1,983,373 |
| DEV Rows Written | 2,100 | 2,494 | +394 |
| DEV Storage | 2.16 GB | 2.16 GB | no displayed change |
| DEV Embedded Syncs | 0 | 2.16 GB | changed |

Sync bytes appearing after the previous MS041 timeout is evidence of
activity, **not** proof of causation, export completion, receipt, correct
generation, or local possession. Download control remained visible; no
verified completed path or bytes present in the documented shared download
directory; the directory itself was unavailable to the execution host.
No repeat download: previous result is unresolved and repeated export
could consume sync quota. No claim that it failed at Turso, or that
2.16 GB is the exact file size. MS041 earlier account snapshot showed
Developer existing USD 5.99/month, overages OFF, storage 7.98/9 GB,
sync 0 B/10 GB (old observation, not a new billing check). No new paid
operation, no new cloud DB; do not infer current allowance from old
cycle or individual DEV sync counter. No paid service change.

## Concrete fix for intake blocker

MS034's immutable review-source capacity cap was 2 GiB (2,147,483,648 B).
A 2.16 decimal GB image could exceed this; rounding and WAL may increase
the actual requirement. This milestone adds `intake.py`, a private-only
orchestrator with exact SHA256-pinned original MS034 and MS033 modules.
It loads exact originals into isolated per-call modules; changes only the
private normalizer module's per-execution capacity variable, never the
original source or default. Every existing receipt, SHA256, WAL frame,
checksum, independent replay, SQLite integrity and latest-pointer check
remains required.

- Absolute review ceiling 4 GiB per base, WAL or worst-case expanded image,
  not provider or D1 limit; cap for each admitted run is the exact maximum of
  actual base, WAL and conservative image upper bound. No unlimited raise.
- Checks actual header page size, file geometry, private owned non-hardlinked
  inputs and empty owned private output directory outside Git. No sidecars
  other than an explicitly receipt-bound SQLite WAL; logical log blocked.
- `upper = base + WAL_frame_count * page_size`; checks sizes before
  expensive hashes/copies. Reserve after inputs are already available:
  `max(4*(base+wal), 5*upper) + 64 MiB + 512 MiB`.
  This preserves the original normalization space gate and MS033's 4x
  workspace after publishing a normalized image; it is a conservative
  admission estimate, not a guarantee against disk contention or unbounded
  SQLite temp usage. Recheck native gates; run alone.
- Capacity-only mode never creates a normalized DB, never establishes
  provenance. Execution additionally requires **independently supplied**
  expected authority AND source receipt SHA256 (not computed from the same
  untrusted download as a substitute for authority). MS034 validates
  source identity, generation, watermark, full receipt and file hashes;
  MS033 checks integrity, latest-pointer readiness and exact rowid tie
  parity. Original receipt/base/WAL are rebound after both phases.
- Keep private result and normalized receipt on local isolated filesystem;
  sanitized stdout excludes raw payloads, private paths and source hashes.
  A preflight failure can leave valid normalization output privately for
  diagnosis, but is NOT accepted or reusable as qualified input; subsequent
  run requires new empty output directory. No source writes, no cloud
  provider calls or activation by this tool.
- Even success verifies local bytes/pointers only; does not authenticate
  an external provider assertion or prove full migration completeness, nor
  qualify P3/report/audit/snapshot candidate or authorize deployment.

### Illustrative capacity, NOT exact DEV file

2,159,996,928 B (4096-aligned near rounded 2.16 GB), no WAL:
old 2 GiB cap fails, new selected cap 2,159,996,928 B; minimum free after
input 11,403,964,416 B (~11.40 GB). Actual available workspace at
observation 18,936,127,488 B **before receiving an actual source copy**.
This illustration is not an actual size admission; missing file/WAL,
receipt, filesystem and actual free bytes will be checked on intake.
The full source image does NOT fit into one Free D1 500 MB database.

## Exact continuation route (no repeated transfer while unresolved)

First locate the previously completed download and original independent
provider receipt/authority in the owner's authorized private environment.
Cloud browser result did not expose completed bytes. Do not derive a
receipt or declare a checkpoint solely from the dashboard size/sync metric.
If first transfer is conclusively failed/unrecoverable AND available
current sync/storage allowance confirms zero incremental cost, the official
Turso Cloud CLI source supports an alternate authorized local download with
`--with-metadata` and `--output-file`; it exports current generation main
and WAL (or TursoDB logical log). Verify installed Cloud CLI help/platform
and existing approved login; no access token in chat/repo or new persistent
credentials. Example command **not executed** and **not a retry instruction
until prior attempt and budget resolved**:

```sh
turso db export waiting-trucks-dev-turso-20260902192750 --with-metadata --output-file dev-export.db
```

Official CLI source:
https://github.com/tursodatabase/turso-cli/blob/main/internal/cmd/db_export.go
(verify actual CLI version/flags; export metadata still needs inspection
and independent authority; don't assume it provides all receipt fields).
No overwrite option; private isolated directory. Keep main/log/metadata
and separately authenticated provenance together, never open original base
in SQLite or discard WAL. No raw DB sent to GitHub, Library or public file
hosting. The previous account and source access are not an authorization
to create another cloud copy or bypass log retention.

After an authorized private POSIX/WSL workspace has the original frozen input
and **independently verified** source receipt + authority:
```sh
# WORK points outside all Git trees; both input and output dirs owned 0700.
# Actual files/receipt and authority are supplied by authorized operator.
python3 docs/wtr-ms044-review/intake.py --base "$WORK/input/dev-export.db" \
  --receipt "$WORK/input/export-receipt.json" \
  --authority-manifest "$WORK/input/authority.json" --out-dir "$WORK/out"
# Only if capacity and provenance individually checked:
python3 docs/wtr-ms044-review/intake.py --base "$WORK/input/dev-export.db" \
  --receipt "$WORK/input/export-receipt.json" \
  --authority-manifest "$WORK/input/authority.json" --out-dir "$WORK/out" \
  --execute --expected-authority-sha256 "$INDEPENDENT_AUTHORITY_SHA256" \
  --expected-receipt-sha256 "$INDEPENDENT_RECEIPT_SHA256"
```
Do not send actual bytes, private receipts, hashes, or credentials in
public evidence. A successful local tool result is not a substitute for
independent provenance validation.

## Local qualification and remaining gates

18/18 focused tests PASS, using tiny artificial SQLite/WAL files and integer
capacity arithmetic, not a 2.16 GB test or real data. Cases: above-old-cap
geometry, worst-case WAL growth, exact disk threshold, 4 GiB rejection, WAL
geometry, exact pinned-module isolation, plan-only, missing/wrong authority
or receipt pins, low disk, actual fixture WAL replay + full fixture row
parity and MS033 latest pointers, standalone fixture, unexpected sidecar,
hardlink, output collision, wrong scope, corrupted WAL, not-ready pointer
fail-closed. Two Python syntax checks PASS. No generic repeat of previous
audits, no Hosted/DEV deployment, no real data SQL or DDL.

Next gate MS045: independently verified real export intake and real
same-generation qualification (P3 cold/warm, report snapshot candidate,
audit index, true seven-day HUB/day membership, link closure and
cross-day cases, size and index overhead, source lossless parity).
Actual provider protocol, quota and transient response stability still
open; use isolated scope and bounded authorized reads only. Cloudflare
plan/cost and restore admission unresolved. Keep 4-second status, same
accepted cards/Proof rules, order, filter, Excel/PNG/history/daily summary.
Initial seed Dec31/Jan1/Jan2 Bangkok plus older necessary open/cross-day and
linked records; full preceding Dec25–31 immediately from hybrid retained
Turso for uncovered days. Tomorrow separate. D1 rolling seven plus archive
and backup unchanged. EA2 401 ignored as directed. No live DDL, deletion,
migration, cutover, new paid commitment or production release.
