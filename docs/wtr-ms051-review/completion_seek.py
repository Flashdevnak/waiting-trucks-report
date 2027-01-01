#!/usr/bin/env python3
"""MS051 review-only exact modern completion witness query candidate.

No database connection, migration or network on import. Existing source SQL
is extracted only after validating exact staged input hash. No legacy-burst
or non-report branch modification; no activation flag wired to runtime.
"""
from pathlib import Path
import hashlib

SOURCE_SHA256 = "af4540ef2c8edad3e52eaff23e07558c8abdbd1933d124b96c5c6645a39de161"
HISTORY_SCHEMA_SHA256 = "afe2009dd9cb6e20efcf6c7d1878be64b7c7c356d4581b5c04a48954f169e984"
INDEX_SHA256 = "734b8931e22a46a9f286f302d748b18afe8d8ae61f77a78494c89dba1df3a53f"
EXISTING_INDEX = "idx_ms_route_history_hub_route_snapshot"
CANDIDATE_INDEX = "idx_ms_history_modern_completion_witness_review"
BOUNDARY = "2026-09-08T12:39:00.000Z"

def read_pinned(path, sha):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError("PIN_MISMATCH")
    return data.decode("utf-8")

def legacy_sql(root, cutoff=False):
    source = read_pinned(Path(root)/"worker/.dev-runtime/src/index.js", SOURCE_SHA256)
    body = source.split("async function verifiedCompletionRouteIds(", 1)[1]
    modern = body.split("if (scoped && reportRead) {", 1)[1]
    query = modern.split("`", 2)[1]
    marker = '${cutoff ? " AND snapshot_at<=?" : ""}'
    if query.count(marker) != 1 or "LAG(" not in query or not query.endswith("))"):
        raise ValueError("SOURCE_CONTRACT_DRIFT")
    sql = query.replace(marker, " AND snapshot_at<=?" if cutoff else "")
    if "${" in sql:
        raise ValueError("UNRESOLVED_TEMPLATE")
    return sql

def predicate(alias=""):
    # CASE is important: partial-index evaluation itself must tolerate invalid JSON
    # on old rows and new inserts; json_valid alone as a separate AND predicate
    # does not provide a general evaluation-order contract.
    p = alias + "." if alias else ""
    j = p+"payload_json"
    return f"""CASE WHEN json_valid({j})=1 THEN (
      CAST(json_extract({j},'$.unloadingState') AS INTEGER)=2
      AND COALESCE(json_extract({j},'$.unloadingCompletedAt'),'')<>''
      AND COALESCE(json_extract({j},'$.unloadingCompletedAt'),'')>='{BOUNDARY}'
      AND (COALESCE(json_extract({j},'$.completionSource'),'')='SCHEDULE'
        OR (COALESCE({p}event_type,'UPDATED')<>'FIRST_SEEN'
          AND COALESCE({p}synced_by,'')<>'MS_RANGE'))
    ) ELSE 0 END"""

def candidate_index_sql():
    return f"""CREATE INDEX {CANDIDATE_INDEX}
      ON ms_route_history(hub,route_id,snapshot_at DESC)
      WHERE {predicate()}"""

def seek_sql(cutoff=False, indexed=False):
    index = CANDIDATE_INDEX if indexed else EXISTING_INDEX
    # chosen IDs are the exact original string IDs (not case-folded/trimmed).
    # EXISTS can stop at an accepted witness. Pred lookup keeps *all* valid
    # prior snapshots even if the earlier snapshot is not itself a witness.
    scope = " AND h.snapshot_at<=a.cutoff" if cutoff else ""
    return f"""WITH a AS (SELECT ? AS hub, ? AS ids{', ? AS cutoff' if cutoff else ''}),
    chosen AS (SELECT DISTINCT value AS route_id FROM a,json_each(a.ids))
    SELECT c.route_id FROM chosen c,a
    WHERE EXISTS (
      SELECT 1 FROM ms_route_history h INDEXED BY {index}
      WHERE h.hub=a.hub AND h.route_id=c.route_id{scope}
        AND {predicate('h')}
        AND (
          CASE WHEN json_valid(h.payload_json)=1
            THEN COALESCE(json_extract(h.payload_json,'$.completionSource'),'')='SCHEDULE'
            ELSE 0 END
          OR (
            SELECT CASE WHEN json_valid(p.payload_json)=1
              THEN CAST(json_extract(p.payload_json,'$.unloadingState') AS INTEGER) END
            FROM ms_route_history p INDEXED BY {EXISTING_INDEX}
            WHERE p.hub=h.hub AND p.route_id=h.route_id
              AND (p.snapshot_at,p.rowid)<(h.snapshot_at,h.rowid)
              AND json_valid(p.payload_json)=1
            ORDER BY p.snapshot_at DESC,p.rowid DESC LIMIT 1
          ) IN (0,1)
        )
    )"""

def validate_ids(ids):
    # Contract: the existing caller passes strings from exact route IDs;
    # malformed types must not silently select a different scope.
    if not isinstance(ids,list) or len(ids)>500 or any(type(v) is not str or not v for v in ids):
        raise ValueError("INVALID_MODERN_SCOPE")
    return ids
