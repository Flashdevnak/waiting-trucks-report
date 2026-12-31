#!/usr/bin/env python3
"""MS035-037 review-only offline synthetic rehearsal. No provider/API/DDL on
live resources. Not an exporter, importer, production adapter or authorization."""
from __future__ import annotations
import base64
import collections
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import re
import sqlite3
from dataclasses import dataclass

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CONTRACT = json.loads((HERE/"schema-contract.json").read_text())
CLASS = CONTRACT["classes"]
BUSINESS = tuple(CLASS["BUSINESS_SEED"])
REGISTRY = "ms_route_registry"
TRANSFER = BUSINESS+(REGISTRY,)
PROOF = tuple(t for t in BUSINESS if t.startswith("ms_proof_"))
PROOF_LINES = tuple(t for t in PROOF if t != "ms_proof_snapshots")
BKK = dt.timezone(dt.timedelta(hours=7))
MAX_FIXTURE_ROWS = 50000  # fixture bounded; not sized for actual Turso
MAX_FIXTURE_BYTES = 64 * 1024**2
class Blocked(ValueError): pass

def need(cond, code):
    if not cond: raise Blocked(code)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def canonical(value):
    return json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False).encode()

def atom(v):
    if v is None: return ["null"]
    if type(v) is int: return ["int",str(v)]
    if type(v) is float: return ["real",v.hex()]
    if type(v) is str: return ["text",v]
    if type(v) is bytes: return ["blob",base64.b64encode(v).decode("ascii")]
    raise Blocked("UNSUPPORTED_SQLITE_VALUE")

def unatom(v):
    need(isinstance(v,list) and len(v) in (1,2), "ARCHIVE_ATOM")
    if v==["null"]: return None
    need(len(v)==2 and isinstance(v[1],str),"ARCHIVE_ATOM")
    kind,value=v
    if kind=="int": out=int(value)
    elif kind=="real": out=float.fromhex(value)
    elif kind=="text": out=value
    elif kind=="blob": out=base64.b64decode(value,validate=True)
    else: raise Blocked("ARCHIVE_ATOM")
    need(atom(out)==v,"ARCHIVE_ATOM_NONCANONICAL")
    return out

