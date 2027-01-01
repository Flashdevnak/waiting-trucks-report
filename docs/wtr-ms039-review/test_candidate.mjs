import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync,readdirSync} from "node:fs";
import {resolve,join} from "node:path";
import {pathToFileURL} from "node:url";
import {createHash} from "node:crypto";
import {DatabaseSync} from "node:sqlite";
import vm from "node:vm";
import {prepare,patchPointer,patchCore,patchFrontend} from "./patch_candidate.mjs";

const BASE=resolve(process.env.MS039_BASE_STAGE||"");
const CANDIDATE=resolve(process.env.MS039_REVIEW_STAGE||"");
const ROOT=resolve(BASE,"../..");
const pin=JSON.parse(readFileSync(new URL("./candidate-contract.json",import.meta.url),"utf8"));
const file=(root,p)=>readFileSync(join(root,p),"utf8");
const hash=b=>createHash("sha256").update(b).digest("hex");
const baselinePointer=await import(pathToFileURL(join(BASE,"src/ms-history-pointer-v1.js")));
const pointer=await import(pathToFileURL(join(CANDIDATE,"src/ms-history-pointer-v1.js")));
const truth=await import(pathToFileURL(join(CANDIDATE,"src/ms-operational-truth-v1.js")));
const HUB="TEST-HUB",DAY="2026-12-31",ASOF="2026-12-31T16:59:59.999Z";
const rowAt="2026-12-31T03:00:00.000Z";
const actor={role:"operator",branches:[HUB]};
const coreAuth=(allowed=true)=>({fetch:async()=>new Response(JSON.stringify({ok:allowed}),{status:allowed?200:403,headers:{"Content-Type":"application/json"}})});
function fixture(n=0){
 const db=new DatabaseSync(":memory:");
 for(const name of readdirSync(join(ROOT,"worker/migrations")).filter(x=>/^\d+.*\.sql$/.test(x)).sort())
   db.exec(file(ROOT,"worker/migrations/"+name));
 db.exec("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,1)");
 const reg=db.prepare("INSERT INTO ms_route_registry(hub,route_id,first_seen_at) VALUES(?,?,?)");
 const hist=db.prepare("INSERT INTO ms_route_history(history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?)");
 function add(id,at=rowAt,payload={},hub=HUB,snapshot=at){
   reg.run(hub,id,snapshot);
   hist.run("history-"+hub+"-"+id,id,hub,"FIRST_SEEN",snapshot,JSON.stringify({id,hub,attendanceType:"ปลายทาง",
      actualArrivalAt:at,scheduleTbrArrivalAt:at,unloadingState:1,...payload}),"fixture");
 }
 db.exec("BEGIN");
 for(let i=0;i<n;i++)add("r"+String(i).padStart(5,"0"));
 db.exec("COMMIT");
 const calls=[];
 const DB={prepare(sql){
   assert.match(sql,/^\s*(SELECT|WITH)\b/i,"read-only SQL");
   return {bind:(...args)=>({all:async()=>{calls.push({sql,args});return {results:db.prepare(sql).all(...args)};},
      first:async()=>{calls.push({sql,args});return db.prepare(sql).get(...args)||null;}}),
      first:async()=>{calls.push({sql,args:[]});return db.prepare(sql).get()||null;}}
 }};
 return {db,add,calls,env:{DB},close:()=>db.close()};
}
const req=(start=DAY,end=DAY,asOf="",hub=HUB)=>new Request("https://dev.example/api?"+new URLSearchParams({action:"msDailyArchive",branch:hub,start,end,...(asOf?{asOf}:{})}));
function excerpt(s,start,end){
 const a=s.indexOf(start),b=s.indexOf(end,a+start.length);
 assert.ok(a>=0&&b>a,start);return s.slice(a,b);
}
function coreFunction(root){
 const s=file(root,"src/index.js");
 const ctx=vm.createContext({Date,Map,Set,JSON,String,Number,Error,Boolean,Array,Object,
   MS_CANONICAL_BUSINESS_DAY_SQL:truth.MS_CANONICAL_BUSINESS_DAY_SQL,canonicalMsBusinessDay:truth.canonicalMsBusinessDay});
 vm.runInContext(excerpt(s,"function access(hub, actor) {","function mustAdmin")+
   excerpt(s,"function fail(message, code =","function cors()")+
   excerpt(s,"function thaiDateBoundary(value, endOfDay) {","// MS_HAR_BROWSER_CONTEXT_V1")+
   excerpt(s,"async function verifiedCompletionRouteIds(","async function ensureMsCompletionRepair(")+
   excerpt(s,"async function msDailyArchive(env, actor, hub,","\nasync function msArchiveTotal")+
   "\nglobalThis.run=msDailyArchive;",ctx);
 return ctx.run;
}
const core=coreFunction(CANDIDATE), oldCore=coreFunction(BASE);
const getReport=(f,start=DAY,end=DAY,asof=ASOF)=>pointer.queryMsDailyArchivePointer(f.env,HUB,start,end,asof);
const throwsCode=(code,status)=>e=>e.code===code&&e.status===status;

