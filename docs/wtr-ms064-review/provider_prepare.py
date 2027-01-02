"""MS064: one-shot, scoped source connectivity and blank target preparation.
No business/control payload transfer, no Worker deploy, no source write.
Only aggregate safe codes go to public run logs. No secrets/artifacts/caches.
"""
import base64, datetime as dt, json, os, re, sys, time
import urllib.request, urllib.error
from target_schema import plan

ORG="flashdevnak"
SOURCE="waiting-trucks-dev-turso-20260902192750"
SOURCE_HOST="waiting-trucks-dev-turso-20260902192750-flashdevnak.aws-ap-northeast-1.turso.io"
TARGET="wtr-dev-scope-seed-20270102"
REPO="Flashdevnak/waiting-trucks-report"
BRANCH="refs/heads/review/wtr-ms064-source-target-20270102"
PLAN_SHA="665cba2c32384f0d8acdda1c7865d86ef65d701ce160a23e58fe0ff17f6888d9"
UUID=r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
class Blocked(Exception):pass
def need(ok,code):
    if not ok:raise Blocked(code)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def call(method,url,token,body=None):
    # Strict destinations assembled only by this module; never follow redirects.
    need(url.startswith(("https://api.turso.tech/v1/","https://"+SOURCE_HOST+"/v2/pipeline","https://api.cloudflare.com/client/v4/accounts/")),"DESTINATION")
    need(isinstance(token,str) and len(token)>0,"AUTH_MISSING")
    data=None if body is None else json.dumps(body,separators=(",",":")).encode()
    try:
        req=urllib.request.Request(url,data=data,method=method,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            raw=res.read(2_000_001)
            need(len(raw)<=2_000_000,"RESPONSE_BOUND")
            return json.loads(raw)
    except urllib.error.HTTPError as e:raise Blocked("HTTP_"+str(e.code)) from None
    except (OSError,ValueError):raise Blocked("NETWORK_OR_PROTOCOL") from None

def auth_expiring(token,now):
    try:
        part=token.split(".")[1]; claims=json.loads(base64.urlsafe_b64decode(part+"="*((-len(part))%4)))
        exp=claims["exp"]
        return type(exp) is int and now<exp<=now+720
    except (IndexError,ValueError,KeyError,TypeError):return False

def statement(sql,args=()):
    return {"type":"execute","stmt":{"sql":sql,"args":[{"type":"text","value":s} for s in args]}}
def scalar(item):
    need(item.get("type")=="ok","SOURCE_STATEMENT_FAILED")
    ans=item["response"]["result"]
    rows=ans["rows"];need(len(rows)==1 and len(rows[0])==1,"SOURCE_SCALAR_SHAPE")
    v=rows[0][0];need(v["type"]=="integer" and re.fullmatch(r"[0-9]+",v["value"]) is not None,"SOURCE_SCALAR_TYPE")
    return int(v["value"])

def source_probe(platform,request=call,now=None):
    now=time.time() if now is None else now
    base="https://api.turso.tech/v1/organizations/"+ORG+"/databases/"+SOURCE
    db=request("GET",base,platform)
    db=db.get("database",db)
    need((db.get("Hostname") or db.get("hostname"))==SOURCE_HOST,"WRONG_SOURCE")
    issued=request("POST",base+"/auth/tokens?authorization=read-only&expiration=10m",platform)
    token=issued.get("jwt")
    need(isinstance(token,str) and auth_expiring(token,now),"TOKEN_EXPIRATION_UNVERIFIED")
    day=dt.datetime.fromtimestamp(now,dt.timezone(dt.timedelta(hours=7))).date()
    days=[(day+dt.timedelta(days=i)).isoformat() for i in (-1,0,1)]
    # Same pipeline transaction, no historical payload or credentials selected.
    requests=[statement("BEGIN"),
       statement("SELECT count(*) FROM (SELECT 1 FROM active_trucks LIMIT 1001)"),
       statement("SELECT count(*) FROM (SELECT 1 FROM ms_route_latest WHERE business_day BETWEEN ? AND ? LIMIT 10001)",[days[0],days[2]]),
       statement("SELECT coalesce((SELECT ready FROM ms_route_latest_meta WHERE id=1),0)"),
       statement("ROLLBACK"),{"type":"close"}]
    ans=request("POST","https://"+SOURCE_HOST+"/v2/pipeline",token,{"requests":requests})
    items=ans.get("results",[])
    need(len(items)==len(requests) and all(x.get("type")=="ok" for x in items) and ans.get("baton") is None,"SOURCE_TRANSACTION_UNCONFIRMED")
    active,latest,ready=(scalar(items[i]) for i in (1,2,3))
    need(0<=active<=1001 and 0<=latest<=10001 and ready in (0,1),"SOURCE_COUNT_BOUND")
    return {"status":"SOURCE_READONLY_CONNECTION_PASS","dates":days,"active_trucks_capped_at_1001":active,
        "latest_pointer_rows_in_dates_capped_at_10001":latest,"latest_pointer_ready":ready,
        "source_payload_returned":False,"source_writes":0,"provider_calls":3,"seed_scope_certified":False}

def d1_body(resp,n):
    need(resp.get("success") is True and isinstance(resp.get("result"),list) and len(resp["result"])==n,"D1_RESULT_SHAPE")
    need(all(x.get("success") is True and isinstance(x.get("results"),list) for x in resp["result"]),"D1_STATEMENT_FAILED")
    return [x["results"] for x in resp["result"]]
def account_list(resp):
    a=resp.get("result");need(resp.get("success") is True and isinstance(a,list) and resp.get("result_info",{}).get("total_pages",1)<=1,"D1_ACCOUNT_LIST")
    need(len(a)<10 and all(type(x.get("file_size")) is int and x["file_size"]>=0 for x in a),"D1_ACCOUNT_LIMIT")
    need(sum(x["file_size"] for x in a)<=4_900_000_000,"D1_ACCOUNT_STORAGE_LIMIT")
    need(all(x.get("name")!=TARGET for x in a),"TARGET_ALREADY_EXISTS_STOP")
    return a

def prepare_target(account,token,request=call):
    need(re.fullmatch(r"[0-9a-fA-F]{32}",account or "") is not None,"ACCOUNT_ID_SHAPE")
    p=plan()
    need(p["schema_sha256"]==PLAN_SHA and p["table_count"]==27 and p["ddl_count"]==36,"SCHEMA_PLAN_DRIFT")
    base="https://api.cloudflare.com/client/v4/accounts/"+account+"/d1/database"
    before=account_list(request("GET",base+"?per_page=100",token))
    # No reuse or overwrite. A failed/uncertain POST is never retried.
    created=request("POST",base,token,{"name":TARGET,"primary_location_hint":"apac"})
    d=created.get("result",{})
    ident=d.get("uuid")
    need(created.get("success") is True and d.get("name")==TARGET and isinstance(ident,str) and re.fullmatch(UUID,ident) is not None,"D1_CREATE_UNVERIFIED")
    print("D1_TARGET_CREATED=true; schema not yet verified",flush=True)
    target=base+"/"+ident
    meta=request("GET",target,token)
    need(meta.get("success") is True and meta.get("result",{}).get("name")==TARGET,"D1_TARGET_ID_MISMATCH")
    def query(sqls):
        return d1_body(request("POST",target+"/query",token,{"batch":[{"sql":s} for s in sqls]}),len(sqls))
    inv="SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' AND sql IS NOT NULL"
    need(query([inv])==[[]],"TARGET_NOT_EMPTY")
    query([e["sql"] for e in p["entries"]]+[p["initialization_sql"]])
    got=query([inv]+["PRAGMA table_xinfo("+t+")" for t in p["tables"]]+["SELECT count(*) AS n FROM "+t for t in p["tables"]]+["SELECT ready FROM ms_route_latest_meta WHERE id=1"])
    want={(e["type"],e["name"]) for e in p["entries"]}; have={(e["type"],e["name"]) for e in got[0]}
    need(have==want,"D1_DDL_INVENTORY_MISMATCH")
    keys=("cid","name","type","notnull","dflt_value","pk","hidden")
    for i,t in enumerate(p["tables"]):
        need([[x[k] for k in keys] for x in got[1+i]]==p["columns"][t],"D1_COLUMN_MISMATCH")
        need(got[1+len(p["tables"])+i]==[{"n":int(t=="ms_route_latest_meta")}],"D1_UNEXPECTED_ROWS")
    need(got[-1]==[{"ready":0}],"D1_POINTER_READY_UNSAFE")
    return {"status":"EMPTY_D1_SCHEMA_VERIFIED","target_name":TARGET,"tables":27,"ddl_objects":36,
        "business_control_rows":0,"latest_pointer_ready":False,"database_count_before":len(before),
        "workers_deployed":0,"source_writes":0,"migration_complete":False}

def main():
    try:
        need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_EVENT_NAME")=="push","RUN_SCOPE")
        need(len(sys.argv)==2,"MODE_REQUIRED")
        if sys.argv[1]=="source":result=source_probe(os.environ.get("TURSO_PLATFORM_API_TOKEN"))
        elif sys.argv[1]=="target":result=prepare_target(os.environ.get("CLOUDFLARE_ACCOUNT_ID"),os.environ.get("CLOUDFLARE_API_TOKEN"))
        else:raise Blocked("MODE_INVALID")
        print(json.dumps(result,separators=(",",":")))
    except Blocked as e:
        print(json.dumps({"status":"BLOCKED","reason":str(e),"no_retry":True}))
        raise SystemExit(1)
    except Exception:
        print('{"status":"BLOCKED","reason":"UNEXPECTED_OR_PROVIDER_RESULT","no_retry":true}')
        raise SystemExit(1)
if __name__=="__main__":main()
