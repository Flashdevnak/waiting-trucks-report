#!/usr/bin/env python3
"""Focused MS042 implementation qualification; synthetic local SQLite only."""
import json
import sqlite3
import time
from p3_projection import (
    PREFIX, MAX_ROWS, base_schema, create_offline, rebuild_offline,
    read_page, legacy, page_sql, args, LEGACY_SQL, SCHEMA_BLOBS, P3_BLOB,
    require_memory,
)

def db_new():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA recursive_triggers=OFF") # REPLACE edge under default behavior
    base_schema(db)
    return db

def new_payload(route, hub="A", attendance="ต้นทาง", actual_departure=None,
                actual_arrival=None, tbr=None, planned="2026-11-01T00:00:00Z"):
    return json.dumps(dict(id=route,hub=hub,attendanceType=attendance,
        actualDepartureAt=actual_departure,actualArrivalAt=actual_arrival,
        scheduleTbrArrivalAt=tbr,estimatedDepartureAt=planned,
        estimatedArrivalAt=planned),ensure_ascii=False,separators=(",",":"))

def insert(db, n, route, hub="A", payload=None, snapshot="2027-01-01T00:00:00Z"):
    db.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",
        (f"h{n}",route,hub,"UPDATED",snapshot,payload or new_payload(route,hub),"fixture"))

def source_state(db):
    return tuple(db.execute(f"SELECT rowid,* FROM {table} ORDER BY rowid").fetchall()
        for table in ("ms_route_history","ms_route_latest"))

def collect(db, hub, start, end):
    current=("",0)
    results=[]
    while True:
        a=legacy(db,hub,start,end,*current)
        b=read_page(db,hub,start,end,*current)
        assert a==b,(current,len(a),len(b))
        if not b: break
        results.extend(b)
        assert len(b)<=MAX_ROWS
        next_cursor=(b[-1][2],b[-1][0])
        assert current!=next_cursor
        current=next_cursor
    assert len({r[0] for r in results})==len(results)
    return results

def blocked(db):
    try:
        read_page(db,"A","2026-12-25","2026-12-31")
    except ValueError as e:
        assert str(e)=="P3_PROJECTION_NOT_READY",str(e)
    else: raise AssertionError("dirty projection exposed as success")

def vm_count(db, func):
    ticks=0
    def bump():
        nonlocal ticks
        ticks+=1
    started=time.perf_counter()
    db.set_progress_handler(bump,100)
    try: result=func()
    finally: db.set_progress_handler(None,0)
    return result,ticks*100,round((time.perf_counter()-started)*1000,3)

