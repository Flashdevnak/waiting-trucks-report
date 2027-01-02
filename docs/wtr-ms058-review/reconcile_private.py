#!/usr/bin/env python3
"""Private historical archive vs independently admitted current Turso copy.
Read both originals only. Aggregate overlap and same-HUB Proof candidates;
no row union, conflict choice, live writes, provider calls or release.
"""
import argparse, collections, contextlib, datetime, hashlib, json, os, re
from pathlib import Path
import shutil, sqlite3, sys, time, types

DOCS=Path(__file__).resolve().parents[1]
PINS={
 "archive":("wtr-ms057-review/restore_archive.py","1f208bb9ea54e158d8079dc9b66f00ea680f7bf7d2098755ea863faa4d57a2fe"),
 "contract":("wtr-ms057-review/archive-contract.json","6b35fc955c21154b3d11aa03015c9c32ce92f66d643fbf97a10104c56c6dc2c2"),
 "batch":("wtr-ms051-review/private_batch.py","d79cb78aad573fe518bea6e38b21bdc1d8c79da5a1f02b209323d9621f61f0e9"),
 "pre":("wtr-ms033-review/preflight_normalized_copy.py","3c9d2ea52e452d3649ef9c12762927562c8a850ec44940c14719f6dd9e142fdd"),
}
RESERVE=576*1024**2
PRIOR={"archived_route_proof_keys":33221,"archived_group_proof_keys":12796,
       "archived_route_proof_keys_match_archive":12712,"archived_route_proof_keys_no_archive_group":20509,
       "archived_route_proof_keys_other_hub_archive_only":69}
class Blocked(ValueError):pass
def need(ok,code):
    if not ok:raise Blocked(code)
def pinned(key):
    rel,expected=PINS[key];p=DOCS/rel;raw=p.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==expected,"PINNED_INPUT_DRIFT")
    return p,raw
def module(key):
    p,raw=pinned(key);m=types.ModuleType("wtr_ms058_"+key);m.__file__=str(p)
    exec(compile(raw,str(p),"exec"),m.__dict__);return m
