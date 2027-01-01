#!/usr/bin/env python3
"""Review-only synthetic SQLite qualification, no input DB, network, credentials."""
import hashlib,json,random,sqlite3,sys,time
from pathlib import Path
from completion_seek import *

ROOT=Path(__file__).resolve().parents[2]
SCHEMA=read_pinned(ROOT/"worker/migrations/0001_colorful_tattoo.sql",HISTORY_SCHEMA_SHA256)
INDEX=read_pinned(ROOT/"worker/migrations/0010_ms_daily_history_read_index.sql",INDEX_SHA256)
def db():
    c=sqlite3.connect(":memory:")
    c.executescript(SCHEMA+"\n"+INDEX)
    return c

def payload(state, completion="", source="", **more):
    return json.dumps({"unloadingState":state,"unloadingCompletedAt":completion,"completionSource":source,**more},ensure_ascii=False,separators=(",",":"))
def add(c,rid,hub,t,p,event="UPDATED",sync="MS_LIVE"):
    n=c.execute("SELECT COALESCE(MAX(rowid),0)+1 FROM ms_route_history").fetchone()[0]
    c.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",(f"h{n}",rid,hub,event,t,p,sync))
def query(c,sql,args):
    return sorted({r[0] for r in c.execute(sql,args)})
def compare(c,ids,cutoff=None,partial=True,hub="A"):
    validate_ids(ids)
    args=[hub,json.dumps(ids,ensure_ascii=False)] + ([cutoff] if cutoff else [])
    expected=query(c,legacy_sql(ROOT,bool(cutoff)),args)
    assert query(c,seek_sql(bool(cutoff)),args)==expected
    if partial:
        assert query(c,seek_sql(bool(cutoff),True),args)==expected
    return expected
NOW="2026-12-31T17:20:00.000Z"
T0="2026-12-31T16:59:59.999Z"; T1="2026-12-31T17:00:00.000Z"; T2="2026-12-31T17:00:01.000Z"
def edge_cases():
    c=db()
    # BKK midnight tie; excluded invalid intermediate JSON, previous valid 1.
    add(c,"cross","A",T0,payload(1));add(c,"cross","A",T1,"{")
    add(c,"cross","A",T1,payload(2,NOW))
    # Rowid tie must keep immediately preceding valid state, even when NULL.
    for state in [0,None,2]:add(c,"null-prev","A",T1,payload(state,NOW if state==2 else ""))
    for state in [0,2,2]:add(c,"tie","A",T1,payload(state,NOW if state==2 else ""))
    add(c,"schedule","A",T1,payload(2,NOW,"SCHEDULE"),"FIRST_SEEN","MS_RANGE")
    add(c,"range","A",T0,payload(0));add(c,"range","A",T1,payload(2,NOW),sync="MS_RANGE")
    add(c,"first","A",T0,payload(0));add(c,"first","A",T1,payload(2,NOW),event="FIRST_SEEN")
    add(c,"legacy","A",T0,payload(1));add(c,"legacy","A",T1,payload(2,"2026-09-08T12:38:59.999Z"))
    add(c,"boundary","A",T0,payload(1));add(c,"boundary","A",T1,payload(2,BOUNDARY))
    add(c,"future","A",T0,payload(1));add(c,"future","A",T2,payload(2,NOW))
    add(c,"hub","B",T0,payload(1));add(c,"hub","B",T1,payload(2,NOW));add(c,"hub","A",T1,payload(2,NOW))
    add(c,"case","A",T1,payload(2,NOW,"SCHEDULE"));add(c,"CASE","A",T1,payload(2,NOW,"schedule"))
    add(c,"text-state","A",T0,payload("1"));add(c,"text-state","A",T1,payload("2",NOW))
    add(c,"regress","A",T0,payload(1));add(c,"regress","A",T1,payload(2,NOW));add(c,"regress","A",T2,payload(0))
    add(c,"bad","A",T1,"not-json")
    # Out of insertion order: timestamp wins, rowid only breaks ties.
    add(c,"backdate","A",T2,payload(2,NOW));add(c,"backdate","A",T0,payload(1))
    c.executescript(candidate_index_sql())
    ids=["cross","null-prev","tie","schedule","range","first","legacy","boundary","future","hub","case","CASE","text-state","regress","bad","backdate","not-present","tie"]
    assert compare(c,ids)==sorted(["cross","tie","schedule","boundary","future","case","text-state","regress","backdate"])
    assert compare(c,ids,T0)==[]
    assert compare(c,ids,T1)==sorted(["cross","tie","schedule","boundary","case","text-state","regress"])
    assert compare(c,[])==[]
    assert compare(c,["hub"],hub="B")==["hub"]
    assert compare(c,["hub"],hub="A")==[]
    # Late backdate changes immediate predecessor; candidate must re-evaluate.
    add(c,"cross","A",T1,payload(0))
    assert compare(c,ids,T1)==sorted(["cross","tie","schedule","boundary","case","text-state","regress"])
    # In-place correction, delete, insert: native index updates transactionally,
    # no derived readiness table, invalid JSON allowed.
    c.execute("UPDATE ms_route_history SET payload_json='malformed' WHERE route_id='schedule'")
    assert "schedule" not in compare(c,ids)
    c.execute("DELETE FROM ms_route_history WHERE route_id='tie' AND rowid=(SELECT MIN(rowid) FROM ms_route_history WHERE route_id='tie')")
    assert "tie" not in compare(c,ids)
    c.execute("UPDATE ms_route_history SET payload_json=? WHERE route_id='schedule'",(payload(2,NOW,"SCHEDULE"),))
    assert "schedule" in compare(c,ids)
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    c.close()
    return 11

