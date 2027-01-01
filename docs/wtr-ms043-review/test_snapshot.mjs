import test from "node:test";
import assert from "node:assert/strict";
import {DatabaseSync} from "node:sqlite";
import {mkdtempSync,readFileSync,rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import vm from "node:vm";

const stage=process.env.MS043_STAGE,base=process.env.MS043_BASE;
assert.ok(stage&&base);
const load=name=>import(pathToFileURL(join(stage,"src",name)).href);
const {TursoD1Database,tursoRuntimeDiagnostics}=await load("turso-d1.js");
const {MODE,LIMITS,QUERIES,COLUMNS,readMs043Archive}=await load("ms043-archive-snapshot.mjs");
const {withMs043ReadSnapshot}=await load("ms043-transport.mjs");
const {queryMsDailyArchivePointer,maybeHandleMsDailyArchivePointer}=await load("ms-history-pointer-v1.js");
const {canonicalMsBusinessDay,MS_CANONICAL_BUSINESS_DAY_SQL}=await load("ms-operational-truth-v1.js");
const pointer=readFileSync(join(stage,"src/ms-history-pointer-v1.js"),"utf8");
const core=readFileSync(join(stage,"src/index.js"),"utf8");
const front=readFileSync(join(stage,"assets/ms.js"),"utf8");
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));
const scoped=(data)=>{let {historyCompleteness,...rest}=data;return rest;};
const hub="A",start="2026-12-25",end="2026-12-31",cutoff="2027-01-01T00:00:00.000Z";
const schemaNames=["0001_colorful_tattoo.sql","0006_d1_read_cache.sql","0007_ms_history_read_index.sql","0009_ms_route_cancellations.sql","0010_ms_daily_history_read_index.sql","0012_ms_route_latest_pointer.sql"];
function fixture(n=0){
  const dir=mkdtempSync(join(tmpdir(),"wtr-ms043-qa-")),file=join(dir,"fixture.sqlite");
  const writer=new DatabaseSync(file);
  writer.exec("PRAGMA journal_mode=WAL");
  for(const name of schemaNames)writer.exec(readFileSync(join(base,"worker/migrations",name),"utf8"));
  writer.exec("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,1)");
  const reader=new DatabaseSync(file);
  reader.exec("PRAGMA query_only=ON");
  const reg=writer.prepare("INSERT OR IGNORE INTO ms_route_registry VALUES(?,?,?)");
  const ins=writer.prepare("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)");
  const cancel=writer.prepare("INSERT OR REPLACE INTO ms_route_cancellations(hub,route_id,cancelled_at,cancelled_by,reason,active) VALUES(?,?,?,?,?,?)");
  let serial=0;
  function add(id,{hub="A",snapshot="2026-12-31T12:00:00.000Z",payload={},raw,registered=true,event="UPDATED",by="fixture"}={}){
    if(registered)reg.run(hub,id,snapshot);
    ins.run("h"+(++serial),id,hub,event,snapshot,
       raw??JSON.stringify({id,hub,attendanceType:"ต้นทาง",actualDepartureAt:"2026-12-30T19:00:00.000Z",estimatedDepartureAt:"2026-11-01T00:00:00Z",...payload}),by);
  }
  writer.exec("BEGIN");
  for(let i=0;i<n;i++)add("R"+String(i).padStart(5,"0"));
  writer.exec("COMMIT");
  const direct={DB:{prepare(sql){
    const q=reader.prepare(sql);
    return {bind(...args){return {async all(){return {results:q.all(...args)}}}},async first(){return q.get()||null}};
  }}};
  const calls=[];let baton=null,next=0,tx=false,afterRead=null,mutate=null,readNo=0;
  const encode=x=>x===null?{type:"null"}:typeof x==="number"?{type:"integer",value:String(x)}:{type:"text",value:String(x)};
  const bind=x=>x.type==="integer"?Number(x.value):x.type==="text"?x.value:null;
  async function fetchImpl(url,opt){
    assert.equal(url,"https://fixture.invalid/v2/pipeline");assert.equal(opt.redirect,"error");
    assert.equal(opt.headers.Authorization,"Bearer fixture-only");
    const request=JSON.parse(opt.body);
    calls.push(request.requests.map(x=>x.stmt?.sql||x.type));
    if(request.baton!==baton)throw Error("stale baton");
    const results=[];
    for(const item of request.requests){
      if(item.type==="close"){
        assert.equal(tx,false);results.push({type:"ok",response:{type:"close"}});continue;
      }
      const {sql,args=[]}=item.stmt;
      let res;
      if(sql==="BEGIN TRANSACTION READONLY"){
        assert.equal(tx,false);reader.exec("BEGIN");tx=true;
        res={cols:[],rows:[],affected_row_count:0,rows_read:0,rows_written:0};
      }else if(sql==="ROLLBACK"){
        assert.equal(tx,true);reader.exec("ROLLBACK");tx=false;
        res={cols:[],rows:[],affected_row_count:0,rows_read:0,rows_written:0};
      }else{
        assert.equal(tx,true);
        const q=reader.prepare(sql), rows=q.all(...args.map(bind)),cols=q.columns().map(c=>c.name);
        res={cols:cols.map(name=>({name})),rows:rows.map(r=>cols.map(name=>encode(r[name]))),affected_row_count:0,
             rows_read:rows.length+3,rows_written:0}; // fake transport metadata, NOT provider billing
        readNo++;
        if(afterRead)afterRead({sql,readNo,rows});
        if(mutate)res=mutate({sql,readNo,res})||res;
      }
      results.push({type:"ok",response:{type:"execute",result:res}});
    }
    baton=request.requests.some(i=>i.type==="close")?null:"fixture-baton-"+(++next);
    return new Response(JSON.stringify({baton,base_url:null,results}),{status:200});
  }
  const db=new TursoD1Database({url:"https://fixture.invalid",authToken:"fixture-only",fetchImpl});
  const env={DB:db,WTR_HISTORY_SNAPSHOT_MODE:MODE};
  return {writer,reader,db,env,direct,add,cancel,calls,fetchImpl,setAfter:f=>afterRead=f,setMutate:f=>mutate=f,
    active:()=>tx,cleanup(){if(tx)reader.exec("ROLLBACK");reader.close();writer.close();rmSync(dir,{recursive:true,force:true})}};
}
function slice(s,a,b){const x=s.indexOf(a),y=s.indexOf(b,x+1);assert.ok(x>=0&&y>x);return s.slice(x,y)}
function sandbox(code){
  const c={MS_CANONICAL_BUSINESS_DAY_SQL,canonicalMsBusinessDay,MS043_MODE:MODE,readMs043Archive,
    access:(h,a)=>a.branches.includes(h),thaiDateBoundary:(v,end)=>
      Date.parse(v+"T00:00:00+07:00")+(end?86400000-1:0),
    fail:(message,code,status)=>{throw Object.assign(new Error(message),{code,status})}};
  vm.createContext(c);vm.runInContext(code,c);return c;
}
function unbounded(s){
  // Local oracle only: remove candidate sentinel limit; exact source SQL and
  // original projector retained. Never run this oracle against a provider.
  return s.replace("LIMIT 5001","LIMIT 1000000").replace(/^  if \(historyRows.length > 5000\).*$/m,"");
}
const originalPointer=slice(pointer,"export async function queryMsDailyArchivePointer(","export async function maybeHandleMsDailyArchivePointer(").replace("export async","async");
const oracle=sandbox(unbounded(originalPointer)).queryMsDailyArchivePointer;
const coreDaily=slice(core,"async function msDailyArchive(","\nasync function msArchiveTotal(");
const verified=slice(core,"async function verifiedCompletionRouteIds(","\nasync function ensureMsCompletionRepair(");
const coreOracle=sandbox(verified+unbounded(coreDaily)).msDailyArchive;
const coreCandidate=sandbox(verified+coreDaily).msDailyArchive;
const validate=sandbox(slice(front,"function ms039ValidateDailyArchive(","async function ms039ReadDailyArchive(")).ms039ValidateDailyArchive;
const actor={branches:["A"]};

