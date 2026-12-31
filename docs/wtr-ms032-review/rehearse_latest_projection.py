#!/usr/bin/env python3
"""Offline-only comparison of a hypothetical latest-finish projection.
No deployment/migration script, input DB, or provider connection.
The prototype assumes accepted history payloads are immutable once inserted.
Any live path needs explicit approval, full consistency and write-path tests."""
from pathlib import Path
import sqlite3
import tempfile
import time
import json
from rehearse_finish_index import (
    setup,populate,query,legacy,finish,indexed,index_sql,data_digest,run,replay_writes,
    START,END,iso,
)

TABLE="qa_ms032_latest_finish"
INDEX="idx_qa_ms032_latest_finish"
# Qualified source is the current pointer's exact history row; no planned-time shortcut.
PROJECT_SELECT=f"""SELECT l.hub,l.route_id,l.history_rowid,
       julianday({finish}) FROM ms_route_latest l
       CROSS JOIN ms_route_history h ON h.rowid=l.history_rowid AND h.hub=l.hub AND h.route_id=l.route_id
       WHERE json_valid(h.payload_json)=1"""
# SQL strings below are intentionally synthetic-only; no production names or runtime selector change.
SCHEMA=f"""
CREATE TABLE {TABLE}(hub TEXT NOT NULL,route_id TEXT NOT NULL,history_rowid INTEGER NOT NULL,
       finished_jd REAL,PRIMARY KEY(hub,route_id));
CREATE INDEX {INDEX} ON {TABLE}(hub,finished_jd,route_id,history_rowid)
       WHERE finished_jd IS NOT NULL;
INSERT INTO {TABLE} {PROJECT_SELECT};
"""
def upsert():
    return f"""INSERT INTO {TABLE}(hub,route_id,history_rowid,finished_jd)
        SELECT NEW.hub,NEW.route_id,NEW.history_rowid,julianday({finish})
        FROM ms_route_history h WHERE h.rowid=NEW.history_rowid AND h.hub=NEW.hub
         AND h.route_id=NEW.route_id AND json_valid(h.payload_json)=1
        ON CONFLICT(hub,route_id) DO UPDATE SET history_rowid=excluded.history_rowid,
         finished_jd=excluded.finished_jd;"""
# In-place history mutation is NOT modeled as supported by this prototype. Direct
# pointer changes, deletion, and same-rowid changes are handled for local replay.
TRIGGERS=f"""
CREATE TRIGGER qa_ms032_projection_insert AFTER INSERT ON ms_route_latest BEGIN
 {upsert()}
END;
CREATE TRIGGER qa_ms032_projection_update AFTER UPDATE ON ms_route_latest
 WHEN OLD.history_rowid<>NEW.history_rowid OR OLD.hub<>NEW.hub OR OLD.route_id<>NEW.route_id BEGIN
 DELETE FROM {TABLE} WHERE hub=OLD.hub AND route_id=OLD.route_id;
 {upsert()}
END;
CREATE TRIGGER qa_ms032_projection_delete AFTER DELETE ON ms_route_latest BEGIN
 DELETE FROM {TABLE} WHERE hub=OLD.hub AND route_id=OLD.route_id;
END;
"""
PROJECT_QUERY=f"""SELECT l.route_id,h.payload_json,h.snapshot_at,({finish}) AS finished_at
 FROM {TABLE} p INDEXED BY {INDEX}
 CROSS JOIN ms_route_latest l ON l.hub=p.hub AND l.route_id=p.route_id AND l.history_rowid=p.history_rowid
 CROSS JOIN ms_route_history h ON h.rowid=l.history_rowid AND h.hub=l.hub AND h.route_id=l.route_id
 WHERE p.hub=? AND p.finished_jd>=julianday(?) AND p.finished_jd<julianday(?)
 AND json_valid(h.payload_json)=1
 ORDER BY finished_at,l.route_id LIMIT 5001"""