def q(s):
    need(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*",s) is not None,"BAD_IDENTIFIER")
    return '"'+s+'"'

def source_text(path):
    p=ROOT/path
    b=p.read_bytes()
    need(sha(b)==CONTRACT["source_files_sha256"][path],"PINNED_SOURCE_MISMATCH")
    return b.decode()

def verify_sources():
    for p in CONTRACT["source_files_sha256"]:source_text(p)
    return len(CONTRACT["source_files_sha256"])

def schema(c):
    """Materialize exact repository migrations + actual runtime CREATE DDL,
    exclusively in our caller-created synthetic local SQLite DB."""
    for p in sorted(x for x in CONTRACT["source_files_sha256"] if x.startswith("worker/migrations/")):
        c.executescript(source_text(p))
    for p in ("worker/src/proof-control.js","worker/src/proof-live-v2.js","worker/src/proof-route-meta-v15.js","worker/src/proof-route-meta-v16.js"):
        ddls=re.findall(r'`(CREATE (?:TABLE|INDEX) IF NOT EXISTS .*?)`',source_text(p),re.S)
        need(bool(ddls),"RUNTIME_DDL_NOT_FOUND")
        for sql in ddls:c.execute(sql)
    c.commit()
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    expected={t for ts in CLASS.values() for t in ts}
    need(tables==expected,"TABLE_INVENTORY_DRIFT")
    return len(tables)-1

def columns(c,t):
    return tuple(row[1] for row in c.execute("PRAGMA table_info("+q(t)+")"))

def rows(c,t):
    return [dict(r) for r in c.execute("SELECT rowid AS _rid,* FROM "+q(t)+" ORDER BY rowid")]

def row_values(r):
    return {k:atom(v) for k,v in r.items()}

def row_hash(r):
    return sha(canonical(row_values(r)))

def table_hash(rs):
    return sha(canonical([row_values(r) for r in sorted(rs,key=lambda r:r["_rid"])]))

def data(c):
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    need(tables=={t for ts in CLASS.values() for t in ts},"TABLE_INVENTORY_DRIFT")
    total=0; nbytes=0; result={}
    for t in TRANSFER:
        rs=[]
        for raw in c.execute("SELECT rowid AS _rid,* FROM "+q(t)+" ORDER BY rowid"):
            r=dict(raw); total+=1;nbytes+=len(canonical(row_values(r)))
            need(total<=MAX_FIXTURE_ROWS and nbytes<=MAX_FIXTURE_BYTES,"FIXTURE_CAPACITY_BOUND")
            rs.append(r)
        result[t]=rs
    return result

def day(v):
    need(isinstance(v,str),"INVALID_DAY")
    try: d=dt.date.fromisoformat(v)
    except ValueError: raise Blocked("INVALID_DAY") from None
    need(d.isoformat()==v,"INVALID_DAY")
    return d

def timestamp(v):
    if v is None or v=="": return None
    need(isinstance(v,str),"INVALID_TIMESTAMP")
    try: value=dt.datetime.fromisoformat(v.replace("Z","+00:00"))
    except ValueError: raise Blocked("INVALID_TIMESTAMP") from None
    need(value.tzinfo is not None,"TIMESTAMP_WITHOUT_ZONE")
    return value.astimezone(dt.timezone.utc)

def timestamp_day(v):
    t=timestamp(v)
    return t.astimezone(BKK).date() if t else None

def window(today):
    d=day(today)
    return {d+dt.timedelta(days=i) for i in (-1,0,1)}

def historical(today):
    d=day(today)
    return [d-dt.timedelta(days=i) for i in range(7,0,-1)]

def route_key(r,field="id"):
    need(isinstance(r["hub"],str) and bool(r["hub"]) and isinstance(r[field],str) and bool(r[field]),"ROUTE_IDENTITY")
    return r["hub"],r[field]

def proof_id(v):
    return re.sub(r"\s+","",str(v or "").strip().upper())

def proof_key(h,v):
    v=proof_id(v)
    return (h,v) if v else None

def json_object(v):
    try: obj=json.loads(v)
    except (ValueError,TypeError): raise Blocked("INVALID_PAYLOAD_JSON") from None
    need(isinstance(obj,dict),"INVALID_PAYLOAD_OBJECT")
    return obj

DATE_FIELDS=("estimatedArrivalAt","actualArrivalAt","estimatedDepartureAt","actualDepartureAt",
             "scheduleTbrArrivalAt","unloadingCompletedAt")
# scheduleKitArrivalAt is retained byte-for-byte but is not admission authority.
# Estimates can seed planned trips; history business day is separate and exact.
CURRENT_FIELDS={"estimatedArrivalAt":"estimated_arrival_at","actualArrivalAt":"actual_arrival_at",
                "estimatedDepartureAt":"estimated_departure_at","actualDepartureAt":"actual_departure_at",
                "scheduleTbrArrivalAt":"schedule_tbr_arrival_at","unloadingCompletedAt":"unloading_completed_at"}

def route_dates(payload):
    return {timestamp_day(payload.get(k)) for k in DATE_FIELDS}-{None}

def current_payload(r):
    return {k:r[v] for k,v in CURRENT_FIELDS.items()} | {
        "proofId":r["proof_id"],"attendanceType":r["attendance_type"],
        "unloadingState":r["unloading_state"]}

def current_unresolved(r):
    a=str(r["attendance_type"] or "").strip().lower()
    if a in ("ต้นทาง","origin"):
        return timestamp(r["actual_departure_at"]) is None
    if a in ("ปลายทาง","destination","จุดดรอป","drop","drop point"):
        return (r["unloading_state"]!=2 or timestamp(r["actual_arrival_at"]) is None
                or timestamp(r["schedule_tbr_arrival_at"]) is None)
    return True  # unknown is not terminal authority

@dataclass
class Plan:
    selected: dict
    retained: dict
    routes: set
    proof_lines: set
    proof_ambiguous: int
    proof_unresolved: int
    cross_hub_candidates: int
    dependency_rows: dict
    root_dates: set

def plan_seed(c,today,rolling=False):
    """Conservative bounded fixture planner. Never rewrites JSON or treats
    estimates as historical authority. Ambiguity is reported, not guessed."""
    root_dates=(set(historical(today))|{day(today),day(today)+dt.timedelta(days=1)}) if rolling else window(today)
    data_by=data(c)
    root_routes=set(); root_trucks=set(); root_lines=set(); root_snapshots=set()
    route_to_proofs=collections.defaultdict(set); proof_to_routes=collections.defaultdict(set)
    group_to_proofs=collections.defaultdict(set); proof_to_groups=collections.defaultdict(set)
    proof_hubs=collections.defaultdict(set)
    registry=set()
    initial={t:set() for t in TRANSFER}
    def link_route(key,p):
        if p:
            route_to_proofs[key].add(p); proof_to_routes[p].add(key);proof_hubs[p[1]].add(p[0])
    def link_group(g,p):
        if p:
            group_to_proofs[g].add(p);proof_to_groups[p].add(g);proof_hubs[p[1]].add(p[0])
    def line_group(h,d,l):
        day(d);need(isinstance(h,str) and bool(h) and isinstance(l,str) and bool(l),"PROOF_LINE_IDENTITY")
        return h,d,l
    for r in data_by[REGISTRY]:
        key=route_key(r,"route_id")
        need(key not in registry,"DUPLICATE_REGISTRY")
        registry.add(key)
    for r in data_by["ms_routes"]:
        k=route_key(r);p=current_payload(r)
        link_route(k,proof_key(k[0],p["proofId"]))
        if route_dates(p)&root_dates or current_unresolved(r):
            root_routes.add(k);initial["ms_routes"].add(r["_rid"])
    for r in data_by["ms_route_history"]:
        k=route_key(r,"route_id");p=json_object(r["payload_json"])
        need(p.get("id",k[1]) in (None,"",k[1]) and p.get("hub",k[0]) in (None,"",k[0]),
             "HISTORY_IDENTITY_MISMATCH")
        observed=timestamp(r["snapshot_at"])
        need(observed is not None and observed.isoformat(timespec="milliseconds").replace("+00:00","Z")==r["snapshot_at"],
             "SNAPSHOT_TIMESTAMP_NOT_CANONICAL")
        link_route(k,proof_key(k[0],p.get("proofId")))
        if route_dates(p)&root_dates:
            root_routes.add(k);initial["ms_route_history"].add(r["_rid"])
    for r in data_by["ms_route_cancellations"]:
        k=route_key(r,"route_id")
        link_route(k,proof_key(k[0],r["proof_id"]))
        if timestamp_day(r["cancelled_at"]) in root_dates:
            root_routes.add(k);initial["ms_route_cancellations"].add(r["_rid"])
    for r in data_by["active_trucks"]:
        root_trucks.add(route_key(r));initial["active_trucks"].add(r["_rid"])
        timestamp(r["arrival_at"])
    for r in data_by["truck_history"]:
        if {timestamp_day(r["arrival_at"]),timestamp_day(r["action_at"])}&root_dates:
            root_trucks.add(route_key(r));initial["truck_history"].add(r["_rid"])
    for t in PROOF_LINES:
        for r in data_by[t]:
            g=line_group(r["hub"],r["business_day"],r["line_id"])
            link_group(g,proof_key(g[0],r.get("proof_id")))
            if t=="ms_proof_events":
                p=json_object(r["snapshot_json"])
                need(p.get("lineId",g[2]) in ("",None,g[2]),"PROOF_EVENT_LINE_MISMATCH")
                link_group(g,proof_key(g[0],p.get("proofId")))
            if day(g[1]) in root_dates:
                root_lines.add(g);initial[t].add(r["_rid"])
    for r in data_by["ms_proof_snapshots"]:
        h,d=r["hub"],r["business_day"];day(d)
        try: snapshots=json.loads(r["rows_json"])
        except (ValueError,TypeError): raise Blocked("INVALID_PROOF_SNAPSHOT") from None
        need(isinstance(snapshots,list),"INVALID_PROOF_SNAPSHOT")
        for p in snapshots:
            need(isinstance(p,dict),"INVALID_PROOF_SNAPSHOT_ROW")
            g=line_group(h,d,p.get("lineId"))
            link_group(g,proof_key(h,p.get("proofId")))
            if day(d) in root_dates:root_lines.add(g)
        if day(d) in root_dates:
            root_snapshots.add((h,d));initial["ms_proof_snapshots"].add(r["_rid"])
    # Closure through scoped exact normalized Proof identity. Multiple
    # candidate groups retained, not collapsed or declared a verified match.
    routes=set(root_routes); groups=set(root_lines); proofs=set()
    todo=collections.deque([("route",x) for x in routes]+[("group",x) for x in groups])
    while todo:
        t,k=todo.popleft()
        if t=="route": candidates=route_to_proofs[k]
        else: candidates=group_to_proofs[k]
        for p in candidates-proofs:
            proofs.add(p)
            for route in proof_to_routes[p]-routes:
                routes.add(route);todo.append(("route",route))
            for g in proof_to_groups[p]-groups:
                groups.add(g);todo.append(("group",g))
    need(routes<=registry,"MISSING_ROUTE_REGISTRY")
    snapshot_days=root_snapshots|{(h,d) for h,d,_ in groups}
    selected={t:[] for t in TRANSFER}; retained={t:[] for t in TRANSFER}
    for t,rs in data_by.items():
        for r in rs:
            if t in ("ms_route_history","ms_route_cancellations",REGISTRY): take=route_key(r,"route_id") in routes
            elif t=="ms_routes": take=route_key(r) in routes
            elif t in ("truck_history","active_trucks"): take=route_key(r) in root_trucks
            elif t=="ms_proof_snapshots":take=(r["hub"],r["business_day"]) in snapshot_days
            else:take=(r["hub"],r["business_day"],r["line_id"]) in groups
            (selected if take else retained)[t].append(r)
    return Plan(selected,retained,routes,groups,
                sum(len(proof_to_groups[p])>1 for p in proofs),
                sum(not proof_to_groups[p] for p in proofs if proof_to_routes[p]),
                sum(len(proof_hubs[p[1]])>1 for p in proofs),
                {t:sum(r["_rid"] not in initial[t] for r in selected[t]) for t in TRANSFER if t!=REGISTRY},
                root_dates)

def connect(path):
    c=sqlite3.connect(path)
    c.row_factory=sqlite3.Row
    return c

def put_exact(c,t,r):
    need(t in TRANSFER,"UNAUTHORIZED_TABLE")
    cols=columns(c,t)
    need(set(r)=={"_rid",*cols},"ROW_SCHEMA_MISMATCH")
    prior=c.execute("SELECT rowid AS _rid,* FROM "+q(t)+" WHERE rowid=?",(r["_rid"],)).fetchone()
    if prior is not None:
        need(row_hash(dict(prior))==row_hash(r),"ROWID_CONTENT_CONFLICT")
        return False
    try:
        c.execute("INSERT INTO "+q(t)+"(rowid,"+",".join(q(x) for x in cols)+") VALUES("+",".join("?" for _ in range(1+len(cols)))+")",[r["_rid"]]+[r[x] for x in cols])
    except sqlite3.IntegrityError:
        raise Blocked("PRIMARY_OR_UNIQUE_KEY_CONFLICT") from None
    return True

def verify_pointer(c):
    for t,field in (("ms_route_history","route_id"),("ms_route_cancellations","route_id"),("ms_routes","id")):
        missing=c.execute("SELECT 1 FROM "+q(t)+" x LEFT JOIN ms_route_registry r ON r.hub=x.hub AND r.route_id=x."+q(field)+
                          " WHERE r.route_id IS NULL LIMIT 1").fetchone()
        need(missing is None,"MISSING_ROUTE_REGISTRY")
    want=c.execute("""WITH x AS (SELECT hub,route_id,rowid AS history_rowid,snapshot_at,
        ROW_NUMBER() OVER(PARTITION BY hub,route_id ORDER BY snapshot_at DESC,rowid DESC) AS n
        FROM ms_route_history WHERE json_valid(payload_json)=1)
        SELECT hub,route_id,history_rowid,snapshot_at FROM x WHERE n=1
        ORDER BY hub,route_id""").fetchall()
    got=c.execute("SELECT hub,route_id,history_rowid,snapshot_at FROM ms_route_latest ORDER BY hub,route_id").fetchall()
    need([tuple(r) for r in want]==[tuple(r) for r in got],"LATEST_POINTER_MISMATCH")
    return len(want)

def integrity(c):
    need([tuple(r) for r in c.execute("PRAGMA integrity_check")]==[("ok",)],"INTEGRITY")
    need(not c.execute("PRAGMA foreign_key_check").fetchall(),"FOREIGN_KEY_CHECK")

def verify_seed(c,plan):
    for t in TRANSFER:
        need(table_hash(rows(c,t))==table_hash(plan.selected[t]),"SEED_TABLE_HASH_MISMATCH")
    for group in ("CONTROL_RETAIN_SOURCE_NEVER_COPY","EPHEMERAL_REBUILD_NOT_COPY"):
        for t in CLASS[group]:
            need(c.execute("SELECT count(*) FROM "+q(t)).fetchone()[0]==0,"CONTROL_OR_EPHEMERAL_COPIED")
    verify_pointer(c);integrity(c)
    need(c.execute("SELECT ready FROM ms_route_latest_meta WHERE id=1").fetchone()[0]==0,"PARTIAL_READY_FORBIDDEN")

def seed(c,plan):
    before=c.total_changes; insert=0
    try:
        with c:
            # Registry first, exact history rowid triggers run in fixture.
            for t in (REGISTRY,)+BUSINESS:
                for r in plan.selected[t]:
                    insert+=put_exact(c,t,r)
            c.execute("INSERT OR IGNORE INTO ms_route_latest_meta(id,ready) VALUES(1,0)")
            verify_seed(c,plan)
    except sqlite3.Error as e: raise Blocked("SEED_TRANSACTION_FAILED") from e
    return {"inserted":insert,"local_sqlite_change_count":c.total_changes-before}

def partition(plan,source):
    for t in TRANSFER:
        a,b=plan.selected[t],plan.retained[t]
        need(not ({r["_rid"] for r in a}&{r["_rid"] for r in b}),"PARTITION_OVERLAP")
        need(table_hash(a+b)==table_hash(source[t]),"PARTITION_DATA_LOSS")

# MS036 -- exact-scope fallback admission. The local proof is NOT runtime
# authorization, and no real watermark or coverage claim is minted.
def report_key(hub,start,end,as_of,watermark):
    need(isinstance(hub,str) and hub and hub==hub.strip().upper(),"HUB_SCOPE")
    a,b=day(start),day(end);need(0<=(b-a).days<=6,"DATE_RANGE")
    t=timestamp(as_of);need(t is not None,"AS_OF_REQUIRED")
    need(isinstance(watermark,str) and watermark,"WATERMARK_REQUIRED")
    return hub,start,end,t.isoformat(),watermark

def exact_report(c,key):
    h,a,b,asof,_=key
    # Extract exact SQL from deployed module. This review-only guard makes
    # one intentional change: LIMIT 5001 to distinguish exactly 5000 from
    # overflow. Existing runtime returns complete=true unconditionally.
    source=source_text("worker/src/ms-history-pointer-v1.js")
    truth=source_text("worker/src/ms-operational-truth-v1.js")
    main=re.search(r'`(WITH latest AS \(.*?LIMIT 5000)`',source,re.S)
    day_sql=re.search(r'MS_CANONICAL_BUSINESS_DAY_SQL = `(.*?)`;',truth,re.S)
    need(main is not None and day_sql is not None,"PINNED_REPORT_SQL_MISSING")
    sql=main.group(1).replace("${MS_CANONICAL_BUSINESS_DAY_SQL}",day_sql.group(1))
    cutoff=dt.datetime.fromisoformat(asof).isoformat(timespec="milliseconds").replace("+00:00","Z")
    need(sql.endswith("LIMIT 5000"),"PINNED_REPORT_LIMIT")
    raw=[dict(r) for r in c.execute(sql[:-len("LIMIT 5000")]+"LIMIT 5001",(cutoff,h,h,a,b))]
    # Sentinel: reject overflow rather than claim complete or return a
    # partially complete report. A larger result needs a separate bounded,
    # performance-qualified pagination/export contract before release.
    need(len(raw)<=5000,"REPORT_LIMIT_UNPROVEN")
    canc=[dict(r) for r in c.execute("SELECT route_id,cancelled_at,cancelled_by,reason FROM ms_route_cancellations WHERE hub=? AND active=1 AND cancelled_at<=?",(h,cutoff))]
    cancel_map={r["route_id"]:r for r in canc}
    return {"rows":raw,"selected_cancellations":[cancel_map[r["route_id"]] for r in raw if r["route_id"] in cancel_map]}

def digest_report(value):
    return sha(canonical(value))

def certify_scope(src,d1,key):
    truth=exact_report(src,key);hot=exact_report(d1,key)
    if digest_report(truth)!=digest_report(hot):return None
    return {"scope":"SYNTHETIC_EXACT_QUERY_ONLY","key":key,"digest":digest_report(truth),
            "count":len(truth["rows"]),"authorization":False}

def hybrid_read(src,d1,key,certificate=None,source_unavailable=False,cached=None):
    # One entire report path; no unsafe day-by-day union of partial results.
    if certificate and certificate.get("scope")=="SYNTHETIC_EXACT_QUERY_ONLY" and certificate.get("key")==key:
        try: result=exact_report(d1,key)
        except (sqlite3.Error,Blocked):result=None
        if result is not None and digest_report(result)==certificate.get("digest"):
            return {"status":"OK_FIXTURE","backend":"D1","complete":True,"data":result}
    if not source_unavailable:
        try:return {"status":"OK_FIXTURE","backend":"TURSO_RETAINED","complete":True,"data":exact_report(src,key)}
        except (sqlite3.Error,Blocked):pass
    if cached and cached.get("key")==key and "data" in cached:
        return {"status":"STALE_FIXTURE","backend":"CACHE","complete":False,"data":cached["data"]}
    return {"status":"SOURCE_UNAVAILABLE","backend":"NONE","complete":False,"data":None}

# MS037 -- lossless archive and replay of fixture rows. No delete or external
# backup writes; hash-bound deterministic gzip, restore only to local fixtures.
def archive_pack(data_by):
    need(set(data_by)==set(TRANSFER),"ARCHIVE_TABLE_SCOPE")
    tables={}
    for t in sorted(TRANSFER):
        rs=data_by[t]
        tables[t]={"count":len(rs),"hash":table_hash(rs),"rows":[row_values(r) for r in sorted(rs,key=lambda r:r["_rid"])]}
    raw=canonical({"format":"WTR_MS037_SYNTHETIC_ARCHIVE_V1","tables":tables})
    need(len(raw)<=MAX_FIXTURE_BYTES,"ARCHIVE_SIZE_BOUND")
    z=gzip.compress(raw,compresslevel=6,mtime=0)
    manifest={"scope":"SYNTHETIC_ONLY","format":"WTR_MS037_ARCHIVE_MANIFEST_V1","bytes":len(z),
              "schema_contract_sha256":sha((HERE/"schema-contract.json").read_bytes()),
              "raw_bytes":len(raw),"sha256":sha(z),"raw_sha256":sha(raw)}
    return z,manifest

def archive_unpack(z,m):
    need(m.get("format")=="WTR_MS037_ARCHIVE_MANIFEST_V1" and m.get("scope")=="SYNTHETIC_ONLY","ARCHIVE_SCOPE")
    need(m.get("schema_contract_sha256")==sha((HERE/"schema-contract.json").read_bytes()),"ARCHIVE_SCHEMA_MISMATCH")
    need(len(z)==m.get("bytes") and sha(z)==m.get("sha256"),"ARCHIVE_COMPRESSED_HASH")
    need(type(m.get("raw_bytes")) is int and 0<m["raw_bytes"]<=MAX_FIXTURE_BYTES,"ARCHIVE_SIZE_BOUND")
    import io
    with gzip.GzipFile(fileobj=io.BytesIO(z)) as f:raw=f.read(m["raw_bytes"]+1)
    need(len(raw)==m["raw_bytes"] and sha(raw)==m.get("raw_sha256"),"ARCHIVE_RAW_HASH")
    obj=json.loads(raw)
    need(obj.get("format")=="WTR_MS037_SYNTHETIC_ARCHIVE_V1" and set(obj["tables"])==set(TRANSFER),"ARCHIVE_TABLE_SCOPE")
    result={}
    for t,body in obj["tables"].items():
        rs=[{k:unatom(v) for k,v in r.items()} for r in body["rows"]]
        need(len(rs)==body["count"] and len({r["_rid"] for r in rs})==len(rs) and table_hash(rs)==body["hash"],"ARCHIVE_TABLE_HASH")
        result[t]=rs
    return result

def archive_restore(c,data_by):
    need(set(data_by)==set(TRANSFER),"ARCHIVE_TABLE_SCOPE")
    with c:
        wrote=sum(put_exact(c,t,r) for t in (REGISTRY,)+BUSINESS for r in data_by[t])
        verify_pointer(c);integrity(c)
    return wrote

def ledger(c):
    c.execute("CREATE TABLE IF NOT EXISTS fixture_replay_ledger(seq INTEGER PRIMARY KEY, event_sha256 TEXT NOT NULL)")
    c.commit()

def event(seq,table,row):
    need(type(seq) is int and seq>0 and table in TRANSFER,"EVENT_SCOPE")
    payload={"seq":seq,"table":table,"row":row_values(row)}
    return payload|{"sha256":sha(canonical(payload))}

def replay(c,events):
    """Append-only fixture ledger. Mutable updates/deletes require separate
    before/after CAS and actual source change-feed authorization, not guessed."""
    before=c.total_changes
    with c:
        for e in events:
            payload={k:e[k] for k in ("seq","table","row")}
            need(sha(canonical(payload))==e.get("sha256"),"EVENT_HASH")
            seq,t=e["seq"],e["table"]
            need(type(seq) is int and seq>0 and t in TRANSFER,"EVENT_SCOPE")
            exist=c.execute("SELECT event_sha256 FROM fixture_replay_ledger WHERE seq=?",(seq,)).fetchone()
            if exist:
                need(exist[0]==e["sha256"],"EVENT_REPLAY_CONFLICT")
                continue
            last=c.execute("SELECT COALESCE(MAX(seq),0) FROM fixture_replay_ledger").fetchone()[0]
            need(seq==last+1,"EVENT_SEQUENCE_GAP")
            r={k:unatom(v) for k,v in e["row"].items()}
            put_exact(c,t,r)
            c.execute("INSERT INTO fixture_replay_ledger VALUES(?,?)",(seq,e["sha256"]))
        verify_pointer(c);integrity(c)
    return c.total_changes-before

# Transaction envelope for explicit before/after fixture mutations. Separate
# from the append-only ledger; not a claimed provider CDC implementation.
MUTABLE={"active_trucks","ms_routes","ms_route_cancellations","ms_proof_snapshots",
         "ms_proof_seen_v2","ms_proof_details_v2","ms_proof_acknowledgements_v2","ms_proof_route_meta_v15"}

def mutation(t,before,after):
    need(t in TRANSFER and (before is not None or after is not None),"MUTATION_SCOPE")
    if before is not None: need(t in MUTABLE,"APPEND_ONLY_MUTATION")
    if before is not None and after is None:need(t in ("active_trucks","ms_routes"),"DELETE_SCOPE")
    return {"table":t,"before":None if before is None else row_values(before),
            "after":None if after is None else row_values(after)}

def transaction(seq,mutations):
    need(type(seq) is int and seq>0 and isinstance(mutations,list) and mutations,"TRANSACTION_SCOPE")
    envelope={"seq":seq,"mutations":mutations}
    return envelope|{"sha256":sha(canonical(envelope))}

def tx_ledger(c):
    c.execute("CREATE TABLE IF NOT EXISTS fixture_tx_ledger(seq INTEGER PRIMARY KEY, digest TEXT NOT NULL)")
    c.commit()

def decode_row(v):
    if v is None:return None
    need(isinstance(v,dict) and "_rid" in v,"MUTATION_ROW")
    return {k:unatom(x) for k,x in v.items()}

def apply_update(c,t,before,after):
    need(t in MUTABLE,"APPEND_ONLY_MUTATION")
    cols=columns(c,t)
    need(set(before)=={"_rid",*cols} and (after is None or set(after)=={"_rid",*cols}),"ROW_SCHEMA_MISMATCH")
    old=c.execute("SELECT rowid AS _rid,* FROM "+q(t)+" WHERE rowid=?",(before["_rid"],)).fetchone()
    need(old is not None and row_hash(dict(old))==row_hash(before),"MUTATION_BEFORE_CONFLICT")
    if after is None:
        need(t in ("ms_routes","active_trucks"),"DELETE_SCOPE")
        c.execute("DELETE FROM "+q(t)+" WHERE rowid=?",(before["_rid"],));return
    need(after["_rid"]==before["_rid"],"MUTATION_ROWID_CHANGED")
    pk=[r[1] for r in c.execute("PRAGMA table_info("+q(t)+")") if r[5]]
    need(all(atom(before[k])==atom(after[k]) for k in pk),"MUTATION_PRIMARY_KEY_CHANGED")
    if row_hash(before)==row_hash(after):return
    c.execute("UPDATE "+q(t)+" SET "+",".join(q(k)+"=?" for k in cols)+" WHERE rowid=?",
              [after[k] for k in cols]+[before["_rid"]])

def replay_transactions(c,batches):
    before_changes=c.total_changes
    with c:
        for batch in batches:
            envelope={"seq":batch["seq"],"mutations":batch["mutations"]}
            need(sha(canonical(envelope))==batch.get("sha256"),"TX_HASH")
            seq=batch["seq"]
            need(type(seq) is int and seq>0 and isinstance(batch["mutations"],list) and batch["mutations"],"TRANSACTION_SCOPE")
            existing=c.execute("SELECT digest FROM fixture_tx_ledger WHERE seq=?",(seq,)).fetchone()
            if existing:
                need(existing[0]==batch["sha256"],"TX_REPLAY_CONFLICT")
                continue
            need(seq==1+c.execute("SELECT COALESCE(MAX(seq),0) FROM fixture_tx_ledger").fetchone()[0],"TX_SEQUENCE_GAP")
            decoded=[]
            for m in batch["mutations"]:
                t,b,a=m["table"],decode_row(m["before"]),decode_row(m["after"])
                need(t in TRANSFER and (b is not None or a is not None),"MUTATION_SCOPE")
                decoded.append((t,b,a))
            # Do not remove current route/truck without new durable history
            # in the same transaction, regardless of event ordering.
            for t,b,a in decoded:
                if b is not None and a is None:
                    if t=="ms_routes":
                        need(any(x=="ms_route_history" and prev is None and new and
                                 new["hub"]==b["hub"] and new["route_id"]==b["id"] and new["event_type"]=="REMOVED"
                                 for x,prev,new in decoded),"DELETE_WITHOUT_REMOVED_HISTORY")
                    elif t=="active_trucks":
                        need(any(x=="truck_history" and prev is None and new and
                                 new["hub"]==b["hub"] and new["id"]==b["id"]
                                 for x,prev,new in decoded),"DELETE_WITHOUT_TRUCK_HISTORY")
            for t,b,a in decoded:
                if b is None:
                    need(put_exact(c,t,a),"TX_INSERT_ALREADY_EXISTS")
                else:
                    apply_update(c,t,b,a)
            verify_pointer(c);integrity(c)
            c.execute("INSERT INTO fixture_tx_ledger VALUES(?,?)",(seq,batch["sha256"]))
    return c.total_changes-before_changes

def expiring_rows(previous,next_plan):
    # A local archive candidate, NOT delete instructions. Closure is
    # recomputed on whole consistent fixture; rows still referenced stay.
    result={}
    for t in TRANSFER:
        keep={x["_rid"] for x in next_plan.selected[t]}
        result[t]=[r for r in previous.selected[t] if r["_rid"] not in keep]
    return result

def capacity_admission(receipt):
    """Fail-closed arithmetic against independent, measured, remaining free
    capacity. Synthetic tests only; never establishes actual account limits."""
    required=("target_peak_bytes","target_db_limit_bytes","account_additional_peak_bytes","account_free_remaining_bytes",
              "writes_peak_day","writes_remaining_day","reads_peak_day","reads_remaining_day",
              "archive_peak_bytes","archive_remaining_bytes","egress_peak_bytes","egress_remaining_bytes")
    if receipt.get("scope")!="SYNTHETIC_BUDGET_FIXTURE" or receipt.get("independent_measurements_verified") is not True:
        return {"status":"BLOCKED","reason":"ACTUAL_PROVIDER_ADMISSION_UNVERIFIED","activation":False}
    if not all(type(receipt.get(k)) is int and receipt[k]>=0 for k in required):
        return {"status":"BLOCKED","reason":"MISSING_OR_INVALID_BUDGET_METRIC","activation":False}
    if receipt.get("free_plan_verified") is not True or receipt.get("paid_operations_required",True) is not False:
        return {"status":"BLOCKED","reason":"ZERO_PAID_NOT_VERIFIED","activation":False}
    for use,limit in zip(required[::2],required[1::2]):
        # 10% headroom reserved in synthetic gate (ceil integer).
        if receipt[use]*10>receipt[limit]*9:
            return {"status":"BLOCKED","reason":"HEADROOM_EXCEEDED","metric":use,"activation":False}
    return {"status":"SYNTHETIC_ARITHMETIC_PASS","activation":False}

def private_fixture_path(path,exists=True):
    """Local closed fixture paths only; no repository or live data."""
    import os,stat
    p=pathlib.Path(path)
    root=p.parent.resolve()
    need(root.name.startswith("wtr-ms035-fixture-") and root.stat().st_uid==os.getuid()
         and stat.S_IMODE(root.stat().st_mode)==0o700 and
         (root/"SYNTHETIC_ONLY").read_text()=="WTR_MS035_SYNTHETIC_ONLY","PRIVATE_FIXTURE_REQUIRED")
    need(not p.is_symlink(),"FIXTURE_SYMLINK")
    if exists:need(p.is_file() and p.stat().st_size<=128*1024**2,"FIXTURE_FILE_BOUND")
    else:need(not p.exists(),"BACKUP_NO_OVERWRITE")
    for suffix in ("-wal","-shm","-journal","-log"):
        need(not os.path.lexists(str(p)+suffix),"UNRESOLVED_FIXTURE_SIDECAR")
    return p

def fixture_backup(source,dest,expected=None):
    """For closed synthetic snapshots only. Byte-identical local checkpoint,
    restore into a NEW path, no replace/delete of the original database."""
    import os,shutil,tempfile
    source=private_fixture_path(source);dest=private_fixture_path(dest,False)
    need(source.parent.resolve()==dest.parent.resolve(),"SAME_PRIVATE_FIXTURE_DIR")
    before=sha(source.read_bytes());size=source.stat().st_size
    if expected is not None:
        need(expected=={"scope":"SYNTHETIC_BACKUP_ONLY","sha256":before,"bytes":size},"BACKUP_HASH_MISMATCH")
    c=sqlite3.connect(source.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    c.row_factory=sqlite3.Row
    try:
        need(c.execute("SELECT count(*) FROM ms_route_history WHERE synced_by<>'fixture'").fetchone()[0]==0,"FIXTURE_ACTOR")
        integrity(c);verify_pointer(c)
    finally:c.close()
    fd,tmp=tempfile.mkstemp(prefix=".fixture-backup-",dir=source.parent)
    os.close(fd);tmp=pathlib.Path(tmp)
    try:
        shutil.copyfile(source,tmp)
        need(sha(tmp.read_bytes())==sha(source.read_bytes())==before,"BACKUP_SOURCE_CHANGED")
        private_fixture_path(source)
        os.link(tmp,dest)
    finally:tmp.unlink()
    return {"scope":"SYNTHETIC_BACKUP_ONLY","sha256":before,"bytes":size}