def q(s):
    need(isinstance(s,str) and re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*",s),"COLUMN")
    return '"'+s+'"'
def exact(a,b):
    return a is not None and b is not None and a==b and tuple(map(type,a))==tuple(map(type,b))
def proof_id(v):
    if v is None or v=="":return None
    need(type(v) is str,"UNSUPPORTED_PROOF_VALUE")
    p=re.sub(r"\s+","",v)
    if not p:return None
    need(len(p)<=512 and all(33<=ord(x)<=126 for x in p),"UNSUPPORTED_PROOF_VALUE")
    return p.upper()
def need_text(v):
    need(type(v) is str and bool(v),"IDENTITY")
    return v
def day(v):
    need_text(v)
    need(datetime.date.fromisoformat(v).isoformat()==v,"DAY")
    return v
def object_json(x):
    v=json.loads(x);need(isinstance(v,dict),"PAYLOAD");return v

class Census:
    """Only scoped Proof keys and group identity in private disk-backed ledger."""
    def __init__(self,db):
        self.db=db
        db.executescript("""
          CREATE TABLE route(side INTEGER NOT NULL,h TEXT NOT NULL,p TEXT NOT NULL,
             PRIMARY KEY(side,h,p)) WITHOUT ROWID;
          CREATE TABLE grp(side INTEGER NOT NULL,h TEXT NOT NULL,p TEXT NOT NULL,d TEXT NOT NULL,l TEXT NOT NULL,
             PRIMARY KEY(side,h,p,d,l)) WITHOUT ROWID;
        """)
    def route(self,side,h,p):
        need_text(h);p=proof_id(p)
        if p:self.db.execute("INSERT OR IGNORE INTO route VALUES(?,?,?)",(side,h,p))
    def group(self,side,h,d,l,p):
        need_text(h);day(d);need_text(l);p=proof_id(p)
        if p:self.db.execute("INSERT OR IGNORE INTO grp VALUES(?,?,?,?,?)",(side,h,p,d,l))
    def observe(self,side,t,v):
        if t=="ms_route_history":
            p=object_json(v["payload_json"]);need_text(v["route_id"])
            self.route(side,v["hub"],p.get("proofId"))
        elif t in ("ms_routes","ms_route_cancellations"):
            self.route(side,v["hub"],v["proof_id"])
        elif t=="ms_proof_events":
            p=object_json(v["snapshot_json"])
            self.group(side,v["hub"],v["business_day"],v["line_id"],v["proof_id"])
            self.group(side,v["hub"],v["business_day"],v["line_id"],p.get("proofId"))
        elif t=="ms_proof_print_log":
            self.group(side,v["hub"],v["business_day"],v["line_id"],v["proof_id"])
        elif t=="ms_proof_snapshots":
            p=json.loads(v["rows_json"]);need(isinstance(p,list) and type(v["total_count"]) is int and len(p)==v["total_count"],"SNAPSHOT_COUNT")
            for row in p:
                need(isinstance(row,dict),"SNAPSHOT_ROW")
                self.group(side,v["hub"],v["business_day"],row.get("lineId"),row.get("proofId"))
    def result(self):
        db=self.db
        db.executescript("""
          CREATE INDEX grp_other_hub ON grp(side,p,h);
          CREATE TEMP VIEW archive_missing AS SELECT h,p FROM route r WHERE side=0
            AND NOT EXISTS(SELECT 1 FROM grp g WHERE side=0 AND g.h=r.h AND g.p=r.p);
          CREATE TEMP VIEW current_missing AS SELECT h,p FROM route r WHERE side=1
            AND NOT EXISTS(SELECT 1 FROM grp g WHERE side=1 AND g.h=r.h AND g.p=r.p);
        """)
        def scalar(s):return db.execute(s).fetchone()[0]
        n={
          "archived_route_proof_keys":scalar("SELECT count(*) FROM route WHERE side=0"),
          "archived_group_proof_keys":scalar("SELECT count(*) FROM (SELECT DISTINCT h,p FROM grp WHERE side=0)"),
          "archived_route_proof_keys_no_archive_group":scalar("SELECT count(*) FROM archive_missing"),
          "archived_route_proof_keys_other_hub_archive_only":scalar("SELECT count(*) FROM archive_missing m WHERE EXISTS(SELECT 1 FROM grp g WHERE side=0 AND g.p=m.p AND g.h<>m.h)"),
          "archive_missing_matched_current_same_hub":scalar("SELECT count(*) FROM archive_missing m WHERE EXISTS(SELECT 1 FROM grp g WHERE side=1 AND g.h=m.h AND g.p=m.p)"),
          "archive_missing_current_multiple_groups":scalar("SELECT count(*) FROM archive_missing m WHERE (SELECT count(*) FROM grp g WHERE side=1 AND g.h=m.h AND g.p=m.p)>1"),
          "archive_missing_unresolved_both":scalar("SELECT count(*) FROM archive_missing m WHERE NOT EXISTS(SELECT 1 FROM grp g WHERE side=1 AND g.h=m.h AND g.p=m.p)"),
          "archive_missing_unresolved_current_other_hub_only":scalar("SELECT count(*) FROM archive_missing m WHERE NOT EXISTS(SELECT 1 FROM grp g WHERE side=1 AND g.h=m.h AND g.p=m.p) AND EXISTS(SELECT 1 FROM grp g WHERE side=1 AND g.p=m.p AND g.h<>m.h)"),
          "current_route_proof_keys":scalar("SELECT count(*) FROM route WHERE side=1"),
          "current_no_current_group":scalar("SELECT count(*) FROM current_missing"),
          "current_missing_matched_archive_same_hub":scalar("SELECT count(*) FROM current_missing m WHERE EXISTS(SELECT 1 FROM grp g WHERE side=0 AND g.h=m.h AND g.p=m.p)"),
          "current_missing_unresolved_both":scalar("SELECT count(*) FROM current_missing m WHERE NOT EXISTS(SELECT 1 FROM grp g WHERE side=0 AND g.h=m.h AND g.p=m.p)"),
        }
        n["archived_route_proof_keys_match_archive"]=n["archived_route_proof_keys"]-n["archived_route_proof_keys_no_archive_group"]
        need(n["archive_missing_matched_current_same_hub"]+n["archive_missing_unresolved_both"]==n["archived_route_proof_keys_no_archive_group"] and n["current_missing_matched_archive_same_hub"]+n["current_missing_unresolved_both"]==n["current_no_current_group"],"LINK_PARTITION")
        return n

def table_contract(db,t,v):
    meta=db.execute("PRAGMA table_xinfo("+q(t)+")").fetchall()
    cols=[a[1] for a in meta]
    pk=[a[1] for a in sorted((a for a in meta if a[5]),key=lambda a:a[5])]
    need(cols==v["columns"][1:] and pk==v["pk"] and all(a[6]==0 for a in meta),"SOURCE_COLUMN_OR_PK_DRIFT")
def row_class(db,t,v,row):
    cols=v["columns"];pk=v["pk"];pks=tuple(row[cols.index(k)] for k in pk)
    need(all(type(x) is str for x in pks),"ARCHIVE_PK_TYPE")
    select="SELECT rowid,"+",".join(map(q,cols[1:]))+" FROM "+q(t)
    hits=db.execute(select+" WHERE "+" AND ".join(q(k)+" COLLATE BINARY=?" for k in pk)+" LIMIT 2",pks).fetchall()
    need(len(hits)<=1,"CURRENT_DUPLICATE_PK")
    if hits:
        hit=hits[0]
        need(exact(tuple(hit[cols.index(k)] for k in pk),pks),"CURRENT_PK_COERCION")
        if exact(hit,row):return "identical"
        if hit[0]==row[0]:return "same_rowid_different_values"
        if exact(hit[1:],row[1:]):return "relocated_same_values"
        return "relocated_different_values"
    occupant=db.execute("SELECT rowid FROM "+q(t)+" WHERE rowid=?",(row[0],)).fetchone()
    return "archive_only_rowid_collision" if occupant else "archive_only_free_rowid"
def read_current(c,db,check):
    # Include current route and cancellations as MS047 links; no non-proof
    # data or excluded credentials/control tables read by this scan.
    plan={
      "ms_route_history":["hub","route_id","payload_json"],
      "ms_routes":["hub","proof_id"],
      "ms_route_cancellations":["hub","proof_id"],
      "ms_proof_events":["hub","business_day","line_id","proof_id","snapshot_json"],
      "ms_proof_print_log":["hub","business_day","line_id","proof_id"],
      "ms_proof_snapshots":["hub","business_day","total_count","rows_json"],
    }
    for t,cols in plan.items():
        for i,row in enumerate(db.execute("SELECT "+",".join(map(q,cols))+" FROM "+q(t)),1):
            c.observe(1,t,dict(zip(cols,row)))
            if i%4096==0:check()
        c.db.commit();check()

def run(a):
    arc=module("archive");b=module("batch");pre=module("pre");_,raw=pinned("contract");contract=arc.parse(raw)
    for p in (a.snapshot,a.receipt,a.authority):b.private_file(p)
    root=arc.private_dir(a.archive_dir);out=arc.private_dir(a.out)
    need(not any(out.iterdir()),"EMPTY_OUTPUT")
    need(not out.is_relative_to(root) and not root.is_relative_to(out),"OUTPUT_ARCHIVE_OVERLAP")
    need(len({x.resolve() for x in (a.snapshot,a.receipt,a.authority)})==3,"INPUT_ALIAS")
    need(all(b.pin(x) for x in (a.expected_authority,a.expected_receipt,a.expected_source_receipt)),"INDEPENDENT_PINS_REQUIRED")
    need(0<a.receipt.stat().st_size<=65536 and 0<a.authority.stat().st_size<=8*1024**2,"METADATA_SIZE")
    r=b.load_json(a.receipt.read_text())
    need(isinstance(r,dict) and r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1" and
         r.get("scope")=="CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT" and
         (r.get("source_organization"),r.get("source_database"))==("flashdevnak","waiting-trucks-dev-turso-20260902192750") and
         r.get("source_receipt_sha256")==a.expected_source_receipt and r.get("authority_manifest_sha256")==a.expected_authority and
         r.get("integrity_check")=="ok" and r.get("input_unchanged") is True and b.pin(r.get("normalized_sha256")) and
         isinstance(r.get("generation"),str) and 0<len(r["generation"])<=200,"RECEIPT_BINDING")
    size=a.snapshot.stat().st_size
    need(0<size<=4*1024**3 and type(r.get("size_bytes")) is int and r["size_bytes"]==size,"IMAGE_SIZE")
    expected={"image":r["normalized_sha256"],"receipt":a.expected_receipt,"authority":a.expected_authority}
    b.unchanged(a.snapshot,a.receipt,a.authority,expected)
    need(shutil.disk_usage(out).free>=max(2*size,RESERVE)+RESERVE,"DISK_PREFLIGHT")
    parts=arc.manifest(root,contract)
    need(pre.normalized(a.snapshot,a.receipt,a.authority)["exact_latest_pointer_parity"] is True,"MS033_PREFLIGHT")
    deadline=time.monotonic()+7200
    def check():
        need(time.monotonic()<deadline and shutil.disk_usage(out).free>=RESERVE,"LOCAL_TIME_OR_DISK_BOUND")
    def progress():
        try:check();return 0
        except Blocked:return 1
    path=out/"private-link-ledger.partial.sqlite";arc.init_file(path)
    with contextlib.closing(sqlite3.connect(path)) as ledger,contextlib.closing(arc.connect_ro(a.snapshot.resolve())) as src:
        for db in (ledger,src):
            db.set_progress_handler(progress,100000);db.execute("PRAGMA cache_size=-24576")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,16*1024**2)
        src.execute("PRAGMA query_only=ON")
        census=Census(ledger);overlap={}
        for t,v in contract["tables"].items():
            table_contract(src,t,v);overlap[t]=collections.Counter()
            overlap[t]["current_rows"]=src.execute("SELECT count(*) FROM "+q(t)).fetchone()[0]
        for p in parts:
            t=p["key"].split("/")[1];v=contract["tables"][t];cum=overlap[t]
            for i,row in enumerate(arc.iter_part(root,p,v),1):
                cum[row_class(src,t,v,row)]+=1
                census.observe(0,t,dict(zip(v["columns"],row)))
                if i%4096==0:check()
            ledger.commit();check()
        for t,v in contract["tables"].items():
            n=overlap[t];archived=sum(count for k,count in n.items() if k!="current_rows")
            need(archived==v["archived"],"ARCHIVE_PARTITION")
            matched=sum(n[k] for k in ("identical","same_rowid_different_values","relocated_same_values","relocated_different_values"))
            need(matched<=n["current_rows"],"CURRENT_PARTITION")
            n["archived_rows"]=archived;n["matched_primary_keys"]=matched;n["current_only_keys"]=n["current_rows"]-matched
        read_current(census,src,check)
        links=census.result()
        need(all(links[k]==v for k,v in PRIOR.items()),"MS058_ACTUAL_CENSUS_PARITY")
        need(ledger.execute("PRAGMA integrity_check").fetchone()==("ok",),"LEDGER_INTEGRITY")
    b.unchanged(a.snapshot,a.receipt,a.authority,expected)
    arc.manifest(root,contract)
    path.rename(out/"private-link-ledger.sqlite")
    return {"status":"LOCAL_SOURCE_ARCHIVE_RECONCILIATION_COMPLETE","table_overlap":overlap,"link_candidates":links,
      "input_unchanged":True,"source_writes":0,"provider_calls":0,"archive_restored_by_this_tool":False,
      "actual_provider_provenance_verified_by_tool":False,"full_link_closure_verified":False,
      "merged_database_created":False,"provider_restore_verified":False,"migration_authorized":False,"production_release":"HOLD"}
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("snapshot","receipt","authority","archive-dir","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("expected-authority","expected-receipt","expected-source-receipt"):p.add_argument("--"+k,required=True)
    try:
        r=run(p.parse_args())
    except Blocked as e:r={"status":"BLOCKED_LOCAL_RECONCILIATION","reason":str(e),"migration_authorized":False}
    except (Exception,):r={"status":"BLOCKED_LOCAL_RECONCILIATION","reason":"INPUT_OR_SQLITE_ERROR","migration_authorized":False}
    print(json.dumps(r,sort_keys=True))
    return 0 if r["status"]=="LOCAL_SOURCE_ARCHIVE_RECONCILIATION_COMPLETE" else 2
if __name__=="__main__":raise SystemExit(main())
