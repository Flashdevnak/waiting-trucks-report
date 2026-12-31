#!/usr/bin/env python3
"""MS033 real, verified historical ARCHIVE PART replay; never opens a live DB.
This input is a partial archive partition, not a full source DB. Only aggregate
evidence is printed. The temporary DBs retain actual payload bytes and rowids,
then are removed. No provider calls, credentials, or write to input.
"""
import argparse
import collections
import gzip
import hashlib
import json
import pathlib
import sqlite3
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "wtr-ms032-review"))
from rehearse_finish_index import setup, run, legacy, indexed, index_sql, finish, data_digest, hash_rows
from rehearse_latest_projection import build, validate, PROJECT_QUERY, TABLE

EXPECTED_COMPRESSED = "88982b05c7c27e20c9977fe05f3f7c8c0a69960289aff4ef7bd230c74c266412"
EXPECTED_RAW = "1db57528c509759a442c7a4c3cd926e93bb40cc52713c4ec541181bd8d09d9b0"
EXPECTED_COMPRESSED_BYTES=190877
EXPECTED_RAW_BYTES=1823590
EXPECTED_ROWS=1347
TZ=timezone(timedelta(hours=7))

def sha(b): return hashlib.sha256(b).hexdigest()

def read_pinned(path):
    # Exactly this known manifest part, no arbitrary archive input, no outputs.
    assert path.is_file() and not path.is_symlink()
    assert path.stat().st_size==EXPECTED_COMPRESSED_BYTES
    compressed=path.read_bytes(); assert sha(compressed)==EXPECTED_COMPRESSED
    raw=gzip.decompress(compressed)
    assert len(raw)==EXPECTED_RAW_BYTES and sha(raw)==EXPECTED_RAW
    typed=[json.loads(s) for s in raw.decode("utf-8",errors="strict").splitlines()]
    assert len(typed)==EXPECTED_ROWS
    rows=[]
    for row in typed:
        assert isinstance(row,list) and len(row)==8
        assert all(isinstance(v,list) and len(v)==2 and isinstance(v[1],str) for v in row)
        assert [v[0] for v in row]==["integer_decimal"]+["text"]*7
        values=[int(row[0][1])]+[v[1] for v in row[1:]]
        assert str(values[0])==row[0][1] and -(2**63)<=values[0]<2**63
        rows.append(tuple(values))
    assert len({r[0] for r in rows})==len(rows)
    assert len({r[1] for r in rows})==len(rows)
    return sorted(rows,key=lambda r:r[0])

def insert_rows(db,rows):
    ticks=0
    def step():
        nonlocal ticks
        ticks+=100
        return 0
    db.set_progress_handler(step,100)
    start=time.perf_counter()
    try:
        db.execute("BEGIN")
        for row in rows:
            rowid,hid,rid,hub,event,snap,payload,by=row
            db.execute("INSERT OR IGNORE INTO ms_route_registry VALUES(?,?,?)",(hub,rid,snap))
            db.execute("INSERT INTO ms_route_history(rowid,history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?,?)",row)
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.set_progress_handler(None,0)
    return {"history_inserts":len(rows),"vm_steps_floor_100":ticks,
            "local_ms":round((time.perf_counter()-start)*1000,3)}

def full_rows(db):
    return db.execute("SELECT rowid,history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by FROM ms_route_history ORDER BY rowid").fetchall()

def check_pointer(db):
    # Independent maximum over the actual accepted history in THIS part only.
    # Do not infer missing records or full-source latest pointers.
    ref={}
    for rowid,rid,hub,snap in db.execute("SELECT rowid,route_id,hub,snapshot_at FROM ms_route_history WHERE json_valid(payload_json)=1"):
        ref[(hub,rid)]=max(ref.get((hub,rid),(snap,rowid)),(snap,rowid))
    got={(h,r):(t,i) for h,r,i,t in db.execute("SELECT hub,route_id,history_rowid,snapshot_at FROM ms_route_latest")}
    assert got==ref
    return len(got)

def scopes(db):
    # Enumerate only the actual archived part's HUB/date groups. No identifiers
    # or dates from individual trips printed in evidence. Include one trailing
    # empty 7-day window per HUB to check empty results.
    v=db.execute(f"""SELECT l.hub,date(({finish}),'+7 hours') AS day
       FROM ms_route_latest l JOIN ms_route_history h ON h.rowid=l.history_rowid
       WHERE json_valid(h.payload_json)=1 AND date(({finish}),'+7 hours') IS NOT NULL
       GROUP BY l.hub,day ORDER BY l.hub,day""").fetchall()
    by=collections.defaultdict(list)
    for hub,d in v: by[hub].append(date.fromisoformat(d))
    selected=[]
    for hub,dates in sorted(by.items()):
        # Single-day (all nonempty dates) + covering contiguous seven-day groups
        # + empty trailing window. Scope derived from this part, not claimed as
        # actual complete HUB/date coverage.
        for day in dates: selected.append((hub,day,day+timedelta(days=1)))
        lo,hi=min(dates),max(dates)
        while lo<=hi:
            selected.append((hub,lo,lo+timedelta(days=7)));lo+=timedelta(days=7)
        selected.append((hub,hi+timedelta(days=1),hi+timedelta(days=8)))
    assert selected and len(selected)<=300,"scope safety bound exceeded"
    return list(dict.fromkeys(selected))

def query_one(db,sql,scope):
    hub,start,end=scope
    def boundary(day):
        return datetime.combine(day,datetime.min.time(),TZ).astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
    args=(hub,boundary(start),boundary(end))
    rows,metric=run(db,sql,args)
    return rows,metric

