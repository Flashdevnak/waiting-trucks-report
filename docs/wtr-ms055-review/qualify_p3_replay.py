#!/usr/bin/env python3
"""Compare bounded artificial history inserts on two prior private clones.
The cold restore (no finish index) and P3/audit qualification image are reused;
no additional full DB copy. Both transactions roll back; no provider writes.
"""
import argparse,hashlib,json,os,sqlite3,time,types
from pathlib import Path
HERE=Path(__file__).resolve().parent
COLD_PIN="21e3bc49133b9bae7076e1b5221be69036951570193548d254b7e7e2283351c5"
class Blocked(ValueError):pass
def need(ok,reason):
    if not ok:raise Blocked(reason)
def cold_module():
    p=HERE/"qualify_cold_restore.py";raw=p.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==COLD_PIN,"COLD_RUNNER_DRIFT")
    m=types.ModuleType("wtr_ms055_cold");m.__file__=str(p)
    exec(compile(raw,str(p),"exec"),m.__dict__);return m
def verify_projection(db,p3):
    pref=p3.PREFIX
    need(db.execute(f"SELECT ready FROM {pref}_meta WHERE id=1").fetchone()==(1,),"P3_NOT_READY")
    need(db.execute(f"SELECT count(*) FROM {pref}_pages").fetchone()==db.execute("SELECT count(*) FROM ms_route_latest").fetchone(),"P3_COUNT_MISMATCH")
    for a,b in ((pref+"_expected",pref+"_pages"),(pref+"_pages",pref+"_expected")):
        need(db.execute(f"SELECT {p3.COLS} FROM {a} EXCEPT SELECT {p3.COLS} FROM {b} LIMIT 1").fetchone() is None,
             "P3_DIRECTIONAL_MISMATCH")
def verify_added(q,p3,source,projected):
    original=q.schema_objects(source);ref=sqlite3.connect(":memory:")
    try:
        p3.base_schema(ref);base=q.schema_objects(ref)
        p3.create_offline(ref);expected=q.schema_objects(ref)-base
    finally:ref.close()
    _,raw=q.pinned_bytes("audit");audit=json.loads(raw)
    # SQLite's CREATE INDEX IF NOT EXISTS SQL is normalized in sqlite_master.
    tmp=sqlite3.connect(":memory:")
    try:
        tmp.execute("CREATE TABLE audit_log(record_id TEXT,timestamp TEXT,action TEXT)")
        before=q.schema_objects(tmp);tmp.execute(audit["candidate_ddl_review_only"])
        expected|=q.schema_objects(tmp)-before
    finally:tmp.close()
    need(q.schema_objects(projected)-original==expected,"P3_SCHEMA_ADDITIONS_DRIFT")
    need(original<=q.schema_objects(projected),"ORIGINAL_SCHEMA_CHANGED")
def guard(db,p3_enabled,prefix,deadline):
    allowed={prefix+"_pointer_insert":{prefix+"_pages",prefix+"_meta"},
             prefix+"_pointer_update_same":{prefix+"_pages",prefix+"_meta"},
             prefix+"_pointer_update_rekey":{prefix+"_pages",prefix+"_meta"},
             prefix+"_pointer_delete":{prefix+"_pages"},
             prefix+"_history_collision":{prefix+"_meta"},
             prefix+"_history_update":{prefix+"_meta"},prefix+"_history_delete":{prefix+"_meta"}}
    def auth(action,a,b,c,d):
        if time.monotonic()>=deadline:return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH,sqlite3.SQLITE_ALTER_TABLE,
            sqlite3.SQLITE_CREATE_TABLE,sqlite3.SQLITE_CREATE_INDEX,sqlite3.SQLITE_CREATE_TRIGGER,
            sqlite3.SQLITE_CREATE_VIEW,sqlite3.SQLITE_DROP_TABLE,sqlite3.SQLITE_DROP_INDEX,
            sqlite3.SQLITE_DROP_TRIGGER,sqlite3.SQLITE_DROP_VIEW,sqlite3.SQLITE_CREATE_VTABLE,sqlite3.SQLITE_DROP_VTABLE):
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_DELETE):
            if action==sqlite3.SQLITE_INSERT and a=="ms_route_history" and d is None:return sqlite3.SQLITE_OK
            if action in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE) and a=="ms_route_latest" and d=="trg_ms_route_history_latest_pointer":return sqlite3.SQLITE_OK
            if p3_enabled and a in allowed.get(d,set()):return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    db.set_authorizer(auth)
