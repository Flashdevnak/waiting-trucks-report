"""Review-only read-only logical seed model; does not connect to Turso or D1.
Uses pinned MS047 closure, with identity projection instead of full old payloads.
A provider adapter and authenticated transaction receipt remain mandatory.
"""
import hashlib
import importlib.util
import pathlib
import sqlite3
import time

HERE=pathlib.Path(__file__).resolve().parent
prior=HERE.parent/"wtr-ms047-review/seed_capacity.py"
if hashlib.sha256(prior.read_bytes()).hexdigest()!="f08bd40267332df78e1c32be6fc2533aa23e7c1e1aa54663afddf6504a4eb168":
    raise RuntimeError("PINNED_MS047_CHANGED")
spec=importlib.util.spec_from_file_location("ms047_seed",prior)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
r=m.pinned("r")

def obj(expr, keys):
    # Only admit JSON object with unique relevant keys and string/null
    # identity/date fields. No SQLite/Python number or duplicate-key guessing.
    keys=",".join("'"+k+"'" for k in keys)
    relevant=f"FROM json_each({expr}) WHERE key IN ({keys})"
    return (f"CASE WHEN json_type({expr})='object' AND NOT EXISTS "
            f"(SELECT 1 {relevant} AND type NOT IN ('text','null')) AND NOT EXISTS "
            f"(SELECT 1 {relevant} GROUP BY key HAVING count(*)>1) "
            f"THEN (SELECT json_group_object(key,value) {relevant}) "
            "ELSE json('INVALID') END")

def projection(t):
    if t==r.REGISTRY: fields=["hub","route_id"]
    elif t=="ms_routes": fields=["hub","id","proof_id","attendance_type","unloading_state",*r.CURRENT_FIELDS.values()]
    elif t=="ms_route_history":
        fields=["hub","route_id","snapshot_at"]
        fields+=[obj("payload_json",["id","hub","proofId",*r.DATE_FIELDS])+" AS payload_json"]
    elif t=="ms_route_cancellations": fields=["hub","route_id","proof_id","cancelled_at"]
    elif t=="active_trucks": fields=["hub","id","arrival_at"]
    elif t=="truck_history": fields=["hub","id","arrival_at","action_at"]
    elif t=="ms_proof_snapshots":
        # Derive only each line/proof identity in source SQL; full immutable
        # rows_json is fetched only for selected hub/day snapshots.
        p=obj("j.value",["lineId","proofId"])
        fields=["hub","business_day",
            f"CASE WHEN json_type(rows_json)='array' THEN (SELECT json_group_array(json(CASE WHEN j.type='object' THEN {p} ELSE json('INVALID') END)) FROM json_each(rows_json) j) ELSE json('INVALID') END AS rows_json"]
    elif t in r.PROOF_LINES:
        fields=["hub","business_day","line_id"]
        if t in ("ms_proof_events","ms_proof_print_log"): fields+=["proof_id"]
        if t=="ms_proof_events": fields+=[obj("snapshot_json",["lineId","proofId"])+" AS snapshot_json"]
    else: raise m.Blocked("UNAUTHORIZED_TABLE")
    return "SELECT rowid AS _rid,"+",".join(fields)+" FROM "+r.q(t)+" ORDER BY rowid"

class Projected:
    def __init__(self,src,guard):
        self.src=src;self.guard=guard;self.projected=0;self.projected_bytes=0
    def execute(self,sql):
        # The reused MS047 Ledger calls exactly this one fixed query per table.
        table=next((t for t in r.TRANSFER if sql=="SELECT rowid AS _rid,* FROM "+r.q(t)+" ORDER BY rowid"),None)
        m.need(table is not None,"UNEXPECTED_LEDGER_QUERY")
        for row in self.src.execute(projection(table)):
            self.guard.tick()
            self.projected+=1
            self.projected_bytes+=len(r.canonical(r.row_values(dict(row))))
            yield row

class Guard:
    def __init__(self,max_rows=8_000_000,seconds=600):
        self.max_rows=max_rows;self.deadline=time.monotonic()+seconds;self.n=0
    def check(self):
        m.need(time.monotonic()<self.deadline and self.n<=self.max_rows,"WORK_BOUND")
    def tick(self):
        self.n+=1;self.check()
    def progress(self):
        return int(time.monotonic()>=self.deadline or self.n>self.max_rows)

