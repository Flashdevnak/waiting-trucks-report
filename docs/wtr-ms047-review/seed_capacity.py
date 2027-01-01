#!/usr/bin/env python3
"""MS047 private offline seed/capacity rehearsal. No cloud/client/network calls.
No migration, release, deletion, coverage authorization or billing claim.
"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import time
import types

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent
MIB = 1024**2
MAX_IMAGE = 4 * 1024**3
RESERVE = 576*MIB
PINS = {
    "r": ("wtr-ms035-038-review/rehearsal.py","d170afa8267357eae959d63af73354a39e89d4b9594c63b37d471b6b35304294"),
    "n": ("wtr-ms034-review/normalize_export.py","b99f8d05cb85001e1c198b8666258c9b35c5d69a71160f7d8ac142c9da974290"),
    "p": ("wtr-ms033-review/preflight_normalized_copy.py","3c9d2ea52e452d3649ef9c12762927562c8a850ec44940c14719f6dd9e142fdd"),
}
class Blocked(ValueError): pass
def need(ok, code):
    if not ok: raise Blocked(code)
def pinned(name):
    path, sha = PINS[name]
    p = DOCS/path
    b = p.read_bytes()
    need(hashlib.sha256(b).hexdigest()==sha,"PINNED_TOOL_CHANGED")
    if name == "r":
        need(hashlib.sha256((p.parent/"schema-contract.json").read_bytes()).hexdigest()
             =="6b46854ea5056fb89f1abc117d3e639f1f1c6f278482eb4df6c2532e381cb11a","PINNED_CONTRACT_CHANGED")
    module = types.ModuleType("wtr_ms047_"+name)
    module.__file__ = str(p)
    sys.modules[module.__name__] = module
    exec(compile(b,str(p),"exec"),module.__dict__)
    return module

def disk_required(size):
    need(type(size) is int and 0<size<=MAX_IMAGE,"IMAGE_SIZE_BOUND")
    return 5*size+RESERVE

class Guard:
    def __init__(self,out,seconds=3600):
        self.out=out
        self.deadline=time.monotonic()+seconds
        self.ticks=0
    def check(self):
        need(time.monotonic()<self.deadline,"LOCAL_TIME_BOUND")
        need(shutil.disk_usage(self.out).free>=RESERVE,"LOCAL_DISK_RESERVE")
    def tick(self):
        self.ticks+=1
        if self.ticks%1000==0:self.check()
    def progress(self):
        # Abort SQLite rather than let an unexpectedly large closure/sort
        # consume the executor indefinitely. IO errors are handled fail-closed.
        try:self.check()
        except Blocked:return 1
        return 0
    def attach(self,c):
        c.set_progress_handler(self.progress,100000)
        c.execute("PRAGMA temp_store=FILE")
        c.execute("PRAGMA cache_size=-24576")
        c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,16*MIB)

def stream(c,t,r):
    for raw in c.execute("SELECT rowid AS _rid,* FROM "+r.q(t)+" ORDER BY rowid"):
        yield dict(raw)

class Ledger:
    """Disk-backed identity/edge graph. No business JSON or full source rows."""
    def __init__(self,c,r,dates,guard):
        self.c,self.r,self.dates,self.guard=c,r,dates,guard
        c.executescript("""
        CREATE TABLE node(n INTEGER PRIMARY KEY,k TEXT NOT NULL,h TEXT NOT NULL,
          a TEXT NOT NULL,b TEXT NOT NULL,root INTEGER NOT NULL DEFAULT 0,
          UNIQUE(k,h,a,b));
        CREATE TABLE edge(a INTEGER NOT NULL,b INTEGER NOT NULL,PRIMARY KEY(a,b)) WITHOUT ROWID;
        CREATE TABLE registry(n INTEGER PRIMARY KEY);
        CREATE TABLE direct(t TEXT NOT NULL,rid INTEGER NOT NULL,PRIMARY KEY(t,rid)) WITHOUT ROWID;
        CREATE TABLE chosen(n INTEGER PRIMARY KEY);
        CREATE TABLE snapshots(h TEXT NOT NULL,d TEXT NOT NULL,PRIMARY KEY(h,d)) WITHOUT ROWID;
        """)
    def node(self,k,key,root=False):
        h,a,*b=key
        val=(k,h,a,b[0] if b else "")
        self.c.execute("INSERT OR IGNORE INTO node(k,h,a,b) VALUES(?,?,?,?)",val)
        nid=self.c.execute("SELECT n FROM node WHERE k=? AND h=? AND a=? AND b=?",val).fetchone()[0]
        if root:self.c.execute("UPDATE node SET root=1 WHERE n=? AND root=0",(nid,))
        return nid
    def link(self,n,p):
        if p:
            m=self.node("proof",p)
            self.c.executemany("INSERT OR IGNORE INTO edge VALUES(?,?)",((n,m),(m,n)))
    def direct(self,t,row):
        self.c.execute("INSERT INTO direct VALUES(?,?)",(t,row["_rid"]))
    def group(self,h,d,l):
        self.r.day(d)
        self.r.need(isinstance(h,str) and bool(h) and isinstance(l,str) and bool(l),"PROOF_LINE_IDENTITY")
        return h,d,l
    def scan(self,src):
        r,c,D=self.r,self.c,self.dates
        for t in (r.REGISTRY,)+r.BUSINESS:
            for row in stream(src,t,r):
                self.guard.tick()
                if t==r.REGISTRY:
                    nid=self.node("route",r.route_key(row,"route_id"))
                    try:c.execute("INSERT INTO registry VALUES(?)",(nid,))
                    except sqlite3.IntegrityError:raise Blocked("DUPLICATE_REGISTRY") from None
                elif t in ("ms_routes","ms_route_history","ms_route_cancellations"):
                    k=r.route_key(row,"id" if t=="ms_routes" else "route_id")
                    if t=="ms_routes":
                        p=r.current_payload(row)
                        root=bool(r.route_dates(p)&D) or r.current_unresolved(row)
                        proof=p["proofId"]
                    elif t=="ms_route_history":
                        p=r.json_object(row["payload_json"])
                        r.need(p.get("id",k[1]) in (None,"",k[1]) and p.get("hub",k[0]) in (None,"",k[0]),"HISTORY_IDENTITY_MISMATCH")
                        observed=r.timestamp(row["snapshot_at"])
                        r.need(observed is not None and observed.isoformat(timespec="milliseconds").replace("+00:00","Z")==row["snapshot_at"],"SNAPSHOT_TIMESTAMP_NOT_CANONICAL")
                        root=bool(r.route_dates(p)&D);proof=p.get("proofId")
                    else:
                        root=r.timestamp_day(row["cancelled_at"]) in D;proof=row["proof_id"]
                    self.link(self.node("route",k,root),r.proof_key(k[0],proof))
                    if root:self.direct(t,row)
                elif t in ("active_trucks","truck_history"):
                    if t=="active_trucks":
                        r.timestamp(row["arrival_at"]);root=True
                    else:root=bool({r.timestamp_day(row["arrival_at"]),r.timestamp_day(row["action_at"])}&D)
                    # The original only validates the identity of a root truck;
                    # selection validates all remaining truck rows on pass 2.
                    if root:
                        self.node("truck",r.route_key(row),True);self.direct(t,row)
                elif t=="ms_proof_snapshots":
                    h,d=row["hub"],row["business_day"];root=r.day(d) in D
                    try:payload=json.loads(row["rows_json"])
                    except (ValueError,TypeError):raise Blocked("INVALID_PROOF_SNAPSHOT") from None
                    r.need(isinstance(payload,list),"INVALID_PROOF_SNAPSHOT")
                    for p in payload:
                        self.guard.tick()
                        r.need(isinstance(p,dict),"INVALID_PROOF_SNAPSHOT_ROW")
                        g=self.group(h,d,p.get("lineId"))
                        self.link(self.node("group",g,root),r.proof_key(h,p.get("proofId")))
                    if root:
                        c.execute("INSERT OR IGNORE INTO snapshots VALUES(?,?)",(h,d));self.direct(t,row)
                else:
                    g=self.group(row["hub"],row["business_day"],row["line_id"])
                    root=r.day(g[1]) in D;nid=self.node("group",g,root)
                    self.link(nid,r.proof_key(g[0],row.get("proof_id")))
                    if t=="ms_proof_events":
                        p=r.json_object(row["snapshot_json"])
                        r.need(p.get("lineId",g[2]) in ("",None,g[2]),"PROOF_EVENT_LINE_MISMATCH")
                        self.link(nid,r.proof_key(g[0],p.get("proofId")))
                    if root:self.direct(t,row)
            c.commit()
            self.guard.check()
    def close_graph(self):
        c=self.c
        # Recursive UNION uses deduplication; each node is visited once even
        # through cycles. No Python collection proportional to source rows.
        c.execute("""INSERT INTO chosen
          WITH RECURSIVE reachable(n) AS (SELECT n FROM node WHERE root=1
          UNION SELECT e.b FROM reachable JOIN edge e ON e.a=reachable.n)
          SELECT n FROM reachable""")
        need(not c.execute("""SELECT 1 FROM chosen x JOIN node n USING(n)
          LEFT JOIN registry j USING(n) WHERE n.k='route' AND j.n IS NULL LIMIT 1""").fetchone(),"MISSING_ROUTE_REGISTRY")
        c.execute("""INSERT OR IGNORE INTO snapshots
          SELECT n.h,n.a FROM chosen x JOIN node n USING(n) WHERE n.k='group'""")
        # Distinct HUB reuse reported rather than turned into a cross-HUB edge.
        c.execute("CREATE INDEX node_proof_lookup ON node(k,a,h)")
        counts=c.execute("""SELECT
          (SELECT count(*) FROM chosen x JOIN node n USING(n) WHERE n.k='route'),
          (SELECT count(*) FROM chosen x JOIN node n USING(n) WHERE n.k='group'),
          (SELECT count(*) FROM chosen x JOIN node n USING(n) WHERE n.k='proof' AND
             (SELECT count(*) FROM edge e JOIN node z ON z.n=e.b WHERE e.a=n.n AND z.k='group')>1),
          (SELECT count(*) FROM chosen x JOIN node n USING(n) WHERE n.k='proof' AND
             NOT EXISTS (SELECT 1 FROM edge e JOIN node z ON z.n=e.b WHERE e.a=n.n AND z.k='group') AND
             EXISTS (SELECT 1 FROM edge e JOIN node z ON z.n=e.b WHERE e.a=n.n AND z.k='route')),
          (SELECT count(*) FROM chosen x JOIN node n USING(n) WHERE n.k='proof' AND
             EXISTS(SELECT 1 FROM node z WHERE z.k='proof' AND z.a=n.a AND z.h<>n.h))
          """).fetchone()
        c.commit()
        return dict(zip(("route_keys","proof_groups","proof_ambiguous","proof_unresolved","cross_hub_candidates"),counts))
    def selected(self,t,row):
        r,c=self.r,self.c
        if t=="ms_proof_snapshots":
            return bool(c.execute("SELECT 1 FROM snapshots WHERE h=? AND d=?",(row["hub"],row["business_day"])).fetchone())
        if t in ("ms_routes","ms_route_history","ms_route_cancellations",r.REGISTRY):
            k="route";key=r.route_key(row,"id" if t=="ms_routes" else "route_id")
        elif t in ("active_trucks","truck_history"):
            k="truck";key=r.route_key(row)
        else:k="group";key=(row["hub"],row["business_day"],row["line_id"])
        a,b,*end=key
        return bool(c.execute("""SELECT 1 FROM node n JOIN chosen x USING(n)
          WHERE k=? AND h=? AND a=? AND b=?""",(k,a,b,end[0] if end else "")).fetchone())
    def is_direct(self,t,rid):
        return bool(self.c.execute("SELECT 1 FROM direct WHERE t=? AND rid=?",(t,rid)).fetchone())

def materialize_schema(c,r):
    # New local empty target only, exact pinned DDL, no source DDL.
    for p in sorted(x for x in r.CONTRACT["source_files_sha256"] if x.startswith("worker/migrations/")):
        c.executescript(r.source_text(p))
    for p in ("worker/src/proof-control.js","worker/src/proof-live-v2.js","worker/src/proof-route-meta-v15.js","worker/src/proof-route-meta-v16.js"):
        ddls=re.findall(r'`(CREATE (?:TABLE|INDEX) IF NOT EXISTS .*?)`',r.source_text(p),re.S)
        need(bool(ddls),"RUNTIME_DDL_NOT_FOUND")
        for sql in ddls:c.execute(sql)
    c.commit()
def table_set(c):
    return {x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
def schema_gate(src,tgt,r):
    expect={t for ts in r.CLASS.values() for t in ts}
    need(table_set(src)==table_set(tgt)==expect,"TABLE_INVENTORY_DRIFT")
    for t in r.TRANSFER:
        # Include PK, declared type, NOT NULL, default, hidden/generated. A
        # schema mismatch blocks rather than silently coercing/truncating.
        desc=lambda c: [tuple(a) for a in c.execute("PRAGMA table_xinfo("+r.q(t)+")")]
        need(desc(src)==desc(tgt),"TRANSFER_SCHEMA_DRIFT")
def append_digest(h,encoded):
    h.update(len(encoded).to_bytes(8,"big"));h.update(encoded)

def verify_pointer(tgt):
    x=tgt.execute("""WITH ranked AS
       (SELECT hub,route_id,rowid AS history_rowid,snapshot_at,
       CASE WHEN COALESCE(json_extract(payload_json,'$.attendanceType'),'') LIKE '%ต้นทาง%'
         THEN date(datetime(COALESCE(NULLIF(json_extract(payload_json,'$.estimatedDepartureAt'),''),
              NULLIF(json_extract(payload_json,'$.actualDepartureAt'),''),
              NULLIF(json_extract(payload_json,'$.estimatedArrivalAt'),'')),'+7 hours'))
         ELSE date(datetime(COALESCE(NULLIF(json_extract(payload_json,'$.estimatedArrivalAt'),''),
              NULLIF(json_extract(payload_json,'$.actualArrivalAt'),''),
              NULLIF(json_extract(payload_json,'$.estimatedDepartureAt'),'')),'+7 hours')) END business_day,
       ROW_NUMBER() OVER(PARTITION BY hub,route_id ORDER BY snapshot_at DESC,rowid DESC) n
       FROM ms_route_history WHERE json_valid(payload_json)=1),
       winners AS (SELECT hub,route_id,history_rowid,snapshot_at,business_day FROM ranked WHERE n=1),
       missing AS (SELECT * FROM winners EXCEPT SELECT hub,route_id,history_rowid,snapshot_at,business_day FROM ms_route_latest),
       extra AS (SELECT hub,route_id,history_rowid,snapshot_at,business_day FROM ms_route_latest EXCEPT SELECT * FROM winners)
       SELECT (SELECT count(*) FROM missing)+(SELECT count(*) FROM extra)""").fetchone()[0]
    need(x==0,"LATEST_POINTER_MISMATCH")
    for t,col in (("ms_routes","id"),("ms_route_history","route_id"),("ms_route_cancellations","route_id")):
        need(not tgt.execute(f"SELECT 1 FROM {t} x LEFT JOIN ms_route_registry r ON r.hub=x.hub AND r.route_id=x.{col} WHERE r.route_id IS NULL LIMIT 1").fetchone(),"MISSING_ROUTE_REGISTRY")
    need(tgt.execute("SELECT ready FROM ms_route_latest_meta WHERE id=1").fetchone()[0]==0,"PARTIAL_READY_FORBIDDEN")
    need([tuple(x) for x in tgt.execute("PRAGMA integrity_check")]==[("ok",)],"TARGET_INTEGRITY")
    need(not tgt.execute("PRAGMA foreign_key_check").fetchone(),"TARGET_FOREIGN_KEY")

def build(src,ledger_db,target,r,today,rolling,guard):
    dates=set(r.historical(today))|{r.day(today),r.day(today)+dt.timedelta(days=1)} if rolling else r.window(today)
    r.verify_sources()
    for con in (src,ledger_db,target):
        guard.attach(con);con.row_factory=sqlite3.Row
    need(src.execute("PRAGMA query_only").fetchone()[0]==1,"SOURCE_NOT_QUERY_ONLY")
    need(not table_set(target) and not table_set(ledger_db),"NONEMPTY_LOCAL_DB")
    materialize_schema(target,r)
    schema_gate(src,target,r)
    led=Ledger(ledger_db,r,dates,guard)
    led.scan(src);summary=led.close_graph()
    before=target.total_changes
    counts={}
    private_digests={}
    with target:
        for t in (r.REGISTRY,)+r.BUSINESS:
            cols=r.columns(target,t)
            sql="INSERT INTO "+r.q(t)+"(rowid,"+",".join(map(r.q,cols))+") VALUES("+",".join("?" for _ in range(len(cols)+1))+")"
            hs=hashlib.sha256();hr=hashlib.sha256()
            all_count=selected=retained=deps=selected_bytes=retained_bytes=0
            for row in stream(src,t,r):
                guard.tick();all_count+=1
                raw=r.canonical(r.row_values(row))
                if led.selected(t,row):
                    target.execute(sql,[row["_rid"]]+[row[k] for k in cols])
                    selected+=1;selected_bytes+=len(raw);append_digest(hs,raw)
                    deps+=int(t!=r.REGISTRY and not led.is_direct(t,row["_rid"]))
                else:
                    retained+=1;retained_bytes+=len(raw);append_digest(hr,raw)
            verify=hashlib.sha256();actual=0
            for row in stream(target,t,r):
                guard.tick();actual+=1;append_digest(verify,r.canonical(r.row_values(row)))
            need(selected==actual and hs.digest()==verify.digest(),"TARGET_TYPED_PARITY")
            need(all_count==selected+retained and all_count==src.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0],"PARTITION_COUNT_MISMATCH")
            counts[t]={"source":all_count,"selected":selected,"retained":retained,
                       "dependency":deps,"selected_canonical_bytes":selected_bytes,"retained_canonical_bytes":retained_bytes}
            private_digests[t]={"selected_sha256":hs.hexdigest(),"retained_sha256":hr.hexdigest()}
            guard.check()
        target.execute("INSERT OR IGNORE INTO ms_route_latest_meta(id,ready) VALUES(1,0)")
        for k in ("CONTROL_RETAIN_SOURCE_NEVER_COPY","EPHEMERAL_REBUILD_NOT_COPY"):
            for t in r.CLASS[k]:
                need(target.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0]==0,"CONTROL_OR_EPHEMERAL_COPIED")
        verify_pointer(target)
    summary.update({"root_dates":sorted(x.isoformat() for x in dates),"mode":"ROLLING_MODEL" if rolling else "INITIAL_THREE_DATE",
                    "tables":counts,"source_rows":sum(x["source"] for x in counts.values()),
                    "selected_rows":sum(x["selected"] for x in counts.values()),
                    "retained_rows":sum(x["retained"] for x in counts.values()),
                    "local_sqlite_changes":target.total_changes-before,
                    "typed_target_parity":True,"partition_count_parity":True,"latest_pointer_ready":False,
                    "control_ephemeral_copied":0,"target_integrity":"ok",
                    "page_count":target.execute("PRAGMA page_count").fetchone()[0],
                    "page_bytes":target.execute("PRAGMA page_size").fetchone()[0],
                    "freelist_pages":target.execute("PRAGMA freelist_count").fetchone()[0]})
    summary["local_sqlite_image_bytes"]=summary["page_count"]*summary["page_bytes"]
    # The public 500 MB reference is a conservative decimal screening threshold,
    # NOT the actual account plan or a D1 measured import/storage/writes result.
    summary["below_free_single_db_reference_500mb"]=summary["local_sqlite_image_bytes"]<=500_000_000
    return summary,private_digests

def run(snapshot,receipt,authority,out,expected_authority,expected_receipt,expected_source_receipt,rolling=False):
    n,p,r=(pinned(x) for x in ("n","p","r"))
    for path in (snapshot,receipt,authority):
        n.regular(path);n.private_dir(path.parent)
        need(path.stat().st_uid==os.getuid() and path.stat().st_nlink==1,"INPUT_NOT_PRIVATE_OWNED")
    n.private_dir(out)
    need(out.stat().st_uid==os.getuid() and not any(out.iterdir()),"EMPTY_PRIVATE_OUTPUT_REQUIRED")
    # Refuse output in the repository and refuse input from repository too.
    repo=HERE.parents[1]
    for path in (snapshot,receipt,authority,out):
        need(not path.resolve().is_relative_to(repo),"OUTSIDE_REPOSITORY_REQUIRED")
    need(len({x.resolve() for x in (snapshot,receipt,authority)})==3,"INPUT_ALIAS")
    need(0<receipt.stat().st_size<=65536 and 0<authority.stat().st_size<=8*MIB,"METADATA_SIZE_BOUND")
    for val in (expected_authority,expected_receipt,expected_source_receipt):
        need(isinstance(val,str) and n.HEX.fullmatch(val),"INDEPENDENT_PINS_REQUIRED")
    def unchanged():
        need(n.digest(authority)==expected_authority and n.digest(receipt)==expected_receipt,"INDEPENDENT_PIN_MISMATCH")
        need(not any(n.exists(Path(str(snapshot)+s)) for s in n.SIDES),"UNRESOLVED_SIDECAR")
    unchanged()
    rec=json.loads(receipt.read_text())
    need(isinstance(rec,dict) and rec.get("scope")==n.CURRENT and
         (rec.get("source_organization"),rec.get("source_database"))==n.DEV_IDENTITY and
         isinstance(rec.get("generation"),str) and bool(rec["generation"]) and
         rec.get("source_receipt_sha256")==expected_source_receipt and
         rec.get("authority_manifest_sha256")==expected_authority and
         rec.get("integrity_check")=="ok" and rec.get("input_unchanged") is True,
         "NOT_MS044_CURRENT_NORMALIZED_RECEIPT")
    today=r.timestamp(rec.get("captured_at_utc"))
    need(today is not None,"CAPTURE_REQUIRED")
    today=today.astimezone(r.BKK).date().isoformat()
    need(shutil.disk_usage(out).free>=disk_required(snapshot.stat().st_size),"INSUFFICIENT_PRIVATE_SPACE")
    # Keep temp sorts private; exclusive directory, no raw artifacts under Git.
    old_umask=os.umask(0o077)
    previous=os.environ.get("SQLITE_TMPDIR")
    os.environ["SQLITE_TMPDIR"]=str(out.resolve())
    src=ld=tgt=None
    try:
        check=p.normalized(snapshot,receipt,authority)
        need(check["input_unchanged"] and check["exact_latest_pointer_parity"] and check["sha256"]==rec["normalized_sha256"],"PREFLIGHT_CONTRACT_MISMATCH")
        unchanged()
        guard=Guard(out);guard.check()
        src=sqlite3.connect(snapshot.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        src.execute("PRAGMA query_only=ON")
        ld=sqlite3.connect(out/"ledger.sqlite")
        tgt=sqlite3.connect(out/"seed-model.sqlite")
        stats,digests=build(src,ld,tgt,r,today,rolling,guard)
        tgt.close();tgt=None;ld.close();ld=None;src.close();src=None
        model=out/"seed-model.sqlite"
        need(model.stat().st_size==stats["local_sqlite_image_bytes"],"TARGET_SIZE_MISMATCH")
        need(not any(n.exists(Path(str(model)+s)) for s in n.SIDES),"TARGET_SIDECAR")
        model_hash=n.digest(model)
        need(n.digest(snapshot)==check["sha256"],"INPUT_CHANGED")
        unchanged();guard.check()
        # Private evidence only. A result does not become migration authority.
        stats.update({"status":"LOCAL_SEED_CAPACITY_MODEL_PASS","input_unchanged":True,
                      "provider_calls":0,"source_writes":0,"activation_authorized":False,
                      "d1_account_plan_verified":False,"d1_provider_import_verified":False,
                      "historical_coverage_authorized":False,"remote_provenance_verified_by_tool":False})
        (out/"private-evidence.json").write_text(json.dumps({"summary":stats,"typed_digests":digests,
          "private_bindings":{"normalized_sha256":check["sha256"],"normalized_receipt_sha256":expected_receipt,
          "authority_sha256":expected_authority,"source_receipt_sha256":expected_source_receipt,
          "seed_model_sha256":model_hash}},sort_keys=True,indent=2)+"\n")
        # Only coarse metadata returned; never stdout private paths/hashes/IDs.
        return {k:v for k,v in stats.items() if k!="tables"}
    finally:
        for c in (src,ld,tgt):
            if c is not None:c.close()
        os.umask(old_umask)
        if previous is None:os.environ.pop("SQLITE_TMPDIR",None)
        else:os.environ["SQLITE_TMPDIR"]=previous

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for x in ("snapshot","receipt","authority","out"):
        ap.add_argument("--"+x,type=Path,required=True)
    for x in ("expected-authority","expected-receipt","expected-source-receipt"):
        ap.add_argument("--"+x,required=True)
    ap.add_argument("--rolling-model",action="store_true")
    a=ap.parse_args()
    try:
        result=run(a.snapshot,a.receipt,a.authority,a.out,a.expected_authority,a.expected_receipt,a.expected_source_receipt,a.rolling_model)
    except Exception as e:
        # Fixed safe codes only. No arbitrary sqlite diagnostics, file paths,
        # payloads or keys exposed. Failed private output is NOT admissible.
        result={"status":"BLOCKED","reason":str(e) if isinstance(e,Blocked) else "LOCAL_GATE_OR_SQLITE_FAILURE",
                "activation_authorized":False,"source_writes":0,"provider_calls":0}
        print(json.dumps(result,sort_keys=True));return 2
    print(json.dumps(result,sort_keys=True));return 0
if __name__=="__main__":raise SystemExit(main())