def run(snapshot,receipt,authority,baseline,projected,out,*,authority_pin,receipt_pin,source_receipt_pin,max_seconds=3600):
    m=cold_module();q=m.module("p3");b=m.module("batch");p3=q.module("p3");n=q.module("normalize")
    for p in (snapshot,receipt,authority,baseline,projected):b.private_file(p)
    b.private_dir(out);need(not any(out.iterdir()),"EMPTY_OUTPUT_REQUIRED")
    need(len({p.resolve() for p in (snapshot,receipt,authority,baseline,projected)})==5,"INPUT_ALIAS")
    # Only the two named outputs of the prior stages in the same private batch.
    need(baseline.resolve()==(out.parent/"cold-restore"/"restored.sqlite").resolve() and
         projected.resolve()==(out.parent/"p3-audit"/"qualification.sqlite").resolve(),"PRIOR_CLONE_PATH_REQUIRED")
    need(all(b.pin(x) for x in (authority_pin,receipt_pin,source_receipt_pin)),"INDEPENDENT_PINS_REQUIRED")
    need(0<receipt.stat().st_size<=65536 and 0<authority.stat().st_size<=8*m.MIB,"METADATA_SIZE_BOUND")
    r=b.load_json(receipt.read_text())
    need(isinstance(r,dict) and r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1" and r.get("scope")==n.CURRENT
         and (r.get("source_organization"),r.get("source_database"))==n.DEV_IDENTITY
         and r.get("source_receipt_sha256")==source_receipt_pin and r.get("authority_manifest_sha256")==authority_pin
         and r.get("integrity_check")=="ok" and r.get("input_unchanged") is True and n.bound_string(r.get("generation"))
         and b.pin(r.get("normalized_sha256")),"RECEIPT_BINDING")
    size=snapshot.stat().st_size
    need(0<size<=4*1024**3 and type(r.get("size_bytes")) is int and size==r["size_bytes"],"IMAGE_SIZE_BOUND")
    # Journals/temp sorts need space, but no third full copy is made.
    m.check_space(out,3*size+m.RESERVE)
    expected={"image":r["normalized_sha256"],"receipt":receipt_pin,"authority":authority_pin}
    b.unchanged(snapshot,receipt,authority,expected)
    for p in (baseline,projected):m.clean_sidecars(p)
    need(30<=max_seconds<=7200,"TIME_BOUND")
    deadline=time.monotonic()+max_seconds
    source=q.readonly(snapshot,deadline)
    clones=[]
    try:
        m.configure(source,q,out,deadline,True)
        objects=q.schema_objects(source)
        for p in (baseline,projected):
            db=sqlite3.connect(str(p.resolve()),timeout=1);clones.append(db)
            m.configure(db,q,out,deadline)
        a,z=clones
        m.verify_restored(source,a,q,objects,out,deadline)
        verify_added(q,p3,source,z);q.original_parity(source,z,objects,deadline);verify_projection(z,p3)
        # Reconfirm the original exact history trigger before enabling replay.
        ref=sqlite3.connect(":memory:")
        try:
            p3.base_schema(ref)
            sql="SELECT sql FROM sqlite_master WHERE name='trg_ms_route_history_latest_pointer' AND type='trigger'"
            need(ref.execute(sql).fetchone()==source.execute(sql).fetchone() is not None,"LATEST_TRIGGER_DRIFT")
        finally:ref.close()
        metrics=[{"artificial_inserts":0,"sqlite_vm_steps_floor_100":0,"local_insert_ms":0.} for _ in clones]
        before=[db.total_changes for db in clones]
        for i,db in enumerate(clones):
            guard(db,bool(i),p3.PREFIX,deadline);db.execute("BEGIN")
        try:
            for ordinal,row in enumerate(source.execute("""SELECT h.route_id,h.hub,h.event_type,h.snapshot_at,h.payload_json,h.synced_by
                    FROM ms_route_latest l JOIN ms_route_history h ON h.rowid=l.history_rowid ORDER BY l.rowid LIMIT 64""")):
                m.checkpoint(out,deadline);ident="WTR_MS055_P3_LOCAL_REPLAY_"+str(ordinal)
                for i,db in enumerate(clones):
                    need(db.execute("SELECT 1 FROM ms_route_history WHERE history_id=?",(ident,)).fetchone() is None,"REPLAY_ID_COLLISION")
                    def tick():
                        metrics[i]["sqlite_vm_steps_floor_100"]+=100
                        return int(time.monotonic()>=deadline)
                    db.set_progress_handler(tick,100)
                    t=time.perf_counter()
                    try:
                        db.execute("""INSERT INTO ms_route_history
                            (history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?)""",(ident,*row))
                    finally:
                        metrics[i]["local_insert_ms"]+=(time.perf_counter()-t)*1000
                        db.set_progress_handler(lambda:int(time.monotonic()>=deadline),10000)
                    metrics[i]["artificial_inserts"]+=1
                    need(db.execute("""SELECT 1 FROM ms_route_latest l JOIN ms_route_history h ON h.rowid=l.history_rowid
                        WHERE h.history_id=? AND l.hub=h.hub AND l.route_id=h.route_id""",(ident,)).fetchone()==(1,),"LATEST_TIE_REPLAY_MISMATCH")
            need(metrics[0]["artificial_inserts"]==metrics[1]["artificial_inserts"]>0,"EMPTY_OR_MISMATCHED_REPLAY")
            for i,db in enumerate(clones):
                metrics[i]["sqlite_logical_changes_before_rollback"]=db.total_changes-before[i]
                metrics[i]["local_insert_ms"]=round(metrics[i]["local_insert_ms"],3)
            # Compare in-transaction exact original-table changes across both
            # paths; projection must be current, not merely restored later.
            q.original_parity(a,z,objects,deadline);verify_projection(z,p3)
        finally:
            for db in clones:
                db.set_progress_handler(None,0)
                try:db.rollback()
                finally:
                    db.set_authorizer(None);db.set_progress_handler(lambda:int(time.monotonic()>=deadline),10000)
        m.verify_restored(source,a,q,objects,out,deadline)
        verify_added(q,p3,source,z);parity=q.original_parity(source,z,objects,deadline);verify_projection(z,p3)
        need(z.execute("PRAGMA integrity_check").fetchone()==("ok",),"P3_CLONE_INTEGRITY_FAILED")
    finally:
        for db in clones:db.close()
        source.close()
    for p in (baseline,projected):m.clean_sidecars(p)
    b.unchanged(snapshot,receipt,authority,expected)
    return {"status":"PRIVATE_LOCAL_P3_WRITE_REPLAY_PASS","legacy":metrics[0],"projection":metrics[1],
            "same_original_changes_in_transaction":True,"projection_parity_during_and_after":True,"rollback_parity":parity,
            "scope":"ARTIFICIAL_ROLLED_BACK_INSERTS_USING_FROZEN_COPY_PAYLOADS",
            "input_unchanged":True,"provider_calls":0,"source_writes":0,"provider_provenance_verified":False,
            "actual_provider_cost_or_latency_verified":False,"actual_provider_write_savings_verified":False,
            "activation_authorized":False}
def main():
    os.umask(0o077);p=argparse.ArgumentParser(description=__doc__)
    for k in ("snapshot","receipt","authority","baseline","projected","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("expected-authority","expected-receipt","expected-source-receipt"):p.add_argument("--"+k,required=True)
    a=p.parse_args()
    try:r=run(a.snapshot,a.receipt,a.authority,a.baseline,a.projected,a.out,authority_pin=a.expected_authority,
              receipt_pin=a.expected_receipt,source_receipt_pin=a.expected_source_receipt)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
        r={"status":"BLOCKED_P3_WRITE_REPLAY","provider_calls":0,"source_writes":0,"activation_authorized":False}
    print(json.dumps(r,sort_keys=True));return 0 if r["status"]=="PRIVATE_LOCAL_P3_WRITE_REPLAY_PASS" else 2
if __name__=="__main__":raise SystemExit(main())
