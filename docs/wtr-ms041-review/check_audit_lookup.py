"""MS041 review-only. No input DB, network, credentials or live DDL."""
import hashlib
import json
import re
import sqlite3
from pathlib import Path

root = Path(__file__).resolve().parents[2]
def verified_source(path, expected):
    raw = (root / path).read_bytes()
    sha = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert sha == expected, (path, sha)
    return raw.decode()

schema = verified_source("worker/migrations/0000_colossal_roland_deschain.sql", "dfd2c0e35416e07ac302579c785a2d14061e97a5")
source = verified_source("worker/src/index.js", "cff377eb07d7465ec3674118f62dd4bf60bd799c")
query = "SELECT MAX(timestamp) AS synced_at FROM audit_log WHERE action='SYNC_MS_ROUTES' AND record_id=?"
assert source.count(query) == 1
ddl = re.search(r'CREATE TABLE `audit_log` \([\s\S]*?\);', schema).group(0)
candidate = "CREATE INDEX idx_audit_sync_ms_routes_record_timestamp ON audit_log(record_id,timestamp) WHERE action='SYNC_MS_ROUTES'"
with sqlite3.connect(":memory:") as db:
    db.execute(ddl)
    rows = [
        ("2026-12-31T23:59:59Z","SYNC_MS_ROUTES","A","", "fixture"),
        ("2027-01-01T00:00:00Z","SYNC_MS_ROUTES","A","", "fixture"),
        ("2027-01-01T00:00:00Z","SYNC_MS_ROUTES","A","same", "fixture"),
        ("2027-01-01T01:00:00Z","OTHER","A","", "fixture"),
        ("2027-01-01T02:00:00Z","SYNC_MS_ROUTES","B","", "fixture"),
        ("2027-01-01T03:00:00Z","OTHER","C","", "fixture"),
        ("2027-01-01T04:00:00Z","SYNC_MS_ROUTES",None,"", "fixture"),
        ("","SYNC_MS_ROUTES","D","", "fixture"),
        ("2027-01-01T01:00:00+07:00","SYNC_MS_ROUTES","E","", "fixture"),
        ("2027-01-01T00:00:00Z","SYNC_MS_ROUTES","E","", "fixture"),
    ]
    db.executemany("INSERT INTO audit_log(timestamp,action,record_id,detail,operator) VALUES(?,?,?,?,?)", rows)
    keys = ("A","B","C","D","E","ABSENT",None)
    def results():
        return [db.execute(query,(key,)).fetchone()[0] for key in keys]
    def data():
        return db.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
    def plan():
        return [r[3] for r in db.execute("EXPLAIN QUERY PLAN "+query,("A",))]
    before, initial, before_plan = results(), data(), plan()
    db.execute(candidate)
    after, after_plan = results(), plan()
    assert before == after
    assert data() == initial
    assert any("idx_audit_sync_ms_routes_record_timestamp" in p for p in after_plan)
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    db.execute("DROP INDEX idx_audit_sync_ms_routes_record_timestamp")
    assert results() == before and data() == initial
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    print(json.dumps({
        "classification": "LOCAL_SCHEMA_QUERY_PLAN_ONLY_NOT_PROVIDER",
        "sqlite": sqlite3.sqlite_version,
        "candidate_ddl_review_only": candidate,
        "query": query,
        "before_plan": before_plan,
        "after_plan": after_plan,
        "scope_parity_cases": len(keys),
        "source_row_parity": len(initial),
        "drop_rollback_parity": True,
        "integrity_check": "ok",
        "actual_provider_schema_cost_latency": "NOT_RUN"
    }, indent=2))