def fuzz():
    c=db();rng=random.Random(5101)
    ids=[f"r{i}" for i in range(40)]+["ไทย","é","é","🚚","001","1","A","a"]
    for n in range(6000):
        rid=rng.choice(ids);hub=rng.choice(["A","A","B"])
        t=f"2026-12-31T17:00:{rng.randrange(0,60):02d}.000Z"
        state=rng.choice([0,1,2,2,2,3,None,"2","1","2junk",False,True,[],{}])
        complete=rng.choice(["",NOW,BOUNDARY,"2024-01-01",None,7,[],{}])
        source=rng.choice(["","SCHEDULE","schedule",None,[],{}])
        p=rng.choice([payload(state,complete,source),payload(state,complete,source),"{","null","[]"])
        add(c,rid,hub,t,p,rng.choice(["UPDATED","FIRST_SEEN","REPAIRED"]),rng.choice(["MS_LIVE","MS_RANGE","OTHER"]))
    c.executescript(candidate_index_sql())
    for i in range(150):
        chosen=rng.choices(ids,k=rng.randrange(0,65))
        cutoff=None if i%3==0 else f"2026-12-31T17:00:{rng.randrange(0,60):02d}.000Z"
        compare(c,chosen,cutoff,hub=rng.choice(["A","B","missing"]))
    assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    c.close()
    return 150

def measure(c,sql,args=None):
    n=0
    def tick():
        nonlocal n
        n+=100
        return 0
    c.set_progress_handler(tick,100)
    start=time.perf_counter()
    try:
        out=c.execute(sql,args or []).fetchall()
    finally:
        c.set_progress_handler(None,0)
    return out,{"ms":round((time.perf_counter()-start)*1000,3),"vm_steps_floor_100":n}

def source_digest(c):
    h=hashlib.sha256()
    for r in c.execute("SELECT rowid,* FROM ms_route_history ORDER BY rowid"):
        b=json.dumps(r,ensure_ascii=False,separators=(",",":")).encode()
        h.update(len(b).to_bytes(8,"big"));h.update(b)
    return h.hexdigest()

