# MS058 — actual historical Route/Proof relationship census and private union preflight

2027-01-02 Asia/Bangkok. Continuation of [MS057](../wtr-ms057-review/README.md),
PR #132 comment 8295405621, exact review parent
`ed79cf2b93feb6de5c471fc03f3e6b6db490dfdc`.
DEV and validation `8b172437e5fe9be356c6f720be33a5db156f3869`,
main `39df260b214526c398e92e12444b5e144510812b` checked before publication.
No restart audit or repeat of MS057 key-uniqueness qualification. Prior
Hosted 1286/1286 and DEV #814 1150/1150 are inherited evidence, not new
runs. Production RELEASE HOLD.

## 1. New actual historical relationship evidence

One bounded provider-side R2 read against the exact MS056/MS057 manifest
pin. Rechecked list/manifest correspondence, all 58 objects explicitly
Standard, exact 56 relevant part compressed+raw length/hash and row
counts. The four truck_history rows in its one part were not needed
and were not fetched. No live-source/Turso/D1 SQL or write, no raw
business identifiers or payloads returned. One ListObjects, 57
GetObject (manifest + 56 parts), zero mutations. Based on prior MS056
observed Standard included allowance; no new bill/invoice verification,
new service, plan, paid commitment, deployment or CI dispatch.

Previously established uniqueness across all 57/842484 archived rows
remains MS057 evidence. MS058 **new** evidence covers 56 parts, 8
tables, **842480 actual rows**. It measures historical relationships,
not duplicates or current-source status.

Route history payload proofId mapped using exact (HUB, route_id) and
(HUB, normalized proof ID) tuples; group keys are (HUB, business_day,
line_id). MS047 removes Python whitespace and uppercases Proof ID;
the new provider scanner uses an explicit matching whitespace set,
ASCII uppercase only; other types/non-ASCII IDs are unsupported
rather than guessed or rounded. No unsupported value observed.
Events contribute declared proof_id and snapshot proofId; print logs
and snapshot lines contribute exact observed aliases. Details/seen/
route meta/ack tables contribute group presence, not invented Proof
IDs. Multiple historical aliases, ambiguous groups and cross-HUB
reuses are counted, never forcibly merged. KIT/TBR figures are
nonempty string field presence, not timestamp validity or full
linked-source parity.

| Actual historical archive metric | Count |
|---|---:|
| Route History rows | 785186 |
| Route History rows with observed Proof ID | 721655 |
| Route History rows without observed Proof ID | 63531 |
| Distinct HUB/route keys | 64135 |
| Distinct HUB/day/line groups | 13426 |
| Distinct HUB/Proof keys on routes | 33221 |
| Distinct HUB/Proof keys in proof groups | 12796 |
| Route/HUB/Proof edges | 33647 |
| Route Proof keys with same-HUB group | 12712 |
| Route Proof keys with **no** same-HUB group in historical archive | 20509 |
| Of these, Proof ID occurs in groups of another HUB only | 69 |
| Group Proof keys with no route reference in archive | 84 |
| Normalized Proof IDs observed in multiple HUBs | 76 |
| Route keys with no admitted Proof ID in any archived history row | 30488 |
| Route keys with all admitted Proof keys linked to archive group | 12713 |
| Route keys with some but not all keys linked | 0 |
| Route keys with admitted Proof but no archive group | 20934 |
| Route keys with multiple admitted Proof IDs | 0 |
| Route Proof keys with >1 same-HUB group | 0 |
| Proof groups with >1 admitted Proof key | 0 |
| Event direct-vs-payload normalized Proof conflict rows | 0 |
| Invalid group observations / unsupported proof values | 0 / 0 |
| Snapshot lines scanned / invalid lines | 12765 / 0 |
| Route rows with KIT estimate field / TBR estimate field / both | 271407 / 302027 / 260065 |

