# MS063 review batch — scoped seed, Cloudflare-only continuity, inbound PNO, 24h

2027-01-02 Asia/Bangkok. New review batch implementing the Owner's revised
three-date initial seed and Cloudflare-only target, plus the requested PNO
bag/scan-gap and separate 24h parcel review. This identifier is a working
review label, not a new canonical registry or authority. Continuation of PR
#132 review parent `5ac96bc7309a128994458576251f979b30480ff1`; DEV read-only
pin `8b172437e5fe9be356c6f720be33a5db156f3869`; main pin
`39df260b214526c398e92e12444b5e144510812b`. No new audit, production change,
GitHub Actions dispatch, subscription, payment, support email, source
mutation, data export or migration activation. Production HOLD.

## 1. Updated migration scope

Bangkok calendar dates relative to the actual switch (example Jan 2:
Jan 1, Jan 2, Jan 3). Prior days of independent closed history no longer
required for initial migration; preserve mandatory older unresolved/open,
cross-day and exact same-HUB dependencies, including original history
rowid and all linked Proof/Route/KIT/TBR data, not a blanket old history
import. The prior full-history archive remains untouched; no older
coverage claim, forced deletion, or ongoing requirement to pay Turso.
Future history grows from the real move day; yesterday's seed is not an
assertion of earlier historical coverage. Keep seven completed calendar
dates and today separately in hot logic (same prior historical lookback),
with tomorrow's plan separate. Future archive receipt before any expiring
data deletion; never delete solely because a date passes. No automatic
Turso fallback after confirmed Cloudflare-only switch.

`scoped_seed.py`: explicitly local SQLite rehearsal of selective logical
read, not a remote Turso exporter. Reuses SHA-pinned original MS047 graph
closure and MS035 schema; checks all 23 source SHA pins. One read-only
source transaction; projected route date/identity/Proof JSON, event
line/Proof JSON, snapshot line/Proof identities and other necessary
columns only. No full-row SELECT of unselected payloads. Exact same-HUB
graph closure, 128 rowid bound per fetch, full selected typed row parity
and source count reconciliation; derived latest pointer verified but not
marked ready. Two identity projection passes plus count operations still
inspect older rows; they may be expensive at provider scale, and payload
bytes measured are local canonical encodings, not wire bytes or provider
quota. Fail closed on unsupported projected JSON types/duplicate relevant
keys, schema drift, limits, missing registry and pointer mismatch.
No automatic retries, no live SQL, no production import. Synthetic oracle
matches exact 56 selected / 37 retained across 13 transfer tables, and
verified WAL snapshot despite concurrent synthetic writer. The 9 source
control and 3 ephemeral tables are not copied by this business seed.
Old source data does not need to be reconstructed or uploaded.
`coverage.mjs` is a non-runtime policy candidate: locally verified
coverage classification only; no claim that the production archive
has data, no background provider requests or retention/deletion job.

## 2. Actual Cloudflare read-only topology evidence

Two current metadata GETs (list database inventory, DEV Worker settings):
five D1 DBs listed, four matching project naming; DEV Worker still
`DB_BACKEND=turso`, no native D1 binding named `DB`, Turso credential
binding names present. No secret values, IDs, private resource payload
or user records returned to the project. Exact current DEV source shows
`databaseEnv` uses native `env.DB` when the backend is not turso; fetch,
scheduled, and Coordinator paths run through that adapter. DEV Wrangler
config has Turso backend and no D1 binding. Merely changing the setting
would not be sufficient. Existing rehearsal DBs are not implicitly
authorized targets. No D1 SQL, billing or account-plan checks in this
batch; actual storage and source-read cost remain unqualified.

Actual cutover requires an authenticated scope-bound source reader with
consistent read transaction, exact typed values (don't use ordinary
JS Number decoding for potentially large SQLite integers), usage budget,
private source provenance; materialize isolated authorized target from
current schema, measure bytes/read/write usage, and verify exact
business rows AND secure login/config/session/control continuity separately.
Existing prior classification excludes users, hub settings, upstream
connection/cipher and related control tables from business seed; this
does not mean they can be abandoned. Privately migrate or recreate approved
configuration/credentials without disclosure, verify each account/HUB
auth path, never copy raw secrets to GitHub. Ephemeral and derived state
must be rebuilt safely. Verify writer watermark and replay or bounded
write pause/drain/reconciliation, report asOf, rowid/ties, scheduled
tasks, cache/quota/PNO and rollback. Only then explicit exact DEV/production
cutover authorization; no simultaneous source split writes. Keep source
intact until validated switch/rollback decision. No payment, deletion,
cancellation or D1 resource creation authorized by review tests.

## 3. PNO & scan-gap

`parcel-evidence.mjs` uses exact existing DEV PNO evidence module
(SHA256 pinned in the test). No changes to that module or runtime.
Candidate normalized contract distinguishes official raw receipt,
verified individual scan, verified inbound bag handling, and pending
unverified. Example label 02 NE1 denotes possible destination; label
alone is not proof. Source HUB different, exact source/target store,
destination HUB, occurrence (HUB/Proof/day/line/source store/target
store/PNO), bag ID, confirmed membership of that PNO and verified
handling event/time required. One PNO counted once per exact trip
segment; conflicting duplicates or mixed scopes block rather than
silently aggregate. Raw received values never double-corrected.
No inferred event/time. Existing `หลุดสแกน` classification retained
separately: bag handling never synthesizes a parcel scan or clears a
suspected gap; incomplete coverage remains insufficient. Existing
DEV scan classifier's legacy missing explicit store positive is treated
as insufficient by this candidate. This is stricter than current runtime,
not an approved behavior change. The normalized event contract is not a
claim about real MS/FBI API fields. Exact source evidence for actual bag
receipt and parcel membership still needed; no provider call or runtime
activation.

## 4. Separate 24h parcel page

Reusable evidence evaluator, strictly explicit policy ID, start/end
event types, 24h comparison inclusivity, same occurrence, observed time
and open-state completeness. Tests use artificial TEST event names;
real policy, source fields and HAR unknown. Open vs completed, over vs
within threshold versus UNKNOWN, no guessed dates. No UI page, provider
integration or production changes. Reuse PNO layout, scope/filter/cache,
Excel and selected-detail affordance when the real rule/data is available,
not new uncontrolled polling.

## 5. Tests and artifact scope

Run in the exact review tree (no installs/provider calls):
```sh
python3 docs/wtr-ms063-review/test_scoped_seed.py
node --test docs/wtr-ms063-review/test-*.mjs
```

Python 13/13; Node 45/45; **58/58 PASS**, synthetic fixtures only.
Node v24.24.0 / Python 3.12.16. Original reference code/pins unchanged.
Review-only source and tests; no raw data, HAR, credentials or actual
private records. No claim that live migration, PNO correction, 24h
page or Cloudflare-only operation is finished. Main and DEV untouched.