def compare(base,idx,proj,ss):
    summaries={n:{"vm_steps_floor_100":0,"local_ms_sum":0} for n in ["legacy","finish_index","projection"]}
    nonempty=0;total=0;empty=0
    for scope in ss:
        actual=[]
        for n,db,sql in [("legacy",base,legacy),("finish_index",idx,indexed),("projection",proj,PROJECT_QUERY)]:
            rows,m=query_one(db,sql,scope)
            actual.append(rows)
            summaries[n]["vm_steps_floor_100"]+=m["vm_steps_floor_100"]
            summaries[n]["local_ms_sum"]+=m["local_ms"]
        assert actual[0]==actual[1]==actual[2] # includes complete payload/order
        n=len(actual[0]);total+=n;nonempty+=bool(n);empty+=not n
    for m in summaries.values():m["local_ms_sum"]=round(m["local_ms_sum"],3)
    return {"scope_count":len(ss),"nonempty_scope_count":nonempty,"empty_scope_count":empty,
            "sum_rows_over_overlapping_scopes_not_unique":total,"exact_ordered_tuple_parity":True,"metrics":summaries}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--archive-part",required=True,type=pathlib.Path)
    args=ap.parse_args()
    rows=read_pinned(args.archive_part)
    seed=rows[:3*len(rows)//4];tail=rows[len(seed):]
    with tempfile.TemporaryDirectory(prefix="wtr-ms033-private-copy-") as tmp:
        p=pathlib.Path(tmp)
        with sqlite3.connect(p/"legacy.sqlite") as base,sqlite3.connect(p/"index.sqlite") as idx,sqlite3.connect(p/"projection.sqlite") as proj:
            setup(base);insert_rows(base,seed)
            assert full_rows(base)==seed
            check_pointer(base)
            base.backup(idx);base.backup(proj)
            pin=data_digest(base)
            assert data_digest(idx)==pin==data_digest(proj)
            _,idx_build=run(idx,index_sql,fetch=False);idx.commit()
            proj_build=build(proj)
            assert data_digest(base)==pin==data_digest(idx)==data_digest(proj)
            assert validate(proj)==check_pointer(base)
            before=compare(base,idx,proj,scopes(base))
            write_metrics={n:insert_rows(d,tail) for n,d in [("legacy",base),("finish_index",idx),("projection",proj)]}
            for d in [base,idx,proj]:
                assert full_rows(d)==rows # raw exact values + rowid
            d0,d1,d2=(data_digest(d) for d in [base,idx,proj])
            assert d0==d1==d2
            n=check_pointer(base)
            assert check_pointer(idx)==n==validate(proj)==check_pointer(proj)
            after=compare(base,idx,proj,scopes(base))
            densities=[x[0] for x in base.execute("SELECT COUNT(*) FROM ms_route_history GROUP BY hub,route_id")]
            hist={"1":0,"2_4":0,"5_16":0,"17_64":0,"65_plus":0}
            for k in densities: hist["1" if k==1 else "2_4" if k<=4 else "5_16" if k<=16 else "17_64" if k<=64 else "65_plus"]+=1
            # Record build sizes only for the local partial copy.
            idx_bytes=idx.execute("SELECT sum(pgsize) FROM dbstat WHERE name='idx_ms023b_history_finish_v1'").fetchone()[0]
            proj_bytes=proj.execute("SELECT sum(pgsize) FROM dbstat WHERE name IN (?,?,?)",(TABLE,"idx_qa_ms032_latest_finish","sqlite_autoindex_"+TABLE+"_1")).fetchone()[0]
            idx.execute("DROP INDEX idx_ms023b_history_finish_v1");idx.commit()
            proj.executescript("DROP TRIGGER qa_ms032_projection_update;DROP TRIGGER qa_ms032_projection_insert;DROP TRIGGER qa_ms032_projection_delete;DROP TABLE "+TABLE+";")
            assert data_digest(idx)==d0==data_digest(proj)
            # Reproduce exact legacy results after both forms of rollback.
            for scope in scopes(base):
                assert query_one(base,legacy,scope)[0]==query_one(idx,legacy,scope)[0]==query_one(proj,legacy,scope)[0]
            assert all(d.execute("PRAGMA integrity_check").fetchone()==("ok",) for d in [base,idx,proj])
            result={"status":"PASS","scope":"REAL_ARCHIVED_PART_ONLY_NOT_CURRENT_DATABASE_OR_PROVIDER_BILLING",
                "sqlite_version":sqlite3.sqlite_version,"archive":"2026-08/ms_route_history/0002.jsonl.gz",
                "compressed_sha256":EXPECTED_COMPRESSED,"raw_sha256":EXPECTED_RAW,
                "compressed_bytes":EXPECTED_COMPRESSED_BYTES,"raw_bytes":EXPECTED_RAW_BYTES,
                "history_rows":len(rows),"seed_rows":len(seed),"actual_replay_rows":len(tail),
                "source_hub_count":len(set(r[3] for r in rows)),"scoped_route_count":len(densities),
                "partial_history_snapshot_density":hist,"partial_history_max_snapshots_per_route":max(densities),
                "local_latest_pointer_count":n,"exact_history_rowid_and_payload_parity":True,
                "independent_pointer_parity_for_this_part":True,"backup_and_build_original_table_hash_parity":True,
                "after_replay_original_table_hash_parity":True,"local_rollback_integrity_and_query_parity":True,
                "before_replay":before,"after_replay":after,"write_metrics":write_metrics,
                "local_build_metrics":{"finish_index":idx_build,"projection":proj_build},
                "local_index_page_bytes":idx_bytes,"local_projection_table_and_index_page_bytes":proj_bytes,
                "full_source_equivalence":False,"current_live_density_verified":False,"production_changed":False}
            print(json.dumps(result,indent=2,ensure_ascii=False))

if __name__=="__main__":main()
