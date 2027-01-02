# MS057 — cross-part historical archive identity and private SQLite restore gate

2027-01-02 Asia/Bangkok. Continues [MS056](../wtr-ms056-review/README.md),
PR #132 comment 8294516089, exact review parent
`a0f7f227c97c09a78b550d091dcf38dbab963317`, parent tree
`d97a6e579ecc821f20e0ebe72ad6c2d1145d61`. DEV and validation
`8b172437e5fe9be356c6f720be33a5db156f3869`, main
`39df260b214526c398e92e12444b5e144510812b` verified read-only before
publication. MS052 Hosted 1286/1286 and MS054 DEV #814 1150/1150 remain
prior evidence, not a new CI or runtime test. Production RELEASE HOLD.

## Actual R2 cross-part key qualification

MS056 verified all 57 historical object bodies and per-part typed rows.
MS057 closes its specific outstanding **within-table cross-part**
rowid and primary-key tuple uniqueness gap, using the same historical
manifest, pin and actual existing Standard R2 objects. The manifest
body hash and length were reverified inside each read-only tool call.
Extracted actual 9 table column/PK contracts, exact counts, and parts
field shape, then checked every row of each whole table against the
same in-memory exact sets across all monthly parts. Composite PKs are
ordered JSON tuples, not delimiter-concatenated keys. Int64 rowids are
canonical decimal strings, not rounded JS Numbers. The compressed and
raw hashes/lengths and per-part row counts were checked again as
necessary admission for this new cross-part test. No raw rows or keys
emitted or stored here. This is not a provider database restore.

| Archive table | Parts | Actual rows | Unique rowids | Unique PKs |
|---|---:|---:|---:|---:|
| ms_route_history | 39 | 785186 | 785186 | 785186 |
| ms_proof_events | 3 | 46233 | 46233 | 46233 |
| ms_proof_details_v2 | 3 | 3938 | 3938 | 3938 |
| ms_proof_route_meta_v15 | 3 | 2147 | 2147 | 2147 |
| ms_proof_seen_v2 | 3 | 4828 | 4828 | 4828 |
| ms_proof_snapshots | 3 | 129 | 129 | 129 |
| ms_proof_print_log | 1 | 16 | 16 | 16 |
| ms_proof_acknowledgements_v2 | 1 | 3 | 3 | 3 |
| truck_history | 1 | 4 | 4 | 4 |
| **Total** | **57** | **842484** | **842484** | **842484** |

The total is the sum of table-local key domains, not a claim that
rowids or PK strings must differ between different tables. All nine
actual scans accepted; no duplicate, mismatched count or hash.
`archive-global-evidence.json` records the two aggregate results:
18 proof/truck parts, 57298 rows, then 39 route history parts, 785186
rows. Published JS reproduces the two exact provider-side scan routes
(first with an explanatory comment); actual inputs and identifiers did
not leave the provider-side tool. One list plus manifest GET for
schema-contract admission, then one list + one manifest GET and all
referenced parts per table group: total **3 ListObjects, 60 GetObject,
zero mutations**. No new storage, paid plan, CI, deployment, live
source/database query, EA2/HAR retry, token, or DDL. Bounded read budget
uses MS056's observed Standard request allowance/headroom, not new
invoice verification or a guarantee of total account spend. No billing
settings changed. No source/hot rows deleted or overwritten.

## New executable private offline archive-only database restore

`restore_archive.py` is a new recovery gate; it is deliberately not
the live system, a D1 import, or the MS055 current-source batch.
`archive-contract.json` pins the exact historical manifest length,
SHA-256, source-claim SHA-256 and nine table counts/columns/PKs. The
operator must independently obtain already-authorized exact frozen
manifest + all 57 gzip parts on an approved private POSIX host (WSL
with private Linux filesystem is suitable). Keep raw data and secrets
out of chat, GitHub, Library and hosted CI/cloud scratch. This tool
does not download or mint credentials. The old archive's source hash
is a manifest claim, not independently validated current-source
provenance.

- Admit owner-only 0700 input/output directories outside any Git tree,
  regular 0600 single-link files, no symlink or traversal, exact
  manifest inventory and bounded part sizes; independently pinned
  bytes on every read. Requires empty distinct output and available
  disk >= 4x raw archive + 512 MiB (~5.66 GB decimal for this manifest).
  Free-space preflight is conservative, not a guaranteed upper bound
  on SQLite/journal/backup space. Frozen local operator input is
  required; this is not a concurrent-writer lock or crash-recovery
  protocol. No use on mounted Windows folders without POSIX permissions.
