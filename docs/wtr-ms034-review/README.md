# MS034 — consistent private SQLite export normalization and export authority review

2026-12-31 Asia/Bangkok. Project Brain continuation of MS033 (evidence parent
`c7a32260f565f0f3a6d3e23594003e8a5a484f91`, PR #132 comment 8256582602).
Active DEV candidate remains MS030 `28d3c2259fb27325523dc4495194e02fb4715659`,
previous Hosted 1286/1286, DEV #813 1150/1150, active Worker
`8419ff88-8a69-4940-8f34-c92486f04603`. No new audit or requalification of EA2 401
(owner excluded). Review evidence only; Production RELEASE HOLD.

## Export route: authority gap now identified

Read exact upstream Turso CLI main source through GitHub. Command implementation
`internal/cmd/db_export.go` authenticates the platform client and delegates to
Databases.Export. Source `internal/turso/databases.go` blob
`6726a275808ffb202548eec4a7dc6b867eea6f43`, lines 317–334 and 390–418:
export supplies a token provider that requests a one-hour database token
with readOnly=false; Token sends a POST to the database auth-token endpoint
and adds read-only authorization only when readOnly is true. Therefore simply
calling the official CLI is NOT equivalent to the existing GET-only usage
authority. Local CLI unavailable. No token request, CLI install, export,
authenticated provider data request, remote SQL, source write, or credentials
read/extraction was performed in MS034.

Sources:
- https://github.com/tursodatabase/turso-cli/blob/main/internal/cmd/db_export.go
- https://github.com/tursodatabase/turso-cli/blob/main/internal/turso/databases.go

Prior evidence branch `evidence/wtr-ms027-turso-usage-readonly` at
`127a558805c719ce22e3f8999df8c72201ff5c3b` contains an exact scoped
`.github/workflows/turso-live-state-readonly.yml` GET usage workflow. That
workflow does not establish authority for token creation/export, source
budget or full-data destination. Do not repurpose its secret, dispatch a
secret-exposing runner, bypass auth, or mint a token. No current consistent
full copy received. Account free-plan/remaining quota and export egress
admission remain unverified. An independent authorized export/recovery receipt
and private frozen bytes from the exact DEV source, or separately approved
supported export authority and verified zero-paid capacity, must precede
current-copy qualification. Do not substitute an application DB token for
management authority.

## Local normalization gate (implemented and tested)

`normalize_export.py` uses Python standard library / SQLite; no provider access.
Source inputs and output directory must be owned private POSIX mode 0700
outside Git; copies only, no live file or changing generation. Exact frozen
base, canonical sibling `<base>-wal` when applicable, receipt and independent
authority manifest are bound by hash and length. Source claim must identify
flashdevnak / waiting-trucks-dev-turso-20260902192750 exactly. Format:
`WTR_MS034_SQLITE_EXPORT_RECEIPT_V1`, scope
`CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT`, engine sqlite; nonempty generation
and snapshot_watermark, captured_at_utc in UTC; source_organization and
source_database; base SHA-256/size, authority_manifest_sha256, log_state
WAL_EXPORTED or NO_WAL_REQUIRED_VERIFIED, matching WAL SHA-256/size for the former
or null for the latter, explicit frame_count plus last_commit_frame. Each
file binding is an object with sha256 and size_bytes. No-WAL requires both
frame counts zero, absent WAL and independent no-required-log proof.
Do not manufacture any attestation, watermark, identity, or scope from filenames.

Checks SQLite format/page size, WAL format header, salts, cumulative checksums
including both endian conventions and exact frame length, page/size bounds,
commit boundaries; conservative policy refuses trailing uncommitted frames
even if checksum-valid, torn/truncated data, unresolved SHM/journal/log,
and non-SQLite logical-log format. It independently reconstructs committed
page images from the base and verified WAL frames, then uses SQLite on a
different private copy (NOT immutable) to integrity-check and checkpoint
all frames. Exact SHA-256 parity of the reconstructed image and SQLite
checkpointed DB required. After closing SQLite and verifying no sidecars,
runs a fresh read-only immutable integrity check on standalone output.
Input hashes rechecked; no overwrites; directory and output permissions
restricted. Output format matches MS033 normalized-copy receipt; synthetic
scope never promoted and MS033 rejects it. Provider provenance, complete
scope, and activation are explicitly unverified. Source authorization must
be established externally before invocation: hashes, checksum, identity and
matching page images do not cryptographically authenticate provider
generation or prevent an incorrectly paired otherwise-valid DB/WAL.
The no-WAL path proves byte parity but cannot establish absence of a missing
remote log. Resource bound is 2 GiB per input/final image and conservative
scratch free-space allowance; not a Turso or D1 quota admission. Filesystems
without POSIX permission semantics/hardlinks, exceptional WAL layouts, encrypted
or logical-log exports remain unqualified. Not a production recovery utility;
on rejection, preserve original bytes and do not repair or amputate logs.

SQLite specification: https://www.sqlite.org/fileformat.html#walformat

For an externally verified private local bundle only (no source connection):
```
python3 docs/wtr-ms034-review/normalize_export.py --base <private-export.sqlite> --receipt <private-verified-export-receipt.json> --authority-manifest <private-authority-evidence-file> --out-dir <empty-private-existing-dir>
python3 docs/wtr-ms033-review/preflight_normalized_copy.py --snapshot <private-dir>/normalized.sqlite --receipt <private-dir>/normalized-receipt.json --authority-manifest <private-authority-evidence-file>
```
Output of normalization is not sufficient to authorize MS033 or migration.
Review independent provenance first. No raw snapshot or credentials to GitHub,
Library, CI logs, summaries or issue comments.

## Executed local evidence

```
python3 docs/wtr-ms034-review/test_normalize_export.py
python3 docs/wtr-ms033-review/preflight_normalized_copy.py --self-test
```
34/34 new tests pass on Python 3.12.16 / SQLite 3.55.0, including real
SQLite-generated WAL (synthetic WTR-shaped tables, explicit rowid hole and
late update, linked rows, multi-commit), full committed page hash parity,
exact rows/rowids/values in five fixture tables, source hashes unchanged,
standalone no-WAL byte parity, alternate endian checksum (synthetic
conversion), missing generation / wrong identity / unsupported engine, uncommitted tail, corrupted
header/frames/salts, truncation, sidecars, mismatched receipts, output
overwrite and private-dir guards. MS033 gate 14/14 prior regression re-run,
and integration rejects synthetic receipt. No provider-origin WAL or
current seven-day data tested; no claim of real speed/Rows Read/Write.

## Decision and next work

Offline tool preparation PASS; live export/normalization, real-current
source completeness, current usage/cost/capacity and migration admission
BLOCKED/NOT_RUN. No new Hosted/DEV regression claim; current deployment,
4s polling, cards, UI/export/history/daily summary unchanged. Remain MS030
on DEV. No index selected or schema applied. No production changes.

Next MS035: build the offline source-to-seed and rolling-history admission
rehearsal for all linked tables using the exact current schema contract and
explicit synthetic boundary fixtures only if real copy remains inaccessible.
Maintain owner seed yesterday/today/tomorrow Asia/Bangkok plus older open/
cross-day and required linked records, immediate full seven historical days
from retained Turso through hybrid reads, then D1 rolling 7-day + backup/
R2/archive; no deletion, DDL, migration/cutover on any live DB. Once an
independently authorized complete current snapshot is available, run MS034
then MS033 and exact MS030/MS032 query and replay qualification on that
copy; validate real all-table closure and usage/capacity before choosing
index/projection or migrating. Production RELEASE HOLD.