def main():
    cases=[]
    db=db_new()
    # Deterministic scale case: many old/latest routes; no actual source records.
    N=12000
    for i in range(N):
        insert(db,i,f"old-{i}",payload=new_payload(f"old-{i}",actual_departure="2026-11-01T00:00:00Z"))
    for i in range(101):
        route=f"recent-{i}"
        date="2026-12-30T19:00:00Z" if i%2 else "2026-12-29T19:00:00Z"
        insert(db,N+i,route,payload=new_payload(route,actual_departure=date))
    insert(db,20000,"drops",payload=new_payload("drops",attendance="จุดดรอป",
        actual_arrival="2026-12-31T18:00:00Z",tbr="2026-12-30T18:00:00Z"))
    insert(db,20001,"dest",payload=new_payload("dest",attendance="ปลายทาง",
        actual_arrival="2026-12-30T18:00:00Z",tbr="2026-12-31T18:00:00Z"))
    insert(db,20002,"no-actual",payload=new_payload("no-actual"))
    insert(db,20003,"unknown",payload=new_payload("unknown",attendance="unknown",actual_departure="2026-12-31T00:00:00Z"))
    insert(db,20004,"invalid",payload="{invalid")
    insert(db,20005,"other-hub","B",new_payload("other-hub","B",actual_departure="2026-12-31T00:00:00Z"))
    insert(db,20006,"offset",payload=new_payload("offset",attendance="ปลายทาง",
        actual_arrival="2027-01-01T01:00:00+07:00",tbr="2026-12-31T15:00:00Z"))
    db.commit()
    initial=source_state(db)
    create_offline(db)
    blocked(db);cases.append("not-ready is not empty")
    projections=rebuild_offline(db)
    assert source_state(db)==initial; cases.append("build preserves all source rows and rowids")
    r=collect(db,"A","2026-12-25","2026-12-31")
    assert len(r)==104
    assert len(collect(db,"B","2026-12-25","2026-12-31"))==1
    assert collect(db,"Z","2026-12-25","2026-12-31")==[]
    assert len(collect(db,"A","2026-12-31","2026-12-31"))==53
    assert all(x[1] not in {"no-actual","unknown","invalid","other-hub"} for x in r)
    cases.append("all 104 rows across 25-row pages, ties, BKK boundaries, earliest KIT/TBR, HUB/no-match parity")
    inputs=("A","2026-12-25","2026-12-31")
    _,legacy_vm,legacy_ms=vm_count(db,lambda:legacy(db,*inputs))
    _,projection_vm,projection_ms=vm_count(db,lambda:read_page(db,*inputs))
    assert projection_vm < legacy_vm
    original_plan=[row[3] for row in db.execute("EXPLAIN QUERY PLAN "+LEGACY_SQL,(*inputs,"","","",0,MAX_ROWS))]
    new_plan=[row[3] for row in db.execute("EXPLAIN QUERY PLAN "+page_sql(False),args(*inputs))]
    assert any(PREFIX+"_seek" in p and "SEARCH" in p for p in new_plan)
    page2_cursor=(r[24][2],r[24][0])
    page2_plan=[row[3] for row in db.execute("EXPLAIN QUERY PLAN "+page_sql(True),args(*inputs,*page2_cursor))]
    assert any(PREFIX+"_seek" in p and "SEARCH" in p for p in page2_plan)
    cases.append("index seeks both first page and keyset continuation")
    # Write overhead on the same starting dataset with/without projection,
    # 100 latest pointer upserts and 100 older (nonpointer) history inserts.
    db0=sqlite3.connect(":memory:")
    # Clone the admitted synthetic database via SQLite backup. Drop review
    # objects from baseline clone only, keeping source tables identical.
    db.backup(db0)
    for typ,name in db0.execute("SELECT type,name FROM sqlite_master WHERE name LIKE ? AND type IN ('trigger','view','table') ORDER BY CASE type WHEN 'trigger' THEN 0 WHEN 'view' THEN 1 ELSE 2 END",(PREFIX+"%",)).fetchall():
        db0.execute(f"DROP {typ} {name}")
    assert source_state(db0)==source_state(db)
    def writes(target):
        with target:
            for i in range(100):
                rt=f"recent-{i}"
                insert(target,30000+i,rt,payload=new_payload(rt,actual_departure="2026-12-31T18:00:00Z"),snapshot="2027-01-01T01:00:00Z")
                insert(target,31000+i,rt,payload=new_payload(rt,actual_departure="2026-12-20T00:00:00Z"),snapshot="2026-12-31T00:00:00Z")
    base_before=db0.total_changes;candidate_before=db.total_changes
    _,base_write_vm,base_write_ms=vm_count(db0,lambda:writes(db0))
    _,candidate_write_vm,candidate_write_ms=vm_count(db,lambda:writes(db))
    base_changes=db0.total_changes-base_before;candidate_changes=db.total_changes-candidate_before
    assert source_state(db0)==source_state(db)
    collect(db,"A","2026-12-25","2026-12-31")
    cases.append("200 inserts incl newer/older correction; exact source rows preserved and projection parity")
    # Equal timestamp higher history rowid updates current pointer.
    insert(db,39000,"recent-0",payload=new_payload("recent-0",actual_departure="2026-12-30T19:00:00Z"),snapshot="2027-01-01T01:00:00Z")
    db.commit()
    collect(db,"A","2026-12-25","2026-12-31")
    cases.append("equal snapshot timestamp rowid tie and cross-day correction")
    # Pointer deletion and insertion (same source history) refresh atomically.
    pointer=db.execute("SELECT rowid,* FROM ms_route_latest WHERE hub='A' AND route_id='drops'").fetchone()
    db.execute("BEGIN")
    db.execute("DELETE FROM ms_route_latest WHERE rowid=?",(pointer[0],))
    collect(db,"A","2026-12-25","2026-12-31")
    db.rollback()
    collect(db,"A","2026-12-25","2026-12-31")
    cases.append("pointer delete and rollback keep page parity")
    # Existing pointer metadata-only update must not touch derived rows.
    before_changes=db.total_changes
    db.execute("UPDATE ms_route_latest SET business_day='2026-10-01' WHERE hub='A' AND route_id='drops'")
    assert db.total_changes-before_changes==1
    db.commit()
    collect(db,"A","2026-12-25","2026-12-31")
    cases.append("legacy planned-day-only change causes zero projection writes")
    # Direct pointer moves still maintain exact legacy join semantics.
    db.execute("BEGIN")
    db.execute("UPDATE ms_route_latest SET rowid=rowid+1000000 WHERE hub='A' AND route_id='drops'")
    collect(db,"A","2026-12-25","2026-12-31")
    db.rollback()
    cases.append("pointer rowid rekey and rollback preserve cursor parity")
    db.execute("BEGIN")
    db.execute("UPDATE ms_route_latest SET history_rowid=9223372036854775807 WHERE hub='A' AND route_id='drops'")
    blocked(db)
    db.rollback()
    collect(db,"A","2026-12-25","2026-12-31")
    cases.append("dangling direct pointer mutation invalidates inside statement")
    db.execute("UPDATE ms_route_latest_meta SET ready=0 WHERE id=1")
    blocked(db)
    db.execute("UPDATE ms_route_latest_meta SET ready=1 WHERE id=1")
    db.commit()
    cases.append("base pointer readiness interlock")
    db.execute("UPDATE ms_route_history SET payload_json=? WHERE history_id='h20000'",(new_payload("drops",attendance="จุดดรอป",actual_arrival="2026-12-30T20:00:00Z"),))
    db.commit()
    blocked(db);rebuild_offline(db);collect(db,"A","2026-12-25","2026-12-31")
    cases.append("history repair invalidates; rebuild checked against exact legacy query")
    db.execute("INSERT OR REPLACE INTO ms_route_history VALUES(?,?,?,?,?,?,?)",
       ("h20001","dest","A","UPDATED","2027-01-01T02:00:00Z",new_payload("dest",attendance="ปลายทาง",actual_arrival="2026-12-31T00:00:00Z"),"fixture"))
    db.commit()
    blocked(db);rebuild_offline(db);collect(db,"A","2026-12-25","2026-12-31")
    cases.append("history REPLACE invalidates with recursive_triggers OFF")
    db.execute("DELETE FROM ms_route_history WHERE rowid=(SELECT history_rowid FROM ms_route_latest WHERE hub='A' AND route_id='dest')")
    db.commit()
    blocked(db)
    try: rebuild_offline(db)
    except ValueError as e: assert str(e)=="P3_DANGLING_OR_INVALID_POINTER"
    else: raise AssertionError("dangling pointer enabled")
    blocked(db);cases.append("history deletion + failed rebuild remain not-ready")
    # Fail even if previous ready was 1 and pointer unexpectedly damaged.
    db.execute(f"UPDATE {PREFIX}_meta SET ready=1 WHERE id=1")
    db.commit()
    try: rebuild_offline(db)
    except ValueError: pass
    else: raise AssertionError("unexpected readiness")
    blocked(db);cases.append("failed rebuild does not roll readiness back to 1")
    assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    cases.append("SQLite integrity check")
    try:
        bytes_=db.execute("SELECT SUM(pgsize) FROM dbstat WHERE name LIKE ? OR name LIKE ?",(PREFIX+"%","sqlite_autoindex_"+PREFIX+"%")).fetchone()[0]
    except sqlite3.OperationalError:
        bytes_=None
    print(json.dumps({
      "classification":"OFFLINE_IMPLEMENTATION_QUALIFICATION_NOT_PROVIDER",
      "sqlite":sqlite3.sqlite_version,"source_blobs":{**SCHEMA_BLOBS,"P3_RUNTIME":P3_BLOB},
      "fixture_old_routes":N,"fixture_recent_result_count":len(r),
      "initial_projection_rows":projections,"page_max":MAX_ROWS,
      "cases_passed":len(cases),"cases":cases,
      "legacy_first_page":{"vm_steps_floor100":legacy_vm,"local_ms":legacy_ms,"plan":original_plan},
      "candidate_first_page":{"vm_steps_floor100":projection_vm,"local_ms":projection_ms,"plan":new_plan},
      "candidate_page2_plan":page2_plan,
      "write_200":{"legacy_vm_steps_floor100":base_write_vm,"candidate_vm_steps_floor100":candidate_write_vm,"legacy_ms":base_write_ms,"candidate_ms":candidate_write_ms,"legacy_sqlite_total_changes":base_changes,"candidate_sqlite_total_changes":candidate_changes},
      "projection_page_bytes_after_mutations":bytes_,
      "actual_source_qualification":"NOT_RUN","live_ddl":False,"production":"RELEASE_HOLD"
    },indent=2))
    db.close();db0.close()

if __name__=="__main__":main()
