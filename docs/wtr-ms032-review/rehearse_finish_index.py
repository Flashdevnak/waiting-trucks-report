#!/usr/bin/env python3
"""MS032: offline synthetic completion-history index rehearsal. No DB path,
network, provider credentials, migration, or live DDL. Standard library only.
Runs exact staged MS030 history lookup SQL and existing reviewed finish index."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / ".github/dev-tools/wtr010-ms008"
MIGRATIONS = ROOT / "worker/migrations"
TZ = timezone(timedelta(hours=7))
DAY = datetime(2026, 12, 31, tzinfo=TZ)
TODAY = DAY.date()
START = DAY - timedelta(days=7)
END = DAY
COUNTS = [249, 246, 250, 226, 216, 239, 227]
SCHEMAS = ["0007_ms_history_read_index.sql", "0010_ms_daily_history_read_index.sql",
           "0012_ms_route_latest_pointer.sql"]
INDEX_NAME = "idx_ms023b_history_finish_v1"
contract = json.loads((TOOLS / "stage-contract.json").read_text())
hunks = contract["patches"]["src/index.js"]["hunks"]
source, = (h["after"] for h in hunks if "async function msCompletionReport(" in h["after"])
report = source.split("async function msCompletionReport(", 1)[1].split("// MS025:", 1)[0]
finish, = re.findall(r"const finishedSql=`([^`]+)`;", report)
indexed, legacy = re.search(r"const query=indexed \? `([^`]+)`\s*:\s*`([^`]+)`;", report).groups()
indexed, legacy = (s.replace("${finishedSql}", finish) for s in (indexed, legacy))
index_review = (TOOLS / "ms023b-index-review.sql").read_text()
index_sql = index_review[index_review.index("CREATE INDEX IF NOT EXISTS " + INDEX_NAME):]
assert index_sql.count("CREATE INDEX") == 1
assert "julianday(" + finish + ")" in index_sql
assert contract["candidate"]["src"]["index.js"]["sha256"] == "af4540ef2c8edad3e52eaff23e07558c8abdbd1933d124b96c5c6645a39de161"

def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def hash_rows(rows):
    sha = hashlib.sha256()
    for row in rows:
        sha.update(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode())
        sha.update(b"\n")
    return sha.hexdigest()

def data_digest(db):
    return {name: hash_rows(db.execute(sql)) for name, sql in {
        "history": "SELECT rowid,* FROM ms_route_history ORDER BY rowid",
        "latest": "SELECT * FROM ms_route_latest ORDER BY hub,route_id",
        "registry": "SELECT * FROM ms_route_registry ORDER BY hub,route_id",
        "meta": "SELECT * FROM ms_route_latest_meta ORDER BY id",
    }.items()}

def run(db, sql, args=(), fetch=True):
    count = 0
    def step():
        nonlocal count
        count += 100
        return 0
    db.set_progress_handler(step, 100)
    at = time.perf_counter()
    try:
        cur = db.execute(sql, args)
        result = cur.fetchall() if fetch else None
    finally:
        elapsed = (time.perf_counter() - at) * 1000
        db.set_progress_handler(None, 0)
    return result, {"vm_steps_floor_100": count, "local_ms": round(elapsed, 3)}

def setup(db):
    db.executescript("""
      CREATE TABLE ms_route_history(history_id TEXT PRIMARY KEY, route_id TEXT NOT NULL,
        hub TEXT NOT NULL,event_type TEXT NOT NULL,snapshot_at TEXT NOT NULL,
        payload_json TEXT NOT NULL,synced_by TEXT NOT NULL);
      CREATE TABLE ms_route_registry(hub TEXT NOT NULL,route_id TEXT NOT NULL,
        first_seen_at TEXT, PRIMARY KEY(hub,route_id));
    """)
    for name in SCHEMAS:
        db.executescript((MIGRATIONS / name).read_text())
    db.execute("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,1) ON CONFLICT(id) DO UPDATE SET ready=1")
    db.commit()

def put(db, serial, rid, snapshot, done, hub="NE1", kind="ปลายทาง", valid=True,
        proof="SYNTHETIC", state=2):
    payload = {"id":rid, "hub":hub, "attendanceType":kind, "proofId":proof,
               "estimatedArrivalAt":iso(snapshot-timedelta(minutes=5)),
               "actualArrivalAt":iso(snapshot-timedelta(minutes=3)),
               "unloadingState":state, "completionSource":"SCHEDULE",
               "unloadingCompletedAt":done if kind=="ปลายทาง" else "",
               "actualDepartureAt":done if kind!="ปลายทาง" else "",
               "fixturePadding":"s"*240}
    db.execute("INSERT OR IGNORE INTO ms_route_registry VALUES(?,?,?)",(hub,rid,iso(snapshot)))
    db.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",
               (f"fixture-{serial}",rid,hub,"UPDATED",iso(snapshot),json.dumps(payload,ensure_ascii=False) if valid else "{broken","QA"))
    return serial+1

def populate(db, hot):
    serial = 0
    db.execute("BEGIN")
    for i in range(70000):
        # Old but retained in Turso. No claim that distribution matches live data.
        at=START-timedelta(days=1+i%180,minutes=i%1440)
        serial=put(db,serial,f"old-{i}",at+timedelta(minutes=1),iso(at),kind=["ต้นทาง","ปลายทาง","จุดดรอป"][i%3])
    for day,n in enumerate(COUNTS):
        for i in range(n):
            dt=START+timedelta(days=day,seconds=i*30)
            done=iso(dt)
            for snap in range(hot):
                serial=put(db,serial,f"recent-{day}-{i}",dt+timedelta(seconds=snap+1),done,
                           kind=["ต้นทาง","ปลายทาง","จุดดรอป"][i%3])
    # Boundary, cross-midnight, timezone-offset, corrections in/out; old same-time
    # rowid loses; invalid newer snapshot must not replace accepted valid pointer.
    def add(rid, done, snapshot, **kw):
        nonlocal serial
        serial=put(db,serial,rid,snapshot,done,**kw)
    cross=DAY-timedelta(days=1)
    add("last-ms",iso(END-timedelta(milliseconds=1)),END)
    add("next-day",iso(END),END+timedelta(seconds=1))
    add("before-range",iso(START-timedelta(milliseconds=1)),START)
    add("offset-time",cross.isoformat(timespec="milliseconds"),cross+timedelta(seconds=1))
    add("cross-night",iso(cross+timedelta(minutes=3)),cross+timedelta(minutes=4))
    add("correct-out",iso(cross),cross+timedelta(seconds=1))
    add("correct-out",iso(END),END+timedelta(seconds=1))
    add("correct-in",iso(END),END+timedelta(seconds=1))
    add("correct-in",iso(cross),END+timedelta(seconds=1)) # later rowid wins
    add("correct-in",iso(END),START-timedelta(days=1)) # late older snapshot ignored
    add("invalid-newer",iso(cross),cross+timedelta(seconds=1))
    add("invalid-newer",iso(END),END+timedelta(seconds=1),valid=False)
    add("unfinished","",cross,state=1)
    add("other-hub",iso(cross),cross+timedelta(seconds=1),hub="QA_OTHER")
    add("missing-proof",iso(cross),cross+timedelta(seconds=1),proof="")
    db.commit()
    return serial

def query(db, sql):
    args=("NE1",iso(START),iso(END))
    plan=[r[3] for r in db.execute("EXPLAIN QUERY PLAN "+sql,args)]
    rows, metric=run(db,sql,args)
    return rows, {**metric,"count":len(rows),"result_sha256":hash_rows(rows),"plan":plan}

def replay_writes(db, serial):
    # Deterministic same insert stream including stale corrections; use measured
    # total local SQLite VM work, not Turso Rows Write or live latency.
    def work():
        nonlocal serial
        db.execute("BEGIN")
        for i in range(600):
            when=DAY+timedelta(seconds=i+1)
            rid=f"recent-{i%7}-{i%200}" if i%2==0 else f"new-{i}"
            serial=put(db,serial,rid,when,iso(DAY-timedelta(hours=1)+timedelta(seconds=i)))
        db.commit()
    ticks=0
    def step():
        nonlocal ticks
        ticks+=100
        return 0
    db.set_progress_handler(step,100)
    at=time.perf_counter()
    try: work()
    finally: db.set_progress_handler(None,0)
    return {"vm_steps_floor_100":ticks,"local_ms":round((time.perf_counter()-at)*1000,3),"history_inserts":600}

def scenario(hot):
    with tempfile.TemporaryDirectory(prefix="wtr-ms032-synthetic-") as temp:
        root=Path(temp)
        with sqlite3.connect(root/"legacy.sqlite") as base, sqlite3.connect(root/"indexed.sqlite") as copy:
            setup(base)
            serial=populate(base,hot)
            original=data_digest(base)
            base.backup(copy)
            assert data_digest(copy)==original
            br,bm=query(base,legacy)
            _,build=run(copy,index_sql,fetch=False)
            copy.commit()
            ir,im=query(copy,indexed)
            assert br==ir and data_digest(copy)==original
            assert "idx_ms023b_history_finish_v1" in " ".join(im["plan"])
            names={r[0] for r in br}
            assert {"last-ms","offset-time","cross-night","correct-in","invalid-newer","missing-proof"}<=names
            assert not names&{"next-day","before-range","correct-out","unfinished","other-hub"}
            assert len(br)==sum(COUNTS)+6
            index_bytes=copy.execute("SELECT sum(pgsize) FROM dbstat WHERE name=?",(INDEX_NAME,)).fetchone()[0]
            wb=replay_writes(base,serial)
            wi=replay_writes(copy,serial)
            assert data_digest(copy)==data_digest(base)
            br2,bm2=query(base,legacy)
            ir2,im2=query(copy,indexed)
            assert br2==ir2
            pre_drop=data_digest(copy)
            copy.execute("DROP INDEX "+INDEX_NAME)
            copy.commit()
            assert data_digest(copy)==pre_drop
            assert query(copy,legacy)[0]==br2
            assert copy.execute("PRAGMA integrity_check").fetchone()==("ok",)
            return {"synthetic_old_routes":70000,"synthetic_recent_routes":sum(COUNTS),
                    "snapshots_per_recent_route":hot,"history_rows_before":serial,
                    "legacy":bm,"indexed":im,"index_build":build,"index_bytes":index_bytes,
                    "base_write":wb,"indexed_write":wi,"after_write_legacy":bm2,
                    "after_write_indexed":im2,"backup_hash_parity":True,
                    "index_build_data_hash_parity":True,"write_data_hash_parity":True,
                    "rollback_data_hash_parity":True,"integrity_check":"ok"}

if __name__=="__main__":
    results={"status":"PASS","engine":sqlite3.sqlite_version,
             "scope":"SYNTHETIC_LOCAL_ONLY_NOT_TURSO_BILLING_OR_LATENCY",
             "scenarios":[scenario(4),scenario(32),scenario(128)]}
    print(json.dumps(results,ensure_ascii=False,indent=2))