def validate(db):
    ref=db.execute(PROJECT_SELECT+" ORDER BY l.hub,l.route_id").fetchall()
    seen=db.execute(f"SELECT * FROM {TABLE} ORDER BY hub,route_id").fetchall()
    assert seen==ref, "derived projection mismatch"
    return len(seen)

def build(db):
    ticks=0
    def step():
        nonlocal ticks
        ticks+=100
        return 0
    db.set_progress_handler(step,100)
    at=time.perf_counter()
    try: db.executescript("BEGIN IMMEDIATE;"+SCHEMA+TRIGGERS+"COMMIT;")
    finally: db.set_progress_handler(None,0)
    return {"vm_steps_floor_100":ticks,"local_ms":round((time.perf_counter()-at)*1000,3)}

def scenario(hot):
    with tempfile.TemporaryDirectory(prefix="wtr-ms032-projection-") as temp:
        root=Path(temp)
        with sqlite3.connect(root/"base.sqlite") as base, sqlite3.connect(root/"projection.sqlite") as copy:
            setup(base)
            serial=populate(base,hot)
            orig=data_digest(base)
            base.backup(copy); assert data_digest(copy)==orig
            br,bm=query(base,legacy)
            build_stats=build(copy)
            count=validate(copy)
            pr,pm=query(copy,PROJECT_QUERY)
            assert br==pr and data_digest(copy)==orig
            assert INDEX in " ".join(pm["plan"])
            size=copy.execute("SELECT name,SUM(pgsize) FROM dbstat WHERE name IN (?,?,?) GROUP BY name",
                 (TABLE,INDEX,"sqlite_autoindex_"+TABLE+"_1")).fetchall()
            # Rollback transaction containing a history/pointer update; projection
            # must follow it and revert together. No real DB writes.
            ident="recent-0-0"
            old=copy.execute("SELECT * FROM ms_route_latest WHERE hub='NE1' AND route_id=?",(ident,)).fetchone()
            assert old is not None
            copy.execute("BEGIN")
            copy.execute("DELETE FROM ms_route_latest WHERE hub='NE1' AND route_id=?",(ident,))
            assert copy.execute(f"SELECT count(*) FROM {TABLE} WHERE hub='NE1' AND route_id=?",(ident,)).fetchone()==(0,)
            copy.rollback()
            assert validate(copy)==count and query(copy,PROJECT_QUERY)[0]==br
            wb=replay_writes(base,serial);wp=replay_writes(copy,serial)
            assert data_digest(base)==data_digest(copy)
            after_count=validate(copy)
            br2,bm2=query(base,legacy);pr2,pm2=query(copy,PROJECT_QUERY)
            assert br2==pr2
            before_drop=data_digest(copy)
            copy.executescript("DROP TRIGGER qa_ms032_projection_update;DROP TRIGGER qa_ms032_projection_insert;DROP TRIGGER qa_ms032_projection_delete;DROP TABLE "+TABLE+";")
            assert data_digest(copy)==before_drop and query(copy,legacy)[0]==br2
            assert copy.execute("PRAGMA integrity_check").fetchone()==("ok",)
            return {"snapshots_per_recent_route":hot,"history_rows_before":serial,"projection_rows":count,
                    "projection_rows_after_writes":after_count,"legacy":bm,"projection":pm,"build":build_stats,
                    "storage_detail_bytes":dict(size),"storage_total_bytes":sum(v for _,v in size),
                    "base_write":wb,"projection_write":wp,"after_write_legacy":bm2,"after_write_projection":pm2,
                    "exact_projection_parity_before_after":True,"pointer_transaction_rollback_parity":True,
                    "base_data_hash_unchanged_by_projection":True,"drop_projection_parity":True,"integrity_check":"ok"}

if __name__=="__main__":
    print(json.dumps({"status":"PASS","engine":sqlite3.sqlite_version,
      "scope":"SYNTHETIC_LOCAL_ONLY_HYPOTHETICAL_PROJECTION_NOT_DEPLOYABLE",
      "scenarios":[scenario(4),scenario(32),scenario(128)]},ensure_ascii=False,indent=2))