test("exact stage input and output pins; three changed files only",()=>{
 assert.deepEqual(prepare(BASE).outputSha256,pin.outputs);
 const diffs=[];
 for(const dir of ["assets","src"]){
   assert.deepEqual(readdirSync(join(BASE,dir)).sort(),readdirSync(join(CANDIDATE,dir)).sort());
   for(const p of readdirSync(join(BASE,dir))){
     const path=dir+"/"+p,a=readFileSync(join(BASE,path)),b=readFileSync(join(CANDIDATE,path));
     if(hash(a)!==hash(b))diffs.push(path);
   }
 }
 assert.deepEqual(diffs.sort(),Object.keys(pin.outputs).sort());
 for(const [p,h] of Object.entries(pin.outputs))assert.equal(hash(readFileSync(join(CANDIDATE,p))),h);
});
test("review patch refuses drift, second application and missing anchor",()=>{
 assert.throws(()=>prepare(CANDIDATE),/BASELINE/);
 assert.throws(()=>patchPointer("unexpected source"),/ANCHOR/);
 assert.throws(()=>patchCore("unexpected source"),/SECTION/);
 assert.throws(()=>patchFrontend("unexpected source"),/ANCHOR/);
});
test("unchanged cards/live cadence and visible export/capture code",()=>{
 const a=file(BASE,"assets/ms.js"),b=file(CANDIDATE,"assets/ms.js");
 for(const [start,end] of [
   ["function applyLiveResult(","function resetArchiveState()"],
   ["function exportCurrent() {","async function exportHistory()"],
   ["function dedupeRoutes(","function exportRow("],
 ]){
   // The new helper is inserted immediately before resetArchiveState; compare
   // original live function through the pre-helper boundary.
   if(start==="function applyLiveResult("){
     const pre=excerpt(a,start,end);
     assert.equal(excerpt(b,start,"// MS039_HISTORY_COMPLETENESS_SENTINEL_V1"),pre);
   } else assert.equal(excerpt(a,start,end),excerpt(b,start,end));
 }
 assert.equal(file(BASE,"assets/ms-report.js"),file(CANDIDATE,"assets/ms-report.js"));
});
test("pointer baseline reproduces 5001 -> 5000 falsely complete; candidate 413",async()=>{
 const f=fixture(5001);
 try{
   const old=await baselinePointer.queryMsDailyArchivePointer(f.env,HUB,DAY,DAY,ASOF);
   assert.equal(old.total,5000);assert.equal(old.complete,true);
   f.calls.length=0;
   await assert.rejects(getReport(f),throwsCode("HISTORY_RESULT_LIMIT",413));
   assert.equal(f.calls.length,2);
   assert.match(f.calls[0].sql,/LIMIT 5001/);
   const res=await pointer.maybeHandleMsDailyArchivePointer(req(),f.env,{},coreAuth());
   assert.equal(res.status,413);
   const body=await res.json();assert.equal(body.code,"HISTORY_RESULT_LIMIT");assert.equal(body.ok,false);assert.equal(body.data,undefined);
 }finally{f.close()}
});
test("core baseline reproduces silent cap; candidate stops before completion read",async()=>{
 const f=fixture(5001);
 try{
   const old=await oldCore(f.env,actor,HUB,DAY,DAY);
   assert.equal(old.total,5000);assert.equal(old.complete,true);
   f.calls.length=0;
   await assert.rejects(core(f.env,actor,HUB,DAY,DAY),throwsCode("HISTORY_RESULT_LIMIT",413));
   assert.equal(f.calls.length,2);
   assert.match(f.calls[0].sql,/LIMIT 5001/);
 }finally{f.close()}
});
test("exact 5000 accepted by both paths, original rows and order retained",async()=>{
 const f=fixture(5000);
 try{
  const a=await getReport(f),b=await core(f.env,actor,HUB,DAY,DAY);
  assert.equal(a.total,5000);assert.equal(b.total,5000);
  assert.equal(a.historyCompleteness,"LIMIT_SENTINEL_V1");assert.equal(b.historyCompleteness,"LIMIT_SENTINEL_V1");
  assert.equal(JSON.stringify(a.rows.map(x=>x.id)),JSON.stringify(b.rows.map(x=>x.id)));
  assert.equal(a.rows[0].id,"r04999");assert.equal(a.complete,true);
 }finally{f.close()}
});
test("authoritative empty success distinct from failed read",async()=>{
 const f=fixture();
 try{
  assert.equal((await getReport(f)).total,0);
  assert.equal((await core(f.env,actor,HUB,DAY,DAY)).historyCompleteness,"LIMIT_SENTINEL_V1");
 }finally{f.close()}
});
test("seven inclusive days: verify baseline fallback defect, both candidate paths accept",async()=>{
 const f=fixture(1);
 try{
   await assert.rejects(oldCore(f.env,actor,HUB,"2026-12-25",DAY),throwsCode("DATE_RANGE_TOO_LARGE",400));
   const a=await core(f.env,actor,HUB,"2026-12-25",DAY);
   const resp=await pointer.maybeHandleMsDailyArchivePointer(req("2026-12-25",DAY),f.env,{},coreAuth());
   assert.equal(resp.status,200);assert.equal((await resp.json()).data.total,1);
   assert.equal(a.total,1);assert.equal(a.asOf,ASOF);
 }finally{f.close()}
});
test("eight days rejected without history query in either path",async()=>{
 const f=fixture(1);
 try{
  await assert.rejects(core(f.env,actor,HUB,"2026-12-24",DAY),throwsCode("DATE_RANGE_TOO_LARGE",400));
  const response=await pointer.maybeHandleMsDailyArchivePointer(req("2026-12-24",DAY),f.env,{},coreAuth());
  assert.equal(response.status,400);assert.equal(f.calls.length,0);
 }finally{f.close()}
});
test("invalid calendar date, reversed range, invalid asOf rejected without history",async()=>{
 const f=fixture(1);
 try{
  for(const [start,end] of [["2026-02-30","2026-03-01"],[DAY,"2026-12-30"]]){
    await assert.rejects(core(f.env,actor,HUB,start,end),throwsCode("INVALID_DATE_RANGE",400));
    assert.equal((await pointer.maybeHandleMsDailyArchivePointer(req(start,end),f.env,{},coreAuth())).status,400);
  }
  await assert.rejects(core(f.env,actor,HUB,DAY,DAY,"not-a-date"),throwsCode("INVALID_HISTORY_AS_OF",400));
  assert.equal((await pointer.maybeHandleMsDailyArchivePointer(req(DAY,DAY,"not-a-date"),f.env,{},coreAuth())).status,400);
  assert.equal(f.calls.length,0);
 }finally{f.close()}
});
test("last 999 ms of Bangkok day preserved in fallback, no next-day observation",async()=>{
 const f=fixture();
 try{
   f.add("end-ms",rowAt,{},HUB,ASOF);
   f.add("next-ms",rowAt,{},HUB,"2026-12-31T17:00:00.000Z");
   const a=await core(f.env,actor,HUB,DAY,DAY),b=await getReport(f);
   assert.equal(a.asOf,ASOF);assert.equal(JSON.stringify(a.rows.map(x=>x.id)),'["end-ms"]');
   assert.equal(JSON.stringify(b.rows.map(x=>x.id)),'["end-ms"]');
 }finally{f.close()}
});
test("explicit asOf preserved by both paths and final core dispatch forwards parameter",async()=>{
 const f=fixture();
 try{
  f.add("observed-early",rowAt,{},HUB,"2026-12-31T04:00:00.000Z");
  f.add("observed-late",rowAt,{},HUB,"2026-12-31T08:00:00.000Z");
  const cutoff="2026-12-31T06:00:00.000Z";
  const a=await core(f.env,actor,HUB,DAY,DAY,cutoff),b=await getReport(f,DAY,DAY,cutoff);
  assert.equal(a.asOf,cutoff);assert.equal(JSON.stringify(a.rows.map(x=>x.id)),'["observed-early"]');
  assert.equal(JSON.stringify(b.rows.map(x=>x.id)),'["observed-early"]');
  assert.match(excerpt(file(CANDIDATE,"src/index.js"),'  if (action === "msDailyArchive") {','  if (action === "msHistory")'),/url\.searchParams\.get\("asOf"\)/);
 }finally{f.close()}
});
test("meta unready delegates; forbidden HUB issues no history SQL",async()=>{
 const f=fixture(1);
 try{
  f.db.exec("UPDATE ms_route_latest_meta SET ready=0");
  assert.equal(await pointer.maybeHandleMsDailyArchivePointer(req(),f.env,{},coreAuth()),null);
  f.calls.length=0;
  const x=await pointer.maybeHandleMsDailyArchivePointer(req(),f.env,{},coreAuth(false));
  assert.equal(x.status,403);assert.equal(f.calls.length,0);
  await assert.rejects(core(f.env,{role:"operator",branches:[]},HUB,DAY,DAY),throwsCode("FORBIDDEN",403));
  assert.equal(f.calls.length,0);
 }finally{f.close()}
});
test("bad/mismatched projection cannot claim complete on either path",async()=>{
 const f=fixture();
 try{
   f.add("wrong-hub",rowAt,{hub:"OTHER"});
   await assert.rejects(getReport(f),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
   await assert.rejects(core(f.env,actor,HUB,DAY,DAY),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
   const res=await pointer.maybeHandleMsDailyArchivePointer(req(),f.env,{},coreAuth());
   assert.equal(res.status,503);assert.equal((await res.json()).code,"HISTORY_RESULT_INCOMPLETE");
 }finally{f.close()}
});
test("duplicate projected route IDs rejected by both paths",async()=>{
 const f=fixture();
 try{
   f.add("a",rowAt,{id:"same"});f.add("b",rowAt,{id:"same"});
   await assert.rejects(getReport(f),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
   await assert.rejects(core(f.env,actor,HUB,DAY,DAY),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
 }finally{f.close()}
});
test("invalid DB result shape does not become empty-success",async()=>{
 const env={DB:{prepare:()=>({bind:()=>({all:async()=>({})})})}};
 await assert.rejects(pointer.queryMsDailyArchivePointer(env,HUB,DAY,DAY,ASOF),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
 await assert.rejects(core(env,actor,HUB,DAY,DAY),throwsCode("HISTORY_RESULT_INCOMPLETE",503));
});

function frontHarness(){
 const s=file(CANDIDATE,"assets/ms.js");
 const state={auth:{token:"fixture-token"},branch:HUB,dateFrom:DAY,dateTo:DAY,archiveRows:[],archiveTotal:0,archiveLoaded:false,
    archiveRangeKey:"",archiveView:false,rows:[],currentRows:[],queue:"queue",cancelledRouteIds:new Set()};
 const elems={"date-from":{value:DAY},"date-to":{value:DAY},"queue-filter":{value:"queue"}};
 const calls=[],toasts=[],downloads=[];
 let responder=(scope)=>response(scope);
 const ctx=vm.createContext({state,Date,Map,Set,Number,String,JSON,Boolean,Object,Array,Error,
   nf:new Intl.NumberFormat("en-US"),displayDateToIso:v=>v,el:name=>elems[name],
   bangkokDateValue:()=>DAY,apiGetOnce:async(action,scope)=>{assert.equal(action,"msDailyArchive");calls.push({...scope});return responder(scope);},
   archiveLoadTimer:null,archiveLoadPromise:null,clearTimeout:()=>{},fillFilters:()=>{},render:()=>{},
   toast:(message,error)=>toasts.push({message,error}),downloadRows:(name,rows)=>downloads.push({name,rows}),exportRow:x=>x,
   archiveTotalPromise:null,completedTodayLoadPromise:null,completedTodayHydratedKey:"",completedTodayHydratedLiveTotal:-1,
   completedTodayNeedsRefresh:false,completedTodayRetryAt:0,cancelledTodayLoadPromise:null,cancelledTodayHydratedKey:""});
 const code=excerpt(s,"// MS039_HISTORY_COMPLETENESS_SENTINEL_V1: accepted daily-history scope","function scheduleArchiveLoad(")+
   excerpt(s,"async function ensureArchiveLoaded(","\nfunction mergeLatest(")+
   excerpt(s,"async function loadRange() {","\nlet rangeTimer;")+
   excerpt(s,"async function exportHistory() {","\nfunction dedupeRoutes(")+
   "\nglobalThis.fns={loadRange,exportHistory,ensureArchiveLoaded,resetArchiveState,ms039AcceptedArchive,ms039Scope};";
 vm.runInContext(code,ctx);
 return {state,elems,calls,toasts,downloads,fn:ctx.fns,setResponder:x=>{responder=x},scope:()=>({branch:state.branch,start:elems["date-from"].value,end:elems["date-to"].value})};
}
function response(scope,rows=[{id:"r1",hub:scope.branch}],extra={}){
 return {branch:scope.branch,start:scope.start,end:scope.end,complete:true,historyCompleteness:"LIMIT_SENTINEL_V1",
  historyMode:"POINT_IN_TIME",asOf:ASOF,total:rows.length,rows,...extra};
}
function deferred(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject}}
test("accepted range plus export reuses exact receipt without extra API",async()=>{
 const h=frontHarness();
 await h.fn.loadRange();await h.fn.exportHistory();
 assert.equal(h.calls.length,1);assert.equal(h.downloads.length,1);assert.equal(h.downloads[0].rows.length,1);
 assert.equal(h.state.archiveLoaded,true);assert.equal(h.state.archiveTotal,1);
});
test("explicit historical export without accepted result reads once and validates",async()=>{
 const h=frontHarness();await h.fn.exportHistory();
 assert.equal(h.calls.length,1);assert.equal(h.downloads.length,1);assert.equal(h.state.archiveLoaded,true);
});
test("zero results require true complete zero, no fabricated zero",async()=>{
 const h=frontHarness();h.setResponder(s=>response(s,[]));
 await h.fn.loadRange();await h.fn.exportHistory();
 assert.equal(h.state.archiveTotal,0);assert.equal(h.calls.length,1);assert.equal(h.downloads[0].rows.length,0);
});
test("overflow typed failure preserves prior accepted table and blocks stale same-scope export",async()=>{
 const h=frontHarness();await h.fn.loadRange();const prior=h.state.rows;
 h.setResponder(()=>{throw Object.assign(new Error("ข้อมูลช่วงวันที่เกิน 5,000 รายการ"),{code:"HISTORY_RESULT_LIMIT"})});
 await h.fn.loadRange();assert.equal(h.state.rows,prior);
 await h.fn.exportHistory();assert.equal(h.downloads.length,0);assert.equal(h.calls.length,3);
 assert.ok(h.toasts.some(t=>t.error===true));
});
test("front rejects old-worker missing sentinel and all malformed/incomplete scopes",async()=>{
 const mutations=[
  s=>response(s,undefined,{historyCompleteness:undefined}),
  s=>response(s,undefined,{complete:false}),
  s=>response(s,undefined,{total:0}),
  s=>response(s,undefined,{total:"1"}),
  s=>response(s,undefined,{branch:"OTHER"}),
  s=>response(s,undefined,{end:"2027-01-01"}),
  s=>response(s,undefined,{asOf:"bad"}),
  s=>response(s,undefined,{historyMode:"CURRENT"}),
  s=>response(s,[{id:"x",hub:"OTHER"}]),
  s=>response(s,[{id:"x",hub:s.branch},{id:"x",hub:s.branch}]),
  s=>response(s,Array.from({length:5001},(_,i)=>({id:String(i),hub:s.branch}))),
 ];
 for(const mutate of mutations){
  const h=frontHarness();h.setResponder(mutate);
  await h.fn.exportHistory();assert.equal(h.downloads.length,0);assert.equal(h.state.archiveLoaded,false);assert.equal(h.calls.length,1);
 }
});
test("same-scope concurrent ensure and export coalesce one request",async()=>{
 const h=frontHarness(),d=deferred();h.setResponder(()=>d.promise);
 const a=h.fn.ensureArchiveLoaded(true),b=h.fn.exportHistory();
 assert.equal(h.calls.length,1);d.resolve(response(h.scope()));
 assert.equal(await a,true);await b;
 assert.equal(h.calls.length,1);assert.equal(h.downloads.length,1);
});
test("late different date cannot overwrite later accepted range",async()=>{
 const h=frontHarness(),a=deferred(),b=deferred();
 h.setResponder(s=>s.start===DAY?a.promise:b.promise);
 const first=h.fn.loadRange();
 h.elems["date-from"].value="2027-01-01";h.elems["date-to"].value="2027-01-01";
 const second=h.fn.loadRange();
 b.resolve(response(h.scope(),[{id:"new",hub:HUB}]));await second;
 a.resolve(response({branch:HUB,start:DAY,end:DAY},[{id:"old",hub:HUB}]));await first;
 assert.equal(h.state.rows[0].id,"new");assert.equal(h.state.dateFrom,"2027-01-01");
});
test("late response after token replacement cannot export",async()=>{
 const h=frontHarness(),d=deferred();h.setResponder(()=>d.promise);
 const work=h.fn.exportHistory();h.state.auth.token="new-fixture-token";
 d.resolve(response(h.scope()));await work;assert.equal(h.downloads.length,0);
});
test("late response after HUB or reset cannot populate archive",async()=>{
 for(const reset of [false,true]){
   const h=frontHarness(),d=deferred();h.setResponder(()=>d.promise);
   const work=h.fn.loadRange();
   if(reset)h.fn.resetArchiveState();else h.state.branch="OTHER";
   d.resolve(response({branch:HUB,start:DAY,end:DAY}));await work;
   assert.equal(h.state.archiveLoaded,false);assert.equal(h.downloads.length,0);
 }
});
test("live card replacement invalidates history receipt; explicit export reads exact range once",async()=>{
 const h=frontHarness();await h.fn.loadRange();
 h.state.archiveRows=[{id:"live",hub:HUB}];
 h.setResponder(s=>response(s,[{id:"authoritative",hub:HUB}]));
 await h.fn.exportHistory();assert.equal(h.calls.length,2);assert.equal(h.downloads[0].rows[0].id,"authoritative");
});
test("eight-day UI range rejected before API",async()=>{
 const h=frontHarness();h.elems["date-from"].value="2026-12-24";
 await h.fn.loadRange();assert.equal(h.calls.length,0);
});
test("late ensure response during date input change cannot replace new accepted dates",async()=>{
 const h=frontHarness(),a=deferred(),b=deferred();
 h.setResponder(s=>s.start===DAY?a.promise:b.promise);
 const first=h.fn.ensureArchiveLoaded(true);
 h.elems["date-from"].value="2027-01-01";h.elems["date-to"].value="2027-01-01";
 const second=h.fn.ensureArchiveLoaded(true);
 b.resolve(response(h.scope(),[{id:"new",hub:HUB}]));assert.equal(await second,true);
 a.resolve(response({branch:HUB,start:DAY,end:DAY},[{id:"old",hub:HUB}]));assert.equal(await first,false);
 assert.equal(h.state.rows[0].id,"new");assert.equal(h.state.dateFrom,"2027-01-01");
 assert.equal(h.toasts.length,0);
});
test("late export after changing dates without starting a search cannot download",async()=>{
 const h=frontHarness(),d=deferred();h.setResponder(()=>d.promise);
 const first=h.fn.exportHistory();
 h.elems["date-from"].value="2027-01-01";h.elems["date-to"].value="2027-01-01";
 d.resolve(response({branch:HUB,start:DAY,end:DAY}));await first;
 assert.equal(h.downloads.length,0);assert.equal(h.state.archiveLoaded,false);assert.equal(h.toasts.length,0);
});
test("invalid ranges cannot start an implicit archive lookup or historical export",async()=>{
 for (const start of ["2026-12-24","2026-12-32","2027-01-01"]) {
  const h=frontHarness();h.elems["date-from"].value=start;
  assert.equal(await h.fn.ensureArchiveLoaded(true),false);await h.fn.exportHistory();
  assert.equal(h.calls.length,0);assert.equal(h.downloads.length,0);
 }
});
