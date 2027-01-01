#!/usr/bin/env python3
"""Qualify pinned P3/audit indexes on a private COPY of an admitted snapshot.
No credentials, network, source DDL, output payloads, or activation.
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import time
import types

ROOT=Path(__file__).resolve().parents[1]
MIB=1024**2
MAX_HUBS=128
MAX_ROWS=2_000_000
MAX_AUDIT_KEYS=5000
PINS={
 "normalize":("wtr-ms034-review/normalize_export.py","b99f8d05cb85001e1c198b8666258c9b35c5d69a71160f7d8ac142c9da974290"),
 "preflight":("wtr-ms033-review/preflight_normalized_copy.py","3c9d2ea52e452d3649ef9c12762927562c8a850ec44940c14719f6dd9e142fdd"),
 "p3":("wtr-ms042-review/p3_projection.py","252e83afc79063891e4f60e17fbab9260124175a4a8aa5dfa7ac9051b88bccdf"),
 "audit":("wtr-ms041-review/audit-lookup-plan.json","1e4d5cf11e15de53b133d15bcf153c05a5e95b48e3bfc518a21e858e902be0b5"),
}

class Blocked(ValueError): pass
def need(condition,code):
    if not condition: raise Blocked(code)

def pinned_bytes(key):
    path,expected=PINS[key]
    raw=(ROOT/path).read_bytes()
    need(hashlib.sha256(raw).hexdigest()==expected,"PINNED_SOURCE_DRIFT")
    return ROOT/path,raw

def module(key):
    path,raw=pinned_bytes(key)
    m=types.ModuleType("wtr_ms045_"+key);m.__file__=str(path)
    exec(compile(raw,str(path),"exec"),m.__dict__)
    return m

def ident(s):
    need(type(s) is str and len(s)<=256 and "\0" not in s,"UNSUPPORTED_IDENTIFIER")
    return '"'+s.replace('"','""')+'"'

def schema_objects(db):
    return {tuple(r) for r in db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master")}

def enforce_deadline(db,deadline):
    db.set_progress_handler(lambda:int(time.monotonic()>deadline),10000)
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,16*MIB)
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA temp_store=FILE")

def readonly(path,deadline):
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    enforce_deadline(db,deadline)
    db.execute("PRAGMA query_only=ON")
    return db

def guard_candidate(db,clone,p3_prefix,audit_name,deadline):
    need(db.execute("PRAGMA database_list").fetchall()==[(0,"main",str(clone.resolve()))],
         "NOT_EXCLUSIVE_PRIVATE_CLONE")
    # SQLite's schema catalog writes are intrinsic to CREATE DDL. Only the
    # checked exact candidate DDL / fixed rebuild below use this connection.
    def authorizer(action,a,b,c,d):
        if time.monotonic()>deadline: return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH,
                      sqlite3.SQLITE_ALTER_TABLE,sqlite3.SQLITE_DROP_TABLE,
                      sqlite3.SQLITE_DROP_INDEX,sqlite3.SQLITE_DROP_TRIGGER,sqlite3.SQLITE_DROP_VIEW,
                      sqlite3.SQLITE_CREATE_VTABLE,sqlite3.SQLITE_DROP_VTABLE,
                      sqlite3.SQLITE_ANALYZE):
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_INSERT,sqlite3.SQLITE_UPDATE,sqlite3.SQLITE_DELETE):
            if not (a in ("sqlite_master","sqlite_schema")
                    or (a or "").startswith(p3_prefix+"_")):
                return sqlite3.SQLITE_DENY
        if action==sqlite3.SQLITE_REINDEX and not ((a or "").startswith(p3_prefix+"_") or a==audit_name):
            return sqlite3.SQLITE_DENY
        if action in (sqlite3.SQLITE_CREATE_INDEX,sqlite3.SQLITE_CREATE_TABLE,
                      sqlite3.SQLITE_CREATE_TRIGGER,sqlite3.SQLITE_CREATE_VIEW):
            if not ((a or "").startswith(p3_prefix+"_")
                    or (a or "").startswith("sqlite_autoindex_"+p3_prefix+"_")
                    or a==audit_name):
                return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    db.set_authorizer(authorizer)

def typed_equal(a,b):
    if len(a)!=len(b): return False
    return all(type(x) is type(y) and (x.hex()==y.hex() if type(x) is float else x==y)
               for x,y in zip(a,b))

def original_parity(source,clone,objects,deadline):
    # Compare every original ordinary table, including rows/IDs/typed values.
    # Virtual/shadow/unsupported tables block rather than be silently skipped.
    actual=schema_objects(clone)
    need(objects<=actual,"ORIGINAL_SCHEMA_CHANGED")
    tables={r[1]:(r[2],r[4]) for r in source.execute("PRAGMA table_list") if r[0]=="main"}
    counts=[]
    for typ,name,_,sql in sorted(objects,key=lambda x:(x[0],x[1])):
        if typ!="table": continue
        kind,wr=tables.get(name,(None,None))
        need(kind=="table","UNSUPPORTED_ORIGINAL_TABLE")
        cols=source.execute("PRAGMA table_xinfo("+ident(name)+")").fetchall()
        names={r[1].lower() for r in cols}
        if wr:
            pk=[r[1] for r in sorted((r for r in cols if r[5]),key=lambda r:r[5])]
            need(bool(pk),"MISSING_PRIMARY_KEY")
            query="SELECT * FROM "+ident(name)+" ORDER BY "+",".join(map(ident,pk))
        else:
            key=next((x for x in ("_rowid_","rowid","oid") if x not in names),None)
            need(key is not None,"ROWID_SHADOWED")
            query="SELECT "+key+",* FROM "+ident(name)+" ORDER BY "+key
        a=source.execute(query);b=clone.execute(query);n=0
        while True:
            need(time.monotonic()<=deadline,"LOCAL_TIME_BOUND")
            # Fetch row-by-row to bound memory even for unusually large payload.
            x=a.fetchone();y=b.fetchone()
            if x is None or y is None:
                need(x is None and y is None,"ORIGINAL_ROW_COUNT_MISMATCH");break
            need(typed_equal(x,y),"ORIGINAL_ROW_CONTENT_MISMATCH")
            n+=1
        counts.append(n)
    return {"original_tables":len(counts),"original_rows":sum(counts),
            "exact_original_schema_and_typed_row_parity":True}

def windows(captured):
    try:
        t=dt.datetime.fromisoformat(captured.replace("Z","+00:00"))
        need(t.tzinfo is not None,"CAPTURE_TIME_REQUIRED")
        today=t.astimezone(dt.timezone(dt.timedelta(hours=7))).date()
    except (ValueError,AttributeError): raise Blocked("CAPTURE_TIME_REQUIRED") from None
    date=lambda offset:(today+dt.timedelta(days=offset)).isoformat()
    return {"p3_window":(date(-8),date(-2)),"previous_seven":(date(-7),date(-1))}

def measured(db,fn,deadline):
    ticks=0
    def tick():
        nonlocal ticks
        ticks+=1
        return int(time.monotonic()>deadline)
    db.set_progress_handler(tick,100)
    started=time.perf_counter()
    try: value=fn()
    finally: db.set_progress_handler(lambda:int(time.monotonic()>deadline),10000)
    return value,{"local_ms":round((time.perf_counter()-started)*1000,3),
                  "sqlite_vm_steps_floor_100":ticks*100}

def candidate_build(db,p3):
    need(not db.in_transaction,"TRANSACTION_ALREADY_OPEN")
    db.executescript("BEGIN;"+p3.DDL+"COMMIT;")
    # Explicit new guarded local file-DB execution; do not alter or bypass
    # original require_memory helper. Same exact pinned DDL/rebuild contract.
    pref=p3.PREFIX
    db.execute(f"UPDATE {pref}_meta SET ready=0 WHERE id=1");db.commit()
    db.execute("BEGIN")
    try:
        need(db.execute("SELECT ready FROM ms_route_latest_meta WHERE id=1").fetchone()==(1,),
             "BASE_POINTER_NOT_READY")
        db.execute(f"INSERT INTO {pref}_pages({p3.COLS}) SELECT {p3.COLS} FROM {pref}_expected")
        expected=db.execute("SELECT count(*) FROM ms_route_latest").fetchone()[0]
        actual=db.execute(f"SELECT count(*) FROM {pref}_pages").fetchone()[0]
        need(expected==actual,"P3_POINTER_COUNT_MISMATCH")
        for left,right in ((pref+"_expected",pref+"_pages"),(pref+"_pages",pref+"_expected")):
            need(db.execute(f"SELECT {p3.COLS} FROM {left} EXCEPT SELECT {p3.COLS} FROM {right} LIMIT 1").fetchone() is None,
                 "P3_DIRECTIONAL_MISMATCH")
        db.execute(f"UPDATE {pref}_meta SET ready=1 WHERE id=1");db.commit()
        return actual
    except Exception:
        db.rollback();raise

def validate_contract(source,p3):
    with sqlite3.connect(":memory:") as ref:
        p3.base_schema(ref)
        for name in ("ms_route_history","ms_route_latest","ms_route_latest_meta"):
            pragma="PRAGMA table_info("+ident(name)+")"
            need(source.execute(pragma).fetchall()==ref.execute(pragma).fetchall(),"P3_TABLE_SCHEMA_DRIFT")
        need(source.execute("PRAGMA index_xinfo(idx_ms_route_latest_hub_day)").fetchall()
             ==ref.execute("PRAGMA index_xinfo(idx_ms_route_latest_hub_day)").fetchall(),"P3_INDEX_SCHEMA_DRIFT")
    cols={r[1] for r in source.execute("PRAGMA table_info(audit_log)")}
    need({"record_id","timestamp","action"}<=cols,"AUDIT_SCHEMA_DRIFT")

def compare_p3(source,clone,p3,captured,deadline):
    hubs=source.execute("SELECT DISTINCT hub FROM ms_route_latest ORDER BY hub LIMIT ?",(MAX_HUBS+1,)).fetchall()
    need(0<len(hubs)<=MAX_HUBS and all(isinstance(h[0],str) and h[0] for h in hubs),"HUB_CAP_OR_INVALID")
    plan_sql=p3.LEGACY_SQL
    need(plan_sql.rsplit("LIMIT ?",1)[1].strip()=="","LEGACY_LIMIT_CONTRACT")
    oracle=plan_sql.rsplit("LIMIT ?",1)[0]
    output={}
    for label,(start,end) in windows(captured).items():
        all_count=0;page_count=0;days=collections.Counter()
        measurements={k:[] for k in ("legacy_first","legacy_repeat","indexed_first","indexed_repeat")}
        for (hub,) in hubs:
            need(time.monotonic()<=deadline,"LOCAL_TIME_BOUND")
            # Only one first/repeat pair for each profile per HUB/window.
            a,m=measured(source,lambda:p3.legacy(source,hub,start,end),deadline)
            measurements["legacy_first"].append(m)
            ar,m=measured(source,lambda:p3.legacy(source,hub,start,end),deadline)
            measurements["legacy_repeat"].append(m)
            b,m=measured(clone,lambda:p3.read_page(clone,hub,start,end),deadline)
            measurements["indexed_first"].append(m)
            br,m=measured(clone,lambda:p3.read_page(clone,hub,start,end),deadline)
            measurements["indexed_repeat"].append(m)
            need(a==ar==b==br,"P3_FIRST_OR_REPEAT_MISMATCH")
            # One full exact ordered legacy cursor per HUB/window rather
            # than re-scanning every prior page; compare every keyset page.
            rows=source.execute(oracle,(hub,start,end,"","","",0))
            cursor=("",0)
            while True:
                need(time.monotonic()<=deadline,"LOCAL_TIME_BOUND")
                expected=rows.fetchmany(p3.MAX_ROWS)
                page=(b if cursor==("",0) else p3.read_page(clone,hub,start,end,*cursor))
                need(len(expected)==len(page) and all(typed_equal(x,y) for x,y in zip(expected,page)),
                     "P3_ORDERED_PAGE_MISMATCH")
                if not page: break
                page_count+=1;all_count+=len(page)
                need(all_count<=MAX_ROWS,"LOCAL_SCOPE_ROW_BOUND")
                days.update(row[2] for row in page)
                next_cursor=(page[-1][2],page[-1][0])
                need(cursor==("",0) or next_cursor<cursor,"P3_CURSOR_NOT_DESCENDING")
                cursor=next_cursor
        day0=dt.date.fromisoformat(start)
        output[label]={"start":start,"end":end,"hubs":len(hubs),
            "exact_ordered_rows":all_count,"nonempty_pages":page_count,
            "day_counts":{(day0+dt.timedelta(days=d)).isoformat():days[(day0+dt.timedelta(days=d)).isoformat()]
                          for d in range(7)},
            "local_aggregate_measurements":{k:{"sample_count":len(v),
                "total_ms":round(sum(x["local_ms"] for x in v),3),
                "vm_steps_floor_100_total":sum(x["sqlite_vm_steps_floor_100"] for x in v)}
                for k,v in measurements.items()}}
    return output

def compare_audit(source,clone,query,index_name,deadline):
    keys=source.execute("SELECT record_id,MAX(timestamp) FROM audit_log WHERE action='SYNC_MS_ROUTES' AND record_id IS NOT NULL GROUP BY record_id ORDER BY record_id LIMIT ?",(MAX_AUDIT_KEYS+1,)).fetchall()
    need(len(keys)<=MAX_AUDIT_KEYS,"AUDIT_KEY_BOUND")
    timings=[]
    for pos,(key,value) in enumerate(keys):
        need(time.monotonic()<=deadline,"LOCAL_TIME_BOUND")
        if pos<3:
            old,m=measured(source,lambda:source.execute(query,(key,)).fetchone(),deadline)
            new,n=measured(clone,lambda:clone.execute(query,(key,)).fetchone(),deadline)
            need(typed_equal(old,new) and typed_equal(old,(value,)),"AUDIT_POINT_MISMATCH")
            plan=clone.execute("EXPLAIN QUERY PLAN "+query,(key,)).fetchall()
            need(any(index_name in r[3] for r in plan),"AUDIT_INDEX_NOT_SELECTED")
            timings.append({"legacy":m,"indexed":n})
        else:
            need(typed_equal(clone.execute(query,(key,)).fetchone(),(value,)),"AUDIT_POINT_MISMATCH")
    need(source.execute(query,(None,)).fetchone()==clone.execute(query,(None,)).fetchone()==(None,),
         "AUDIT_NULL_MISMATCH")
    return {"actual_nonnull_keys_checked":len(keys),"null_key_parity":True,
            "local_point_samples":timings}

def space(db):
    page=db.execute("PRAGMA page_size").fetchone()[0]
    return {"page_size":page,"logical_database_bytes":page*db.execute("PRAGMA page_count").fetchone()[0],
            "freelist_bytes":page*db.execute("PRAGMA freelist_count").fetchone()[0]}

def run(snapshot,receipt,authority,out,*,authority_pin,receipt_pin,max_seconds):
    n=module("normalize");pre=module("preflight");p3=module("p3")
    try:
        for p in (snapshot,receipt,authority):
            n.regular(p);n.private_dir(p.parent)
            need(p.stat().st_uid==os.getuid() and p.stat().st_nlink==1,"PRIVATE_INPUT_NOT_OWNED_UNIQUE")
        n.private_dir(out);need(not any(out.iterdir()),"EMPTY_PRIVATE_OUTPUT_REQUIRED")
        need(type(max_seconds) is int and 30<=max_seconds<=7200,"LOCAL_TIME_LIMIT")
        need(bool(n.HEX.fullmatch(authority_pin or "")) and bool(n.HEX.fullmatch(receipt_pin or "")),
             "INDEPENDENT_PINS_REQUIRED")
        need(receipt.stat().st_size<=65536 and 0<authority.stat().st_size<=8*MIB,"METADATA_SIZE_BOUND")
        need(n.digest(authority)==authority_pin and n.digest(receipt)==receipt_pin,"INDEPENDENT_PIN_MISMATCH")
        r=json.loads(receipt.read_text())
        need(isinstance(r,dict) and r.get("scope")==n.CURRENT and
             (r.get("source_organization"),r.get("source_database"))==n.DEV_IDENTITY
             and r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1"
             and bool(n.HEX.fullmatch(r.get("source_receipt_sha256","")))
             and n.bound_string(r.get("generation"))
             and r.get("input_unchanged") is True and r.get("integrity_check")=="ok",
             "MS044_NORMALIZED_RECEIPT_REQUIRED")
        size=snapshot.stat().st_size
        need(0<size<=4*1024**3 and shutil.disk_usage(out).free>=4*size+576*MIB,
             "PRIVATE_REHEARSAL_SPACE_BOUND")
        need(not any(n.exists(Path(str(snapshot)+s)) for s in n.SIDES),"UNRESOLVED_SIDECAR")
        need(len({snapshot.resolve(),receipt.resolve(),authority.resolve()})==3,"INPUT_ALIAS")
        # Run exact prior real-copy gate again against this same local snapshot.
        # It does not authenticate authority. No source DDL/credential operation.
        previous=os.environ.get("SQLITE_TMPDIR")
        os.environ["SQLITE_TMPDIR"]=str(out.resolve())
        try:
            check=pre.normalized(snapshot,receipt,authority)
            orig_sha=check["sha256"]
            need(check["exact_latest_pointer_parity"],"PREFLIGHT_NOT_QUALIFIED")
            deadline=time.monotonic()+max_seconds
            clone=out/"qualification.sqlite"
            shutil.copyfile(snapshot,clone);os.chmod(clone,0o600)
            need(n.digest(clone)==orig_sha,"CLONE_SHA_MISMATCH")
            source=readonly(snapshot,deadline)
            c=sqlite3.connect(str(clone.resolve()),timeout=1)
            try:
                enforce_deadline(c,deadline)
                need(c.execute("PRAGMA journal_mode=DELETE").fetchone()==("delete",),"CLONE_JOURNAL_MODE")
                original=schema_objects(source)
                need(not any(x[1].startswith(p3.PREFIX+"_") for x in original),"P3_ALREADY_PRESENT")
                _,raw=pinned_bytes("audit");audit=json.loads(raw)
                index="idx_audit_sync_ms_routes_record_timestamp"
                need(not any(x[1]==index for x in original),"AUDIT_ALREADY_PRESENT")
                need(p3.source("worker/src/index.js","cff377eb07d7465ec3674118f62dd4bf60bd799c").count(audit["query"])==1,
                     "AUDIT_QUERY_SOURCE_DRIFT")
                validate_contract(source,p3)
                baseline=space(c)
                guard_candidate(c,clone,p3.PREFIX,index,deadline)
                count=candidate_build(c,p3)
                after_p3=space(c)
                ranges=compare_p3(source,c,p3,r["captured_at_utc"],deadline)
                c.execute(audit["candidate_ddl_review_only"]);c.commit()
                after_audit=space(c)
                audit_results=compare_audit(source,c,audit["query"],index,deadline)
                added=schema_objects(c)-original
                need(all(x[1].startswith(p3.PREFIX+"_") or x[1].startswith("sqlite_autoindex_"+p3.PREFIX+"_") or x[1]==index for x in added),
                     "UNEXPECTED_CANDIDATE_SCHEMA_OBJECT")
                parity=original_parity(source,c,original,deadline)
                need(c.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"CLONE_INTEGRITY_FAILED")
            finally:
                c.close();source.close()
            need(not any(n.exists(Path(str(snapshot)+s)) for s in n.SIDES),"SOURCE_SIDECAR_CREATED")
            need(n.digest(snapshot)==orig_sha and n.digest(receipt)==receipt_pin and n.digest(authority)==authority_pin,
                 "INPUT_CHANGED")
            return {"status":"PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS",
                    "scope":"NORMALIZED_SNAPSHOT_LOCAL_ONLY","projection_rows":count,
                    "windows":ranges,"audit":audit_results,"parity":parity,
                    "space":{"baseline":baseline,"after_p3":after_p3,"after_audit":after_audit,
                             "p3_net_file_growth_bytes":after_p3["logical_database_bytes"]-baseline["logical_database_bytes"],
                             "audit_net_file_growth_bytes":after_audit["logical_database_bytes"]-after_p3["logical_database_bytes"]},
                    "input_unchanged":True,"provider_provenance_verified":False,
                    "full_report_and_link_closure_verified":False,"actual_provider_cost_or_latency_verified":False,
                    "actual_write_overhead_verified":False,"activation_authorized":False,
                    "provider_calls":0,"source_writes":0}
        finally:
            if previous is None: os.environ.pop("SQLITE_TMPDIR",None)
            else: os.environ["SQLITE_TMPDIR"]=previous
    except (n.Blocked,pre.IntakeBlocked) as exc:
        raise Blocked(str(exc)) from None

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("snapshot","normalized-receipt","authority-manifest","out-dir"):
        ap.add_argument("--"+name,type=Path,required=True)
    ap.add_argument("--expected-authority-sha256",required=True)
    ap.add_argument("--expected-normalized-receipt-sha256",required=True)
    ap.add_argument("--max-seconds",type=int,default=1800)
    a=ap.parse_args()
    try:
        result=run(a.snapshot,a.normalized_receipt,a.authority_manifest,a.out_dir,
                   authority_pin=a.expected_authority_sha256,receipt_pin=a.expected_normalized_receipt_sha256,
                   max_seconds=a.max_seconds)
    except (Blocked,ValueError,OSError,sqlite3.Error,KeyError,TypeError) as exc:
        result={"status":"BLOCKED","reason":str(exc) if isinstance(exc,Blocked) else "LOCAL_IO_SCHEMA_OR_SQLITE_FAILURE",
                "source_writes":0,"provider_calls":0,"activation_authorized":False}
        print(json.dumps(result));return 2
    print(json.dumps(result,sort_keys=True));return 0

if __name__=="__main__":
    raise SystemExit(main())
