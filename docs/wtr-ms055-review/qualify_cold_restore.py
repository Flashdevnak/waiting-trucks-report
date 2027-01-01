#!/usr/bin/env python3
"""Private local backup/restore + exact MS052 cold-report index qualification.
Only admitted frozen standalone SQLite input; never network, source writes or
activation. The insert replay is an artificial workload on the restored clone.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
import types

HERE=Path(__file__).resolve().parent
DOCS=HERE.parent
MIB=1024**2
RESERVE=576*MIB
MAX_HUBS=128
MAX_REPLAY=64
PINS={
 "p3":("wtr-ms045-review/qualify_private_p3.py","9c20a8874444de3828131920b150c9df02ea06c2eb7ca343555ce0b3976521d7"),
 "batch":("wtr-ms051-review/private_batch.py","d79cb78aad573fe518bea6e38b21bdc1d8c79da5a1f02b209323d9621f61f0e9"),
 "plan":("wtr-ms055-review/cold-plan.json","5399ba6615645ca78ab12be159e6c8eab822351eaa0416b7af869e72add573c2"),
}
class Blocked(ValueError):pass
def need(ok,code):
    if not ok:raise Blocked(code)
def pinned(key):
    rel,sha=PINS[key]
    path=DOCS/rel;raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==sha,"PINNED_INPUT_DRIFT")
    return path,raw
def module(key):
    path,raw=pinned(key)
    m=types.ModuleType("wtr_ms055_"+key);m.__file__=str(path)
    exec(compile(raw,str(path),"exec"),m.__dict__)
    return m
def check_space(out,minimum=RESERVE):
    need(shutil.disk_usage(out).free>=minimum,"LOCAL_DISK_RESERVE")
def checkpoint(out,deadline):
    need(time.monotonic()<deadline,"LOCAL_TIME_BOUND");check_space(out)
def header_flags(db):
    return tuple(db.execute("PRAGMA "+k).fetchone()[0] for k in ("user_version","application_id","encoding"))
def configure(db,q,out,deadline,readonly=False):
    q.enforce_deadline(db,deadline)
    db.execute("PRAGMA cache_size=-24576")
    db.set_progress_handler(lambda:int(time.monotonic()>=deadline),10000)
    if readonly:db.execute("PRAGMA query_only=ON")
    else:need(db.execute("PRAGMA journal_mode=DELETE").fetchone()==("delete",),"CLONE_JOURNAL_MODE")
    checkpoint(out,deadline)
def clean_sidecars(path):
    need(not any(os.path.lexists(str(path)+s) for s in ("-wal","-shm","-journal","-log")),"UNRESOLVED_SIDECAR")
def backup(source,path,q,out,deadline):
    # Exclusive create, no overwrite; SQLite backup API writes ONLY this new file.
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    db=sqlite3.connect(str(path.resolve()),timeout=1)
    started=time.perf_counter()
    try:
        configure(db,q,out,deadline)
        def progress(status,remaining,total):
            checkpoint(out,deadline)
        source.backup(db,pages=256,progress=progress,sleep=0.01)
        need(not db.in_transaction,"BACKUP_TRANSACTION_OPEN")
    finally:db.close()
    clean_sidecars(path)
    return {"bytes":path.stat().st_size,"local_ms":round((time.perf_counter()-started)*1000,3)}
def verify_restored(source,restored,q,objects,out,deadline):
    checkpoint(out,deadline)
    need(q.schema_objects(restored)==objects,"RESTORE_SCHEMA_MISMATCH")
    need(header_flags(source)==header_flags(restored),"RESTORE_HEADER_METADATA_MISMATCH")
    p=q.original_parity(source,restored,objects,deadline)
    need(restored.execute("PRAGMA integrity_check").fetchone()==("ok",),"RESTORE_INTEGRITY_FAILED")
    need(restored.execute("PRAGMA foreign_key_check").fetchone() is None,"RESTORE_FOREIGN_KEY_FAILED")
    return p
def iso(day):
    return dt.datetime.combine(day,dt.time(),dt.timezone(dt.timedelta(hours=7))).astimezone(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def windows(captured):
    t=dt.datetime.fromisoformat(captured.replace("Z","+00:00"))
    need(t.tzinfo is not None and t.utcoffset()==dt.timedelta(0),"CAPTURE_UTC_REQUIRED")
    d=t.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    days=[d-dt.timedelta(days=n) for n in range(7,0,-1)]
    return [("seven_first",days[0],d),("seven_repeat",days[0],d),
            *(("day_"+str(i+1),day,day+dt.timedelta(days=1)) for i,day in enumerate(days)),
            ("31_day",d-dt.timedelta(days=31),d)]
def query_pair(source,clone,plan,args,q,out,deadline):
    # Stream exact typed rows; include the runtime's 5001st overflow sentinel.
    # Separate elapsed active-call times (execute+fetch), not true cold-cache
    # timings. Progress counters are approximate local SQLite VM work.
    counters=[0,0];seconds=[0.,0.]
    def ticker(i):
        def tick():
            counters[i]+=100
            return int(time.monotonic()>=deadline)
        return tick
    for i,db in enumerate((source,clone)):db.set_progress_handler(ticker(i),100)
    def timed(i,call):
        t=time.perf_counter()
        try:return call()
        finally:seconds[i]+=time.perf_counter()-t
    try:
        a=timed(0,lambda:source.execute(plan["legacy_sql"],args))
        b=timed(1,lambda:clone.execute(plan["indexed_sql"],args))
        count=0
        while True:
            x=timed(0,a.fetchone);y=timed(1,b.fetchone)
            if x is None or y is None:
                need(x is None and y is None,"COLD_QUERY_COUNT_MISMATCH");break
            need(q.typed_equal(x,y),"COLD_QUERY_ORDERED_TYPED_MISMATCH")
            count+=1;need(count<=plan["limit"],"COLD_QUERY_BOUND")
            if count%128==0:checkpoint(out,deadline)
        return {"returned_raw_rows":count,"overflow":count==plan["limit"],
                "legacy_vm_floor_100":counters[0],"indexed_vm_floor_100":counters[1],
                "legacy_active_ms":round(seconds[0]*1000,3),"indexed_active_ms":round(seconds[1]*1000,3)}
    finally:
        for db in (source,clone):
            db.set_progress_handler(lambda:int(time.monotonic()>=deadline),10000)
def replay(source,clone,q,out,deadline):
    """Same deterministic insert workload before/after index; ONLY rollback.
    Uses up to 64 existing latest payloads (no output), new artificial IDs and
    same snapshot timestamps, exercises the existing rowid tiebreak trigger.
    Not measured real traffic or full application writer path.
    """
    count=0;ticks=0
    def tick():
        nonlocal ticks
        ticks+=100
        return int(time.monotonic()>=deadline)
    def authorizer(action,a,b,c,d):
        if action in (sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH,sqlite3.SQLITE_ALTER_TABLE,
                      sqlite3.SQLITE_DROP_TABLE,sqlite3.SQLITE_DROP_INDEX,sqlite3.SQLITE_DROP_TRIGGER,
                      sqlite3.SQLITE_CREATE_TABLE,sqlite3.SQLITE_CREATE_INDEX,sqlite3.SQLITE_CREATE_TRIGGER,
                      sqlite3.SQLITE_CREATE_VTABLE,sqlite3.SQLITE_DROP_VTABLE,sqlite3.SQLITE_DELETE):
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE):
            if action==sqlite3.SQLITE_INSERT and a=="ms_route_history" and d is None:return sqlite3.SQLITE_OK
            if a=="ms_route_latest" and d=="trg_ms_route_history_latest_pointer":return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    clone.set_authorizer(authorizer)
    start=time.perf_counter();before=clone.total_changes
    clone.set_progress_handler(tick,100)
    try:
        clone.execute("BEGIN")
        for row in source.execute("""SELECT h.route_id,h.hub,h.event_type,h.snapshot_at,h.payload_json,h.synced_by
          FROM ms_route_latest l JOIN ms_route_history h ON h.rowid=l.history_rowid
          ORDER BY l.rowid LIMIT ?""",(MAX_REPLAY,)):
            checkpoint(out,deadline)
            identifier="WTR_MS055_LOCAL_REPLAY_"+str(count)
            need(clone.execute("SELECT 1 FROM ms_route_history WHERE history_id=?",(identifier,)).fetchone() is None,
                 "REPLAY_ID_COLLISION")
            clone.execute("""INSERT INTO ms_route_history
              (history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?)""",
              (identifier,*row))
            count+=1
        need(count>0,"EMPTY_REPLAY_SCOPE")
        changes=clone.total_changes-before
    finally:
        clone.set_progress_handler(None,0)
        try:clone.rollback()
        finally:
            clone.set_authorizer(None)
            clone.set_progress_handler(lambda:int(time.monotonic()>=deadline),10000)
    return {"artificial_history_inserts_rolled_back":count,"sqlite_logical_changes_before_rollback":changes,
            "sqlite_vm_steps_floor_100":ticks,"local_ms_including_rollback":round((time.perf_counter()-start)*1000,3)}
def query_all(source,clone,q,plan,captured,out,deadline):
    hubs=source.execute("""SELECT hub FROM ms_route_history UNION SELECT hub FROM ms_route_registry
      UNION SELECT hub FROM ms_route_latest ORDER BY hub LIMIT ?""",(MAX_HUBS+1,)).fetchall()
    need(0<len(hubs)<=MAX_HUBS and all(isinstance(h[0],str) and h[0] for h in hubs),"HUB_SCOPE_INVALID")
    scopes=windows(captured)
    results={}
    for label,start,end in scopes:
        results[label]={"from_bangkok":start.isoformat(),"until_exclusive_bangkok":end.isoformat(),
                        "hubs":0,"raw_rows_returned_including_sentinel":0,"overflow_hubs":0,
                        "legacy_vm_floor_100":0,"indexed_vm_floor_100":0,
                        "legacy_active_ms":0.,"indexed_active_ms":0.,"indexed_vm_regression_hubs":0}
    for (hub,) in hubs:
        counts={};overflows={}
        for label,start,end in scopes:
            checkpoint(out,deadline);args=(hub,iso(start),iso(end))
            qp=clone.execute("EXPLAIN QUERY PLAN "+plan["indexed_sql"],args).fetchall()
            need(any(plan["index_name"] in p[3] for p in qp),"FINISH_INDEX_NOT_USED")
            m=query_pair(source,clone,plan,args,q,out,deadline)
            counts[label]=m["returned_raw_rows"];overflows[label]=m["overflow"]
            aggregate=results[label]
            aggregate["hubs"]+=1
            aggregate["raw_rows_returned_including_sentinel"]+=m["returned_raw_rows"]
            aggregate["overflow_hubs"]+=int(m["overflow"])
            aggregate["indexed_vm_regression_hubs"]+=int(m["indexed_vm_floor_100"]>m["legacy_vm_floor_100"])
            for k in ("legacy_vm_floor_100","indexed_vm_floor_100","legacy_active_ms","indexed_active_ms"):aggregate[k]+=m[k]
        need(counts["seven_first"]==counts["seven_repeat"],"FROZEN_REPEAT_COUNT_MISMATCH")
        daily=["day_"+str(i) for i in range(1,8)]
        if not overflows["seven_first"]:
            need(not any(overflows[k] for k in daily) and sum(counts[k] for k in daily)==counts["seven_first"],
                 "SEVEN_DAY_RAW_PARTITION_MISMATCH")
    for aggregate in results.values():
        for k in ("legacy_active_ms","indexed_active_ms"):aggregate[k]=round(aggregate[k],3)
        aggregate["raw_scope_uncapped"]=aggregate["overflow_hubs"]==0
    return results
def run(snapshot,receipt,authority,out,*,authority_pin,receipt_pin,source_receipt_pin,max_seconds):
    q=module("p3");b=module("batch");n=q.module("normalize");pre=q.module("preflight")
    _,raw=pinned("plan");plan=json.loads(raw)
    for p in (snapshot,receipt,authority):b.private_file(p)
    b.private_dir(out);need(not any(out.iterdir()),"EMPTY_OUTPUT_REQUIRED")
    need(len({p.resolve() for p in (snapshot,receipt,authority)})==3,"INPUT_ALIAS")
    need(all(b.pin(p) for p in (authority_pin,receipt_pin,source_receipt_pin)),"INDEPENDENT_PINS_REQUIRED")
    need(30<=max_seconds<=7200,"TIME_BOUND")
    need(0<receipt.stat().st_size<=65536 and 0<authority.stat().st_size<=8*MIB,"METADATA_SIZE_BOUND")
    clean_sidecars(snapshot)
    r=b.load_json(receipt.read_text())
    need(isinstance(r,dict) and r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1" and r.get("scope")==n.CURRENT
         and (r.get("source_organization"),r.get("source_database"))==n.DEV_IDENTITY
         and r.get("source_receipt_sha256")==source_receipt_pin and r.get("authority_manifest_sha256")==authority_pin
         and r.get("input_unchanged") is True and r.get("integrity_check")=="ok" and n.bound_string(r.get("generation"))
         and b.pin(r.get("normalized_sha256")),"RECEIPT_BINDING")
    size=snapshot.stat().st_size
    need(0<size<=4*1024**3 and type(r.get("size_bytes")) is int and r["size_bytes"]==size,"IMAGE_SIZE_BOUND")
    check_space(out,5*size+RESERVE)
    expected={"image":r["normalized_sha256"],"receipt":receipt_pin,"authority":authority_pin}
    b.unchanged(snapshot,receipt,authority,expected)
    # Exact prior preflight; its digest/sort time is outside the new SQL deadline.
    prior=os.environ.get("SQLITE_TMPDIR");os.environ["SQLITE_TMPDIR"]=str(out.resolve())
    try:
        gate=pre.normalized(snapshot,receipt,authority)
        need(gate["exact_latest_pointer_parity"] is True,"PREFLIGHT_REJECTED")
        deadline=time.monotonic()+max_seconds
        source=q.readonly(snapshot,deadline)
        try:
            configure(source,q,out,deadline,True)
            objects=q.schema_objects(source)
            need(not any(x[1]==plan["index_name"] for x in objects),"FINISH_INDEX_ALREADY_PRESENT")
            p3=q.module("p3");q.validate_contract(source,p3)
            # Validate the exact existing latest trigger against pinned migration.
            ref=sqlite3.connect(":memory:")
            try:
                p3.base_schema(ref)
                get=lambda db:db.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='trg_ms_route_history_latest_pointer'").fetchone()
                need(get(source)==get(ref) and get(ref) is not None,"LATEST_TRIGGER_DRIFT")
            finally:ref.close()
            backup_path=out/"backup.sqlite";restored_path=out/"restored.sqlite"
            first=backup(source,backup_path,q,out,deadline)
            bk=q.readonly(backup_path,deadline)
            try:
                configure(bk,q,out,deadline,True)
                backup_parity=verify_restored(source,bk,q,objects,out,deadline)
                second=backup(bk,restored_path,q,out,deadline)
            finally:bk.close()
            backup_sha=n.digest(backup_path)
            clone=sqlite3.connect(str(restored_path.resolve()),timeout=1)
            try:
                configure(clone,q,out,deadline)
                restored_parity=verify_restored(source,clone,q,objects,out,deadline)
                legacy_replay=replay(source,clone,q,out,deadline)
                q.original_parity(source,clone,objects,deadline)
                initial=q.space(clone)
                # Prior parity sorts may attach SQLite's temp schema. Reopen
                # the same private main image to preserve MS045's exact
                # exclusive-main requirement; don't weaken the guard.
                clone.close();clean_sidecars(restored_path)
                clone=sqlite3.connect(str(restored_path.resolve()),timeout=1)
                configure(clone,q,out,deadline)
                # Authorizer from MS045 allows only exact candidate index and
                # internal catalog writes; no source-table DML or live schema.
                q.guard_candidate(clone,restored_path,"wtr_ms055_unused",plan["index_name"],deadline)
                started=time.perf_counter()
                clone.execute(plan["ddl_review_only"]);clone.commit()
                build_ms=round((time.perf_counter()-started)*1000,3)
                clone.set_authorizer(None)
                added=q.schema_objects(clone)-objects
                need(len(added)==1 and next(iter(added))[:3]==("index",plan["index_name"],"ms_route_history"),"UNEXPECTED_INDEX_OBJECT")
                after=q.space(clone)
                queries=query_all(source,clone,q,plan,r["captured_at_utc"],out,deadline)
                indexed_replay=replay(source,clone,q,out,deadline)
                need(legacy_replay["artificial_history_inserts_rolled_back"]==indexed_replay["artificial_history_inserts_rolled_back"],"REPLAY_COUNT_MISMATCH")
                q.original_parity(source,clone,objects,deadline)
                # Remove only this newly derived index on this disposable
                # restored clone; verify exact original schema/rows again.
                clone.execute("DROP INDEX "+plan["index_name"]);clone.commit()
                rollback_parity=verify_restored(source,clone,q,objects,out,deadline)
            finally:clone.close()
            clean_sidecars(backup_path);clean_sidecars(restored_path)
            need(n.digest(backup_path)==backup_sha,"BACKUP_IMAGE_CHANGED")
        finally:source.close()
        b.unchanged(snapshot,receipt,authority,expected)
        return {"status":"PRIVATE_LOCAL_COLD_RESTORE_QUALIFICATION_PASS",
                "backup":first,"restore":second,"backup_parity":backup_parity,"restored_parity":restored_parity,
                "rollback_parity":rollback_parity,"queries":queries,
                "build":{"local_ms":build_ms,"before":initial,"after":after,
                         "local_net_file_growth_bytes":after["logical_database_bytes"]-initial["logical_database_bytes"]},
                "replay":{"legacy":legacy_replay,"indexed":indexed_replay,"scope":"ARTIFICIAL_INSERT_ROLLBACK_ON_LOCAL_RESTORED_COPY"},
                "input_unchanged":True,"provider_calls":0,"source_writes":0,
                "provider_provenance_verified":False,"actual_provider_cost_or_latency_verified":False,
                "full_report_and_link_closure_verified":False,"actual_provider_restore_verified":False,
                "actual_provider_write_savings_verified":False,"activation_authorized":False}
    finally:
        if prior is None:os.environ.pop("SQLITE_TMPDIR",None)
        else:os.environ["SQLITE_TMPDIR"]=prior

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("snapshot","receipt","authority","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("expected-authority","expected-receipt","expected-source-receipt"):p.add_argument("--"+k,required=True)
    p.add_argument("--max-seconds",type=int,default=3600);a=p.parse_args()
    try:
        result=run(a.snapshot,a.receipt,a.authority,a.out,authority_pin=a.expected_authority,
                   receipt_pin=a.expected_receipt,source_receipt_pin=a.expected_source_receipt,max_seconds=a.max_seconds)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
        # No private paths, raw errors, statements, rows, or identifiers.
        result={"status":"BLOCKED_LOCAL_COLD_RESTORE","source_writes":0,"provider_calls":0,"activation_authorized":False}
    print(json.dumps(result,sort_keys=True))
    return 0 if result["status"]=="PRIVATE_LOCAL_COLD_RESTORE_QUALIFICATION_PASS" else 2
if __name__=="__main__":raise SystemExit(main())
