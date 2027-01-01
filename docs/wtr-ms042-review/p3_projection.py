#!/usr/bin/env python3
"""MS042 review SQL/qualification helpers; NOT a live migration or deploy tool.
No provider connections, file-DB arguments, credentials, or network."""
from pathlib import Path
import hashlib
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[2]
P3_BLOB = "c2cd26ba5e5aed86142758f616a39989403f5bb6"
POINTER_BLOB = "a548e2c9f9ed9cec7461bdbd26b66319c17b6c16"
PREFIX = "wtr_ms042_p3"
MAX_ROWS = 25

def source(path, expected):
    raw = (ROOT / path).read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    if blob != expected:
        raise ValueError("SOURCE_BLOB_DRIFT")
    return raw.decode()

def exact_contract():
    runtime = source(".github/dev-tools/bus-time-hot-lane-v14-runtime.mjs", P3_BLOB)
    day = re.search(r"const BUS_TIME_P3_BUSINESS_DAY_SQL = `([\s\S]*?)`;", runtime).group(1)
    query = re.search(r"`(WITH canonical AS \([\s\S]*?LIMIT \?)`", runtime).group(1)
    assert query.count("${BUS_TIME_P3_BUSINESS_DAY_SQL}") == 1
    assert "const BUS_TIME_P3_MAX_ROWS_PER_CYCLE = 25;" in runtime
    assert "ORDER BY business_day DESC,latest_rowid DESC" in query
    assert "l.rowid AS latest_rowid,l.route_id,h.payload_json" in query
    return day, query.replace("${BUS_TIME_P3_BUSINESS_DAY_SQL}", day)

DAY_SQL, LEGACY_SQL = exact_contract()

# One projection row per accepted latest pointer whose joined history is valid.
# NULL day is a distinct value, never admitted by the range. Existing history
# and pointer data are not modified. Names isolated from active schema.
EXPECTED_VIEW = f"""CREATE VIEW {PREFIX}_expected AS
SELECT l.rowid AS latest_rowid,l.hub,l.route_id,l.history_rowid,
       CASE WHEN json_valid(h.payload_json)=1 THEN {DAY_SQL} END AS business_day
FROM ms_route_latest l
JOIN ms_route_history h ON h.rowid=l.history_rowid AND h.hub=l.hub
WHERE json_valid(h.payload_json)=1"""

def refresh_pointer(ref, clear_conflicts=True):
    # Ordinary latest-history changes can update the same projection row
    # without deleting/reinserting the unique key and seek index.
    clear = f"""DELETE FROM {PREFIX}_pages
    WHERE hub={ref}.hub AND route_id={ref}.route_id AND latest_rowid<>{ref}.rowid;""" if clear_conflicts else ""
    return f"""
  {clear}
  INSERT INTO {PREFIX}_pages(latest_rowid,hub,route_id,history_rowid,business_day)
  SELECT latest_rowid,hub,route_id,history_rowid,business_day
  FROM {PREFIX}_expected WHERE latest_rowid={ref}.rowid
  ON CONFLICT(latest_rowid) DO UPDATE SET
    hub=excluded.hub,route_id=excluded.route_id,history_rowid=excluded.history_rowid,
    business_day=excluded.business_day;
  -- No eligible joined history: dirty the projection. Any stale row is
  -- inaccessible while dirty; rebuild must independently verify it.
  UPDATE {PREFIX}_meta SET ready=0 WHERE id=1 AND changes()=0;
"""