def bench(depth,mode,n=500):
    c=db()
    chosen=[f"r{i:04d}" for i in range(n)]
    insert=[]
    for i in range(n+100):
        rid=f"r{i:04d}"
        for j in range(depth):
            t=f"2026-12-31T{j//60:02d}:{j%60:02d}:00.000Z"
            if mode=="mixed":
                state=0 if j<depth//2 else 2
                src="SCHEDULE" if i%5==0 and state==2 else ""
                event="FIRST_SEEN" if j==0 else "UPDATED"
                sync="MS_RANGE" if i%13==0 else "LIVE"
            elif mode=="no_witness":
                state=2;src="";event="UPDATED";sync="LIVE"
            elif mode=="dense_schedule":
                state=2;src="SCHEDULE";event="FIRST_SEEN";sync="MS_RANGE"
            else:raise AssertionError(mode)
            # Include invalid intermediate entries and another hub.
            p="{" if j%31==30 else payload(state,NOW if state==2 else "",src)
            insert.append((f"h{i}-{j}",rid,"B" if i>=n else "A",event,t,p,sync))
    c.executemany("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",insert);c.commit()
    args=["A",json.dumps(chosen)];before=source_digest(c)
    o0,m0=measure(c,legacy_sql(ROOT),args)
    o1,m1=measure(c,seek_sql(),args)
    assert sorted(o0)==sorted(o1)
    base_size=c.execute("PRAGMA page_count").fetchone()[0]*c.execute("PRAGMA page_size").fetchone()[0]
    copy=db();c.backup(copy)
    _,build=measure(copy,candidate_index_sql())
    o2,m2=measure(copy,seek_sql(indexed=True),args);assert sorted(o0)==sorted(o2)
    assert before==source_digest(copy)==source_digest(c)
    plan0=[r[3] for r in c.execute("EXPLAIN QUERY PLAN "+seek_sql(),args)]
    plan2=[r[3] for r in copy.execute("EXPLAIN QUERY PLAN "+seek_sql(indexed=True),args)]
    assert CANDIDATE_INDEX in " ".join(plan2) and EXISTING_INDEX in " ".join(plan2)
    size=copy.execute("PRAGMA page_count").fetchone()[0]*copy.execute("PRAGMA page_size").fetchone()[0]
    # Identical write workload on both copies, including invalid row and correction.
    writes=[(f"new{j}",chosen[j%n],"A","UPDATED",NOW,"{" if j%7==0 else payload(2 if j%2==0 else 1,NOW,"SCHEDULE" if j%5==0 else ""),"LIVE") for j in range(600)]
    def write(conn):
        metrics={"vm_steps_floor_100":0,"ms":0}
        for sql,params in [
          ("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",w) for w in writes
        ]+[("UPDATE ms_route_history SET payload_json=? WHERE history_id=?", (payload(1), "new0")),
            ("DELETE FROM ms_route_history WHERE history_id=?",("new5",))]:
            _,m=measure(conn,sql,params)
            for k in metrics:metrics[k]+=m[k]
        conn.commit()
        return {k:round(v,3) for k,v in metrics.items()}
    w0=write(c);w1=write(copy)
    assert source_digest(c)==source_digest(copy)
    compare(copy,chosen)
    # Drop review-only index exclusively from synthetic clone; revert exact original schema.
    copy.execute(f"DROP INDEX {CANDIDATE_INDEX}")
    assert query(copy,legacy_sql(ROOT),args)==query(c,legacy_sql(ROOT),args)
    assert copy.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    out={"mode":mode,"depth":depth,"source_rows":len(insert),"selected":n,"matched":len(o0),
      "legacy":m0,"seek_no_new_index":m1,"seek_partial_index":m2,"index_build":build,
      "base_bytes":base_size,"candidate_bytes":size,"additional_allocated_bytes":size-base_size,
      "write_602_calls_baseline":w0,"write_602_calls_indexed":w1,"plan_no_index":plan0,"plan_indexed":plan2,
      "typed_source_digest_parity_after_build_and_writes":True,"rollback_parity":True}
    c.close();copy.close();return out
def main():
    results={"classification":"SYNTHETIC_SQLITE_NOT_PROVIDER","sqlite":sqlite3.sqlite_version,"source_sha256":SOURCE_SHA256,
      "schema_sha256":HISTORY_SCHEMA_SHA256,"existing_index_sha256":INDEX_SHA256,
      "directed_checks":edge_cases(),"random_scope_comparisons":fuzz(),"benchmarks":[]}
    for depth,mode in [(24,"mixed"),(128,"mixed"),(128,"no_witness"),(128,"dense_schedule")]:
        result=bench(depth,mode);results["benchmarks"].append(result)
        print("BENCH",json.dumps({k:result[k] for k in ["mode","depth","source_rows","matched","legacy","seek_no_new_index","seek_partial_index","additional_allocated_bytes"]}),flush=True,file=sys.stderr)
    print(json.dumps(results,indent=2))
if __name__=="__main__":main()