- Decode signed int64/UTF-8 TEXT/NULL exactly, including embedded JSON
  validity and known conditional Scope/count checks, without parsing
  and reserializing payload text into storage. Build a new archive-only
  SQLite schema with no coercive affinity, rowid as INTEGER PRIMARY KEY
  and declared table PK tuple as UNIQUE NOT NULL. No INSERT OR IGNORE,
  replacement, or silent duplicate dropping. On any exception block
  without a successful completion marker.
- Run integrity/count checks, create actual SQLite backup/restore
  using the backup API, close and reopen both files read-only, re-read
  every original part and compare every complete tuple including
  storage types/rowid against BOTH images. Check manifest/inventory
  again. Only after successful checks rename images and emit
  `complete.json`; partial files are not acceptance and stay private.
- This reconstructs the nine archived tables only. No claim of the
  original source schema/triggers, excluded tables, current/latest
  registry pointers, all logical Route/Proof/KIT/TBR links, full hot +
  archive completeness, provider restore, application report or
  migration readiness. No automatically deleted data or activation.

Run only once the actual private archive bundle is admitted:
```sh
umask 077
# Both already-existing directories must be private mode 0700;
# archive contains only manifest.json and 57 exact relative part files.
python3 docs/wtr-ms057-review/restore_archive.py \
  --archive-dir "$PRIVATE_ARCHIVE" --out "$EMPTY_PRIVATE_RESTORE"
```
Do not upload the reconstructed database or its input; report aggregate
status only. Even a local archive-only PASS must not be used as a
current Turso snapshot or production restore authorization.

### Local qualification (NEW gate, not a re-run of prior artificial bulk tests)

Python 3.12 / local SQLite. **18/18** new focused tests passed:
actual SQLite restore with both signed int64 endpoints, Thai/Unicode,
NULL and numeric-looking text preserved; exact nine manifest table
column/PK contracts on a tiny artificial mixed fixture; cross-month
duplicate rowid/PK denied; conditional scope mismatch; tampered
manifest/gzip, missing/extra/unexpected part, traversal, symlink,
hardlink, permissive mode, occupied output, noncanonical integer,
missing final LF, duplicate manifest field. Python syntax 2/2 and
JavaScript syntax 2/2 PASS. These test newly implemented gates only,
not actual archive database restore. The actual R2 row scan is above;
actual private input bundle is not in this executor, full real local
restore **NOT_RUN**.

```sh
cd docs/wtr-ms057-review
python3 -m unittest -v test_restore_archive.py
python3 -m py_compile restore_archive.py test_restore_archive.py
node --check archive_cross_part_scan.js
node --check archive-route-cross-part-scan.js
```

## Main Brain decision / next material gate

Actual archive key uniqueness across all parts is now established for
this pinned historical manifest; current source, complete logical links
and actual restored DB remain separate. Do not treat the historical
archive as the current-source authority; do not repeat its scan
without material reason. Independently authenticated current Turso
snapshot (MS049 terminal/authority or verified equivalent + MS044
normalized frozen copy) remains indispensable for MS055's five-stage
actual batch. Run newly prepared private archive restore in parallel
only if authorized private inputs exist; do not substitute synthetic
counts. Verify complete hot/archive and all-HUB real report/link
coverage, cold/warm/actual provider read and write savings, capacity,
backup retention and provider recovery before requesting any gated
migration or index/change. Current archive scan does not qualify full
operational acceptance.

Initial migration Jan2 example: initial Jan1–3 Bangkok dates plus
necessary older open/cross-midnight linked Route/Proof/KIT/TBR/status
records. Immediately full preceding Dec26–Jan1 via retained Turso
for uncovered days; tomorrow separate; rolling seven online D1 +
backup/archive unchanged. Preserve cards, 4-second status-only
polling, cross-day ordering, 60s freshness rule, Proof/KIT/TBR,
filters, Excel/PNG, history/daily, temporary-response behavior.
No extra live read/SQL, deployment, DDL/import, deletion/cutover or
paid commitment. Production RELEASE HOLD.