DDL = f"""
CREATE TABLE {PREFIX}_meta(
  id INTEGER PRIMARY KEY CHECK(id=1),ready INTEGER NOT NULL CHECK(ready IN (0,1))
);
INSERT INTO {PREFIX}_meta VALUES(1,0);
CREATE TABLE {PREFIX}_pages(
  latest_rowid INTEGER PRIMARY KEY,
  hub TEXT NOT NULL,route_id TEXT NOT NULL,history_rowid INTEGER NOT NULL,business_day TEXT,
  UNIQUE(hub,route_id)
);
CREATE INDEX {PREFIX}_seek ON {PREFIX}_pages(hub,business_day DESC,latest_rowid DESC);
{EXPECTED_VIEW};
CREATE TRIGGER {PREFIX}_pointer_insert AFTER INSERT ON ms_route_latest BEGIN
  {refresh_pointer("NEW")}
END;
CREATE TRIGGER {PREFIX}_pointer_update_same AFTER UPDATE ON ms_route_latest
WHEN OLD.rowid=NEW.rowid AND OLD.hub=NEW.hub AND OLD.route_id=NEW.route_id
 AND OLD.history_rowid<>NEW.history_rowid BEGIN
  {refresh_pointer("NEW",False)}
END;
CREATE TRIGGER {PREFIX}_pointer_update_rekey AFTER UPDATE ON ms_route_latest
WHEN OLD.rowid<>NEW.rowid OR OLD.hub<>NEW.hub OR OLD.route_id<>NEW.route_id BEGIN
  DELETE FROM {PREFIX}_pages WHERE latest_rowid=OLD.rowid;
  {refresh_pointer("NEW")}
END;
CREATE TRIGGER {PREFIX}_pointer_delete AFTER DELETE ON ms_route_latest BEGIN
  DELETE FROM {PREFIX}_pages WHERE latest_rowid=OLD.rowid;
END;
-- Unqualified in-place history repair/deletion must invalidate readiness,
-- rather than silently trusting stale derived dates. No automatic rearm.
CREATE TRIGGER {PREFIX}_history_update BEFORE UPDATE ON ms_route_history BEGIN
  UPDATE {PREFIX}_meta SET ready=0 WHERE id=1;
END;
CREATE TRIGGER {PREFIX}_history_delete BEFORE DELETE ON ms_route_history BEGIN
  UPDATE {PREFIX}_meta SET ready=0 WHERE id=1;
END;
-- REPLACE may delete without a DELETE trigger when recursive_triggers=OFF.
-- Conservatively invalidate any existing-key or explicit-rowid collision.
CREATE TRIGGER {PREFIX}_history_collision BEFORE INSERT ON ms_route_history
WHEN EXISTS(SELECT 1 FROM ms_route_history WHERE history_id=NEW.history_id)
  OR EXISTS(SELECT 1 FROM ms_route_history WHERE rowid=NEW.rowid)
BEGIN
  UPDATE {PREFIX}_meta SET ready=0 WHERE id=1;
END;
"""

COLS = "latest_rowid,hub,route_id,history_rowid,business_day"
# Query readiness and the page in a single SQLite statement, retaining the
# exact P3 order and keyset semantics. A not-ready result cannot be empty-good.
def page_sql(has_cursor):
    cursor = "AND (p.business_day,p.latest_rowid)<(?,?)" if has_cursor else ""
    return f"""WITH readiness AS (
 SELECT CASE WHEN EXISTS(SELECT 1 FROM ms_route_latest_meta WHERE id=1 AND ready=1)
               AND EXISTS(SELECT 1 FROM {PREFIX}_meta WHERE id=1 AND ready=1)
             THEN 1 ELSE 0 END AS ready
), page AS (
 SELECT p.latest_rowid,p.route_id,h.payload_json,p.business_day
 FROM {PREFIX}_pages p INDEXED BY {PREFIX}_seek
 JOIN ms_route_history h ON h.rowid=p.history_rowid AND h.hub=p.hub
 JOIN ms_route_latest l ON l.rowid=p.latest_rowid AND l.hub=p.hub
   AND l.route_id=p.route_id AND l.history_rowid=p.history_rowid
 WHERE (SELECT ready FROM readiness)=1 AND p.hub=?
   AND p.business_day>=? AND p.business_day<=? {cursor}
 ORDER BY p.business_day DESC,p.latest_rowid DESC LIMIT ?
)
SELECT readiness.ready,page.latest_rowid,page.route_id,page.business_day,page.payload_json,
       (SELECT COUNT(*) FROM page) AS page_count
FROM readiness LEFT JOIN page ON readiness.ready=1
ORDER BY page.business_day DESC,page.latest_rowid DESC"""

def args(hub, start, end, cursor_day="", cursor_rowid=0):
    return (hub, start, end, cursor_day, cursor_rowid, MAX_ROWS) if cursor_day else (hub, start, end, MAX_ROWS)

def legacy(db, hub, start, end, cursor_day="", cursor_rowid=0):
    return db.execute(LEGACY_SQL, (hub,start,end,cursor_day,cursor_day,cursor_day,cursor_rowid,MAX_ROWS)).fetchall()