def build(src,ledger,target,move_day,*,max_rows=8_000_000,max_payload_bytes=1_000_000_000,seconds=600):
    """Caller-created new target + ledger; src query_only and no open transaction.
    Runs one consistent SQLite snapshot, with no original mutation.
    Bounds local test; actual provider usage/transaction limits still unverified.
    """
    m.need(len({id(src),id(ledger),id(target)})==3,"CONNECTION_ALIAS")
    m.need(not src.in_transaction and src.execute("PRAGMA query_only").fetchone()[0]==1,"SOURCE_NOT_READ_ONLY")
    m.need(not m.table_set(ledger) and not m.table_set(target),"NONEMPTY_TARGET")
    r.verify_sources()
    g=Guard(max_rows,seconds)
    for c in (src,ledger,target):
        c.row_factory=sqlite3.Row;c.set_progress_handler(g.progress,20000)
        c.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,16*1024**2)
    stats={};payload=0
    src.execute("BEGIN")
    try:
        m.materialize_schema(target,r);m.schema_gate(src,target,r)
        led=m.Ledger(ledger,r,r.window(move_day),g)
        projected=Projected(src,g)
        led.scan(projected);summary=led.close_graph()
        with target:
            for t in (r.REGISTRY,)+r.BUSINESS:
                ids=[];have=all_rows=0;digest=hashlib.sha256()
                cols=r.columns(target,t)
                insert="INSERT INTO "+r.q(t)+"(rowid,"+",".join(map(r.q,cols))+") VALUES("+",".join("?" for _ in range(len(cols)+1))+")"
                def flush():
                    nonlocal have,payload
                    if not ids:return
                    query="SELECT rowid AS _rid,* FROM "+r.q(t)+" WHERE rowid IN ("+",".join("?" for _ in ids)+") ORDER BY rowid"
                    returned=[]
                    for row in src.execute(query,ids):
                        g.tick();row=dict(row);returned.append(row["_rid"])
                        raw=r.canonical(r.row_values(row));payload+=len(raw)
                        m.need(payload<=max_payload_bytes,"PAYLOAD_BOUND")
                        target.execute(insert,[row["_rid"]]+[row[x] for x in cols])
                        m.append_digest(digest,raw);have+=1
                    m.need(returned==ids,"SCOPED_FETCH_MISMATCH");ids.clear()
                for row in src.execute(projection(t)):
                    g.tick();all_rows+=1
                    if led.selected(t,dict(row)):
                        ids.append(row["_rid"])
                        if len(ids)==128:flush()
                flush()
                target_digest=hashlib.sha256();actual=0
                for row in m.stream(target,t,r):
                    g.tick();actual+=1;m.append_digest(target_digest,r.canonical(r.row_values(row)))
                m.need(actual==have and target_digest.digest()==digest.digest(),"TARGET_TYPED_PARITY")
                m.need(all_rows==src.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0],"SOURCE_COUNT_MISMATCH")
                stats[t]={"inspected":all_rows,"full_payload_fetched":have,"retained":all_rows-have}
            target.execute("INSERT OR IGNORE INTO ms_route_latest_meta(id,ready) VALUES(1,0)")
            for kind in ("CONTROL_RETAIN_SOURCE_NEVER_COPY","EPHEMERAL_REBUILD_NOT_COPY"):
                for t in r.CLASS[kind]:
                    m.need(target.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0]==0,"CONTROL_OR_EPHEMERAL_COPIED")
            m.verify_pointer(target)
        return {"status":"LOCAL_SCOPED_SEED_MODEL_PASS","root_dates":sorted(d.isoformat() for d in r.window(move_day)),
                "tables":stats,"identity_rows":projected.projected,"identity_canonical_bytes_first_pass":projected.projected_bytes,
                "selected_canonical_bytes":payload,"full_payload_rows":sum(x["full_payload_fetched"] for x in stats.values()),
                "retained_rows":sum(x["retained"] for x in stats.values()),"latest_pointer_ready":False,
                "provider_calls":0,"activation_authorized":False,**summary}
    finally:
        src.set_progress_handler(None,0);src.rollback()
        for c in (ledger,target):c.set_progress_handler(None,0)
