"""Apply MS043 only to isolated MS039 review stage, never repo or live Worker."""
import argparse
import hashlib
import json
import pathlib as P
import re
import shutil

HERE=P.Path(__file__).resolve().parent
INPUTS={
 "src/turso-d1.js":"e39db82feebde5eef7298aa809dc99fb38b3c798eba0a8a176bf44e531206768",
 "src/ms-operational-truth-v1.js":"f618e894916b052fe132203ccf9e463d7a7a13c04c87988875bb5d5777bd4a72",
 "src/ms-history-pointer-v1.js":"f4178868c89e73d7d4bc57a5803f51db621bdc6246290b5d402078ad7a681cca",
 "src/index.js":"5908829a61a8dad42d1d1a6936e7080f9afbda95e019cd86ff9a93c9599d8a76",
 "assets/ms.js":"7e2d039d4fd9c80b8d14025e9f23d80d6741a8a08cb1f0a9a00ce0dab542c605",
}
def one(s,a,b):
    if s.count(a)!=1:raise ValueError("ANCHOR_DRIFT")
    return s.replace(a,b,1)
def sha(b):return hashlib.sha256(b).hexdigest()
def apply(stage):
    stage=stage.resolve()
    if (stage.name!=".ms039-stage" or stage.parent.name!="worker" or
        not stage.parent.parent.name.startswith("wtr-ms039-candidate.") or
        not any(str(stage).startswith(x) for x in ("/tmp/","/var/tmp/"))):
        raise ValueError("ISOLATED_STAGE_ONLY")
    src={}
    for name,expected in INPUTS.items():
        p=stage/name
        if not p.is_file() or p.is_symlink() or p.stat().st_nlink!=1 or sha(p.read_bytes())!=expected:raise ValueError("INPUT_DRIFT_"+name)
        src[name]=p.read_text()
    index=src["src/index.js"]
    a=index.index("async function verifiedCompletionRouteIds(")
    b=index.index("\nasync function ensureMsCompletionRepair(",a)
    completion=re.search(r"`(WITH ordered AS \([\s\S]*?completion_at NOT IN \(SELECT completion_at FROM legacy_bursts\))`",index[a:b]).group(1)
    # Preserve original window and HUB-global legacy burst grouping exactly;
    # filter selected payload IDs at final verified-route set only.
    old="     SELECT DISTINCT route_id\n       FROM transitions\n      WHERE completion_at NOT IN (SELECT completion_at FROM legacy_bursts)"
    extra="""     , verified AS MATERIALIZED (
       SELECT DISTINCT route_id FROM transitions
       WHERE completion_at NOT IN (SELECT completion_at FROM legacy_bursts)
         AND route_id IN (SELECT value FROM json_each(?))
     ), tally AS (SELECT COUNT(*) AS page_count FROM verified)
     SELECT tally.page_count,v.route_id FROM tally LEFT JOIN verified v ON 1=1
     ORDER BY v.route_id COLLATE BINARY"""
    completion=one(completion,old,extra)
    completion_js="export const COMPLETION_SQL = "+json.dumps(completion,ensure_ascii=False)+";\n"
    imports='import {MODE as MS043_MODE,readMs043Archive} from "./ms043-archive-snapshot.mjs";\n'
    # Pointer authorization/date checks are unchanged; candidate owns readiness
    # within its own snapshot instead of prior out-of-snapshot read.
    ptr=src["src/ms-history-pointer-v1.js"]
    ptr=imports+one(ptr,"export async function queryMsDailyArchivePointer(env, hub, start, end, asOf) {",
        """export async function queryMsDailyArchivePointer(env, hub, start, end, asOf) {
  if (env.WTR_HISTORY_SNAPSHOT_MODE === MS043_MODE)
    return readMs043Archive(env, hub, start, end, asOf, {requirePointer:true});""")
    a=ptr.index("  let meta;\n",ptr.index("export async function maybeHandle"))
    b=ptr.index("\n  try {\n    const data = await queryMsDailyArchivePointer",a)
    ptr=ptr[:a]+"  if (env.WTR_HISTORY_SNAPSHOT_MODE !== MS043_MODE) {\n"+ptr[a:b]+"\n  }\n"+ptr[b:]
    ptr=one(ptr,'    if (cause?.code === "HISTORY_RESULT_LIMIT")', '''    if (String(cause?.code || "").startsWith("HISTORY_SNAPSHOT_"))
      return error("โหลดข้อมูลย้อนหลังไม่ครบ กรุณาลองใหม่", cause.code, cause.status === 413 ? 413 : cause.status === 400 ? 400 : 503);
    if (cause?.code === "HISTORY_RESULT_LIMIT")''')
    # Candidate also handles original core fallback when explicitly invoked.
    # Do not auto-fan-out from an opted-in failed pointer request to fallback.
    a=index.index("async function msDailyArchive(");b=index.index("\nasync function msArchiveTotal",a)
    daily=index[a:b]
    daily=one(daily,"  const [historyResult, cancellationResult] = await Promise.all([",'''  if (env.WTR_HISTORY_SNAPSHOT_MODE === MS043_MODE) {
    try {
      return await readMs043Archive(env, hub, start, end, historyCutoff, {completion:true});
    } catch (cause) {
      fail("โหลดข้อมูลย้อนหลังไม่ครบ กรุณาลองใหม่", String(cause?.code || "").startsWith("HISTORY_SNAPSHOT_") ? cause.code : "HISTORY_SNAPSHOT_INCOMPLETE", cause?.status === 413 ? 413 : 503);
    }
  }
  const [historyResult, cancellationResult] = await Promise.all([''')
    core=imports+index[:a]+daily+index[b:]
    adapter=src["src/turso-d1.js"]
    adapter='import {withMs043ReadSnapshot} from "./ms043-transport.mjs";\n'+one(adapter,"  async batch(statements) {",'''  // MS043 opt-in only; existing adapter behavior is unchanged.
  async withMs043ReadSnapshot(task) {
    this._assertConfigured();
    return withMs043ReadSnapshot({
      url:this.url, authToken:this.authToken, fetchImpl:this.fetchImpl,
      assertReadAllowed:assertTursoReadAllowed, observeStatement:observeStatementResult,
      observeRead:observeTursoRead, providerError:noteProviderReadBlock,
      onRequest:()=>{tursoRuntimeCounters.httpRequests+=1;tursoRuntimeCounters.lastObservedAt=new Date().toISOString();},
      onError:()=>{tursoRuntimeCounters.errors+=1;tursoRuntimeCounters.lastObservedAt=new Date().toISOString();}
    },task);
  }

  async batch(statements) {''')
    front=one(src["assets/ms.js"],'data.complete !== true || data.historyCompleteness !== "LIMIT_SENTINEL_V1" ||',
              'data.complete !== true || !["LIMIT_SENTINEL_V1","SNAPSHOT_KEYSET_V1"].includes(data.historyCompleteness) ||')
    front=one(front,"data.total > 5000 ||",'data.total > (data.historyCompleteness === "SNAPSHOT_KEYSET_V1" ? 10000 : 5000) ||')
    outputs={
      "src/ms-history-pointer-v1.js":ptr,"src/index.js":core,
      "src/turso-d1.js":adapter,"assets/ms.js":front,
      "src/ms043-archive-snapshot.mjs":(HERE/"archive-snapshot.mjs").read_text(),
      "src/ms043-transport.mjs":(HERE/"transport.mjs").read_text(),
      "src/ms043-completion-query.mjs":completion_js,
    }
    for name in outputs:
        if name not in INPUTS and (stage/name).exists():raise ValueError("NEW_PATH_EXISTS")
    # Stage-only, separate temp tree. Never writes original source.
    for name,content in outputs.items():(stage/name).write_text(content)
    return {"inputs":INPUTS,"outputs":{name:sha((stage/name).read_bytes()) for name in outputs},
            "format":"WTR_MS043_LOCAL_STAGE_CANDIDATE_V1","activation_authorized":False}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",type=P.Path);print(json.dumps(apply(p.parse_args().stage),indent=2))