def read_page(db, hub, start, end, cursor_day="", cursor_rowid=0):
    """Offline reference consumer: never treat missing/dirty projection as empty."""
    records = db.execute(page_sql(bool(cursor_day)),args(hub,start,end,cursor_day,cursor_rowid)).fetchall()
    if not records or any(r[0] != 1 for r in records):
        raise ValueError("P3_PROJECTION_NOT_READY")
    count = 0 if records[0][1] is None else len(records)
    if any(r[5] != count for r in records):
        raise ValueError("P3_PROJECTION_PAGE_COUNT_MISMATCH")
    if records[0][1] is None:
        if len(records) != 1 or any(x is not None for x in records[0][1:5]):
            raise ValueError("P3_PROJECTION_INVALID_EMPTY")
        return []
    # Same tuple column order as legacy. No change to downstream JS parser.
    return [(r[1],r[2],r[3],r[4]) for r in records]

def base_schema(db):
    """Pinned source migrations, in-memory fixture only."""
    names = ["0001_colorful_tattoo.sql","0006_d1_read_cache.sql",
             "0007_ms_history_read_index.sql","0010_ms_daily_history_read_index.sql",
             "0012_ms_route_latest_pointer.sql"]
    for name in names:
        path = "worker/migrations/"+name
        statement = source(path, SCHEMA_BLOBS[name])
        db.executescript(statement)
    db.execute("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,1)")
    db.commit()

def require_memory(db):
    # Deliberately no real-copy execution until a different authorized runner
    # verifies MS034/MS033 receipt, capacity and exact schema.
    if db.execute("PRAGMA database_list").fetchall() != [(0, "main", "")]:
        raise ValueError("IN_MEMORY_DB_ONLY")

def create_offline(db):
    require_memory(db)
    if db.in_transaction: raise ValueError("TRANSACTION_ALREADY_OPEN")
    db.executescript("BEGIN;"+DDL+"COMMIT;")

def rebuild_offline(db):
    """Atomic build + independent directional parity, then ready; local only."""
    require_memory(db)
    if db.in_transaction: raise ValueError("TRANSACTION_ALREADY_OPEN")
    # Persist dirty state first; a failed rebuild must not restore prior readiness.
    db.execute(f"UPDATE {PREFIX}_meta SET ready=0 WHERE id=1")
    db.commit()
    db.execute("BEGIN")
    try:
        if db.execute("SELECT ready FROM ms_route_latest_meta WHERE id=1").fetchone() != (1,):
            raise ValueError("P3_BASE_POINTER_NOT_READY")
        db.execute(f"DELETE FROM {PREFIX}_pages")
        db.execute(f"INSERT INTO {PREFIX}_pages({COLS}) SELECT {COLS} FROM {PREFIX}_expected")
        expected = db.execute("SELECT count(*) FROM ms_route_latest").fetchone()[0]
        actual = db.execute(f"SELECT count(*) FROM {PREFIX}_pages").fetchone()[0]
        if expected != actual:
            raise ValueError("P3_DANGLING_OR_INVALID_POINTER")
        for left,right in [(f"{PREFIX}_expected",f"{PREFIX}_pages"),(f"{PREFIX}_pages",f"{PREFIX}_expected")]:
            if db.execute(f"SELECT {COLS} FROM {left} EXCEPT SELECT {COLS} FROM {right} LIMIT 1").fetchone():
                raise ValueError("P3_PROJECTION_PARITY_MISMATCH")
        db.execute(f"UPDATE {PREFIX}_meta SET ready=1 WHERE id=1")
        db.commit()
        return actual
    except Exception:
        db.rollback()
        raise

SCHEMA_BLOBS = {
    "0001_colorful_tattoo.sql": "a86530f19ce1b696a84db69ad2e93bbc3134410f",
    "0006_d1_read_cache.sql": "b35afa052df2de1000a4260fca949d1e94dd7488",
    "0007_ms_history_read_index.sql": "84c68acfb7237dff0c7a8532864e74aa58af58d5",
    "0010_ms_daily_history_read_index.sql": "44f6d10f1fcbf5ad13e4a6362a06d207b3e8d661",
    "0012_ms_route_latest_pointer.sql": "a548e2c9f9ed9cec7461bdbd26b66319c17b6c16",
}