test("MS043 6003 synthetic SQLite rows, exact full pointer projection/order/cancellation parity",async()=>{
  const f=fixture(6001);
  try{
    f.add("u\uE000");f.add("u𐀀");
    f.add("R00005",{payload:{actualDepartureAt:"2026-12-29T19:00:00Z"}});
    f.add("invalid",{raw:"{bad"});
    f.add("R00007",{raw:"{bad"});
    f.add("future",{snapshot:"2027-01-02T00:00:00Z"});
    f.add("out",{payload:{actualDepartureAt:"2026-12-01T00:00:00Z"}});
    f.add("other-hub",{hub:"B"});
    f.add("no-reg",{registered:false});
    f.add("kit",{payload:{attendanceType:"ปลายทาง",actualArrivalAt:"2026-12-31T00:00:00Z",scheduleTbrArrivalAt:"2026-12-30T18:00:00Z"}});
    f.cancel.run("A","R00001","2026-12-31T15:00:00Z","fixture","cancelled",1);
    f.cancel.run("A","R00002","2027-01-02T00:00:00Z","fixture","future",1);
    const firstPlan=f.reader.prepare("EXPLAIN QUERY PLAN "+QUERIES.first).all(hub,LIMITS.page,hub,cutoff,hub,start,end,hub,cutoff).map(x=>x.detail);
    const nextPlan=f.reader.prepare("EXPLAIN QUERY PLAN "+QUERIES.next).all(hub,"R01000",LIMITS.page,hub,cutoff,hub,start,end,hub,cutoff).map(x=>x.detail);
    assert.ok(firstPlan.some(p=>p.includes("SEARCH ms_route_registry")&&p.includes("hub=?")));
    assert.ok(nextPlan.some(p=>p.includes("SEARCH ms_route_registry")&&p.includes("route_id>?")));
    assert.ok(nextPlan.some(p=>p.includes("idx_ms_route_history_hub_route_snapshot")));
    const t0=performance.now();
    const expected=await oracle(f.direct,hub,start,end,cutoff);
    const t1=performance.now();
    const candidate=await queryMsDailyArchivePointer(f.env,hub,start,end,cutoff);
    const t2=performance.now();
    console.log("MS043_LOCAL_METRICS="+JSON.stringify({
      oracle_local_ms:Number((t1-t0).toFixed(3)),candidate_mock_wire_local_ms:Number((t2-t1).toFixed(3)),
      response_bytes:new TextEncoder().encode(JSON.stringify(candidate)).length,result_rows:candidate.total,
      page_statements:f.calls.filter(x=>x[0]===QUERIES.first||x[0]===QUERIES.next).length,
      mock_pipeline_requests:f.calls.length,first_plan:firstPlan,next_plan:nextPlan
    }));
    assert.equal(candidate.total,6003);same(scoped(candidate),scoped(expected));
    assert.equal(candidate.historyCompleteness,"SNAPSHOT_KEYSET_V1");
    assert.equal(f.active(),false);
    assert.equal(f.calls.filter(a=>a[0]===QUERIES.first||a[0]===QUERIES.next).length,6);
    assert.equal(f.calls.at(-1)[0],"ROLLBACK");
    assert.equal(validate(candidate,{branch:hub,start,end}),candidate);
    assert.throws(()=>validate({...candidate,historyCompleteness:"LIMIT_SENTINEL_V1"},{branch:hub,start,end}));
    await assert.rejects(queryMsDailyArchivePointer(f.direct,hub,start,end,cutoff),{code:"HISTORY_RESULT_LIMIT"});
  }finally{f.cleanup()}
});

