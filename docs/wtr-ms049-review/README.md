# WTR MS049 — upstream Turso CLI export-terminal ambiguity / private intake interlock

2027-01-01 Asia/Bangkok. Continue MS048 without restarting an audit.
Review parent `39b579a37b0fdabe0987571c4ca64f72a0ec6c30`, tree
`6e94c58fa9bcca06ec09bbcc51d20a35ac7e11db`. DEV
`28d3c2259fb27325523dc4495194e02fb4715659`, main
`39df260b214526c398e92e12444b5e144510812b` checked. MS048 actual report
and XLSX PASS remain unchanged; no new repeated report read. No new
paid commitment or source/admin/DDL/production write. Production HOLD.

## 1. Actual provider source evidence: do NOT equate CLI success with terminal completeness

Verified public Turso CLI tagged v1.0.34 exact commit
`cc95e984e61f8ec3cde2b85e39bda7131be1ab08` via GitHub connector.
The official command description and code confirm current-generation
main image, WAL for SQLite or logical log for TursoDB, optional metadata.
Local workspace has no installed Turso CLI and no completed independently
verified current database export; prior browser download manager was not
accessible. The currently accessible download directory metadata did not
show any large candidate (>100 MiB); this does not prove the old remote
transfer failed or that a file cannot exist elsewhere. No retry export.

