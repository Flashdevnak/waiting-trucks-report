"""Generate exact empty D1 schema from pinned review migrations; no provider calls."""
import hashlib,json,pathlib,sqlite3,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"docs/wtr-ms063-review"))
from scoped_seed import m,r
def plan():
    r.verify_sources()
    c=sqlite3.connect(":memory:")
    m.materialize_schema(c,r)
    expected={t for ts in r.CLASS.values() for t in ts}
    assert m.table_set(c)==expected
    entries=[{"type":t,"name":n,"sql":sql} for t,n,sql in c.execute(
        "SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' "
        "ORDER BY CASE type WHEN 'table' THEN 0 WHEN 'index' THEN 1 WHEN 'trigger' THEN 2 ELSE 3 END,rowid")]
    assert all(e["type"] in ("table","index","trigger") for e in entries)
    tables=sorted(t for t in expected if t!="sqlite_sequence")
    assert all(c.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0]==0 for t in tables)
    columns={t:[list(a) for a in c.execute("PRAGMA table_xinfo("+r.q(t)+")")] for t in tables}
    other=sqlite3.connect(":memory:")
    for entry in entries:other.execute(entry["sql"])
    other.execute("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,0)")
    assert m.table_set(other)==expected
    for t in tables:
        assert columns[t]==[list(a) for a in other.execute("PRAGMA table_xinfo("+r.q(t)+")")]
        assert other.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0]==int(t=="ms_route_latest_meta")
    m.verify_pointer(other)
    return {"format":"WTR_MS064_EMPTY_SCHEMA_V1","entries":entries,"tables":tables,"columns":columns,
            "initialization_sql":"INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,0)",
            "schema_sha256":hashlib.sha256(r.canonical(entries)).hexdigest(),
            "table_count":len(tables),"ddl_count":len(entries)}
if __name__=="__main__": print(json.dumps(plan(),ensure_ascii=False,separators=(",",":")))