Actual same-HUB historical group candidates for 12712/33221
(38.26%) route Proof keys. Remaining 20509/33221 (61.74%) must be
checked against retained current source and original hot/archival
coverage. **Missing within this historical archive does NOT mean
missing from Turso, invalid Proof, data loss, current open vehicles,
or permission to discard anything.** Likewise a candidate group is
not automatically the correct active occurrence, verified barcode
print, queue state, history or business-day report. The archive
excludes current/control tables and old hot partition; date scope
and different table retention can explain misses, but actual cause
unverified. 69 other-HUB-only cases must not be linked cross-HUB.
Do not move any of the 63531 historical rows without a Proof ID into
the current "รถยังไม่ถึง" card by inference. Keep current approved
60s freshness, actual Proof/Route and source admission rules.

See `archive-link-evidence.json` (aggregate actual result), exact
`link-census.js` and `provider-scan.js` (concatenate inside
`async()=>{...;return scanArchiveLinks();}`). This is a complete
new historical census on the declared scope, not full current
source, archive recovery, hot+archive completeness or migration PASS.

## 2. New private current-vs-archive reconciliation gate

`reconcile_private.py` is expressly local/offline. It addresses the
actual unmatched Proof-key and hot/archive row identity questions
without uploading or combining business rows in this chat. On an
approved private POSIX host only, provide **both**:
- exact independently authenticated current frozen normalized Turso
  snapshot (MS049 terminal/authority or verified equivalent + MS044);
- exact historical manifest and all 57 gzip files on private disk
  (MS057 pin); prior archive is not current-source provenance.

Reuses exact SHA-pinned MS057 parser/manifest contract and MS051
private file/pin checker plus MS033 real SQLite integrity/latest
pointer preflight. Requires independent authority, normalized receipt
and original receipt pins with exact DEV source identity, generation,
frozen hashes, sidecar denial and 4 GiB image cap. Does not generate
or authenticate authority by itself. Source readonly immutable ONLY
after preflight; local private disk-backed identity ledger only;
no source DDL, writes, copying full source payloads into ledger,
automatic union/overwrite/insertion/deletion, provider action or
credential use. Requires distinct empty 0700 output, private 0600
source files per admission, reserves disk; after source/manifest
preflight the new work has two-hour SQL/loop deadline and periodic
disk reserve checkpoint. Frozen operator-controlled inputs assumed;
preflight/hash time outside new work deadline. Errors block;
no successful result from partial private ledger.

Across all nine archival table contracts, query the source by exact
declared PK; require source column order and source PK contract
match, otherwise BLOCK (never coerce or guess). Each archive row:
- identical all typed fields and rowid;
- same PK/rowid but different values;
- same PK relocated rowid, same or different typed values;
- archive PK absent, original rowid free or occupied by another PK.
Current-only keys counted separately. No assertion that any newer/
older values represent the correct winner, rowid can safely be
reused, hot partition is complete, or archive-only record is lost.
Do not sum duplicate source and archive records to make a purported
complete report. Conflict/relocation require explicit reconciliation
with original history/pointer and asOf semantics before any union.

Rebuild disk-backed scoped Proof key/group identities from the pinned
archive and actual current local history, current routes/cancellation,
Proof events/print log/snapshots. Confirm prior real census
33221/12796/12712/20509/69 exact matches before accepting output.
Specifically classify the 20509 archive-unmatched keys by same-HUB
candidates in current normalized snapshot (unique/multiple), unresolved
in both, and other-HUB-only current candidates; reciprocal current
missing vs archive candidates. Unsupported current ID formats and
malformed inputs fail closed. This is candidate reachability, not
authoritative current event/time truth or full group/route registry
closure. SQLite locally enforces exact tuple identity, never cross-HUB
joining. Ledger holds private identities, not published or uploaded;
only aggregate JSON, no private IDs, paths, credentials or source
hashes printed. On failure preserve originals and partial outputs;
fresh empty output required for another run.