Three exact upstream blobs (public source code, not actual installed CLI):
- [db_export.go](https://github.com/tursodatabase/turso-cli/blob/cc95e984e61f8ec3cde2b85e39bda7131be1ab08/internal/cmd/db_export.go)
  `f1d6dca419f0b590abfb6b84bb4bc8bc5b464c97`
- [databases.go](https://github.com/tursodatabase/turso-cli/blob/cc95e984e61f8ec3cde2b85e39bda7131be1ab08/internal/turso/databases.go#L317-L334)
  `6726a275808ffb202548eec4a7dc6b867eea6f43`
- [tursoServer.go](https://github.com/tursodatabase/turso-cli/blob/cc95e984e61f8ec3cde2b85e39bda7131be1ab08/internal/turso/tursoServer.go#L444-L709)
  `3125d1258ad70c89b49fa0636536099e4191b22e`

New precise upstream terminal gap at tursoServer.go L546–709:
- A WAL output header is created before retrieving frames; the method
  may exit the loop without error on first transport failure, first
  non-200 response, and HTTP 400 or HTTP 500 at any batch. It also exits
  on empty response or short batch. No independent authoritative
  terminal durable-frame confirmation is emitted by this method.
  A valid-looking header-only or prefix WAL can therefore result
  from failure, not necessarily verified zero log or complete log.
  Code computes framesInBatch by integer division; local constructed
  file geometry does not establish that remote body had no omitted
  partial frame. Do not attribute any such case to WTR's actual prior
  transfer; no captured provider protocol evidence for it.
- The optional `<main>-info` contains just numeric version, generation,
  locally accumulated frame number named durable_frame_num, CRC32 of
  3 uint32 little-endian fields. Not a content checksum of base/WAL,
  independent provider durable watermark, capture timestamp or source
  identity, signature, independent permission/authority proof.
- Existing MS034 authority gap re-confirmed: token provider calls
  Token(dbName, 1h, false, ...); L390–409 POSTs database token endpoint
  without read-only parameter in that case. Do not use prior narrow
  GET-only usage authority for it, mint new token, install CLI or
  invoke export from this environment. Need separately authorized
  private source operator with verified budget, permission and actual
  provider-terminal evidence (or independently verified supported
  consistent snapshot equivalent). Do not derive that evidence from
  local CRC or invent terminal watermark.

This analysis does not prove that CLI is universally broken, that the
user's actual export was truncated, or that provider 400/500 never
signals expected end-of-data. It demonstrates ambiguous terminal
handling in this exact tagged source and why user data cannot be
accepted solely from exit code / downloaded main / info.

## 2. Concrete new offline intake gate

`inspect_cli_bundle.py` reads an already available private frozen
SQLite CLI bundle outside all Git trees, no provider calls or SQLite
connection; no activation. Pins MS034 normalizer source. Enforces
POSIX 0700 directories, owner-only regular nonaliased input files,
4 GiB max each, 4096-byte pages as emitted by this CLI, expected WAL
header, strict metadata JSON with no duplicate keys, CRC32, frame
geometry, exactly matched info/local frame counts, WAL salts and
every cumulative checksum, valid bounded page references and committed
final frame. SHA256 of main, WAL and info privately binds local scan;
checks file stats again. 1800-second periodic WAL-loop guard; initial
base hash and final metadata hash/preflight can require more time.
This is frozen-file acceptance only, not process lock against a
concurrent writer or provider provenance verification. No writes,
no raw IDs, private hashes, paths, credentials or rows in CLI stdout.

Format-only output is **LOCAL_CLI_FORMAT_ONLY_PROVIDER_TERMINAL_UNVERIFIED**
even if CRC, all local checksums, commits and frame counts pass. A 32-byte
header-only WAL is explicitly not a qualified standalone DB; do not
delete that WAL or invent a no-WAL receipt.

When independently authenticated original MS034 current receipt and
authority plus their pins are supplied, require an additional independent
terminal observation reference and confirmed generation/watermark/frame
boundary binding as described below. The tool validates local hashes,
metadata and already-existing MS034 receipt (full byte bindings) against
the supplied pins. It does NOT independently authenticate external
statements or establish a current provider snapshot. A positive binding
is still not normalization, permission or ready. Header-only bundle
requires a separately independently bound verified equivalent standalone
input; originals preserved unchanged.

Independent receipt extension (private, schematic only; NOT an example
of actual provider output and not a receipt generator):
```json
"independent_cli_terminal_evidence": {
  "format": "WTR_MS049_INDEPENDENT_TERMINAL_V1",
  "provider_terminal_confirmed": true,
  "provider_observation_reference": "<independent authenticated observation>",
  "provider_committed_frame": "<integer independently verified>",
  "generation": "<exact string matching source receipt>",
  "snapshot_watermark": "<exact independently verified watermark>",
  "cli_info_sha256": "<independently bound exact metadata SHA256>"
}
```
Do not fill these fields from CLI -info itself, make up a provider
terminal result, or use a self-computed pin as independent authority.
Independent observation should establish complete authorized source
identity, capture UTC, actual generation, committed frame boundary,
watermark, and exact file bytes. If provider/operator cannot supply
that evidence, stop this route, use a separately verified equivalent
source instead. No raw files or credentials uploaded to GitHub, Library,
CI, chat or third-party service.

Local use after obtaining authorized private bytes:
```sh
python3 docs/wtr-ms049-review/inspect_cli_bundle.py --base "$WORK/export.db"
# FORMAT_ONLY is NOT acceptance.
python3 docs/wtr-ms049-review/inspect_cli_bundle.py --base "$WORK/export.db" \
  --receipt "$WORK/receipt.json" --authority "$WORK/authority.json" \
  --expected-receipt-sha256 "$INDEPENDENT_RECEIPT_SHA256" \
  --expected-authority-sha256 "$INDEPENDENT_AUTHORITY_SHA256"
# Only after independent external authentication, run MS044/MS033,
# MS045 actual index/latency and MS047 initial+rolling capacity.
```
No new online action; independent source unavailable. 14/14 focused local
tests PASS (actual SQLite-generated **synthetic** 4096-byte frames adapted
to exact CLI format, not provider data), 2 syntax checks PASS. Cases:
valid structure not provenance, externally bound fabricated fixture
not authentication, missing terminal, independently higher frame
boundary, valid header-only/zero count not no-log, invalid CRC, valid
CRC with wrong local frame count, tampered WAL, truncation, wrong pin,
metadata binding mismatch, duplicate JSON, unsafe permission and
unexpected logical-log sidecar. No fresh synthetic bulk load or generic
audit. No actual current export, index or provider terminal test.

## 3. Cloudflare sign-in gate and next executable actions

Official Cloudflare dashboard remained signed out. Initial login
page showed verification error; reported via browser capability and
performed one permitted reload. Form visibly recovered, still no
authenticated account or plan. Prior API account subscription GET 403
remains unresolved; no retry of denied endpoint or credentials/permission
changes. Existing account login method not established, so user must
complete secure account sign-in/selection to read actual D1 plan/allowance
(no purchase/upgrade). It is an essential gate, not a routine approval
request or confirmation of production. Other live work can proceed
only within known included quotas. No further redundant dashboard
read or new app search this turn.

MS050: obtain authenticated Cloudflare account plan/usage read-only,
and actual independently authorized consistent private Turso snapshot.
No new paid cost or blind duplicate export. Confirm actual D1 read/write/
storage headroom, then MS044/MS033 normalization+preflight, both MS047
seed sizes, MS045 actual P3/index audit, MS043 exact report,
all-HUB source-vs-report parity, actual private restore test. Prior
MS046 historical R2 57/57 archive hash/line parity and bookmarks
not current data or actual database restore. MS048 actual daily
report/Excel parity excludes all-HUB/source/history/PNG acceptance.

Preserve accepted cards, four-second status, cross-day ordering, Proof
rules, all filters, Excel/table capture, history/daily. Initial
Dec31/Jan1/Jan2 BKK plus older required open/cross-day linked rows,
immediately full preceding Dec25–31 through retained Turso fallback,
tomorrow separate; rolling D1 seven + backup/archive. No live DDL,
migration, cutover, data deletion, deployment, paid commitment or
Production release. EA2 401 skipped.