test("MS043 concurrent newly backdated trip, correction, cancellation cannot mix pages",async()=>{
  const f=fixture(2100);
  try{
    const before=await oracle(f.direct,hub,start,end,cutoff);
    let wrote=false;
    f.setAfter(({sql})=>{
      if(sql!==QUERIES.first||wrote)return;
      wrote=true;f.add("ZZ-new",{snapshot:"2026-12-31T11:00:00Z"});
      f.add("R02000",{snapshot:"2026-12-31T13:00:00Z",payload:{actualDepartureAt:"2026-12-29T19:00:00Z"}});
      f.cancel.run("A","R02001","2026-12-31T15:00:00Z","fixture","new cancel",1);
    });
    const snapshot=await queryMsDailyArchivePointer(f.env,hub,start,end,cutoff);
    assert.equal(wrote,true);same(scoped(snapshot),scoped(before));
    const later=await queryMsDailyArchivePointer(f.env,hub,start,end,cutoff);
    assert.equal(later.total,before.total+1);
    assert.equal(later.rows.find(r=>r.id==="R02001").queueCancelReason,"new cancel");
    assert.notEqual(later.rows.find(r=>r.id==="R02000").businessDay,snapshot.rows.find(r=>r.id==="R02000").businessDay);
    assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 core completion parity: global legacy burst cannot be narrowed to selected ids",async()=>{
  const f=fixture(5);
  try{
    // Eight distinct routes with a legacy burst, only one within target day.
    for(let i=0;i<8;i++){
      const id="burst"+i;
      const time="2026-09-01T00:00:00.000Z";
      f.add(id,{payload:{attendanceType:"ปลายทาง",actualArrivalAt:i===0?"2026-12-30T19:00:00Z":"2026-09-01T0"+i+":00:00Z",
        unloadingState:2,unloadingCompletedAt:time,completionSource:"SCHEDULE"}});
    }
    f.add("schedule",{payload:{attendanceType:"ปลายทาง",actualArrivalAt:"2026-12-30T19:00:00Z",
      unloadingState:2,unloadingCompletedAt:"2026-12-31T01:00:00Z",completionSource:"SCHEDULE"}});
    f.add("transition",{snapshot:"2026-12-31T01:00:00Z",payload:{attendanceType:"ปลายทาง",actualArrivalAt:"2026-12-30T19:00:00Z",unloadingState:1}});
    f.add("transition",{payload:{attendanceType:"ปลายทาง",actualArrivalAt:"2026-12-30T19:00:00Z",unloadingState:2,unloadingCompletedAt:"2026-12-31T02:00:00Z"}});
    const expected=await coreOracle(f.direct,actor,hub,start,end,cutoff);
    const candidate=await coreCandidate(f.env,actor,hub,start,end,cutoff);
    same(scoped(candidate),scoped(expected));
    same(scoped(await coreCandidate(f.direct,actor,hub,start,end,cutoff)),scoped(expected));
    assert.equal(candidate.rows.find(r=>r.id==="burst0").unloadingCompletedAt,"");
    assert.equal(candidate.rows.find(r=>r.id==="schedule").completionObservedLive,true);
    assert.equal(candidate.rows.find(r=>r.id==="transition").completionObservedLive,true);
    assert.equal(f.calls.filter(x=>x[0]===QUERIES.completion).length,1);
    await assert.rejects(coreCandidate(f.env,{branches:[]},"A",start,end,cutoff),{code:"FORBIDDEN"});
  }finally{f.cleanup()}
});

test("MS043 exact page boundary requires explicit end sentinel; empty not confused with missing wire",async()=>{
  const f=fixture(1024);
  try{
    const result=await queryMsDailyArchivePointer(f.env,hub,start,end,cutoff);
    assert.equal(result.total,1024);
    assert.equal(f.calls.filter(x=>x[0]===QUERIES.next).length,1);
    const empty=await queryMsDailyArchivePointer(f.env,"Z",start,end,cutoff);
    assert.equal(empty.total,0);assert.equal(empty.complete,true);
    f.setMutate(({sql,res})=>{if(sql===QUERIES.first)res.rows=[];return res});
    await assert.rejects(queryMsDailyArchivePointer(f.env,"Z",start,end,cutoff),{code:"HISTORY_SNAPSHOT_INCOMPLETE"});
    assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 malformed or truncated page / oversized payload produce no partial report",async()=>{
  const f=fixture(1200);
  try{
    f.setMutate(({sql,res})=>{if(sql===QUERIES.next)res.rows.pop();return res});
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_PAGE_COUNT"});
    assert.equal(f.active(),false);assert.equal(f.calls.at(-1)[0],"ROLLBACK");
    f.setMutate(null);
    f.add("large",{payload:{blob:"x".repeat(LIMITS.rawRowBytes)}});
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_ROW_BYTES"});
    assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 provider metric missing abort and cleanup, no retry/fallback",async()=>{
  const f=fixture(100);
  try{
    f.setMutate(({sql,res})=>{if(sql===QUERIES.first)delete res.rows_read;return res});
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_METRICS_UNKNOWN"});
    assert.equal(f.calls.filter(x=>x[0]===QUERIES.first).length,1);
    assert.equal(f.calls.at(-1)[0],"ROLLBACK");assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 not-ready and forbidden scopes do not fan out to core fallback",async()=>{
  const f=fixture(4);
  try{
    const request=new Request("https://fixture.invalid/api?action=msDailyArchive&branch=A&start="+start+"&end="+end);
    const deny=await maybeHandleMsDailyArchivePointer(request,f.env,null,{fetch:async()=>new Response("denied",{status:403})});
    assert.equal(deny.status,403);assert.equal(f.calls.length,0);
    f.writer.exec("UPDATE ms_route_latest_meta SET ready=0");
    const reply=await maybeHandleMsDailyArchivePointer(request,f.env,null,{fetch:async()=>new Response("ok",{status:200})});
    assert.equal(reply.status,503);
    assert.equal((await reply.json()).code,"HISTORY_SNAPSHOT_POINTER_NOT_READY");
    assert.equal(f.calls.filter(x=>x[0]===QUERIES.first).length,0);
    assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 failed middle page is all-or-nothing; later independent snapshot can recover",async()=>{
  const f=fixture(2100);
  try{
    let fails=true;
    f.setMutate(({sql,res})=>{if(fails&&sql===QUERIES.next)res.rows.pop();return res});
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_PAGE_COUNT"});
    assert.equal(f.active(),false);assert.equal(f.calls.at(-1)[0],"ROLLBACK");
    fails=false;
    f.add("ZZ-added-after-failure");
    const recovered=await queryMsDailyArchivePointer(f.env,hub,start,end,cutoff);
    assert.equal(recovered.total,2101);
    const expected=await oracle(f.direct,hub,start,end,cutoff);
    same(scoped(recovered),scoped(expected));assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

test("MS043 explicit report cap 10000 rejects entire overflow",async()=>{
  const f=fixture(10001);
  try{
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_RESULT_LIMIT"});
    assert.equal(f.active(),false);
  }finally{f.cleanup()}
});

// Fault cases use the actual transport with injected provider-like response,
// no network and no mutation to global original-adapter guard state.
function transportOptions(fetchImpl,observed=[]){
  return {url:"https://fixture.invalid",authToken:"fixture-only",fetchImpl,
    assertReadAllowed(){},observeStatement(r){observed.push(r)},observeRead(){},providerError(){},onRequest(){},onError(){}};
}
const ok=(r={cols:[],rows:[],rows_read:0,rows_written:0,affected_row_count:0})=>({type:"ok",response:{type:"execute",result:r}});
const response=(baton,results,base_url=null)=>new Response(JSON.stringify({baton,results,base_url}));
test("MS043 endpoint change forbidden, no token reroute or old-baton retry",async()=>{
  let calls=0;
  await assert.rejects(withMs043ReadSnapshot(transportOptions(async(url,opt)=>{
    calls++;assert.equal(url,"https://fixture.invalid/v2/pipeline");assert.equal(opt.redirect,"error");
    return response("first", [ok()], "https://different.invalid");
  }),async()=>assert.fail("must not open task")),{code:"HISTORY_SNAPSHOT_ENDPOINT"});
  assert.equal(calls,1);
});
test("MS043 HTTP failure after BEGIN invalidates baton; no retries or fresh transaction",async()=>{
  const f=fixture(4);let calls=0;
  try{
    const opts=transportOptions(async(url,opt)=>{
      calls++;
      if(calls===2)return new Response('{"error":{"message":"reads blocked"}}',{status:429});
      return f.fetchImpl(url,opt);
    });
    await assert.rejects(withMs043ReadSnapshot(opts,q=>q("ready",[])),{code:"HISTORY_SNAPSHOT_PROVIDER_ERROR"});
    assert.equal(calls,2);
  }finally{f.cleanup()}
});
test("MS043 failed close cannot release an otherwise complete result nor retry cleanup",async()=>{
  const f=fixture(3);let calls=0;
  try{
    const opts=transportOptions(async(url,opt)=>{
      calls++;
      if(JSON.parse(opt.body).requests[0].stmt?.sql==="ROLLBACK")return response("badclose",[{type:"error",error:{message:"rejected"}},{type:"ok",response:{type:"close"}}]);
      return f.fetchImpl(url,opt);
    });
    await assert.rejects(withMs043ReadSnapshot(opts,async q=>{await q("ready",[]);return {complete:true}}),{code:"HISTORY_SNAPSHOT_PROVIDER_ERROR"});
    assert.equal(calls,3);
  }finally{f.cleanup()}
});
test("MS043 hard wire cap and stale baton fail closed",async()=>{
  let calls=0;
  await assert.rejects(withMs043ReadSnapshot(transportOptions(async()=>{
    calls++;return new Response("x".repeat(LIMITS.wireBytes+1));
  }),async()=>assert.fail("must not execute")),{code:"HISTORY_SNAPSHOT_WIRE_BYTES"});
  assert.equal(calls,1);
  calls=0;
  await assert.rejects(withMs043ReadSnapshot(transportOptions(async()=>{
    calls++;return response("same",[ok()]);
  }),q=>q("ready",[])),{code:"HISTORY_SNAPSHOT_STREAM"});
  assert.equal(calls,2);
});
test("MS043 slow provider query aborts at deadline, no stale-baton retry",async()=>{
  const realNow=Date.now;let clock=realNow(),calls=0;
  Date.now=()=>clock;
  try{
    const opts=transportOptions(async(_url,opt)=>{
      calls++;
      if(calls===1)return response("begin-baton",[ok()]);
      // Simulate network that honors AbortSignal exactly, no 20s wall wait.
      return new Promise((resolve,reject)=>{
        if(opt.signal.aborted)reject(Error("aborted"));
        else opt.signal.addEventListener("abort",()=>reject(Error("aborted")),{once:true});
      });
    });
    await assert.rejects(withMs043ReadSnapshot(opts,async q=>{
      clock+=LIMITS.timeoutMs-1;
      await q("ready",[]);
      return {complete:true};
    }),{code:"HISTORY_SNAPSHOT_TIMEOUT"});
    assert.equal(calls,2);
  }finally{Date.now=realNow;}
});
test("MS043 aggregate quota interlock counts smaller pages and blocks next request",async()=>{
  const f=fixture(2100);
  try{
    f.setMutate(({sql,res})=>{if(sql===QUERIES.first||sql===QUERIES.next)res.rows_read=60000;return res});
    const before=tursoRuntimeDiagnostics().heavyReadEvents;
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_READ_LIMIT"});
    assert.equal(f.calls.filter(x=>x[0]===QUERIES.first||x[0]===QUERIES.next).length,2);
    assert.equal(f.calls.at(-1)[0],"ROLLBACK");assert.equal(f.active(),false);
    assert.ok(tursoRuntimeDiagnostics().heavyReadEvents>before);
    let previous=f.calls.length;
    await assert.rejects(queryMsDailyArchivePointer(f.env,hub,start,end,cutoff),{code:"HISTORY_SNAPSHOT_READ_GUARD"});
    assert.equal(f.calls.length,previous);
  }finally{f.cleanup()}
});