```sh
umask 077
# Only after independent source admission MS049/MS044 and private archive input:
python3 docs/wtr-ms058-review/reconcile_private.py \
  --snapshot "$WORK/normalized.sqlite" --receipt "$WORK/normalized-receipt.json" \
  --authority "$WORK/authority.json" --archive-dir "$PRIVATE_ARCHIVE" \
  --out "$EMPTY_PRIVATE_RECONCILIATION" \
  --expected-authority "$INDEPENDENT_AUTHORITY_SHA256" \
  --expected-receipt "$INDEPENDENT_NORMALIZED_RECEIPT_SHA256" \
  --expected-source-receipt "$INDEPENDENT_SOURCE_RECEIPT_SHA256"
```

New focused tests: **9/9 JS + 9/9 Python = 18/18 PASS**, Node
24.24.0, Python 3.12.16 / SQLite 3.55.0; 5 syntax checks, 4 exact
dependency SHA256 pins verified. JS cases same-HUB case/whitespace,
cross-HUB nonjoin, multi-day ambiguity, conflict, unsupported IDs,
snapshot shape, delimiter separation, KIT/TBR presence, malformed
data. Python cases all 6 typed row class possibilities incl numeric
string and relocated rowid, schema drift, bidirectional same-HUB
candidate partitions, cross-HUB nonjoin, unsupported ID, bad
snapshot. These exercise **new** specific classification logic only;
no full actual private reconciliation, restore, migration or remote
provider performance test run. Actual provider census above is
separate. No rerun of MS055/57 synthetic bulk fixtures.

## 3. Current-source route remains gated — no blind retry

Current working environment has no independently admitted private
Turso snapshot or exact private archive bundle. Prior export attempt
was unresolved (MS044/MS049); no repeat transfer, new export/token,
source SQL, credential lookup, source write, clone, billing/login
retry or claim of current download completion. Official supported
alternative avenues:
- [Turso Cloud SDK](https://docs.turso.tech/turso-cloud) and
  [libSQL TS reference](https://github.com/tursodatabase/turso-docs/blob/main/sdk/ts/reference.mdx)
  document local embedded replicas with explicit manual sync.
- [libSQL Rust Database](https://docs.rs/libsql/latest/libsql/struct.Database.html)
  documents sync returning committed frame when applicable and
  sync_until for a supplied replication index. This does **not**
  supply an independently authenticated provider target watermark,
  prove exact WTR engine/SDK/token compatibility, or establish a
  complete current snapshot from a Boolean or local metadata.
  Do not use a general app credential or mint a token. Verify
  supported protocol/version and independent source/target receipt
  through the authorized private operator before considering an
  alternate acquisition. No SQL/network/SDK called here.
- [Turso branching/PITR](https://turso.tech/blog/turso-now-supports-database-branching-and-point-in-time-restore-eaadb8c4dce5)
  creates a cloud database. Do not do this under unresolved budget:
  prior observed 7.99/9 GB storage, 2.16 GB DEV DB, not confirmed
  today's space or copy-on-write quota/billing. No resource creation.

Critical material next step: authorized private operator locate original
export/terminal receipt (or independently verified provider-supported
equivalent) and exact historical archive bundle. Run MS049/MS044 then
MS055 five-stage qualification, MS057 actual local restore, MS058
reconciliation, then exact all-HUB final report/links, cold/warm
performance and provider quota/recovery admission. Raw files,
credentials, private hashes/receipts stay in private authorized
environment, NOT uploaded to chat/GitHub/Library/hosted CI. No
incremental cloud cost claim beyond no new paid commitment.
No repeated provider archive scan merely to obtain new counts. No
more synthetic qualification of already accepted stages instead of
the actual input. Do not claim 100% source completeness or proceed
to live DDL/import/deletion, migration/cutover or Production until
material gates and Owner approval.

Preserve initial 3 Bangkok dates + older cross-day/open/linked
records, immediate prior seven historical days via retained Turso
fallback, tomorrow separate, rolling 7-day D1 plus backup/archive;
4s status, 60s freshness, approved cards, Proof/KIT/TBR, filters,
Excel/PNG, history/daily, temporary-response behavior. No EA2/HAR retry.
Production RELEASE HOLD.
