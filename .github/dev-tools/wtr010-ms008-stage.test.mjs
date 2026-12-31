import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {applyWtr010Stage} from './patch-wtr010-ms008-stage.mjs';
const base=process.env.WTR010_BASELINE_WORKER,expected=process.env.WTR010_CANDIDATE_WORKER;
if(!base||!expected)throw Error('WTR010_BASELINE_WORKER and WTR010_CANDIDATE_WORKER required');
const dir=path.dirname(fileURLToPath(import.meta.url));
const digest=b=>createHash('sha256').update(b).digest('hex');
function inventory(w){
 const out={};
 for(const rel of ['.dev-assets','.dev-runtime/src']){
  const p=path.join(w,rel);
  for(const n of fs.readdirSync(p).sort()){
   const f=path.join(p,n),s=fs.lstatSync(f);
   out[rel+'/'+n]=s.isSymbolicLink()?'SYMLINK:'+fs.readlinkSync(f):digest(fs.readFileSync(f));
  }
 }
 return out;
}
const expectedInventory=inventory(expected),baselineInventory=inventory(base);
function fixture(t){
 const d=fs.mkdtempSync(path.join(os.tmpdir(),'wtr010-ms008-'));
 t.after(()=>fs.rmSync(d,{recursive:true,force:true}));
 const w=path.join(d,'worker');fs.mkdirSync(w);
 for(const rel of ['.dev-assets','.dev-runtime'])fs.cpSync(path.join(base,rel),path.join(w,rel),{recursive:true});
 return {d,w,a:path.join(w,'.dev-assets'),r:path.join(w,'.dev-runtime/src')};
}
function unchangedAfterRejected(f,run,re){
 const before=inventory(f.w);
 assert.throws(run,re);
 assert.deepEqual(inventory(f.w),before);
}
test('exact baseline stages 58 files, exact candidate rerun is idempotent',t=>{
 const f=fixture(t);
 assert.equal(applyWtr010Stage(f.a,f.r).status,'APPLIED');
 assert.deepEqual(inventory(f.w),expectedInventory);
 assert.equal(applyWtr010Stage(f.a,f.r).status,'ALREADY_APPLIED');
 assert.deepEqual(inventory(f.w),expectedInventory);
});
test('MS023A exact eight changed, three added, forty-seven preserved',()=>{
 const old=Object.keys(baselineInventory),next=Object.keys(expectedInventory);
 assert.equal(old.length,55);assert.equal(next.length,58);
 assert.deepEqual(old.filter(n=>baselineInventory[n]!==expectedInventory[n]).sort(),[
 '.dev-assets/ms.html','.dev-assets/ms.js','.dev-assets/ms-report.html','.dev-assets/ms-report.js','.dev-assets/style.css','.dev-runtime/src/bus-time-hot-lane-v14.js','.dev-runtime/src/index.js','.dev-runtime/src/turso-index.js'].sort());
 assert.equal(old.filter(n=>baselineInventory[n]===expectedInventory[n]).length,47);
 assert.equal(next.filter(n=>!(n in baselineInventory)).length,3);
 assert.equal(old.filter(n=>!(n in expectedInventory)).length,0);
});
test('wrong input hash rejects before writes',t=>{
 const f=fixture(t); fs.appendFileSync(path.join(f.a,'ms.js'),'\n');
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/BASELINE_FILE_SET_OR_BYTES/);
});
test('missing legacy file rejects before writes',t=>{
 const f=fixture(t);fs.unlinkSync(path.join(f.a,'proof.html'));
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/BASELINE_FILE_SET_OR_BYTES/);
});
test('unexpected extra runtime file rejects before writes',t=>{
 const f=fixture(t);fs.writeFileSync(path.join(f.r,'unexpected.js'),'export {};');
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/BASELINE_FILE_SET_OR_BYTES/);
});
test('partial candidate cannot be completed silently',t=>{
 const f=fixture(t);fs.copyFileSync(path.join(expected,'.dev-assets/ms.js'),path.join(f.a,'ms.js'));
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/BASELINE_FILE_SET_OR_BYTES/);
});
test('canonical src path cannot be targeted',t=>{
 const f=fixture(t);const canonical=path.join(f.w,'src');fs.mkdirSync(canonical);
 assert.throws(()=>applyWtr010Stage(f.a,canonical),/DEV_STAGE_PATH_REQUIRED/);
 assert.deepEqual(fs.readdirSync(canonical),[]);
});
test('symlink file rejected without modifying linked source',t=>{
 const f=fixture(t);const victim=path.join(f.a,'ms.js'),original=path.join(f.d,'outside.js');
 fs.renameSync(victim,original);fs.symlinkSync(original,victim);
 const bytes=fs.readFileSync(original);
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/NONREGULAR_STAGE_ENTRY/);
 assert.deepEqual(fs.readFileSync(original),bytes);
});
test('hardlink rejected before any output write',t=>{
 const f=fixture(t);fs.linkSync(path.join(f.r,'index.js'),path.join(f.d,'outside.js'));
 unchangedAfterRejected(f,()=>applyWtr010Stage(f.a,f.r),/UNSAFE_FILE/);
});
test('mismatched new module source aborts before any output write',async t=>{
 const f=fixture(t);const stageDir=path.join(f.d,'tools');fs.mkdirSync(stageDir);
 fs.copyFileSync(path.join(dir,'patch-wtr010-ms008-stage.mjs'),path.join(stageDir,'patch-wtr010-ms008-stage.mjs'));
 fs.cpSync(path.join(dir,'wtr010-ms008'),path.join(stageDir,'wtr010-ms008'),{recursive:true});
 fs.appendFileSync(path.join(stageDir,'wtr010-ms008/wtr010-proof-gate-v1.js'),'\n');
 const m=await import(pathToFileURL(path.join(stageDir,'patch-wtr010-ms008-stage.mjs')).href);
 unchangedAfterRejected(f,()=>m.applyWtr010Stage(f.a,f.r),/OUTPUT_PIN/);
});

// MS010: exact staged operational observation regression; no provider calls.
import vm from 'node:vm';
{
const root=path.join(expected,'.dev-runtime/src');
const load=async n=>import(pathToFileURL(path.join(root,n)).href);
const {wtr010ProjectRoute,wtr010ProjectBus}=await load('wtr010-live-review-v1.js');
const {wtr010RouteCoverage,wtr010PageMeta,wtr010BusPage,wtr010BuildSourceEvidence,wtr010PublicSourceEvidence,wtr010MergeSourceEvidence}=await load('wtr010-source-evidence-v1.js');
const {extractBusTbrAtV28}=await load('bus-time-hot-lane-v14.js');
const {msDate}=await load('index.js');
const source=fs.readFileSync(path.join(root,'index.js'),'utf8');
const map=vm.runInNewContext(source.slice(source.indexOf('function mapMsRow('),source.indexOf('export function msDate('))+'\nmapMsRow',{msDate});
const frontend=fs.readFileSync(path.join(expected,'.dev-assets/ms.js'),'utf8');
const meta=(page,total,rawItems,observedAt)=>wtr010PageMeta({page,total,rawItems,responsePage:page,responseSize:100,observedAt});
const at=Date.parse('2026-12-30T01:00:00+07:00'), hub='NE1';
const make=(r,b,{routeTime=at,busTime=at,now=at,accepted=true,current,ambiguousKeys,total=r.length,start=at-86400000,end=at+86400000}={})=>{
  const pages=[];for(let i=0;i<Math.max(1,Math.ceil(r.length/100));i++)pages.push(meta(i+1,total,r.slice(i*100,i*100+100),routeTime));
  const coverage=wtr010RouteCoverage({pages,rows:r,start,end,projectRoute:map});
  const bus=new Map();bus.ambiguousKeys=ambiguousKeys||new Set();
  bus.wtr010ActivePage=wtr010BusPage({hub,day:'2026-12-30',lane:'HOT',meta:meta(1,b.length,b,busTime),
    exactRows:b.map(x=>wtr010ProjectBus(x,{msDate,extractTbr:extractBusTbrAtV28,hub})),observations:[]});
  const result={status:'synced',syncedAt:new Date(now).toISOString(),rows:current||r.map(map)};
  result.wtr010SourceEvidence=wtr010BuildSourceEvidence({hub,result,routeCoverage:coverage,routeAccepted:accepted,bus,now});
  return {result,bus,public:wtr010PublicSourceEvidence(hub,result,now),now};
};
const raw=(id='1',proof='PROOF-1',proofState=3,eta='2026-12-30 01:00:00')=>({id,proof_id:proof,proof_state:proofState,line_name:'QA-CROSS-DAY',type_text:'ปลายทาง',estimate_end_time:eta,actual_end_time:null,actual_start_time:null,car_state:3,car_state_text:'ยังมาไม่ถึง',unloading_state:0});
const fields=(...v)=>v.map(value=>({value}));
const br=(proof='PROOF-1',eta='2026-12-30 01:00:00')=>({proof_id:fields(proof),line_info:fields('QA-CROSS-DAY'),next_store_info:fields('NE1','ปลายทาง','-','P:'+eta,'A:-'),kit_arrive_time:fields('-'),fleet_sign_info:fields('TBR: -')});
const observed=x=>x.public?.operationalPending;
test('exact active Proof row is shown without total authority',()=>{let x=make([raw()],[br()]);assert.equal(observed(x).rows.length,1);assert.equal(observed(x).scopeComplete,false);assert.equal(x.public.publicationGate.canPublish,false);assert.equal(x.public.pendingAvailable,false);});
test('unassigned / unopened / cancelled / completed / cancellation pending / unknown proof excluded',()=>{for(const p of [1,4,5,6,undefined,9])assert.equal(observed(make([raw('1','PROOF-1',p===undefined?9:p)],[br()])).rows.length,0);assert.equal(observed(make([raw('1','',3)],[br()])).rows.length,0)});
test('positive KIT, TBR, route, schedule unloading, cancelled each veto',()=>{for(const patch of [{actualArrivalAt:new Date(at).toISOString()},{scheduleKitArrivalAt:new Date(at).toISOString()},{scheduleTbrArrivalAt:new Date(at).toISOString()},{queueCancelledAt:'yes'},{unloadingState:1},{scheduleUnloadingStartedAt:new Date(at).toISOString()}]){const x=make([raw()],[br()],{current:[{...map(raw()),...patch}]});if(patch.scheduleKitArrivalAt){assert.equal(observed(x),null);assert.equal(x.public.routeReview.handoffUnresolved,1);}else assert.equal(observed(x).rows.length,0)}});
test('missing bus field and unmatched Proof do not become pending',()=>{const b=br();delete b.kit_arrive_time;assert.equal(observed(make([raw()],[b])).rows.length,0);assert.equal(observed(make([raw()],[br('OTHER')])).rows.length,0)});
test('duplicate bus / route / proof, ambiguous cache blocked',()=>{assert.equal(observed(make([raw()],[br(),br()])).rows.length,0);assert.equal(observed(make([raw(),raw('2')],[br()])).rows.length,0);assert.equal(observed(make([raw()],[br()],{ambiguousKeys:new Set(['P:PROOF-1|A:ปลายทาง'])})).rows.length,0)});
test('same proof wrong ETA/day or changed route name fails',()=>{assert.equal(observed(make([raw()],[br('PROOF-1','2026-12-29 01:00:00')])).rows.length,0);const b=br();b.line_info=fields('OTHER');assert.equal(observed(make([raw()],[b])).rows.length,0)});
test('freshness and failed route gate remain',()=>{assert.equal(observed(make([raw()],[br()],{routeTime:at-16001})),null);assert.equal(observed(make([raw()],[br()],{busTime:at-16001})),null);assert.equal(observed(make([raw()],[br()],{accepted:false})),null)});
test('public projection rechecks current identities and positive progress',()=>{const x=make([raw()],[br()]);x.result.rows[0].actualArrivalAt=new Date(at).toISOString();assert.equal(wtr010PublicSourceEvidence(hub,x.result,at).operationalPending,null)});
test('optional merge cannot resurrect arrival or cross-snapshot',()=>{const x=make([raw()],[br()]);const out={...x.result,rows:[{...x.result.rows[0],scheduleTbrArrivalAt:new Date(at).toISOString()}]};const next=wtr010MergeSourceEvidence(hub,x.result,out,x.bus,at);assert.equal(next.operationalPending.rows.length,0);const shifted={...out,syncedAt:new Date(at+1000).toISOString()};assert.equal(wtr010MergeSourceEvidence(hub,x.result,shifted,x.bus,at+1000).operationalPending,null)});
function browser(x,now=at,{routeReported=false}={}){
 const storage={getItem:()=>null,setItem(){},removeItem(){}};
 const doc={createElement(){return {}},head:{append(){},appendChild(){}},body:{append(){},appendChild(){}},addEventListener(){},getElementById(){return null},querySelector(){return null},querySelectorAll(){return []},documentElement:{classList:{toggle(){}}}};
 const ctx=vm.createContext({Date:class extends Date{constructor(...args){super(...(args.length?args:[now]))}static now(){return now}},console,document:doc,window:{addEventListener(){},location:{search:'',href:'https://offline.invalid'}},location:{search:'',hash:'',href:'https://offline.invalid'},localStorage:storage,sessionStorage:storage,URL,URLSearchParams,TextEncoder,TextDecoder,AbortController,performance,setTimeout(){},clearTimeout(){},setInterval(){},clearInterval(){},navigator:{},requestAnimationFrame(){},crypto:globalThis.crypto,Blob,fetch:()=>{throw Error('NETWORK_FORBIDDEN')}});
 vm.runInContext(frontend,ctx);ctx.payload={branch:hub,msStatus:'synced',rows:x.result.rows,lastSync:x.result.syncedAt,wtr010SourceEvidence:routeReported?x.public:{...x.public,routeReportedPending:null}};ctx.qaNow=now;
 const result=vm.runInContext(`state.auth={};state.branch="NE1";state.currentRows=payload.rows;state.rows=payload.rows;state.msStatus="synced";state.syncError="";state.msSnapshotDatabaseDegraded=false;state.transportFailures=0;state.dateFrom="";state.dateTo="";state.summary="not-arrived";wtr010Accept(payload,qaNow);wtr010PendingView(qaNow)`,ctx);
 return {ctx,result,count:vm.runInContext('wtr010Count(wtr010PendingView(qaNow))',ctx)};
}
test('real frontend partial view shows rows and lower-bound count; stale and positive guard',()=>{const x=make([raw(),raw('2','OTHER')],[br()]);const a=browser(x);assert.equal(a.result.rows.length,1);assert.equal(a.count,'1+');assert.equal(a.result.partial,true);assert.equal(vm.runInContext('wtr010PendingView(qaNow+16001).available',a.ctx),false)});
test('real frontend no verified rows never displays 0',()=>{const a=browser(make([raw()],[br('OTHER')]));assert.equal(a.count,'—');assert.equal(a.result.rows.length,0)});

const declared=x=>x.public?.routeReportedPending;
test('MS011 fresh Route with stale TBR remains a clearly labeled source-reported row, no total authority',()=>{
 const x=make([raw()],[br()],{busTime:at-16001});
 assert.equal(observed(x),null);assert.equal(declared(x).rows.length,1);
 assert.equal(declared(x).rows[0].matchedAt,'');assert.equal(declared(x).scopeComplete,false);
 assert.equal(x.public.publicationGate.canPublish,false);assert.equal(x.public.pendingAvailable,false);
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.matched,0);
});
test('MS011 current Route only: unassigned, unopened, cancelled, ended, pending cancel excluded',()=>{
 const r=[raw('1','ACTIVE',3),raw('2','',1),raw('3','NOTOPEN',1),raw('4','CANCEL',5),raw('5','END',4),raw('6','CANCELWAIT',6),raw('7','UNKNOWN',8)];
 assert.equal(declared(make(r,[br('OTHER')],{busTime:at-16001})).rows.length,1);
});
test('MS011 raw Route status affirmative; missing/invalid arrival fields and nonpending status rejected',()=>{
 const r=[{...raw('1','A'),actual_end_time:undefined},{...raw('2','B'),actual_start_time:'invalid'},{...raw('3','C'),car_state:2},{...raw('4','D'),unloading_state:1},{...raw('5','E'),type_text:'ต้นทาง'}];
 assert.equal(declared(make(r,[],{busTime:at-16001})),null);
});
test('MS011 positive KIT/TBR, cancelled, actual release or unloading always disqualify',()=>{
 for(const patch of [{actualArrivalAt:new Date(at).toISOString()},{scheduleKitArrivalAt:new Date(at).toISOString()},{scheduleTbrArrivalAt:new Date(at).toISOString()},{queueCancelledAt:'yes'},{unloadingState:1},{actualDepartureAt:new Date(at).toISOString()},{scheduleUnloadingStartedAt:new Date(at).toISOString()}]){
 const x=make([raw()],[br()],{current:[{...map(raw()),...patch}],busTime:at-16001});
 if(patch.scheduleKitArrivalAt){assert.equal(declared(x),null);assert.equal(x.public.routeReview.handoffUnresolved,1);assert.equal(browser(x,at,{routeReported:true}).count,'—');}
 else assert.equal(declared(x).rows.length,0);}
 const b=br();b.kit_arrive_time=fields('2026-12-30 00:45:00');const x=make([raw()],[b],{busTime:at-16001});assert.equal(declared(x),null);assert.equal(x.public.routeReview.handoffUnresolved,1);assert.equal(browser(x,at,{routeReported:true}).count,'—');
});
test('MS011 active proof repeated on distinct occurrences or same id cannot produce duplicate',()=>{
 assert.equal(declared(make([raw(),raw('2')],[br()],{busTime:at-16001})),null);
 assert.equal(declared(make([raw(),raw('1','OTHER')],[br()],{busTime:at-16001})),null);
});
test('MS011 fresh exact match stays distinguished, stale match downgraded; future or wrong route timestamp cannot count',()=>{
 const x=make([raw()],[br()]);assert.equal(declared(x).rows[0].matchedAt,new Date(at).toISOString());
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.matched,1);
 assert.equal(vm.runInContext('wtr010PendingView(qaNow+16001).available',a.ctx),true);
 assert.equal(vm.runInContext('wtr010PendingView(qaNow+16001).matched',a.ctx),0);
 assert.equal(vm.runInContext('wtr010PendingView(qaNow+60001).available',a.ctx),false);
 assert.equal(declared(make([raw()],[br()],{routeTime:at-16001})).rows.length,1);
 assert.equal(declared(make([raw()],[br()],{routeTime:at-60001})),null);
 assert.equal(declared(make([raw()],[br()],{accepted:false})),null);
});
test('MS011 no eligible rows can show scoped zero only in the current observed Route scope, not an unqualified zero',()=>{
 const a=browser(make([raw('1','',1)],[]),at,{routeReported:true});assert.equal(a.count,'0');assert.equal(a.result.routeReported,true);
 vm.runInContext('state.dateFrom="2026-12-27";state.dateTo="2026-12-31";',a.ctx);
 assert.equal(vm.runInContext('wtr010Count(wtr010PendingView(qaNow))',a.ctx),'—');
});
test('MS011 public projection rejects changed row progress and forged envelope identity',()=>{
 const x=make([raw()],[br()]);x.result.rows[0].scheduleTbrArrivalAt=new Date(at).toISOString();
 assert.equal(wtr010PublicSourceEvidence(hub,x.result,at).routeReportedPending,null);
 const y=make([raw()],[br()]);y.result.wtr010SourceEvidence.routeReportedPending.rows[0].occurrenceId='OTHER';
 assert.equal(wtr010PublicSourceEvidence(hub,y.result,at).routeReportedPending,null);
});
test('MS011 late optional BusTime merge evicts arrived route reported row and prevents resurrection',()=>{
 const x=make([raw()],[br()],{busTime:at-16001});
 const output={...x.result,rows:[{...x.result.rows[0],scheduleTbrArrivalAt:new Date(at).toISOString()}]};
 const next=wtr010MergeSourceEvidence(hub,x.result,output,x.bus,at);
 assert.equal(next.routeReportedPending.rows.length,0);
});
test('MS011 desktop and mobile actual renderers show source distinction and no cancel action',()=>{
 const a=browser(make([raw()],[br()],{busTime:at-16001}),at,{routeReported:true});
 const h=vm.runInContext('wtr010RenderView=wtr010PendingView(qaNow);[tableRow(state.currentRows[0]),card(state.currentRows[0])]',a.ctx);
 for(const html of h){assert.match(html,/พบคู่ TBR ล่าสุด · รอยืนยันข้อมูลสด/);assert.match(html,/รอรถถึงคลัง/);assert.doesNotMatch(html,/ยกเลิกเส้นทาง|ยกเลิกเที่ยวรถ/);}
});

// MS012 reproduce the exact production-shaped ID written by syncMs.
const persisted=(row,branch=hub)=>{const r=map(row);const p=String(r.proofId||'').trim().toUpperCase().replace(/\s+/g,'');const stamp=r.estimatedArrivalAt||r.estimatedDepartureAt||'';const natural=p?[p,r.attendanceType,stamp?new Date(stamp).toISOString():''].join('|'):String(r.id).trim();return {...r,id:createHash('sha256').update(`${branch}|${natural}`).digest('hex'),hub:branch};};
test('MS012 raw provider ID differs from persisted ID; exact Proof/attendance/ETA/route still joins',()=>{
 const r=raw('PROVIDER-177','ACTIVE');const db=persisted(r);assert.notEqual(db.id,r.id);
 const x=make([r],[br('ACTIVE')],{current:[db]});
 assert.equal(declared(x).rows.length,1);assert.equal(observed(x).rows.length,1);assert.equal(declared(x).rows[0].id,db.id);
 assert.equal(browser(x,at,{routeReported:true}).count,'1');
});

test('MS012 persisted raw route identity requires exact route name, full date and unique source/result',()=>{
 const r=raw('MS-123','ACTIVE'), db=persisted(r);
 for(const patch of [{routeName:'OTHER'},{estimatedArrivalAt:'2026-12-28T18:00:00.000Z'},{hub:'EA2'},{proofId:'OTHER'}]){
 const x=make([r],[],{current:[{...db,...patch}],busTime:at-16001});assert.equal(declared(x),null);}
 const x=make([r],[],{current:[db,{...db,id:'OTHER'}],busTime:at-16001});assert.equal(declared(x),null);
});
test('MS012 serialized accepted source survives optional enrichment with stale TBR, never revives positive row',()=>{
 const r=raw('MS-123','ACTIVE'),db=persisted(r);const x=make([r],[],{current:[db],busTime:at-16001});
 const serialized=JSON.parse(JSON.stringify(x.result));const output=JSON.parse(JSON.stringify(serialized));
 let e=wtr010MergeSourceEvidence(hub,serialized,output,x.bus,at);assert.equal(e.routeReportedPending.rows.length,1);
 output.rows[0].scheduleTbrArrivalAt=new Date(at).toISOString();e=wtr010MergeSourceEvidence(hub,serialized,output,x.bus,at);assert.equal(e.routeReportedPending.rows.length,0);
 const bad={...serialized,rows:[{...db,routeName:'OTHER'}]};assert.equal(wtr010MergeSourceEvidence(hub,serialized,bad,x.bus,at).routeReportedPending,null);
});


test('MS013 bounded partial Route positive row is explicitly incomplete, not empty authority',()=>{
 const x=make([raw()],[],{total:101,busTime:at-16001});
 assert.equal(x.public.route.enumerationComplete,false);assert.equal(x.public.route.subsetObserved,true);
 assert.equal(declared(x).rows.length,1);assert.equal(x.public.routeReview.shown,1);
 assert.equal(x.public.publicationGate.canPublish,false);assert.equal(x.public.operationalPending,null);
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.routeIncomplete,true);
 const y=make([raw('1','',1)],[],{total:101});assert.equal(declared(y),null);
 assert.equal(browser(y,at,{routeReported:true}).count,'—');
});
test('MS013 age and observation diagnostics distinguish live Route report from confirmed matching',()=>{
 const x=make([raw()],[],{routeTime:at-30000,busTime:at-30000});
 const a=browser(x,at,{routeReported:true});
 assert.equal(a.count,'1');assert.equal(a.result.reportAgeSeconds,30);assert.equal(a.result.matched,0);
 assert.equal(wtr010PublicSourceEvidence(hub,x.result,at+30001).routeReportedPending,null);
 const y=make([raw()],[],{routeTime:at-60001});
 assert.equal(y.public.routeReview.reason,'ROUTE_OBSERVATION_STALE');assert.equal(declared(y),null);
});

test('MS013 documented numeric-string states normalize without admitting malformed states',()=>{
 const good={...raw('1','GOOD'),car_state:'3',proof_state:'3',unloading_state:'0'};
 const bad={...raw('2','BAD'),car_state:'03',proof_state:'3',unloading_state:'0'};
 const x=make([good,bad],[],{total:101});
 assert.equal(declared(x).rows.length,1);assert.equal(declared(x).rows[0].proofId,'GOOD');
});

test('MS014 a positive progress observation during projection does not suppress the other exact pending trip',()=>{
 const x=make([raw('1','ACTIVE-1'),raw('2','ACTIVE-2')],[]);
 x.result.rows[0].actualArrivalAt=new Date(at).toISOString();
 const p=wtr010PublicSourceEvidence(hub,x.result,at);
 assert.equal(p.routeReview.shown,2);assert.equal(p.routeReview.publicRows,1);
 assert.equal(p.routeReview.publicState,'PUBLISHED_SUBSET');assert.equal(p.routeReportedPending.rows[0].proofId,'ACTIVE-2');
 const a=browser({...x,public:p},at,{routeReported:true});assert.equal(a.count,'1');
 const y=make([raw()],[]);y.result.wtr010SourceEvidence.routeReportedPending.rows[0].occurrenceId='MISMATCH';
 const rejected=wtr010PublicSourceEvidence(hub,y.result,at);
 assert.equal(rejected.routeReview.publicRows,null);assert.equal(rejected.routeReview.publicState,'PROJECTION_REJECTED');
 assert.equal(browser({...y,public:rejected},at,{routeReported:true}).count,'—');
});
test('MS014 ISO Bangkok dates are independent from browser formatting, clipped positive Route scope remains explicit',()=>{
 const x=make([raw()],[],{start:at-3600000,end:at+3600000});const a=browser(x,at,{routeReported:true});
 assert.equal(a.count,'1');assert.equal(a.result.routeIncomplete,true);assert.equal(a.result.viewReason,'VISIBLE');
 vm.runInContext('bangkokDateValue=()=>"12/30/2026";',a.ctx);
 assert.equal(vm.runInContext('wtr010Count(wtr010PendingView(qaNow))',a.ctx),'1');
 vm.runInContext('state.dateFrom="2026-12-31";state.dateTo="2026-12-31";',a.ctx);
 assert.equal(vm.runInContext('wtr010PendingView(qaNow).viewReason',a.ctx),'VIEW_WINDOW');
 assert.equal(vm.runInContext('wtr010Count(wtr010PendingView(qaNow))',a.ctx),'—');
});

test('MS015 actual appended Origin Manifest preserves pending view and strict inbound binding',async()=>{
 const x=make([raw('1','PENDING'),{...raw('ORIGIN-1','ORIGIN-PROOF'),type_text:'ต้นทาง'}],[],{busTime:at-16001});
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');
 const cache={rows:[{proofId:'origin-proof',manifestOccurrenceKey:'ORIGIN-1',manifestShippedParcels:123,manifestWeightKg:55,manifestSource:'LH_MANIFEST',manifestUpdatedAt:new Date(at).toISOString()}]};
 a.ctx.localStorage.getItem=name=>name==='ms_origin_manifest_v1_NE1'?JSON.stringify(cache):null;
 const {appendOriginManifestFrontend}=await load("origin-manifest-v1.js");
 const composed=await (await appendOriginManifestFrontend(new Response(frontend))).text();
 assert.ok(composed.startsWith(frontend.trimEnd()));
 vm.runInContext('render=function(){wtr010RenderView=wtr010PendingView(qaNow);return wtr010Count(wtr010RenderView);};',a.ctx);
 vm.runInContext(composed.slice(frontend.trimEnd().length),a.ctx);
 const run=code=>vm.runInContext(code,a.ctx);
 assert.equal(run('state.currentRows===payload.rows'),false);
 assert.equal(run('state.currentRows[1].manifestShippedParcels'),123);
 assert.equal(run('state.currentRows[0]===payload.rows[0]'),true);
 assert.equal(run('render()'),'1');
 assert.equal(run('render()'),'1');
 assert.ok(run('wtr010SelectedItem(state.currentRows[0])'));
 for(const html of run('[tableRow(state.currentRows[0]),card(state.currentRows[0])]')) {
  assert.match(html,/ตาม Route · รอยืนยัน TBR/);assert.match(html,/รอรถถึงคลัง/);assert.doesNotMatch(html,/ยกเลิกเส้นทาง|ยกเลิกเที่ยวรถ/);
 }
 run('const qaOverlay=state.currentRows;');
 for(const altered of [
 'qaOverlay.map((r,i)=>i===0?{...r}:r)',
 'qaOverlay.map((r,i)=>i===1?{...r,vehicleStatus:"รถถึงแล้ว"}:r)',
 'qaOverlay.map((r,i)=>i===1?{...r,proofId:"OTHER"}:r)',
 'qaOverlay.map((r,i)=>i===1?{...r,estimatedArrivalAt:"2026-12-31T01:00:00+07:00"}:r)',
 'qaOverlay.slice(0,1)','[...qaOverlay].reverse()']){
  run('state.currentRows='+altered);
  assert.equal(run('wtr010PendingView(qaNow).available'),false,altered);
  assert.equal(run('wtr010SelectedItem(qaOverlay[0])'),undefined,altered);
 }
 run('state.currentRows=qaOverlay;');
 assert.equal(run('wtr010PendingView(qaNow+60001).available'),false);
 assert.equal(run('wtr010Count(wtr010PendingView(qaNow))'),'1');
});

test('MS016 exact previous-stop and P1 correlation survive midnight and serialized optional merge without elevating TBR authority',()=>{
 const route={...raw('1','ACTIVE'),previous_estimate_start_time:'2026-12-29 20:00:00',previous_actual_start_time:'2026-12-29 20:20:00'};
 const busRow={...br('ACTIVE'),leave_store_info:fields('OTHER_DC','attendanceรถออกจากคลังต้นทาง','-','P:2026-12-29 20:00:00','A:2026-12-29 20:20:00')};
 const x=make([route],[busRow],{busTime:at-16001});
 const p=declared(x).rows[0];assert.equal(p.matchedAt,'');assert.equal(p.correlation.observedAt,new Date(at-16001).toISOString());
 assert.equal(p.previousDeparture.stopType,'ORIGIN');assert.equal(p.previousDeparture.actualAt,'2026-12-29T13:20:00.000Z');
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.matched,0);assert.equal(a.result.correlated,1);
 const t=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx);
 assert.equal(t.delay,20);assert.equal(t.revised.toISOString(),'2026-12-29T18:20:00.000Z');
 for(const h of vm.runInContext('wtr010RenderView=wtr010PendingView(qaNow);[tableRow(state.currentRows[0]),card(state.currentRows[0])]',a.ctx)){
  assert.match(h,/ปล่อยรถ \(ต้นทาง\)/);assert.match(h,/ประมาณจากแผน/);assert.match(h,/พบคู่ TBR ล่าสุด/);assert.doesNotMatch(h,/ยกเลิกเที่ยวรถ/);
 }
 const input=JSON.parse(JSON.stringify(x.result)),output=JSON.parse(JSON.stringify(input));
 const merged=wtr010MergeSourceEvidence(hub,input,output,x.bus,at);
 assert.equal(merged.routeReportedPending.rows[0].previousDeparture.stopType,'ORIGIN');
 assert.ok(merged.routeReportedPending.rows[0].correlation);
 output.wtr010SourceEvidence=merged;
 assert.equal(wtr010PublicSourceEvidence(hub,output,at).routeReportedPending.rows[0].previousDeparture.actualAt,p.previousDeparture.actualAt);
 assert.equal(wtr010PublicSourceEvidence(hub,output,at+60001).routeReportedPending,null);
});
test('MS016 P1 pages are distinct, newest unrelated page cannot erase prior exact match; conflict, stale, ambiguous and positive arrival fail closed',()=>{
 const r={...raw('1','ACTIVE'),previous_estimate_start_time:'2026-12-29 20:00:00',previous_actual_start_time:'2026-12-29 20:30:00'};
 const a={...br('ACTIVE'),leave_store_info:fields('OTHER_DC','attendanceรถออกจากจุดดรอป','-','P:2026-12-29 20:00:00','A:2026-12-29 20:30:00')};
 const x=make([r],[a],{busTime:at-30000});const y=make([r],[br('OTHER')]);
 const recompute=pages=>{x.bus.wtr010ObservedPages=pages;x.bus.wtr010ActivePage=y.bus.wtr010ActivePage;const result={...x.result};result.wtr010SourceEvidence=wtr010BuildSourceEvidence({hub,result,routeCoverage:x.result.wtr010SourceEvidence.route,routeAccepted:true,bus:x.bus,now:at});return wtr010PublicSourceEvidence(hub,result,at).routeReportedPending;};
 const page=x.bus.wtr010ActivePage, other=y.bus.wtr010ActivePage;
 let p=recompute([page,other]);assert.equal(p.rows[0].previousDeparture.stopType,'DROP');assert.ok(p.rows[0].correlation);assert.equal(p.rows[0].matchedAt,'');
 p=recompute([{...page,observedAt:new Date(at-60001).toISOString()},other]);assert.equal(p.rows[0].correlation,null);assert.equal(p.rows[0].previousDeparture.stopType,'PREVIOUS');
 p=recompute([page,{...page,page:2}]);assert.equal(p.rows[0].correlation,null);
 const positive={...page,page:2,exactRows:page.exactRows.map(x=>({...x,tbr:new Date(at-3000).toISOString()}))};
 p=recompute([page,positive]);assert.equal(p,null); // positive veto without accepted handoff is unknown
});
test('MS016 rejects invalid future release and wrong-stop/ETA evidence, never claims unknown previous stop as origin',()=>{
 const route={...raw('1','ACTIVE'),previous_estimate_start_time:'2026-12-29 20:00:00',previous_actual_start_time:'2026-12-30 02:00:00'};
 const x=make([route],[]);const p=declared(x).rows[0].previousDeparture;
 assert.equal(p.stopType,'PREVIOUS');assert.equal(p.actualAt,'');
 const a=browser(x,at,{routeReported:true});const t=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx);
 assert.equal(t.revised,null);assert.equal(t.actual,null);
 x.result.wtr010SourceEvidence.routeReportedPending.rows[0].previousDeparture={...p,occurrenceId:'WRONG'};
 assert.equal(wtr010PublicSourceEvidence(hub,x.result,at).routeReportedPending.rows[0].previousDeparture,null);
});

test('MS016 owner plain count and neutral plan-only countdown, amber overdue without actual evidence',()=>{
 const x=make([raw('1','ACTIVE',3,'2026-12-30 01:31:00')],[]);
 const a=browser(x,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.routeReported,true);
 const t=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx);
 assert.equal(t.severity,'neutral');assert.equal(t.minutes,31);assert.match(t.status,/เหลือ 31 นาที · อิงแผนเดิม/);
 const past=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow+32*60000)',a.ctx);
 assert.equal(past.severity,'warning');assert.match(past.status,/เกินเวลาตามแผน 1 นาที/);
 for(const html of vm.runInContext('wtr010RenderView=wtr010PendingView(qaNow);[tableRow(state.currentRows[0]),card(state.currentRows[0])]',a.ctx)){
  assert.match(html,/classic-operation-summary compact-summary is-neutral/);assert.match(html,/เหลือ 31 นาที · อิงแผนเดิม/);
 }
 assert.match(frontend,/<span>รถยังไม่ถึง<\/span>/);
});

test('MS017 exact pairs from different P1 pages are counted independently of last-page strict lease, with fresh/recent split',()=>{
 const x=make([raw('1','ONE'),raw('2','TWO')],[br('ONE')],{busTime:at-5000});
 const y=make([raw('1','ONE'),raw('2','TWO')],[br('TWO')],{busTime:at-20000});
 x.bus.wtr010ObservedPages=[x.bus.wtr010ActivePage,{...y.bus.wtr010ActivePage,page:2}];
 x.bus.wtr010ActivePage=x.bus.wtr010ObservedPages[1];
 const result={...x.result};result.wtr010SourceEvidence=wtr010BuildSourceEvidence({hub,result,routeCoverage:x.result.wtr010SourceEvidence.route,routeAccepted:true,bus:x.bus,now:at});
 const pub=wtr010PublicSourceEvidence(hub,result,at);assert.equal(pub.operationalPending,null);
 const a=browser({...x,result,public:pub},at,{routeReported:true});
 assert.equal(a.count,'2');assert.equal(a.result.correlated,2);assert.equal(a.result.freshCorrelated,1);
 assert.equal(a.result.matched,0);assert.equal(pub.pendingAvailable,false);assert.equal(pub.publicationGate.canPublish,false);
 const run=code=>vm.runInContext(code,a.ctx);
 const labels=run('wtr010PendingView(qaNow).rows.map(r=>wtr010PairLabel(wtr010PendingView(qaNow).byRow.get(r),qaNow))');
 assert.ok(labels.includes('พบคู่ TBR ในรอบสด'));assert.ok(labels.includes('พบคู่ TBR ล่าสุด · รอยืนยันข้อมูลสด'));
 assert.equal(run('wtr010PendingView(qaNow+12000).freshCorrelated'),0);
 assert.equal(run('wtr010PendingView(qaNow+12000).correlated'),2);
 assert.equal(run('wtr010PendingView(qaNow+40001).correlated'),1);
 // Same accepted snapshot across serialized optional merge, no new records.
 const input=JSON.parse(JSON.stringify(result)),output=JSON.parse(JSON.stringify(input));
 output.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,input,output,x.bus,at);
 const merged=browser({...x,result:output,public:wtr010PublicSourceEvidence(hub,output,at)},at,{routeReported:true});
 assert.equal(merged.result.correlated,2);assert.equal(merged.result.freshCorrelated,1);
});
test('MS017 owner lower card plain label; upper counts and row labels remain honest and accessible',()=>{
 const a=browser(make([raw()],[br()]),at,{routeReported:true});
 const run=code=>vm.runInContext(code,a.ctx);
 const info=run(`(()=>{const small={textContent:""},count={textContent:"",closest:()=>node},node={querySelector:()=>small,setAttribute(){},title:""},summary={classList:{remove(){}},innerHTML:"",querySelectorAll:()=>[]};
 document.getElementById=id=>id==="metric-wtr010-pending"?count:id==="filter-summary"?summary:null;
 wtr010RenderView=wtr010PendingView(qaNow);wtr010Metric(wtr010RenderView);
 renderFilterSummary([]);return {metric:small.textContent,count:count.textContent,html:summary.innerHTML,title:node.title};})()`);
 assert.equal(info.count,'1');assert.match(info.metric,/ตาม Route · พบคู่ TBR 1\/1 · สด 1\/1/);
 const h=info.html.match(/<article class="summary-card summary-not-arrived">.*?<\/article>/s)[0];
 assert.match(h,/<span>รถยังไม่ถึง<\/span>/);assert.doesNotMatch(h,/<small|\*|รถยังไม่ถึงตาม Route/);
 assert.match(h,/ตาม Route; ยังตรวจ KIT\/TBR ไม่ครบ/);
 assert.ok(info.title.includes('ไม่ใช่ยอดยืนยัน KIT/TBR ทั้งหมด'));
});
test('MS017 previous-stop origin/drop identity expires with matching witness; UI and CSV use identical source and full Bangkok dates',()=>{
 const r={...raw('1','ACTIVE'),previous_estimate_start_time:'2026-12-29 20:00:00',previous_actual_start_time:'2026-12-29 20:20:00'};
 const b={...br('ACTIVE'),leave_store_info:fields('OTHER_DC','attendanceรถออกจากจุดดรอป','-','P:2026-12-29 20:00:00','A:2026-12-29 20:20:00')};
 const x=make([r],[b],{busTime:at-50000});
 const a=browser(x,at,{routeReported:true});const run=code=>vm.runInContext(code,a.ctx);
 const csv=run('wtr010Export(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)');
 assert.equal(csv['จุดปล่อยรถ'],'จุดดรอปก่อนหน้า');assert.match(csv['ออกจริง'],/2026-12-29 20:20:00/);
 assert.match(csv['คาดว่าจะถึงใหม่'],/2026-12-30 01:20:00/);
 assert.equal(csv['ข้อมูล KIT/TBR'],'พบคู่ TBR ล่าสุด · รอยืนยันข้อมูลสด');assert.equal(csv['ออกจริงจากต้นทาง'],undefined);
 assert.equal(run('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow+10001).stop'),'สาขาก่อนหน้า');
 const pub=wtr010PublicSourceEvidence(hub,x.result,at+10001);
 assert.equal(pub.routeReportedPending.rows[0].previousDeparture.stopType,'PREVIOUS');assert.equal(pub.routeReportedPending.rows[0].correlation,null);
});
test('MS017 wrong-HUB positive observation cannot veto the accepted local occurrence, while real same-HUB arrival still vetoes',()=>{
 const x=make([raw()],[br()]);const page=x.bus.wtr010ActivePage;
 const re=(h)=>{x.bus.wtr010ObservedPages=[page];x.bus.wtr010ActivePage={...page,hub:h,exactRows:page.exactRows.map(b=>({...b,hub:h,tbr:new Date(at-1000).toISOString()}))};
 const result={...x.result};result.wtr010SourceEvidence=wtr010BuildSourceEvidence({hub,result,routeCoverage:x.result.wtr010SourceEvidence.route,routeAccepted:true,bus:x.bus,now:at});
 return wtr010PublicSourceEvidence(hub,result,at).routeReportedPending;};
 assert.equal(re('EA2').rows.length,1);
 assert.equal(re('NE1'),null); // positive TBR veto, not a resolved queue admission
});
test('MS017 malformed/ambiguous pending identity cannot appear as zero, and a valid subset cannot imply full Route count',()=>{
 const duplicates=[raw('1','P'),raw('2','P')];
 const incomplete=make(duplicates,[br('P')]);
 assert.equal(declared(incomplete),null);assert.equal(incomplete.public.routeReview.unresolved,2);
 assert.equal(browser(incomplete,at,{routeReported:true}).count,'—');
 const mixed=make([...duplicates,raw('3','Q')],[br('Q')]);assert.equal(declared(mixed).rows.length,1);
 const a=browser(mixed,at,{routeReported:true});assert.equal(a.count,'1');assert.equal(a.result.routeIncomplete,true);
 assert.equal(mixed.public.routeReview.unresolved,2);
 for(const r of [{...raw(),actual_end_time:undefined},{...raw(),proof_id:undefined},{...raw(),estimate_end_time:'bad'}]){
  const x=make([r],[]);assert.equal(declared(x),null);assert.ok(x.public.routeReview.unresolved>0);
 }
 const known=make([raw('1','',1)],[]);assert.equal(browser(known,at,{routeReported:true}).count,'0');
});
test('MS017 rotating Bus pages cannot resurrect prior positive veto on same Route snapshot and serialized ambiguity is not zero',()=>{
 const r=[raw('1','ONE'),raw('2','TWO')], b=br('ONE');b.kit_arrive_time=fields('2026-12-30 00:50:00');
 const x=make(r,[b,br('TWO')]);assert.equal(declared(x).rows.length,1);
 const y=make(r,[br('ONE'),br('TWO')]);const output={...x.result};
 output.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,x.result,output,y.bus,at);
 const publicOut=wtr010PublicSourceEvidence(hub,output,at);assert.equal(publicOut.routeReportedPending.rows.length,1);
 assert.equal(publicOut.routeReportedPending.rows[0].proofId,'TWO');assert.ok(publicOut.routeReview.unresolved>0);
 const input=JSON.parse(JSON.stringify(x.result)),out=JSON.parse(JSON.stringify(input));
 y.bus.ambiguousKeys=new Set(['P:TWO|A:ปลายทาง']);
 out.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,input,out,y.bus,at);
 const pub=wtr010PublicSourceEvidence(hub,out,at);assert.equal(pub.routeReportedPending,null);assert.ok(pub.routeReview.unresolved>0);
});

// MS018 existing clock: truthful age, local transitions and no provider requests.
function ticking(x,selected=true){
 const a=browser(x,at,{routeReported:true});
 const run=code=>vm.runInContext(code,a.ctx);
 run(`var qaTickNow=qaNow,qaRenders=0,qaMetricCalls=0;
 Date.now=()=>qaTickNow;
 const qaSmall={textContent:""},qaCount={textContent:"",closest:()=>qaMetricNode},qaMetricNode={querySelector:()=>qaSmall,setAttribute(){},title:""},qaClock={textContent:""};
 document.getElementById=id=>id==="metric-wtr010-pending"?qaCount:id==="live-clock"?qaClock:null;
 const qaOriginalMetric=wtr010Metric;
 wtr010Metric=(v)=>{qaMetricCalls++;qaOriginalMetric(v);};
 state.summary=${JSON.stringify(selected?'not-arrived':'all')};
 render=()=>{qaRenders++;wtr010RenderView=wtr010PendingView(qaTickNow);wtr010Metric(wtr010RenderView);};
 render();qaRenders=0;qaMetricCalls=0;
 function qaStep(ms){qaTickNow=qaNow+ms;clock();const v=wtr010PendingView(qaTickNow);return {renders:qaRenders,metric:qaSmall.textContent,count:qaCount.textContent,available:v.available,fresh:v.freshCorrelated,correlated:v.correlated,pair:v.rows.length?wtr010PairLabel(v.byRow.get(v.rows[0]),qaTickNow):"",status:v.rows.length?wtr010Timing(v.rows[0],v.byRow.get(v.rows[0]),qaTickNow).status:""};}
 `);
 return {run,step:ms=>run(`qaStep(${ms})`)};
}
test('MS018 unchanged pending count still updates real source age; fresh-to-recent and expiry use existing clock',()=>{
 const a=ticking(make([raw('1','ONE',3,'2026-12-30 10:00:00')],[br('ONE','2026-12-30 10:00:00')],{busTime:at-1000}));
 const start=a.step(1000);assert.equal(start.renders,0);assert.equal(start.count,'1');assert.match(start.metric,/สด 1\/1 · Route ล่าสุด 1 วินาที/);
 const fresh=a.step(15000);assert.equal(fresh.fresh,1);assert.equal(fresh.renders,0);
 const recent=a.step(15001);assert.equal(recent.renders,1);assert.equal(recent.fresh,0);assert.equal(recent.correlated,1);assert.match(recent.pair,/รอยืนยันข้อมูลสด/);
 const again=a.step(16000);assert.equal(again.renders,1);
 const unmatched=a.step(59001);assert.equal(unmatched.count,'1');assert.equal(unmatched.correlated,0);assert.match(unmatched.pair,/รอยืนยัน TBR/);
 const expired=a.step(60001);assert.equal(expired.count,'—');assert.equal(expired.available,false);assert.ok(expired.renders>unmatched.renders);
 assert.equal(a.step(61000).renders,expired.renders);
});
test('MS018 not-selected lower card stays plain and stable while upper source evidence ages; no full-view redraw until expiry',()=>{
 const a=ticking(make([raw()],[br()]),false);
 assert.equal(a.step(1000).renders,0);
 const recent=a.step(16001);assert.equal(recent.renders,0);assert.match(recent.metric,/พบคู่ TBR 1\/1 · สด 0\/1 · Route ล่าสุด 16 วินาที/);assert.equal(recent.count,'1');
 assert.equal(a.step(60000).count,'1');
 const expired=a.step(60001);assert.equal(expired.count,'—');assert.equal(expired.renders,1);
});
test('MS018 local countdown crosses ETA without new snapshot, remains neutral/amber when departure not proved',()=>{
 const a=ticking(make([raw('1','ONE',3,'2026-12-30 01:00:30')],[]));
 const before=a.step(29000);assert.match(before.status,/เหลือ 0 นาที/);
 const late=a.step(31000);assert.match(late.status,/เกินเวลาตามแผน/);assert.ok(late.renders>before.renders);assert.equal(late.count,'1');
 assert.equal(a.run('wtr010Timing(state.currentRows[0],wtr010PendingView(qaTickNow).byRow.get(state.currentRows[0]),qaTickNow).severity'),'warning');
});
test('MS018 degraded transport invalidates selected count without displaying zero or re-dating the prior Route',()=>{
 const a=ticking(make([raw()],[br()]));const before=a.step(1000);assert.equal(before.count,'1');
 a.run('state.msStatus="degraded";state.syncError="TEMPORARY";');
 const bad=a.step(1001);assert.equal(bad.count,'—');assert.equal(bad.available,false);assert.match(bad.metric,/กำลังรอรอบข้อมูล Route ใหม่/);assert.equal(bad.renders,before.renders+1);
 assert.equal(a.run('wtr010.evidence.envelope.routeObservedAt'),new Date(at).toISOString());
});

// MS019: exact real producer + frontend sorting/transition tests, no network.
const ms019Ids=(ctx,expr)=>JSON.parse(vm.runInContext('JSON.stringify(('+expr+').map(r=>String(r.id)))',ctx));
const ms019Release=(id,eta,planned,actual)=>({...raw(id,'Q-'+id,3,eta),
 previous_estimate_start_time:planned,previous_actual_start_time:actual});
test('MS019 released first, revised ETA ascending, no-release ETA ascending, deterministic tie',()=>{
 const r=[
  ms019Release('5','2026-12-30 00:05:00','2026-12-29 20:00:00',null),
  ms019Release('3','2026-12-30 00:30:00','2026-12-29 20:00:00','2026-12-29 21:00:00'),
  ms019Release('1','2026-12-30 01:10:00','2026-12-29 20:00:00','2026-12-29 20:00:00'),
  ms019Release('2','2026-12-30 01:10:00','2026-12-29 20:00:00','2026-12-29 20:00:00'),
  ms019Release('4','2026-12-29 23:55:00','2026-12-29 20:00:00',null),
  ms019Release('6','2026-12-30 00:01:00','2026-12-29 20:00:00','2026-12-30 02:00:00')
 ];
 for(const rows of [r,[...r].reverse()]){
  const a=browser(make(rows,[]),at,{routeReported:true});
  assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['1','2','3','4','6','5']);
  assert.equal(a.result.rows.length,6);
  assert.equal(vm.runInContext('wtr010Timing(wtr010PendingView(qaNow).rows[4],wtr010PendingView(qaNow).byRow.get(wtr010PendingView(qaNow).rows[4]),qaNow).actual',a.ctx),null);
 }
});
test('MS019 release is promoted on accepted new round without duplicate',()=>{
 const rr=ms019Release('1','2026-12-30 02:00:00','2026-12-29 20:00:00',null);
 const other=ms019Release('2','2026-12-30 01:00:00','2026-12-29 20:00:00',null);
 const a=browser(make([rr,other],[]),at,{routeReported:true});
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['2','1']);
 const next=make([{...rr,previous_actual_start_time:'2026-12-29 20:01:00'},other],[]);
 a.ctx.next={branch:hub,msStatus:'synced',rows:next.result.rows,lastSync:next.result.syncedAt,wtr010SourceEvidence:next.public};
 vm.runInContext('state.currentRows=next.rows;state.rows=next.rows;wtr010Accept(next,qaNow)',a.ctx);
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['1','2']);
});
test('MS019 same snapshot KIT or TBR arrival moves pending into waiting FIFO across Bangkok midnight',()=>{
 const r=[raw('1','Q-1'),raw('2','Q-2'),raw('3','Q-3'),raw('4','Q-4'),raw('5','Q-5')];
 const a=browser(make(r,[]),at,{routeReported:true});
 assert.equal(a.result.rows.length,5);
 const nextRows=r.map(map);
 Object.assign(nextRows[0],{actualArrivalAt:'2026-12-29T16:50:00Z',scheduleTbrArrivalAt:'2026-12-29T17:05:00Z'});
 Object.assign(nextRows[1],{scheduleTbrArrivalAt:'2026-12-29T17:10:00Z'});
 Object.assign(nextRows[2],{actualArrivalAt:'2026-12-29T17:40:00Z',scheduleTbrArrivalAt:'2026-12-29T17:01:00Z'});
 Object.assign(nextRows[3],{actualArrivalAt:'2026-12-29T17:30:00Z',unloadingState:1});
 Object.assign(nextRows[4],{queueCancelledAt:'2026-12-29T17:00:00Z'});
 const n=make(r,[],{current:nextRows});
 a.ctx.next={branch:hub,msStatus:'synced',rows:n.result.rows,lastSync:n.result.syncedAt,wtr010SourceEvidence:n.public};
 vm.runInContext('state.currentRows=next.rows;state.rows=next.rows;wtr010Accept(next,qaNow);state.summary="waiting";state.queue="queue"',a.ctx);
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),[]);
 assert.deepEqual(ms019Ids(a.ctx,'filteredRows()'),['1','3','2']);
 assert.deepEqual(ms019Ids(a.ctx,'filteredRows(false,"all")'),['1','3','2']);
 assert.equal(vm.runInContext('wtr010Count(wtr010PendingView(qaNow))',a.ctx),'0');
 assert.equal(vm.runInContext('inboundOperationalStage(state.currentRows[3])',a.ctx),'unloading');
 assert.equal(vm.runInContext('inboundOperationalStage(state.currentRows[4])',a.ctx),'none');
 // Older data must not resurrect any already progressed pending row.
 vm.runInContext('state.currentRows=payload.rows;state.rows=payload.rows;wtr010Accept(payload,qaNow)',a.ctx);
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),[]);
});
test('MS019 no Proof, estimated-only arrival and supplementary KIT never create waiting admission',()=>{
 const r=[raw('1',''),raw('2','Q-2'),raw('3','Q-3')];
 const rows=r.map(map);
 rows[2].scheduleKitArrivalAt='2026-12-29T17:00:00Z';
 const a=browser(make(r,[],{current:rows}),at,{routeReported:true});
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['2']);
 vm.runInContext('state.summary="waiting";state.queue="queue"',a.ctx);
 assert.deepEqual(ms019Ids(a.ctx,'filteredRows()'),[]);
});

// MS020: unresolved positive evidence is not a confirmed empty pending queue.
test('MS020 positive Bus witness without accepted KIT/TBR handoff is unknown until a new accepted arrival',()=>{
 const r=raw('1','ONE');const b=br('ONE');b.fleet_sign_info=fields('TBR: 2026-12-30 00:52:00');
 const unknown=make([r],[b]);
 assert.equal(declared(unknown),null);assert.equal(unknown.public.routeReview.handoffUnresolved,1);
 const a=browser(unknown,at,{routeReported:true});assert.equal(a.count,'—');
 vm.runInContext('state.summary="waiting";state.queue="queue"',a.ctx);
 assert.deepEqual(ms019Ids(a.ctx,'filteredRows()'),[]);
 const arrived={...map(r),scheduleTbrArrivalAt:'2026-12-29T17:52:00Z'};
 const accepted=make([r],[b],{current:[arrived]});
 assert.equal(declared(accepted).rows.length,0);assert.equal(accepted.public.routeReview.handoffUnresolved,0);
 const c=browser(accepted,at,{routeReported:true});assert.equal(c.count,'0');
 vm.runInContext('state.summary="waiting";state.queue="queue"',c.ctx);
 assert.deepEqual(ms019Ids(c.ctx,'filteredRows()'),['1']);
});
test('MS020 positive handoff mixed with valid pending preserves subset and reports uncertainty',()=>{
 const r=[raw('1','ONE'),raw('2','TWO')],b=br('ONE');b.kit_arrive_time=fields('2026-12-30 00:55:00');
 const x=make(r,[b,br('TWO')]);assert.equal(declared(x).rows.length,1);assert.equal(x.public.routeReview.handoffUnresolved,1);
 const a=browser(x,at,{routeReported:true});
 assert.equal(a.count,'1');assert.equal(a.result.routeIncomplete,true);
 const text=vm.runInContext(`var qaSmall={textContent:""},qaNode={querySelector:()=>qaSmall,setAttribute(){},title:""},qaCount={textContent:"",closest:()=>qaNode};
 document.getElementById=id=>id==="metric-wtr010-pending"?qaCount:null;
 wtr010Metric(wtr010PendingView(qaNow));qaSmall.textContent`,a.ctx);
 assert.match(text,/ยังตรวจไม่ครบ/);assert.match(text,/มีเที่ยวรอยืนยันเข้าคิว/);
});
test('MS020 serialized optional positive handoff cannot yield zero or revive pending',()=>{
 const x=make([raw('1','ONE')],[br('ONE')]);const input=JSON.parse(JSON.stringify(x.result));
 const b=br('ONE');b.next_store_info=fields('NE1','ปลายทาง','-','P:2026-12-30 01:00:00','A:2026-12-30 00:55:00');
 const y=make([raw('1','ONE')],[b]);const out=JSON.parse(JSON.stringify(input));
 out.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,input,out,y.bus,at);
 const pub=wtr010PublicSourceEvidence(hub,out,at);assert.equal(pub.routeReportedPending,null);assert.ok(pub.routeReview.handoffUnresolved>0);
 assert.equal(browser({...x,result:out,public:pub},at,{routeReported:true}).count,'—');
 const cleared=JSON.parse(JSON.stringify(out));
 cleared.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,out,cleared,x.bus,at);
 const later=wtr010PublicSourceEvidence(hub,cleared,at);
 assert.equal(later.routeReportedPending,null);assert.equal(later.operationalPending,null);assert.ok(later.routeReview.handoffUnresolved>0);
});
test('MS020 public projection rechecks supplemental-only progress rather than hiding its uncertainty',()=>{
 const x=make([raw('1','ONE'),raw('2','TWO')],[br('ONE'),br('TWO')]);
 x.result.rows[0].scheduleKitArrivalAt='2026-12-29T17:45:00Z';
 const pub=wtr010PublicSourceEvidence(hub,x.result,at);
 assert.equal(pub.routeReportedPending.rows.length,1);
 assert.equal(pub.routeReview.handoffUnresolved,1);assert.equal(pub.routeReview.unresolved,1);
 const a=browser({...x,public:pub},at,{routeReported:true});assert.equal(a.result.routeIncomplete,true);
});

test('MS020 conflicting previous positive and newest blank Bus page cannot bypass veto via matched fallback',()=>{
 const r=raw('1','ONE'),positive=br('ONE');positive.fleet_sign_info=fields('TBR: 2026-12-30 00:55:00');
 const x=make([r],[positive],{busTime:at-1000}),y=make([r],[br('ONE')]);
 x.bus.wtr010ObservedPages=[{...x.bus.wtr010ActivePage,page:2},y.bus.wtr010ActivePage];
 x.bus.wtr010ActivePage=y.bus.wtr010ActivePage;
 const result={...x.result};result.wtr010SourceEvidence=wtr010BuildSourceEvidence({hub,result,routeCoverage:x.result.wtr010SourceEvidence.route,routeAccepted:true,bus:x.bus,now:at});
 const pub=wtr010PublicSourceEvidence(hub,result,at);
 assert.equal(pub.routeReportedPending,null);assert.equal(pub.operationalPending,null);
 assert.equal(pub.routeReview.handoffUnresolved,1);
 assert.equal(browser({...x,result,public:pub},at,{routeReported:true}).count,'—');
});


// MS021: presentation-only compaction, source and admission still fully available.
function ms021Render(a) {
 return vm.runInContext('wtr010RenderView=wtr010PendingView(Date.now());[tableRow(state.currentRows[0]),card(state.currentRows[0])]',a.ctx);
}
function ms021Released(actual='2026-12-29 22:48:00') {
 const eta='2026-12-30 20:50:00', route={...raw('1','ACTIVE',3,eta),previous_estimate_start_time:'2026-12-29 23:00:00',previous_actual_start_time:actual};
 const bus={...br('ACTIVE',eta),leave_store_info:fields('OTHER_DC','attendanceรถออกจากคลังต้นทาง','-','P:2026-12-29 23:00:00','A:'+actual)};
 return {route,bus,eta};
}
test('MS021 selected fresh pending removes empty actuals and routine source status on both existing renderers',()=>{
 const {route,bus}=ms021Released();
 const a=browser(make([route],[bus]),at,{routeReported:true});
 assert.equal(a.count,'1');
 for(const h of ms021Render(a)){
  assert.match(h,/wtr010-pending-eta/);assert.match(h,/คาดว่าจะถึง<\/b>/);assert.match(h,/คาดว่าจะถึงใหม่/);
  assert.match(h,/ปล่อยก่อนเวลา · 12 นาที/);assert.match(h,/ออกต้นทางช้า<\/span><strong>0 นาที/);
  assert.match(h,/รอรถถึงคลัง/);assert.match(h,/ประมาณจากแผน/);
  assert.doesNotMatch(h,/ถึงจริง|ยังไม่มีเวลาจริง|arrival-system-row|ตรวจข้อมูลต้นทาง|ข้อมูล KIT\/TBR|พบคู่ TBR ในรอบสด|data-cancel-ms-route/);
 }
 const exp=vm.runInContext('wtr010Export(state.currentRows[0],wtr010SelectedItem(state.currentRows[0]),qaNow)',a.ctx);
 assert.match(exp['ตรวจข้อมูลจุดปล่อยรถ'],/2026-12-30 01:00:00/);
 assert.equal(exp['ข้อมูล KIT/TBR'],'พบคู่ TBR ในรอบสด');
 assert.equal(exp['ออกช้า (นาที)'],0);
 assert.equal(vm.runInContext('wtr010PendingView(qaNow).freshCorrelated',a.ctx),1);
});
test('MS021 stale and unmatched pairing keep visible warnings and unverified plan-only countdown',()=>{
 const {route,bus}=ms021Released();
 for(const [b,opts,label] of [[[bus],{busTime:at-16001},/รอยืนยันข้อมูลสด/],[[],{},/รอยืนยัน TBR/]]){
  const a=browser(make([route],b,opts),at,{routeReported:true});assert.equal(a.count,'1');
  for(const h of ms021Render(a)){assert.match(h,label);assert.match(h,/ข้อมูล KIT\/TBR/);assert.doesNotMatch(h,/arrival-system-row|ถึงจริง|ตรวจข้อมูลต้นทาง|ตรวจข้อมูลสาขาก่อนหน้า/);}
 }
 const a=browser(make([raw()],[]),at,{routeReported:true});
 for(const h of ms021Render(a)){assert.match(h,/ยังไม่พบเวลาปล่อยจริง/);assert.match(h,/ยังประเมินไม่ได้/);assert.match(h,/อิงแผนเดิม/);}
});
test('MS021 routine TBR status becomes an actual warning as the same observation ages, no refresh request',()=>{
 const {route,bus}=ms021Released();
 const a=browser(make([route],[bus]),at,{routeReported:true});
 assert.doesNotMatch(ms021Render(a)[0],/ข้อมูล KIT\/TBR/);
 vm.runInContext('Date.now=()=>qaNow+16001',a.ctx);
 for(const h of ms021Render(a))assert.match(h,/รอยืนยันข้อมูลสด/);
 vm.runInContext('Date.now=()=>qaNow+60001',a.ctx);
 assert.equal(vm.runInContext('wtr010PendingView(Date.now()).available',a.ctx),false);
});
test('MS021 nonselected and accepted arrival views preserve actual KIT/TBR fields and waiting queue',()=>{
 const {route,bus}=ms021Released();
 const a=browser(make([route],[bus]),at,{routeReported:true});
 const run=code=>vm.runInContext(code,a.ctx);
 run('state.summary="all"');
 for(const h of ms021Render(a)){assert.match(h,/arrival-system-row/);assert.match(h,/ถึงจริงที่ใช้/);assert.doesNotMatch(h,/wtr010-pending-eta/);}
 run('state.currentRows=state.currentRows.map(r=>({...r,actualArrivalAt:new Date(qaNow-60000).toISOString(),scheduleTbrArrivalAt:new Date(qaNow-30000).toISOString()}));state.rows=state.currentRows;state.summary="waiting";state.queue="queue";');
 assert.deepEqual(ms019Ids(a.ctx,'filteredRows()'),['1']);
 assert.equal(run('queueAdmissionArrival(state.currentRows[0]).toISOString()'),new Date(at-60000).toISOString());
 for(const h of ms021Render(a)){assert.match(h,/arrival-system-row/);assert.match(h,/<em>KIT<\/em>/);assert.match(h,/<em>TBR<\/em>/);assert.match(h,/ถึงจริงที่ใช้/);assert.doesNotMatch(h,/wtr010-pending-eta/);}
});
test('MS021 destination and drop retain distinct routing labels, unknown source details stay hidden only in selected pending',()=>{
 const {route,bus,eta}=ms021Released('2026-12-29 23:20:00');
 const drop={...route,type_text:'จุดดรอป'};
 const busDrop={...bus,next_store_info:fields('NE1','จุดดรอป','-','P:'+eta,'A:-')};
 const a=browser(make([drop],[busDrop]),at,{routeReported:true});assert.equal(a.count,'1');
 for(const h of ms021Render(a)){assert.match(h,/รอรถถึงจุดดรอป/);assert.match(h,/20 นาที/);assert.match(h,/wtr010-pending-eta/);assert.doesNotMatch(h,/arrival-system-row|data-cancel-ms-route/);}
});

// MS022: signed departure offset, exact timestamps and unchanged source/queue admission.
test('MS022 early departure adjusts ETA, render and XLSX export from the same full timestamp',()=>{
 const {route,bus}=ms021Released('2026-12-29 22:48:24');
 const a=browser(make([route],[bus]),at,{routeReported:true});
 const run=code=>vm.runInContext(code,a.ctx);
 const t=run('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)');
 assert.equal(t.delay,0);assert.equal(t.revised.toISOString(),'2026-12-30T13:38:24.000Z');
 assert.equal(t.target,Date.parse('2026-12-30T20:38:24+07:00'));
 assert.equal(t.actual.toISOString(),'2026-12-29T15:48:24.000Z');
 for(const html of ms021Render(a)){assert.match(html,/คาดว่าจะถึงใหม่/);assert.match(html,/ปล่อยก่อนเวลา · 12 นาที/);assert.ok(html.includes(run('shortDateTime("2026-12-30T13:38:24Z")')));assert.ok(html.includes(run('shortDateTime("2026-12-30T13:50:00Z")')));}
 const exported=run('wtr010Export(state.currentRows[0],wtr010SelectedItem(state.currentRows[0]),qaNow)');
 assert.equal(exported['คาดว่าจะถึงใหม่'],'2026-12-30 20:38:24');
 assert.equal(exported['ออกช้า (นาที)'],0);
});
test('MS022 signed ETA for owner sample with second precision, late, on-time and unknown departure',()=>{
 const sample=Date.parse('2026-12-30T18:00:00+07:00');
 for(const [actual,expected,delay] of [
  ['2026-12-30 17:20:30','2026-12-30T11:15:30.000Z',0],
  ['2026-12-30 18:10:00','2026-12-30T12:05:00.000Z',0],
  ['2026-12-30 18:20:29','2026-12-30T12:15:29.000Z',10],
  [null,null,null]
 ]){
  const r=ms019Release('1','2026-12-30 19:05:00','2026-12-30 18:10:00',actual);
  const now=actual&&Date.parse(actual.replace(' ','T')+'+07:00')>sample?Date.parse('2026-12-30T18:30:00+07:00'):sample;
  const a=browser(make([r],[],{routeTime:now,busTime:now,now,start:now-86400000,end:now+86400000}),now,{routeReported:true});
  assert.equal(a.count,'1');
  const t=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx);
  assert.equal(t.revised?.toISOString()||null,expected,actual);assert.equal(t.delay,delay,actual);
 }
});
test('MS022 early shift across Bangkok midnight reorders released group and countdown without changing planned date or queue admission',()=>{
 const r=[
  ms019Release('1','2026-12-30 01:10:00','2026-12-29 23:50:00','2026-12-29 22:20:00'),
  ms019Release('2','2026-12-30 00:10:00','2026-12-29 23:30:00','2026-12-29 23:30:00'),
  ms019Release('3','2026-12-30 00:05:00','2026-12-29 23:30:00',null)
 ];
 const a=browser(make(r,[]),at,{routeReported:true});
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['1','2','3']);
 const t=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx);
 assert.equal(t.revised.toISOString(),'2026-12-29T16:40:00.000Z');assert.equal(t.minutes,80);assert.equal(t.severity,'danger');
 assert.equal(vm.runInContext('wtr010BangkokDay(state.currentRows[0].estimatedArrivalAt)',a.ctx),'2026-12-30');
 assert.equal(vm.runInContext('queueAdmissionArrival(state.currentRows[0])',a.ctx),null);
});
test('MS022 unverified or invalid travel duration does not manufacture revised ETA',()=>{
 const r=ms019Release('1','2026-12-30 01:00:00','2026-12-29 23:00:00','2026-12-29 22:00:00');
 const a=browser(make([r],[]),at,{routeReported:true});
 const run=code=>vm.runInContext(code,a.ctx);
 run('globalThis.badItem={...wtr010PendingView(qaNow).byRow.get(state.currentRows[0])};badItem.previousDeparture={...badItem.previousDeparture,plannedAt:"2026-12-30T02:00:00+07:00"}');
 assert.equal(run('wtr010Timing(state.currentRows[0],badItem,qaNow).revised'),null);
 run('badItem.previousDeparture={...badItem.previousDeparture,plannedAt:"2026-12-29T23:00:00+07:00",etaBaseAt:"2026-12-30T02:00:00+07:00"}');
 assert.equal(run('wtr010Timing(state.currentRows[0],badItem,qaNow).revised'),null);
});

// MS024: departure event time only, exact existing route/bus occurrence.
// No provider calls, no new DB reads, no changes to nonpending admission.
const ms024Route=(actual,eta='2026-12-30 01:00:00',plan='2026-12-29 20:00:00')=>ms019Release('1',eta,plan,actual);
const ms024Bus=(actual,eta='2026-12-30 01:00:00',plan='2026-12-29 20:00:00',leave='OTHER_DC',type='attendanceรถออกจากคลังต้นทาง')=>({...br('Q-1',eta),leave_store_info:fields(leave,type,'-','P:'+plan,actual?'A:'+actual:'A:-')});
const ms024Timing=(x,now=at)=>{const a=browser(x,now,{routeReported:true});return {a,t:vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow)',a.ctx)};};
const ms024Iso=s=>new Date(Date.parse(s.replace(' ','T')+'+07:00')).toISOString();

test('MS024 earliest valid departure wins in both source orders, with signed seconds and exact desktop/mobile/export',()=>{
 for(const [routeActual,busActual] of [['2026-12-29 20:20:35','2026-12-29 20:18:17'],['2026-12-29 20:18:17','2026-12-29 20:20:35']]){
  const x=make([ms024Route(routeActual)],[ms024Bus(busActual)]);
  const p=declared(x).rows[0].previousDeparture;
  assert.equal(p.routeActualAt,ms024Iso(routeActual));assert.equal(p.busDeparture.actualAt,ms024Iso(busActual));
  assert.equal(p.actualAt,ms024Iso('2026-12-29 20:18:17'));assert.equal(p.stopType,'ORIGIN');
  const {a,t}=ms024Timing(x);assert.equal(t.actual.toISOString(),ms024Iso('2026-12-29 20:18:17'));
  assert.equal(t.revised.toISOString(),ms024Iso('2026-12-30 01:18:17'));assert.equal(t.delay,18);
  for(const html of ms021Render(a)){assert.match(html,/ปล่อยรถ \(ต้นทาง\)/);assert.match(html,/คาดว่าจะถึงใหม่/);assert.ok(html.includes(vm.runInContext('shortDateTime("2026-12-30T01:18:17+07:00")',a.ctx)));}
  assert.equal(vm.runInContext('wtr010Export(state.currentRows[0],wtr010SelectedItem(state.currentRows[0]),qaNow)["คาดว่าจะถึงใหม่"]',a.ctx),'2026-12-30 01:18:17');
 }
});
test('MS024 one source can supply valid departure immediately; no verified actual means no revised ETA',()=>{
 for(const [r,b,expected] of [
  [null,'2026-12-29 19:45:12','2026-12-29 19:45:12'],
  ['2026-12-29 19:45:12',null,'2026-12-29 19:45:12'],
  [null,null,null],
 ]){
  const x=make([ms024Route(r)],[ms024Bus(b)]);assert.equal(declared(x).rows.length,1);
  const {t}=ms024Timing(x);assert.equal(t.actual?.toISOString()||null,expected?ms024Iso(expected):null);
  assert.equal(t.revised?.toISOString()||null,expected?ms024Iso('2026-12-30 00:45:12'):null);
 }
 const x=make([ms024Route('2026-12-29 19:45:12')],[]);
 assert.equal(ms024Timing(x).t.actual.toISOString(),ms024Iso('2026-12-29 19:45:12'));
});
test('MS024 bus observation after Route snapshot can supply actual newer than Route observation clock',()=>{
 const r=ms024Route(null,'2026-12-30 02:00:00','2026-12-30 00:50:00');
 const b=ms024Bus('2026-12-30 00:59:55','2026-12-30 02:00:00','2026-12-30 00:50:00');
 const x=make([r],[b],{routeTime:at-10000,busTime:at,now:at});
 const {t}=ms024Timing(x);assert.equal(t.actual.toISOString(),ms024Iso('2026-12-30 00:59:55'));
 assert.equal(t.revised.toISOString(),ms024Iso('2026-12-30 02:09:55'));
});
test('MS024 delayed Bus data reconciles same serialized Route occurrence and never promotes Bus actual to Route evidence',()=>{
 const r=ms024Route('2026-12-29 20:20:35'),first=make([r],[]),late=make([r],[ms024Bus('2026-12-29 20:18:17')]);
 const base=JSON.parse(JSON.stringify(first.result)),out=JSON.parse(JSON.stringify(base));
 out.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,base,out,late.bus,at);
 let pub=wtr010PublicSourceEvidence(hub,out,at);
 assert.equal(pub.routeReportedPending.rows[0].previousDeparture.routeActualAt,ms024Iso('2026-12-29 20:20:35'));
 assert.equal(pub.routeReportedPending.rows[0].previousDeparture.actualAt,ms024Iso('2026-12-29 20:18:17'));
 assert.equal(ms024Timing({...late,result:out,public:pub}).t.revised.toISOString(),ms024Iso('2026-12-30 01:18:17'));
 const next=JSON.parse(JSON.stringify(out));
 next.wtr010SourceEvidence=wtr010MergeSourceEvidence(hub,out,next,first.bus,at);
 pub=wtr010PublicSourceEvidence(hub,next,at);
 assert.equal(pub.routeReportedPending.rows[0].previousDeparture.actualAt,ms024Iso('2026-12-29 20:20:35'));
 assert.equal(pub.routeReportedPending.rows[0].previousDeparture.busDeparture,null);
});
test('MS024 Bus-first then accepted Route snapshot updates ETA in-place; older API reply is not the event authority',()=>{
 const bus=ms024Bus('2026-12-29 20:20:35'),first=make([ms024Route(null)],[bus]);
 const a=browser(first,at,{routeReported:true}),run=code=>vm.runInContext(code,a.ctx);
 assert.equal(run('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow).byRow.get(state.currentRows[0]),qaNow).revised.toISOString()'),ms024Iso('2026-12-30 01:20:35'));
 const second=make([ms024Route('2026-12-29 20:18:17')],[bus],{routeTime:at+1000,busTime:at,now:at+1000});
 a.ctx.next={branch:hub,msStatus:'synced',rows:second.result.rows,lastSync:second.result.syncedAt,wtr010SourceEvidence:second.public};
 run('state.currentRows=next.rows;state.rows=next.rows;wtr010Accept(next,qaNow+1000)');
 assert.equal(run('wtr010PendingView(qaNow+1000).rows.length'),1);
 assert.equal(run('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow+1000).byRow.get(state.currentRows[0]),qaNow+1000).revised.toISOString()'),ms024Iso('2026-12-30 01:18:17'));
});
test('MS024 strict trip/stop/plan/date/observation guards keep valid Route fallback',()=>{
 const r=ms024Route('2026-12-29 20:20:35'),earlier='2026-12-29 20:18:17';
 const good=ms024Bus(earlier);
 for(const [bus,options] of [
  [[ms024Bus(earlier,'2026-12-30 01:00:00','2026-12-29 19:00:00')],{}],
  [[ms024Bus(earlier,'2026-12-30 01:00:00','2026-12-29 20:00:00','NE1')],{}],
  [[ms024Bus(earlier,'2026-12-30 01:00:00','2026-12-29 20:00:00','')],{}],
  [[ms024Bus(earlier,'2026-12-30 01:00:00','2026-12-29 20:00:00','OTHER_DC','other')],{}],
  [[{...good,proof_id:fields('OTHER')}],{}],
  [[{...good,line_info:fields('OTHER')}],{}],
  [[ms024Bus(earlier,'2026-12-29 01:00:00')],{}],
  [[ms024Bus('2026-12-30 01:00:01')],{}],
  [[ms024Bus('invalid')],{}],
  [[good,good],{}],
  [[good],{busTime:at-60001}]
 ]){
  const x=make([r],bus,options),p=declared(x).rows[0].previousDeparture;
  assert.equal(p.actualAt,ms024Iso('2026-12-29 20:20:35'));assert.equal(p.busDeparture,null);
  assert.equal(ms024Timing(x).t.actual.toISOString(),ms024Iso('2026-12-29 20:20:35'));
 }
});
test('MS024 corrupted serialized Bus occurrence or observation cannot select earlier time',()=>{
 const x=make([ms024Route('2026-12-29 20:20:35')],[ms024Bus('2026-12-29 20:18:17')]);
 for(const patch of [{occurrenceId:'WRONG'},{observedAt:new Date(at-1000).toISOString()},{plannedAt:ms024Iso('2026-12-29 20:30:00')},{actualAt:ms024Iso('2026-12-30 01:00:01')}]) {
  const copy=JSON.parse(JSON.stringify(x.result)),p=copy.wtr010SourceEvidence.routeReportedPending.rows[0].previousDeparture;
  Object.assign(p.busDeparture,patch);p.actualAt=ms024Iso('2026-12-29 19:00:00');
  const pub=wtr010PublicSourceEvidence(hub,copy,at);
  assert.equal(pub.routeReportedPending.rows[0].previousDeparture.actualAt,ms024Iso('2026-12-29 20:20:35'));
 }
});
test('MS024 Bus early evidence expires independently of valid Route data in selected view',()=>{
 const x=make([ms024Route('2026-12-29 20:20:35')],[ms024Bus('2026-12-29 20:18:17')],{busTime:at-59000});
 const a=ms024Timing(x).a;
 const timing=vm.runInContext('wtr010Timing(state.currentRows[0],wtr010PendingView(qaNow+1001).byRow.get(state.currentRows[0]),qaNow+1001)',a.ctx);
 assert.equal(timing.actual.toISOString(),ms024Iso('2026-12-29 20:20:35'));
 assert.equal(timing.revised.toISOString(),ms024Iso('2026-12-30 01:20:35'));
});
test('MS024 earlier departure across Bangkok midnight affects only pending-card ETA and released-first sort',()=>{
 const r=ms024Route(null,'2026-12-30 01:10:00','2026-12-29 23:50:00');
 const b=ms024Bus('2026-12-29 22:20:00','2026-12-30 01:10:00','2026-12-29 23:50:00');
 const r2=ms019Release('2','2026-12-30 00:10:00','2026-12-29 23:30:00','2026-12-29 23:30:00');
 const r3=ms019Release('3','2026-12-30 00:05:00','2026-12-29 23:30:00',null);
 const x=make([r,r2,r3],[b]);const {a,t}=ms024Timing(x);
 assert.equal(t.revised.toISOString(),ms024Iso('2026-12-29 23:40:00'));
 assert.deepEqual(ms019Ids(a.ctx,'wtr010PendingView(qaNow).rows'),['1','2','3']);
 assert.equal(vm.runInContext('wtr010BangkokDay(state.currentRows[0].estimatedArrivalAt)',a.ctx),'2026-12-30');
 assert.equal(vm.runInContext('queueAdmissionArrival(state.currentRows[0])',a.ctx),null);
 assert.equal(vm.runInContext('state.summary="waiting"; state.queue="queue"; filteredRows().length',a.ctx),0);
});

}

// MS022: use exact staged Worker wrapper and real Turso HTTP adapter. Only
// network transport and clock are fake; no actual DB requests or data writes.
{
const root=path.join(expected,'.dev-runtime/src');
const worker=fs.readFileSync(path.join(root,'index.js'),'utf8');
const adapter=fs.readFileSync(path.join(root,'turso-d1.js'),'utf8');
function fn(name){const start=worker.indexOf('function '+name+'(');assert.ok(start>=0,name);const rest=worker.slice(start);return (worker.slice(start-6,start)==='async '?'async ':'')+rest.slice(0,rest.indexOf('\n}')+2);}
function method(name){const start=worker.indexOf('  '+name+'(');assert.ok(start>=0,name);const rest=worker.slice(start);return rest.slice(0,rest.indexOf('\n  }')+4);}
function harness(grace=true){
 let now=0,id=0;
 const timers=new Map(),calls=[],deadlines=[],logs=[],background=[];
 const flush=async()=>{for(let i=0;i<100;i++)await Promise.resolve();};
 const ctx=vm.createContext({AbortController,URL,console:{warn(){},error(){},log(line){logs.push(JSON.parse(line));}},performance:{now:()=>now},
  Date:class extends Date{static now(){return now;}},
  setTimeout(fn,ms){const n=++id;deadlines.push(ms);timers.set(n,{fn,at:now+ms});return n;},
  clearTimeout(n){timers.delete(n);},recentMsSync:new Map(),msTraceEnvelope:()=>({}),wtr010PublicSourceEvidence:()=>null});
 vm.runInContext(adapter.replace(/export /g,'')+'\nglobalThis.Database=TursoD1Database;',ctx);
 vm.runInContext(worker.slice(worker.indexOf('// MS_TURSO_TIMEOUT_PRODUCER_V1_WORKER'))+'\n'+['msLiveDbStage','msTursoAvailability','msLiveDatabaseEnv','wtr010TransportScopeMatches'].map(fn).join('\n'),ctx);
 const db=new ctx.Database({url:'https://mock.invalid',authToken:'TEST_ONLY',fetchImpl:(url,init)=>{
  let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});
  const call={body:JSON.parse(init.body),signal:init.signal,resolve, reject};
  call.ok=(value='accepted')=>resolve({ok:true,status:200,json:async()=>({baton:'QA_BATON',results:call.body.requests.map(request=>request.type==='execute'?{type:'ok',response:{type:'execute',result:{cols:[{name:'value'}],rows:[[{type:'text',value}]],affected_row_count:0}}}:{type:'ok'})})});
  // Deliberately ignore abort at transport, as in the reported late-success case.
  calls.push(call);return promise;
 }});
 const env={DB:db,DEV_ACCEPTANCE_TELEMETRY:'1',MS_BACKGROUND_WAIT:task=>background.push(task)};
 const live=ctx.msLiveDatabaseEnv(env,'NE1',grace).DB;
 const advance=async ms=>{const target=now+ms;while(true){const next=[...timers].filter(([,t])=>t.at<=target).sort((a,b)=>a[1].at-b[1].at)[0];if(!next)break;now=next[1].at;timers.delete(next[0]);next[1].fn();await flush();}now=target;await flush();};
 const trace=()=>JSON.parse(JSON.stringify(ctx.msProducerTraceEnvelope(env,'NE1')));
 const observe=promise=>{const state={done:false,value:null,error:null};promise.then(value=>{state.done=true;state.value=value;},error=>{state.done=true;state.error=error;});return state;};
 return {ctx,env,db,live,calls,deadlines,logs,background,advance,flush,trace,observe};
}
for(const [name,sql] of [
 ['route','SELECT * FROM ms_routes WHERE hub=?'],
 ['snapshot','SELECT source_hash,rows_json FROM ms_live_cache WHERE hub=?'],
 ['credential','SELECT session_cipher FROM ms_connections WHERE hub=?'],
 ['settings','SELECT * FROM hub_settings WHERE branch=?'],
 ['claim','SELECT state FROM ms_sync_claims WHERE hub=?'],
 ['completion','SELECT * FROM ms_route_history WHERE hub=?']
]){
 test('MS022 '+name+' real adapter accepts single response at 3100 ms without degradation or extra fetch',async()=>{
  const h=harness(),p=h.observe(h.live.prepare(sql).bind('NE1').first('value'));
  await h.advance(2800);assert.equal(p.done,false);assert.equal(h.calls.length,1);assert.equal(h.calls[0].signal.aborted,false);
  await h.advance(300);h.calls[0].ok();await h.flush();
  assert.equal(p.value,'accepted');assert.equal(p.error,null);assert.equal(h.calls.length,1);assert.equal(h.calls[0].signal.aborted,false);
  assert.ok(h.logs.some(x=>x.event==='ms_live_db_read_grace'&&x.softDeadlineMs===2800&&x.hardDeadlineMs===5000&&x.elapsedMs===3100&&x.outcome==='SUCCESS'));
  const phase=h.trace().msTursoCriticalPathPhaseTrace;
  assert.ok(phase.events.some(x=>x.phase==='DB_ACCOUNTING'&&x.outcome==='SUCCESS'&&x.operationElapsedMs===3100));
  assert.ok(!phase.events.some(x=>x.phase==='LOCAL_DEADLINE_EXPIRED'||x.phase==='LOCAL_ABORT_REQUESTED'));
 });
}
test('MS022 fast read uses original cumulative budget, reserves returned, exact signed hard boundary and subsequent write preserved',async()=>{
 const h=harness();let p=h.observe(h.live.prepare('SELECT * FROM ms_live_cache').first());
 await h.advance(100);h.calls[0].ok();await h.flush();assert.equal(p.done,true);
 p=h.observe(h.live.prepare('SELECT * FROM ms_connections').first());
 await h.advance(4999);h.calls[1].ok();await h.flush();assert.equal(p.done,true);assert.equal(p.error,null);
 p=h.observe(h.live.prepare('UPDATE ms_live_cache SET rows_json=?').bind('QA').run());
 assert.equal(h.deadlines.at(-1),2700);await h.advance(2699);h.calls[2].ok();await h.flush();assert.equal(p.error,null);assert.equal(p.done,true);
 assert.equal(h.calls.length,3);
});
test('MS022 hard timeout at 5000, abort and real degraded error retained; late success never admitted or retried',async()=>{
 const h=harness(),p=h.observe(h.live.prepare('SELECT * FROM ms_routes').first());
 await h.advance(5000);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls[0].signal.aborted,true);assert.equal(p.error.dbTrace.remainingBeforeMs,5000);
 await h.advance(200);h.calls[0].ok();await h.flush();assert.equal(p.value,null);assert.equal(h.calls.length,1);
 const q=h.observe(h.live.prepare('SELECT * FROM ms_live_cache').first());await h.flush();assert.equal(q.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls.length,1);
});
test('MS022 no retry after nominal deadline for genuine network or HTTP 503 error',async()=>{
 for(const kind of ['network','http']){
  const h=harness();const p=h.observe(h.live.prepare('SELECT * FROM ms_live_cache').first());
  await h.advance(3100);
  if(kind==='network')h.calls[0].reject(new TypeError('QA_NETWORK'));else h.calls[0].resolve({ok:false,status:503,json:async()=>({message:'QA_UNAVAILABLE'})});
  await h.flush();assert.equal(p.error?.code,kind==='network'?'TURSO_NETWORK_ERROR':'TURSO_HTTP_ERROR');assert.equal(h.calls.length,1);
  assert.equal(h.logs.at(-1).outcome,'ERROR');
 }
});
test('MS022 inherited early read retry uses one hard deadline, never a third attempt',async()=>{
 const h=harness(),p=h.observe(h.live.prepare('SELECT * FROM ms_live_cache').first('value'));
 await h.advance(100);h.calls[0].reject(new TypeError('QA_NETWORK'));await h.flush();assert.equal(h.calls.length,2);
 await h.advance(3000);h.calls[1].ok();await h.flush();assert.equal(p.value,'accepted');assert.equal(h.deadlines.filter(x=>x===5000).length,1);
});
test('MS022 no extension for writes, open transaction, unknown/multi-statement reads, or disabled lane',async()=>{
 for(const [sql,enabled,opts] of [
  ['UPDATE ms_routes SET hub=?',true,undefined],['COMMIT',true,{baton:'QA'}],
  ['SELECT * FROM ms_routes',true,{baton:'QA'}],['SELECT 1',true,undefined],
  ['SELECT * FROM ms_routes; UPDATE ms_routes SET hub=?',true,undefined],
  ['SELECT * FROM ms_routes',false,undefined]
 ]){
  const h=harness(enabled);const p=h.observe(h.live._pipeline([{type:'execute',stmt:{sql}},{type:'close'}],opts));
  assert.equal(h.deadlines[0],2800);await h.advance(2800);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls[0].signal.aborted,true);assert.equal(h.calls.length,1);h.calls[0].ok();await h.flush();
 }
});
test('MS022 Route transaction still rolls back abandoned late BEGIN after hard limit, never sends COMMIT',async()=>{
 const h=harness();const p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
 await h.advance(5000);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls[0].signal.aborted,true);
 await h.advance(300);h.calls[0].ok();await h.flush();
 assert.equal(h.calls.length,2);assert.equal(h.calls[1].body.requests[0].stmt.sql,'ROLLBACK');h.calls[1].ok();await h.flush();assert.ok(!h.calls.some(c=>c.body.requests.some(r=>r.stmt?.sql==='COMMIT')));
});
test('MS022 overlap reserve bounded before submit, no extra fetch or unbounded late acceptance',async()=>{
 const h=harness();const p=[0,1,2].map(()=>h.observe(h.live.prepare('SELECT * FROM ms_routes').first()));
 assert.deepEqual(h.deadlines.slice(0,3),[5000,5000,2800]);assert.equal(h.calls.length,3);
 await h.advance(200);h.calls[2].ok();await h.flush();
 await h.advance(2900);h.calls[0].ok();h.calls[1].ok();await h.flush();
 assert.ok(p.every(x=>x.done&&!x.error));
 const q=h.observe(h.live.prepare('SELECT * FROM ms_routes').first());
 assert.equal(h.deadlines.at(-1),3800);await h.advance(3799);h.calls[3].ok();await h.flush();assert.equal(q.error,null);
 const r=h.observe(h.live.prepare('SELECT * FROM ms_routes').first());assert.equal(h.deadlines.at(-1),2800);await h.advance(2800);assert.equal(r.error?.code,'TURSO_LIVE_TIMEOUT');
});
test('MS022 cold stream snapshot joins late actual settings response, preserves true error and does not replay superseded result',async()=>{
 for(const fail of [false,true]){
  const h=harness();
  // Use the actual staged stream method; only external settings mapping is isolated.
  h.ctx.msTraceSettingsRead=async(env)=>{await env.DB.prepare('SELECT * FROM hub_settings').first();return {msVehicleLimits:[{type:'QA',minutes:90}]};};
  vm.runInContext('class Owner {\n'+method('async streamPayload')+'\n}\nglobalThis.Owner=Owner;',h.ctx);
  const owner=new h.ctx.Owner();owner.env=h.env;owner.lastResult={status:'degraded',errorCode:'TURSO_LIVE_TIMEOUT',rows:[{hub:'NE1',id:'old'}],syncedAt:'2026-12-30T00:00:00Z'};
  owner.refresh=async()=>owner.lastResult;
  const p=h.observe(owner.streamPayload('NE1'));await h.flush();assert.equal(h.calls.length,1);
  owner.lastResult={status:'synced',rows:[{hub:'NE1',id:'new'}],syncedAt:'2026-12-30T00:00:04Z'};
  await h.advance(3100);
  if(fail)h.calls[0].reject(new TypeError('QA_NETWORK'));else h.calls[0].ok();
  await h.flush();
  assert.equal(p.error,null);assert.equal(p.value.rows[0].id,'new');assert.equal(p.value.lastSync,'2026-12-30T00:00:04Z');
  assert.equal(p.value.msStatus,fail?'degraded':'synced');assert.equal(p.value.errorCode,fail?'TURSO_NETWORK_ERROR':'');
  assert.equal(h.calls.length,1);
 }
});
test('MS022 actual seven-statement route batch at 3100 ms and matching COMMIT at 3100 ms succeeds once, only real acknowledgement',async()=>{
 const h=harness();
 const p=h.observe(h.live.batch(Array.from({length:7},()=>h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1'))));
 await h.advance(2800);assert.equal(p.done,false);assert.equal(h.calls.length,1);assert.equal(h.calls[0].signal.aborted,false);
 await h.advance(300);h.calls[0].ok();await h.flush();
 assert.equal(h.calls.length,2);assert.equal(h.calls[1].body.requests[0].stmt.sql,'COMMIT');assert.equal(h.calls[1].body.baton,'QA_BATON');
 assert.equal(h.deadlines.at(-1),5000);assert.equal(p.done,false);
 await h.advance(3100);h.calls[1].ok();await h.flush();assert.equal(p.done,true);assert.equal(p.error,null);assert.equal(p.value.length,7);assert.equal(h.calls.length,2);
 assert.equal(h.logs.filter(x=>x.event==='ms_live_db_route_transaction_grace'&&x.outcome==='SUCCESS').length,2);
 const events=h.trace().msTursoCriticalPathPhaseTrace.events;
 assert.ok(events.some(e=>e.phase==='BEGIN_ACKNOWLEDGED'));assert.ok(events.some(e=>e.phase==='COMMIT_ACKNOWLEDGED'));
 assert.ok(!events.some(e=>e.phase==='LOCAL_DEADLINE_EXPIRED'));
});
test('MS022 slow matching COMMIT hard timeout leaves unknown, no retry, no rollback or success after late commit',async()=>{
 const h=harness(),p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
 await h.advance(100);h.calls[0].ok();await h.flush();assert.equal(h.calls.length,2);
 await h.advance(4999);assert.equal(p.done,false);await h.advance(1);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls[1].signal.aborted,true);
 await h.advance(100);h.calls[1].ok();await h.flush();assert.equal(h.calls.length,2);assert.equal(p.value,null);
 assert.ok(h.trace().msTursoCriticalPathPhaseTrace.events.some(e=>e.phase==='TRANSACTION_OUTCOME_UNKNOWN'));
});
test('MS022 unrelated and mixed table transaction keep original 2800 hard bound',async()=>{
 for(const list of [['UPDATE audit_log SET detail=?'],['UPDATE ms_routes SET hub=?','UPDATE ms_connections SET last_error=?']]){
  const h=harness(),p=h.observe(h.live.batch(list.map(sql=>h.live.prepare(sql).bind('QA'))));
  assert.equal(h.deadlines[0],2800);await h.advance(2800);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');h.calls[0].ok();await h.flush();assert.equal(h.calls[1].body.requests[0].stmt.sql,'ROLLBACK');h.calls[1].ok();await h.flush();
 }
});
test('MS022 route transaction stays bounded by existing 60-second cumulative route budget',async()=>{
 const h=harness();
 for(let i=0;i<6;i++){
  const p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
  await h.advance(4900);h.calls[i*2].ok();await h.flush();
  await h.advance(4900);h.calls[i*2+1].ok();await h.flush();
  assert.equal(p.error,null);assert.equal(p.done,true);
 }
 const p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
 assert.equal(h.deadlines.at(-1),1200);await h.advance(1200);assert.equal(p.error?.code,'TURSO_LIVE_TIMEOUT');assert.equal(h.calls.length,13);
 h.calls[12].ok();await h.flush();assert.equal(h.calls[13].body.requests[0].stmt.sql,'ROLLBACK');h.calls[13].ok();await h.flush();
});
test('MS022 malformed route begin acknowledgement never commits; valid baton gets one rollback',async()=>{
 const h=harness(),p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
 await h.advance(3100);h.calls[0].resolve({ok:true,status:200,json:async()=>({baton:'QA_BATON',results:[]})});await h.flush();
 assert.equal(p.error?.code,'TURSO_PROTOCOL_ERROR');assert.equal(h.calls.length,2);assert.equal(h.calls[1].body.requests[0].stmt.sql,'ROLLBACK');h.calls[1].ok();await h.flush();
});
test('MS022 malformed COMMIT acknowledgement cannot be accepted, replayed or rolled back as though certainly failed',async()=>{
 const h=harness(),p=h.observe(h.live.batch([h.live.prepare('UPDATE ms_routes SET hub=?').bind('NE1')]));
 await h.advance(20);h.calls[0].ok();await h.flush();
 await h.advance(3100);h.calls[1].resolve({ok:true,status:200,json:async()=>({results:[]})});await h.flush();
 assert.equal(p.error?.code,'TURSO_PROTOCOL_ERROR');assert.equal(p.value,null);assert.equal(h.calls.length,2);
 assert.ok(h.trace().msTursoCriticalPathPhaseTrace.events.some(e=>e.phase==='TRANSACTION_OUTCOME_UNKNOWN'));
});
test('MS022 real coordinator opts in, HTTP carries error code and 4-second poll retained; legacy paths not extended',()=>{
 assert.match(worker,/if \(key === "MS_LIVE_DB_GRACE"\) return true/);
 assert.match(worker,/msLiveDatabaseEnv\(env, "", env.MS_LIVE_DB_GRACE === true\)/);
 assert.match(worker,/msTraceSettingsRead\(msLiveDatabaseEnv\(env, branch, true\), branch\)/);
 assert.match(worker,/msStatus: live.status,\s*syncError: live.error \|\| "",\s*errorCode: live.errorCode \|\| ""/);
 assert.match(method('async streamPayload'),/pollMs: 4000/);
 assert.match(method('async refresh'),/if \(this.active\) return this.lastResult \|\| this.active/);
});
}

// MS023A fixture tests use actual SQLite, no provider calls.
{
const {DatabaseSync}=await import("node:sqlite");
const root=expected;
const staged=path.join(root,'.dev-runtime/src');
const src=fs.readFileSync(path.join(staged,'index.js'),'utf8');
const {MS_CANONICAL_BUSINESS_DAY_SQL,canonicalMsBusinessDay}=await import(pathToFileURL(path.join(staged,'ms-operational-truth-v1.js')));
const section=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const c=vm.createContext({MS_CANONICAL_BUSINESS_DAY_SQL,canonicalMsBusinessDay,Date,Set,Map,setTimeout,clearTimeout,
 access:(hub,a)=>a.branches.includes(hub),fail:(message,code,status)=>{throw Object.assign(new Error(message),{code,status})}});
vm.runInContext(section('function thaiDateBoundary(', '// MS_HAR_BROWSER_CONTEXT_V1')+section('function normalizeMsAttendance(', 'export function msDate(')+section('async function verifiedCompletionRouteIds(', 'async function ensureMsCompletionRepair(')+section('async function msDailyArchive(', 'async function msArchiveTotal('),c);
function fixture(){
 const db=new DatabaseSync(':memory:'), statements=[];
 db.exec('CREATE TABLE ms_route_history (history_id TEXT PRIMARY KEY,route_id TEXT NOT NULL,hub TEXT NOT NULL,event_type TEXT NOT NULL,snapshot_at TEXT NOT NULL,payload_json TEXT NOT NULL,synced_by TEXT NOT NULL);CREATE TABLE ms_route_registry(hub TEXT NOT NULL,route_id TEXT NOT NULL,first_seen_at TEXT,PRIMARY KEY(hub,route_id));CREATE TABLE ms_route_cancellations(hub TEXT,route_id TEXT,active INTEGER,cancelled_at TEXT,cancelled_by TEXT,reason TEXT);');
 for(const name of ['0007_ms_history_read_index.sql','0010_ms_daily_history_read_index.sql','0012_ms_route_latest_pointer.sql'])db.exec(fs.readFileSync(path.join(root,'migrations',name),'utf8'));
 db.exec("INSERT INTO ms_route_latest_meta(id,ready)VALUES(1,1)");
 let n=0;const add=(r,snapshot='2026-12-29T19:00:00.000Z',event='UPDATED',by='MS_AUTO')=>{
 const row={hub:'NE1',proofId:'SHARED',attendanceType:'ปลายทาง',actualArrivalAt:'2026-12-29T16:00:00.000Z',estimatedArrivalAt:'2026-12-29T16:00:00.000Z',...r};
 db.prepare('INSERT OR IGNORE INTO ms_route_registry VALUES(?,?,?)').run(row.hub,row.id,snapshot);
 db.prepare('INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)').run('h'+(++n),row.id,row.hub,event,snapshot,JSON.stringify(row),by);
 };
 add({id:'cross',unloadingState:1},'2026-12-29T16:00:00.000Z','FIRST_SEEN');
 add({id:'cross',unloadingState:2,unloadingCompletedAt:'2026-12-29T17:20:00.000Z'},'2026-12-29T17:21:00.000Z');
 add({id:'sched',unloadingState:2,completionSource:'SCHEDULE',unloadingCompletedAt:'2026-12-29T19:00:00.000Z'},'2026-12-29T19:01:00.000Z','FIRST_SEEN');
 add({id:'unverified',unloadingState:2,unloadingCompletedAt:'2026-12-29T18:00:00.000Z'},'2026-12-29T18:01:00.000Z','FIRST_SEEN');
 add({id:'drop',attendanceType:'จุดดรอป',actualDepartureAt:'2026-12-30T16:59:59.999Z'},'2026-12-30T17:00:00.000Z');
 add({id:'next',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-30T17:00:00.000Z'},'2026-12-30T17:01:00.000Z');
 add({id:'otherhub',hub:'EA2',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-29T19:00:00.000Z'});
 add({id:'noproof',proofId:'',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-29T19:00:00.000Z'});
 for(let i=0;i<1000;i++)add({id:'old'+i,attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-20T10:00:00.000Z'},'2026-12-20T10:01:00.000Z');
 const env={DB:{prepare(sql){assert.match(sql,/^\s*(SELECT|WITH)/i);const entry={sql,args:[],plan:[]};statements.push(entry);return{bind(...v){entry.args=v;return this},async all(){entry.plan=db.prepare('EXPLAIN QUERY PLAN '+sql).all(...entry.args).map(x=>x.detail);return {results:db.prepare(sql).all(...entry.args)}},async first(){return db.prepare(sql).get(...entry.args)}}}}};
 return {db,env,statements,add,actor:{branches:['NE1']}};
}
test('MS023 report uses pointer + scoped proof, includes cross-midnight, exact last millisecond, distinct repeated barcode, excludes unverified/other HUB/no proof',async()=>{
 const f=fixture();try{const r=await c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30');assert.deepEqual(Array.from(r.rows,x=>x.id).sort(),['cross','drop','sched']);assert.equal(r.complete,true);assert.equal(r.upstreamMsCalls,0);assert.equal(r.historyWrites,0);assert.equal(f.statements.length,3);assert.match(f.statements[0].sql,/SELECT ready, EXISTS/);assert.match(f.statements[1].plan.join(' '),/SEARCH l USING INDEX|SEARCH l USING COVERING INDEX/);assert.match(f.statements[1].plan.join(' '),/SEARCH h USING INTEGER PRIMARY KEY/);assert.doesNotMatch(f.statements[1].plan.join(' '),/SEARCH h USING INDEX idx_ms_route_history/);assert.match(f.statements[2].sql,/route_id IN/);console.log('MS023_PLAN',f.statements.map(x=>x.plan.join(' | ')).join('\n'));}finally{f.db.close()}
});
test('MS023 report authorization, ready marker, invalid date, maximum range, zero matches',async()=>{
 const f=fixture();try{await assert.rejects(c.msCompletionReport(f.env,f.actor,'EA2','2026-12-30','2026-12-30'),{code:'FORBIDDEN'});assert.equal(f.statements.length,0);await assert.rejects(c.msCompletionReport(f.env,f.actor,'NE1','2026-02-31','2026-03-04'),{code:'INVALID_DATE_RANGE'});await assert.rejects(c.msCompletionReport(f.env,f.actor,'NE1','2026-11-01','2026-12-30'),{code:'DATE_RANGE_TOO_LARGE'});assert.equal((await c.msCompletionReport(f.env,f.actor,'NE1','2026-12-25','2026-12-25')).rows.length,0);f.db.exec('UPDATE ms_route_latest_meta SET ready=0');await assert.rejects(c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30'),{code:'HISTORY_POINTER_UNAVAILABLE'});}finally{f.db.close()}
});
test('MS023 daily 7 inclusive days, 8 rejected before db, completion proof at cutoff, last millisecond',async()=>{
 const f=fixture();try{const r=await c.msDailyArchive(f.env,f.actor,'NE1','2026-12-23','2026-12-29');assert.equal(r.asOf,'2026-12-29T16:59:59.999Z');const cross=r.rows.find(x=>x.id==='cross');assert.equal(cross.unloadingState,1);assert.equal(cross.completionObservedLive,false);const count=f.statements.length;await assert.rejects(c.msDailyArchive(f.env,f.actor,'NE1','2026-12-23','2026-12-30'),{code:'DATE_RANGE_TOO_LARGE'});assert.equal(f.statements.length,count);const next=await c.msDailyArchive(f.env,f.actor,'NE1','2026-12-24','2026-12-30');assert.equal(next.rows.find(x=>x.id==='cross').completionObservedLive,true);assert.equal(next.rows.find(x=>x.id==='unverified').unloadingCompletedAt,'');}finally{f.db.close()}
});

test('MS023B optional day and finish expression indexes preserve exact results, cross-day corrections, timestamps, and cancellation scope',async()=>{
 const f=fixture();try{
  f.add({id:'moved',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-29T09:00:00.000Z'},'2026-12-29T10:00:00.000Z');
  f.add({id:'moved',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-30T12:00:00.000Z'},'2026-12-30T13:00:00.000Z');
  f.add({id:'tie',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-29T09:00:00.000Z'},'2026-12-29T10:00:00.000Z');
  f.add({id:'tie',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-30T12:00:00.000Z'},'2026-12-29T10:00:00.000Z');
  f.db.prepare("INSERT INTO ms_route_cancellations VALUES(?,?,?,?,?,?)").run('NE1','cross',1,'2026-12-29T12:00:00.000Z','QA','cancel');
  f.db.prepare("INSERT INTO ms_route_cancellations VALUES(?,?,?,?,?,?)").run('EA2','cross',1,'2026-12-29T12:00:00.000Z','OTHER','cancel');
  f.db.prepare("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)").run('invalidJSON','old1','NE1','UPDATED','2026-12-29T13:00:00.000Z','{invalid','QA');
  const daily=()=>c.msDailyArchive(f.env,f.actor,'NE1','2026-12-29','2026-12-29');
  const report=()=>c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30');
  const base=await daily(),baseReport=await report();const baseStatements=f.statements.slice();
  assert.equal(base.readPlan,'LEGACY_REGISTRY');assert.equal(baseReport.readPlan,'LEGACY_LATEST_POINTER');
  assert.ok(base.rows.some(r=>r.id==='moved'));assert.ok(!base.rows.some(r=>r.id==='tie'));assert.equal(base.rows.find(r=>r.id==='cross').queueCancelledBy,'QA');
  f.db.exec(fs.readFileSync(path.join(dir,'wtr010-ms008/ms023b-index-review.sql'),'utf8'));
  f.statements.length=0;const next=await daily(),nextReport=await report();
  assert.equal(next.readPlan,'INDEXED_DAY_CANDIDATES');assert.equal(nextReport.readPlan,'INDEXED_FINISH_DAY');
  assert.deepEqual(JSON.stringify(next.rows),JSON.stringify(base.rows));assert.deepEqual(JSON.stringify(nextReport.rows),JSON.stringify(baseReport.rows));
  const read=f.statements.find(x=>x.sql.includes('WITH candidate_ids')),finish=f.statements.find(x=>x.sql.includes('INDEXED BY idx_ms023b_history_finish_v1'));
  assert.match(read.plan.join(' '),/SEARCH ms_route_history USING INDEX idx_ms023b_history_business_day_v1 \(hub=\? AND <expr>>\? AND <expr><\?\)/);
  assert.match(finish.plan.join(' '),/SEARCH h USING INDEX idx_ms023b_history_finish_v1 \(hub=\? AND <expr>>\? AND <expr><\?\)/);
  assert.ok(f.statements.filter(x=>x.sql.includes('ms_route_cancellations')).every(x=>x.sql.includes('route_id IN')));
  // A later correction must remove the stale candidate, even if an older snapshot matched the selected day.
  const later=await c.msDailyArchive(f.env,f.actor,'NE1','2026-12-29','2026-12-29','2026-12-30T14:00:00.000Z');
  assert.ok(!later.rows.some(r=>r.id==='moved'||r.id==='tie'));
  // Add after indexes: no backfill/manual writes needed for normal subsequent history inserts.
  f.add({id:'new-indexed',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-30T14:00:00.000Z'},'2026-12-30T14:01:00.000Z');
  assert.ok((await report()).rows.some(r=>r.id==='new-indexed'));
  await assert.rejects(c.msDailyArchive(f.env,f.actor,'NE1','2026-02-31','2026-03-04'),{code:'INVALID_DATE_RANGE'});
  console.log('MS023B_INDEX_PLAN',read.plan.join(' | '),finish.plan.join(' | '));
  if(process.env.MS023B_QUERY_EVIDENCE)fs.writeFileSync(process.env.MS023B_QUERY_EVIDENCE,JSON.stringify({dailyOld:baseStatements.find(x=>x.sql.includes('WITH latest')),dailyNew:read,reportOld:baseStatements.find(x=>x.sql.includes('CROSS JOIN ms_route_history h ON h.rowid=l.history_rowid')),reportNew:finish}));
 }finally{f.db.close()}
});
test('MS026 1653 selected routes: JSON batches preserve old completion truth and reduce cold read round trips',async()=>{
 const f=fixture();try{
  const ids=[];
  for(let i=0;i<1653;i++){
   const id=i===0?"trip ' \\ \" ; --":'ms026-'+i;
   ids.push(id);
   const day=24+i%7,stamp='2026-12-'+day+'T03:00:00.000Z',done='2026-12-'+day+'T05:00:00.000Z',obs='2026-12-'+day+'T05:01:00.000Z';
   const common={id,actualArrivalAt:stamp,estimatedArrivalAt:stamp};
   if(i%11!==0)f.add({...common,unloadingState:1},stamp,'FIRST_SEEN');
   f.add({...common,unloadingState:2,unloadingCompletedAt:done,...(i%23===0?{completionSource:'SCHEDULE'}:{})},obs,i%11===0?'FIRST_SEEN':'UPDATED');
   if(i%17===0)f.db.prepare("INSERT INTO ms_route_cancellations VALUES(?,?,?,?,?,?)").run('NE1',id,1,obs,'QA','test');
   if(i%31===0)f.db.prepare("INSERT INTO ms_route_cancellations VALUES(?,?,?,?,?,?)").run('EA2',id,1,obs,'OTHER','wrong hub');
  }
  // Use the unchanged non-report helper as executable old truth oracle.
  const cutoff='2026-12-30T16:59:59.999Z';
  f.statements.length=0;
  const old=await c.verifiedCompletionRouteIds(f.env,'NE1',cutoff,ids);
  const oldQueries=f.statements.length;
  assert.equal(oldQueries,21);
  f.statements.length=0;
  const next=await c.verifiedCompletionRouteIds(f.env,'NE1',cutoff,ids,true);
  assert.deepEqual([...next].sort(),[...old].sort());
  assert.equal(f.statements.length,4);
  for(const q of f.statements){
   assert.equal(q.args.length,3);assert.ok(JSON.parse(q.args[1]).length<=500);assert.equal(q.args[2],cutoff);assert.doesNotMatch(q.sql,/legacy_bursts/);
   assert.match(q.plan.join(' '),/SEARCH ms_route_history USING INDEX idx_ms_route_history_hub_route_snapshot \(hub=\? AND route_id=\? AND snapshot_at<\?\)/);
  }
  // Execute both cold report types, before and after review-only index activation in SQLite.
  // Existing source reads latest pointer/history and the completion proof; old route/cancellation truth is independently checked.
  f.statements.length=0;
  const daily=await c.msDailyArchive(f.env,f.actor,'NE1','2026-12-24','2026-12-30');
  const dailyQueries=f.statements.length;
  assert.equal(daily.originReadMetrics.statements,dailyQueries);
  const families=daily.originReadMetrics.queryFamilies;
  assert.equal(families.READINESS_INDEX.statements,1);assert.equal(families.HISTORY_LOOKUP.statements,1);
  assert.equal(families.COMPLETION_PROOF.statements,4);assert.equal(families.CANCELLATIONS.statements,4);
  assert.equal(Object.values(families).reduce((n,g)=>n+g.statements,0),dailyQueries);
  assert.equal(daily.originReadMetrics.rowsReadReported,null);
  assert.equal(daily.originReadMetrics.rowsWrittenReported,null);
  assert.equal(daily.readPlan,'LEGACY_REGISTRY');
  assert.equal(daily.rows.filter(r=>ids.includes(r.id)).length,1653);
  for(const row of daily.rows.filter(r=>ids.includes(r.id))){
   const i=ids.indexOf(row.id);
   assert.equal(row.completionObservedLive,old.has(row.id));
   assert.equal(row.queueCancelledBy||'',i%17===0?'QA':'');
  }
  assert.equal(dailyQueries,10); // index probe + main + four proof + four cancellation
  f.statements.length=0;
  const report=await c.msCompletionReport(f.env,f.actor,'NE1','2026-12-24','2026-12-30');
  assert.equal(report.readPlan,'LEGACY_LATEST_POINTER');
  assert.deepEqual(Array.from(report.rows.filter(r=>ids.includes(r.id)),r=>r.id).sort(),[...old].sort());
  const reportQueries=f.statements.length;
  assert.equal(reportQueries,6); // combined ready/index probe + main + four proof
  assert.equal(report.originReadMetrics.statements,reportQueries);
  f.db.exec(fs.readFileSync(path.join(dir,'wtr010-ms008/ms023b-index-review.sql'),'utf8'));
  const indexedDaily=await c.msDailyArchive(f.env,f.actor,'NE1','2026-12-24','2026-12-30');
  const indexedReport=await c.msCompletionReport(f.env,f.actor,'NE1','2026-12-24','2026-12-30');
  assert.deepEqual(JSON.stringify(indexedDaily.rows),JSON.stringify(daily.rows));
  assert.deepEqual(JSON.stringify(indexedReport.rows),JSON.stringify(report.rows));
  assert.equal(indexedDaily.readPlan,'INDEXED_DAY_CANDIDATES');assert.equal(indexedReport.readPlan,'INDEXED_FINISH_DAY');
  // Isolated query round trips for the exact large workload, not billed rows.
  const legacyDaily=2+2*Math.ceil(daily.total/80),legacyReport=3+Math.ceil((1653+3)/80);
  console.log('MS026_COLD_QUERY_BUNDLES',JSON.stringify({selectedFixtureRoutes:1653,dailyRows:daily.total,completionRows:report.total,proofBefore:oldQueries,proofAfter:4,dailyBefore:legacyDaily,dailyAfter:dailyQueries,completionBefore:legacyReport,completionAfter:reportQueries}));
 }finally{f.db.close()}
});
test('MS028 report-only range scan retains exact completion semantics including cutoff and legacy boundary',async()=>{
 const f=fixture();try{
  const cut='2026-12-30T00:00:00.000Z',prior='2026-12-29T23:00:00.000Z',future='2026-12-30T00:00:00.001Z';
  const add=(id,at,state,done,extra={},event='UPDATED',by='MS_AUTO')=>f.add({id,unloadingState:state,unloadingCompletedAt:done,...extra},at,event,by);
  for(const id of ['tie','future','range','first','boundary','beforeBoundary','malformed','samehub'])add(id,prior,1,'');
  add('tie',prior,2,prior);add('future',future,2,future);
  add('range',cut,2,cut,{},'UPDATED','MS_RANGE');
  add('first',cut,2,cut,{},'FIRST_SEEN');
  add('boundary',cut,2,'2026-09-08T12:39:00.000Z',{completionSource:'SCHEDULE'});
  add('beforeBoundary',cut,2,'2026-09-08T12:38:59.999Z',{completionSource:'SCHEDULE'});
  add('samehub',cut,2,cut,{hub:'EA2',completionSource:'SCHEDULE'});
  f.db.prepare("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)").run('malformed-row','malformed','NE1','UPDATED',cut,'{invalid','QA');
  const ids=['tie','future','range','first','boundary','beforeBoundary','malformed','samehub','sched','unverified'];
  for(const cutoff of [cut,'','bad-date']){
   const old=await c.verifiedCompletionRouteIds(f.env,'NE1',cutoff,ids);
   f.statements.length=0;
   const next=await c.verifiedCompletionRouteIds(f.env,'NE1',cutoff,ids,true);
   assert.deepEqual([...next].sort(),[...old].sort());
   assert.deepEqual([...next].sort(),(cutoff===cut?['boundary','sched','tie']:['boundary','future','sched','tie']));
   const q=f.statements[0];assert.equal(f.statements.length,1);
   assert.equal(q.args.length,cutoff===cut?3:2);
   assert.doesNotMatch(q.sql,/legacy_bursts/);
   assert.equal(q.sql.includes('AND snapshot_at<=?'),cutoff===cut);
  }
  const before=f.statements.length;assert.equal((await c.verifiedCompletionRouteIds(f.env,'NE1',cut,[],true)).size,0);assert.equal(f.statements.length,before);
  await c.verifiedCompletionRouteIds(f.env,'NE1',cut,null,true);assert.match(f.statements.at(-1).sql,/legacy_bursts/);
 }finally{f.db.close()}
});
test('MS026 meter reads only once per statement, no global counters, null if metadata missing',async()=>{
 const f=fixture();try{
  const real=f.env.DB;
  let call=0;
  const wrap=stmt=>({bind:(...args)=>wrap(stmt.bind(...args)),
   all:async()=>{call++;const r=await stmt.all();return {...r,meta:call===2?{rows_read:7,rows_written:0}:{rows_read:3,rows_written:0}}},
   first:()=>{throw Error('must measure same select through all')}});
  const env={DB:{prepare:sql=>wrap(real.prepare(sql))}};
  const r=await c.msCompletionReport(env,f.actor,'NE1','2026-12-30','2026-12-30');
  assert.equal(call,3);assert.equal(r.originReadMetrics.statements,3);
  assert.equal(r.originReadMetrics.rowsReadReported,13);assert.equal(r.originReadMetrics.rowsWrittenReported,0);
  assert.equal(r.originReadMetrics.readMetaCount,3);assert.equal(r.originReadMetrics.source,'ADAPTER_RESULT_META_NOT_BILLING');
  const groups=r.originReadMetrics.queryFamilies;
  assert.equal(Object.values(groups).reduce((n,g)=>n+g.rowsReadReported,0),13);
  assert.equal(Object.values(groups).reduce((n,g)=>n+g.statements,0),3);
  assert.ok(Object.values(groups).every(g=>g.rowsWrittenReported===0&&g.elapsedMs>=0));
  assert.equal((await c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30')).originReadMetrics.rowsReadReported,null);
  // Failure is hard; no retry or success/cached partial output.
  let attempts=0;
  const failing={DB:{prepare:sql=>({bind(){return this},async all(){attempts++;if(attempts===2)throw Error('provider blocked');return {results:[{ready:1}]};}})}};
  await assert.rejects(c.msCompletionReport(failing,f.actor,'NE1','2026-12-30','2026-12-30'),/provider blocked/);
  assert.equal(attempts,2);
 }finally{f.db.close()}
});
test('MS027 sealed adapter cannot distinguish missing and zero: report meter remains honest without additional requests',async()=>{
 const {TursoD1Database}=await import(pathToFileURL(path.join(staged,'turso-d1.js')));
 let calls=0;
 const db=new TursoD1Database({url:'https://fixture-ms027.invalid',authToken:'fixture',
  fetchImpl:async()=>{calls++;return {ok:true,status:200,json:async()=>({results:[{type:'ok',response:{type:'execute',result:{
    cols:[{name:'v'}],rows:[[{type:'integer',value:'1'}]],
    ...(calls===1?{}:calls===2?{rows_read:0,rows_written:0}:{rows_read:9,rows_written:0})
  }}},{type:'ok',response:{type:'close'}}]})}}});
 const meter=c.ms026ReportReadMeter({DB_BACKEND:'turso',DB:db});
 for(let i=0;i<3;i++)assert.equal((await meter.env.DB.prepare('SELECT 1 AS v').first()).v,1);
 const r=meter.summary();
 assert.equal(calls,3);assert.equal(r.statements,3);
 assert.equal(r.rowsReadReported,null);assert.equal(r.rowsWrittenReported,null);
 assert.equal(r.ambiguousReadZeros,2);assert.equal(r.ambiguousWriteZeros,3);
 assert.equal(r.readMetaCount,1);assert.equal(r.writeMetaCount,0);
 assert.equal(r.rowsReadKnownSubset,9);assert.equal(r.rowsWrittenKnownSubset,null);
 assert.equal(r.queryFamilies.OTHER.rowsReadReported,null);assert.equal(r.queryFamilies.OTHER.rowsReadKnownSubset,9);
 assert.equal(r.queryFamilies.OTHER.ambiguousWriteZeros,3);
 const positive=c.ms026ReportReadMeter({DB_BACKEND:'turso',DB:db});
 await positive.env.DB.prepare('SELECT 1 AS v').all();
 assert.equal(positive.summary().rowsReadReported,9);assert.equal(positive.summary().rowsWrittenReported,null);
 assert.equal(calls,4);
});
test('MS027 combined readiness guard fails closed before report scan; optional index lifecycle unchanged',async()=>{
 const f=fixture();try{
  f.db.exec('UPDATE ms_route_latest_meta SET ready=0');
  await assert.rejects(c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30'),{code:'HISTORY_POINTER_UNAVAILABLE'});
  assert.equal(f.statements.length,1);assert.match(f.statements[0].sql,/SELECT ready, EXISTS/);
  f.db.exec('UPDATE ms_route_latest_meta SET ready=1');
  const read=()=>c.msCompletionReport(f.env,f.actor,'NE1','2026-12-30','2026-12-30');
  const old=await read();f.db.exec(fs.readFileSync(path.join(dir,'wtr010-ms008/ms023b-index-review.sql'),'utf8'));
  const indexed=await read();assert.equal(indexed.readPlan,'INDEXED_FINISH_DAY');
  f.db.exec('DROP INDEX idx_ms023b_history_finish_v1');
  const restored=await read();assert.equal(restored.readPlan,'LEGACY_LATEST_POINTER');
  assert.deepEqual(JSON.stringify(indexed.rows),JSON.stringify(old.rows));
  assert.deepEqual(JSON.stringify(restored.rows),JSON.stringify(old.rows));
 }finally{f.db.close()}
});
test('MS025 real SQLite shared seven-day reads: 20 authorized viewers, one query bundle, no writes; HUB and cutoff isolation',async()=>{
 const f=fixture();try{
  f.env.DB_BACKEND='turso';f.env.TURSO_DATABASE_URL='https://fixture-ms025-one.invalid';
  c.thaiDay=()=> '2026-12-31';
  // Use the legacy deployed fallback and then the optional index on this local copy.
  const start='2026-12-24',end='2026-12-30';
  const direct=await c.msDailyArchive(f.env,f.actor,'NE1',start,end);
  const directQueries=f.statements.length;assert.ok(directQueries>0);f.statements.length=0;
  const get=actor=>c.ms025ReadHistory(f.env,actor,'NE1','daily',start,end);
  const retained=[];
  const lead=c.ms025ReadHistory(f.env,f.actor,'NE1','daily',start,end,"",{waitUntil:p=>retained.push(p)});
  const viewers=await Promise.all([lead,...Array.from({length:19},(_,i)=>get({branches:['NE1'],username:'viewer'+i}))]);
  assert.equal(retained.length,1);await retained[0];
  assert.equal(viewers.filter(x=>x.cacheStatus==='MISS').length,1);
  assert.equal(viewers.filter(x=>x.cacheStatus==='JOIN').length,19);
  const sharedQueries=f.statements.length;assert.equal(sharedQueries,directQueries);
  assert.equal(viewers.filter(x=>x.reportRequestRead.originRole==='OWNER').length,1);
  assert.equal(viewers.filter(x=>x.reportRequestRead.originRole==='SHARED').length,19);
  assert.equal(viewers.reduce((n,x)=>n+x.reportRequestRead.originStatementsStarted,0),sharedQueries);
  assert.ok(viewers.every(x=>x.originReadMetrics.statements===sharedQueries));
  for(const value of viewers){assert.deepEqual(JSON.stringify(value.rows),JSON.stringify(direct.rows));assert.equal(value.asOf,direct.asOf);assert.equal(value.historyWrites,0);assert.equal(value.upstreamMsCalls,0);}
  viewers[0].rows.length=0;const hit=await get(f.actor);assert.equal(hit.cacheStatus,'HIT');assert.equal(hit.rows.length,direct.rows.length);assert.equal(f.statements.length,sharedQueries);assert.equal(hit.reportRequestRead.originRole,'CACHE');assert.equal(hit.reportRequestRead.originStatementsStarted,0);assert.equal(hit.originReadMetrics.statements,sharedQueries);
  await assert.rejects(get({branches:['EA2']}),{code:'FORBIDDEN'});assert.equal(f.statements.length,sharedQueries);
  const cutoff=await c.ms025ReadHistory(f.env,f.actor,'NE1','daily',start,end,'2026-12-29T16:10:00.000Z');
  assert.equal(cutoff.cacheStatus,'MISS');assert.notEqual(cutoff.asOf,direct.asOf);
  f.db.exec(fs.readFileSync(path.join(dir,'wtr010-ms008/ms023b-index-review.sql'),'utf8'));
  const a=await c.ms025ReadHistory(f.env,f.actor,'NE1','completion',start,end);
  assert.equal(a.readPlan,'INDEXED_FINISH_DAY');assert.equal(a.cacheStatus,'MISS');
  const before=f.statements.length;
  const b=await c.ms025ReadHistory(f.env,{branches:['NE1'],username:'another'},'NE1','completion',start,end);
  assert.equal(b.cacheStatus,'HIT');assert.equal(f.statements.length,before);assert.deepEqual(JSON.stringify(a.rows),JSON.stringify(b.rows));
  console.log('MS025_SQLITE_QUERY_BUNDLES',JSON.stringify({viewers:20,statementsWithoutReuse:directQueries*20,statementsWithReuse:sharedQueries,historyWrites:0,upstreamCalls:0}));
 }finally{f.db.close()}
});
test('MS025 server cache age, failures, distinct DB, exact scopes and bounded pending/cache',async()=>{
 let now=Date.parse('2026-12-31T10:00:00+07:00'),calls=0,behavior='good',release=[];
 const clock=class extends Date{constructor(...a){super(...(a.length?a:[now]))}static now(){return now}};
 const result=(branch,start,end)=>({branch,start,end,total:1,complete:true,rows:[{id:'trip'}]});
 const read=async(env,a,hub,start,end)=>{calls++;if(behavior==='fail')throw Error('temporarily unavailable');if(behavior==='wrong')return {...result(hub,start,end),branch:'OTHER'};if(behavior==='wait')await new Promise(r=>release.push(r));return result(hub,start,end)};
 const ctx=vm.createContext({Date:clock,JSON,Map,setTimeout,clearTimeout,access:(hub,a)=>a.branches.includes(hub),fail:(message,code,status)=>{throw Object.assign(Error(message),{code,status})},thaiDay:()=> '2026-12-31',msDailyArchive:read,msCompletionReport:read});
 vm.runInContext(section('// MS025: DEV-only','async function msArchiveTotal('),ctx);
 const env={DB_BACKEND:'turso',TURSO_DATABASE_URL:'https://db-a.invalid'},actor={branches:['NE1','EA2']};
 const get=(start='2026-12-30',end=start,kind='daily',hub='NE1',other=env)=>ctx.ms025ReadHistory(other,actor,hub,kind,start,end);
 assert.equal((await get()).cacheRemainingMs,300000);now+=299000;
 assert.equal((await get()).cacheRemainingMs,1000);assert.equal(calls,1);now+=1000;
 assert.equal((await get()).cacheStatus,'MISS');assert.equal(calls,2);
 assert.equal((await get('2026-12-31')).cacheRemainingMs,15000);now+=15000;await get('2026-12-31');assert.equal(calls,4);
 await get('2026-12-30','2026-12-30','daily','EA2');await get('2026-12-30','2026-12-30','completion');await get('2026-12-30','2026-12-30','daily','NE1',{...env,TURSO_DATABASE_URL:'https://db-b.invalid'});assert.equal(calls,7);
 behavior='fail';await assert.rejects(get('2026-12-20'),/unavailable/);behavior='wrong';await assert.rejects(get('2026-12-20'),{code:'REPORT_SCOPE_MISMATCH'});behavior='good';assert.equal((await get('2026-12-20')).cacheStatus,'MISS');assert.equal(calls,10);
 for(let i=1;i<=10;i++)await get('2026-12-'+String(i).padStart(2,'0'));
 assert.equal(vm.runInContext('ms025HistoryCache.size',ctx),8);assert.ok(vm.runInContext('ms025HistoryCacheBytes',ctx)<=8*1024*1024);
 behavior='wait';const pending=Array.from({length:8},(_,i)=>get('2026-11-'+String(i+1).padStart(2,'0')));
 await assert.rejects(get('2026-11-09'),{code:'REPORT_READ_BUSY'});const joined=get('2026-11-01');release.forEach(r=>r());await Promise.all(pending);assert.equal((await joined).cacheStatus,'JOIN');assert.equal(vm.runInContext('ms025HistoryPending.size',ctx),0);
 const count=calls;behavior='good';await get('2026-12-30','2026-12-30','daily','NE1',{});await get('2026-12-30','2026-12-30','daily','NE1',{});assert.equal(calls,count+2);
});
test('MS025 disconnected producer cannot strand a follower or republish an expired slot',async()=>{
 let now=1000000,calls=0,timers=[],resolves=[];
 const cclock=class extends Date{static now(){return now}};
 const ctx=vm.createContext({Date:cclock,JSON,Map,setTimeout:(f)=>{timers.push(f);return timers.length},clearTimeout:()=>{},access:()=>true,fail:(message,code,status)=>{throw Object.assign(Error(message),{code,status})},thaiDay:()=> '2026-12-31',msDailyArchive:async(env,actor,hub,start,end)=>{const id=++calls;await new Promise(r=>resolves.push(r));return {branch:hub,start,end,complete:true,total:1,rows:[{id}]}}});
 vm.runInContext(section('// MS025: DEV-only','async function msArchiveTotal('),ctx);
 const get=()=>ctx.ms025ReadHistory({DB_BACKEND:'turso',TURSO_DATABASE_URL:'https://disconnect-fixture.invalid'}, {},'NE1','daily','2026-12-30','2026-12-30');
 const first=get(),follower=get();assert.equal(calls,1);timers[0]();await assert.rejects(follower,{code:'REPORT_READ_BUSY'});assert.equal(calls,1);
 now+=90001;await assert.rejects(get(),{code:'REPORT_READ_BUSY'});assert.equal(calls,1);
 const next=get();assert.equal(calls,2);resolves[0]();await first;assert.equal(vm.runInContext('ms025HistoryCache.size',ctx),0);
 resolves[1]();await next;assert.equal((await get()).rows[0].id,2);assert.equal(calls,2);
});
test('MS023B v7 accepted daily cache never bootstraps history; invalid/midnight caches rebuild; missing TBR indexed top-one batches only',async()=>{
 const f=fixture();try{
  let bootstrap=0,cache;
  const nowDay='2026-12-30';
  const row={id:'cross',attendanceType:'ปลายทาง',unloadingState:2,completionObservedLive:true,unloadingCompletedAt:'2026-12-29T17:20:00.000Z',scheduleTbrArrivalAt:'2026-12-29T16:20:00.000Z'};
  const ctx=vm.createContext({Date,Set,Map,Intl,access:()=>true,fail:()=>{throw Error('denied')},thaiDay:()=>nowDay,readMsLiveCache:async()=>cache,bootstrapCompletedToday:async()=>{bootstrap++;return [row]}});
  vm.runInContext(section('function normalizeMsAttendance(', 'export function msDate(')+section('function thaiDayForValue(', 'async function bootstrapCompletedToday(')+section('async function recoverCompletedTbrV29(', 'const MS_SYNC_CLAIM_LEASE_MS'),ctx);
  cache={format:7,completedDay:nowDay,completedRows:[row],rows:[]};
  for(let i=0;i<50;i++){const r=await ctx.readMsCompletedToday(f.env,f.actor,'NE1');assert.equal(r.total,1);}
  assert.equal(bootstrap,0);assert.equal(f.statements.length,0);
  cache={...cache,completedDay:'2026-12-29'};await ctx.readMsCompletedToday(f.env,f.actor,'NE1');assert.equal(bootstrap,1);
  cache={...cache,format:7,completedDay:nowDay,completedRows:[{...row,completionObservedLive:undefined}]};await ctx.readMsCompletedToday(f.env,f.actor,'NE1');assert.equal(bootstrap,2);
  cache={format:2,completedDay:nowDay,completedRows:[row],rows:[]};await ctx.readMsCompletedToday(f.env,f.actor,'NE1');assert.equal(bootstrap,3);
  f.add({id:'cross',scheduleTbrArrivalAt:'2026-12-29T16:05:00.000Z'},'2026-12-29T16:50:00.000Z');
  f.add({id:'cross',scheduleTbrArrivalAt:'bad'},'2026-12-29T19:00:00.000Z');
  f.add({id:'cross',scheduleTbrArrivalAt:''},'2026-12-29T20:00:00.000Z');
  f.add({id:'cross',hub:'EA2',scheduleTbrArrivalAt:'2026-12-29T16:10:00.000Z'},'2026-12-29T22:00:00.000Z');
  const many=[{...row,scheduleTbrArrivalAt:''},...Array.from({length:161},(_,i)=>({id:'not-found-'+i}))];
  f.statements.length=0;const got=await ctx.recoverCompletedTbrV29(f.env,'NE1',many);
  assert.equal(got[0].scheduleTbrArrivalAt,'2026-12-29T16:05:00.000Z');assert.equal(f.statements.length,3);
  for(const x of f.statements){assert.match(x.sql,/LIMIT 1/);assert.match(x.plan.join(' '),/SEARCH h2 USING INDEX idx_ms_route_history_hub_route_snapshot/);assert.ok(x.args.length<=82);}
  assert.equal(got.length,many.length);
 }finally{f.db.close()}
});
}

// MS023A isolated browser controller and real XLSX byte tests.
{
const assets=path.join(expected,'.dev-assets');
const report=fs.readFileSync(assets+'/ms-report.js','utf8'), main=fs.readFileSync(assets+'/ms.js','utf8');
const data=[{id:'a',proofId:'000123',hub:'NE1',attendanceType:'ปลายทาง',unloadingState:2,completionObservedLive:true,unloadingCompletedAt:'2026-12-29T17:20:00.000Z',supplier:'A',routeAttribute:'ปกติ',vehicleType:'6W',driverPhone:'00123'},{id:'b',proofId:'000123',hub:'NE1',attendanceType:'จุดดรอป',actualDepartureAt:'2026-12-30T16:59:59.999Z',supplier:'B',routeAttribute:'ปกติ',vehicleType:'4WJ'},{id:'c',proofId:'C',hub:'NE1',attendanceType:'ต้นทาง',actualDepartureAt:'2026-12-30T17:00:00.000Z'}];
function reportVM({debug=false}={}){
 const elems=Object.fromEntries(['report-from','report-to','report-hub','report-load','report-export','report-results','report-note','report-runtime-status'].map(id=>[id,{value:'',disabled:false,innerHTML:'',textContent:'',dataset:{},classList:{toggle(){}}}]));
 elems['report-from'].value='2026-12-30T00:00';elems['report-to'].value='2026-12-30T23:59';elems['report-hub'].value='NE1';
 const picks={};let token='QA',now=Date.parse('2026-12-30T18:00:00+07:00'),calls=[],defer=null;
 const ctx=vm.createContext({location:{hostname:debug?'waiting-trucks-report-api-dev.26nak-testdev.workers.dev':'offline.invalid',hash:debug?'#wtr-read-evidence':'',origin:'https://offline.invalid'},window:{addEventListener(){}},document:{getElementById:id=>elems[id],addEventListener(){},querySelectorAll:s=>{const m=s.match(/data-filter-key="([^"]*)"/);return (picks[m?.[1]]||[]).filter(x=>!s.includes(':checked')||x.checked)}},localStorage:{getItem:()=>JSON.stringify({token})},Date:class extends Date{constructor(...args){super(...(args.length?args:[now]))}static now(){return now}},URL,TextEncoder,Uint8Array,Uint32Array,DataView,Blob,console,setTimeout(){},fetch:()=>{throw Error('NETWORK_FORBIDDEN')},mockApi:async(action,p)=>{calls.push(action);return defer?defer(p):{branch:p.branch,start:p.start,end:p.end,total:data.length,complete:true,rows:data}},mockBuild:(rows)=>{for(const [key,,get,defaults] of vm.runInContext('defs',ctx))picks[key]=(defaults||[...new Set(rows.map(get))]).map(value=>({value,checked:true}))},save:(b,n)=>{ctx.written={bytes:b,name:n}}});
 vm.runInContext(report+'\napi=mockApi;buildFilters=mockBuild;ms023ReportDownload=save;',ctx);
 return {ctx,elems,picks,calls,token:v=>token=v,advance:ms=>now+=ms,defer:f=>defer=f,run:code=>vm.runInContext(code,ctx)};
}
test('MS023 actual report load/filter/second click calls one read-only endpoint; exact Bangkok 00:20 and 23:59:59.999; native XLSX bytes',async()=>{
 const f=reportVM();await f.run('load()');await f.run('load()');assert.deepEqual(f.calls,['msCompletionReport']);assert.equal(f.run('reportFilteredRows().length'),2);assert.equal(f.run('hour(finish(sourceRows[0]))'),0);
 f.picks.supplier.find(x=>x.value==='B').checked=false;f.run('render();exportExcel()');assert.equal(f.run('reportFilteredRows().length'),1);assert.equal(f.calls.length,1);assert.equal(Buffer.from(f.ctx.written.bytes).readUInt32LE(0),0x04034b50);assert.match(Buffer.from(f.ctx.written.bytes).toString('utf8'),/000123/);
 if(process.env.MS023_WRITE_FIXTURE)fs.writeFileSync(process.env.MS023_WRITE_FIXTURE,Buffer.from(f.ctx.written.bytes));
 f.advance(16000);await f.run('load()');assert.equal(f.calls.length,2);f.token('CHANGED');assert.equal(f.run('reportFilteredRows().length'),0);
});
test('MS030 opt-in whitelisted origin evidence distinguishes browser cache, owner and absent metrics without extra requests',async()=>{
 const source={source:'ADAPTER_RESULT_META_NOT_BILLING',statements:6,elapsedMs:1250,rowsReadReported:null,rowsWrittenReported:null,readMetaCount:0,ambiguousReadZeros:6,queryFamilies:{COMPLETION_PROOF:{source:'ADAPTER_RESULT_META_NOT_BILLING',statements:4,elapsedMs:900,rowsReadReported:null,rowsWrittenReported:null,rowsReadKnownSubset:9,ambiguousWriteZeros:4,secret:'never emitted'},NEVER_EMIT:{source:'ADAPTER_RESULT_META_NOT_BILLING',statements:1}},secret:'never emitted'};
 const reply=p=>({branch:p.branch,start:p.start,end:p.end,rows:data,total:data.length,complete:true,cacheStatus:'MISS',originReadMetrics:source,reportRequestRead:{originRole:'OWNER',originStatementsStarted:6,secret:'never emitted'}});
 const f=reportVM({debug:true}),read=()=>JSON.parse(f.elems['report-runtime-status'].dataset.wtrReadEvidence);
 f.defer(reply);await f.run('load()');let e=read();
 assert.equal(e.browserRole,'NETWORK');assert.equal(e.browserRequestsStarted,1);assert.equal(e.workerOriginRole,'OWNER');assert.equal(e.workerOriginStatementsStarted,6);
 assert.equal(e.sourceMetrics.rowsReadReported,null);assert.equal(e.sourceMetrics.rowsWrittenReported,null);
 assert.equal(e.sourceMetrics.queryFamilies.COMPLETION_PROOF.statements,4);assert.equal(e.sourceMetrics.queryFamilies.COMPLETION_PROOF.rowsReadKnownSubset,9);
 assert.equal(e.sourceMetrics.queryFamilies.NEVER_EMIT,undefined);assert.doesNotMatch(JSON.stringify(e),/secret|never emitted|driverPhone|proofId|QA/);
 assert.equal(e.sourceRows,3);assert.equal(e.scopeRowsBeforeFilters,2);
 await f.run('load()');e=read();assert.equal(e.browserRole,'CACHE');assert.equal(e.browserRequestsStarted,0);assert.equal(e.workerOriginStatementsStarted,0);assert.equal(e.workerOriginRole,null);assert.equal(e.workerCacheStatus,null);assert.equal(e.sourceMetrics.statements,6);assert.equal(f.calls.length,1);
 f.run('clearReportCache()');assert.equal(f.elems['report-runtime-status'].dataset.wtrReadEvidence,undefined);
 f.defer(p=>({...reply(p),cacheStatus:'HIT',reportRequestRead:{originRole:'CACHE',originStatementsStarted:0}}));await f.run('load()');e=read();assert.equal(e.browserRole,'NETWORK');assert.equal(e.workerOriginRole,'CACHE');assert.equal(e.workerOriginStatementsStarted,0);assert.equal(e.sourceMetrics.statements,6);
 f.run('clearReportCache()');f.defer(p=>({...reply(p),originReadMetrics:undefined,reportRequestRead:undefined}));await f.run('load()');e=read();assert.equal(e.sourceMetrics,null);assert.equal(e.workerOriginStatementsStarted,null);
 f.run('location.hash="";');await f.run('load()');assert.equal(f.elems['report-runtime-status'].dataset.wtrReadEvidence,undefined);
 const normal=reportVM();normal.defer(reply);normal.run('location.hash="#wtr-read-evidence"');await normal.run('load()');assert.equal(normal.elems['report-runtime-status'].dataset.wtrReadEvidence,undefined);
});
test('MS030 joined and stale report diagnostics retain current selection; failure never publishes evidence',async()=>{
 const f=reportVM({debug:true});let resolve;f.defer(p=>new Promise(r=>resolve=()=>r({branch:p.branch,start:p.start,end:p.end,rows:data,total:data.length,complete:true,reportRequestRead:{originRole:'OWNER',originStatementsStarted:3}})));
 const a=f.run('load()'),b=f.run('load()');assert.equal(f.calls.length,1);resolve();await Promise.all([a,b]);let e=JSON.parse(f.elems['report-runtime-status'].dataset.wtrReadEvidence);
 assert.equal(e.browserRole,'SHARED');assert.equal(e.browserRequestsStarted,0);assert.equal(e.workerOriginStatementsStarted,0);
 f.run('clearReportCache()');const pending=f.run('load()');f.token('new');f.run('clearReportCache();reportOwner++');resolve();await pending;assert.equal(f.elems['report-runtime-status'].dataset.wtrReadEvidence,undefined);
 f.defer(p=>({branch:p.branch,start:p.start,end:p.end,complete:false,rows:[],total:0}));await f.run('load()');assert.equal(f.elems['report-runtime-status'].dataset.wtrReadEvidence,undefined);
 assert.equal(f.elems['report-export'].disabled,true);
});
test('MS023 simultaneous report click shared, old response cannot publish after HUB/identity change',async()=>{
 const f=reportVM();let resolve;f.defer(()=>new Promise(r=>resolve=r));const a=f.run('load()'),b=f.run('load()');assert.equal(f.calls.length,1);f.elems['report-hub'].value='EA2';resolve({branch:'NE1',start:'2026-12-30',end:'2026-12-30',total:data.length,complete:true,rows:data});await Promise.all([a,b]);assert.equal(f.run('reportFilteredRows().length'),0);assert.equal(f.elems['report-export'].disabled,true);
});
test('MS023 main archive cache reuses accepted range and rejects incomplete/wrong scope',async()=>{
 const a=main.indexOf('let ms023ArchiveCache'),b=main.indexOf('let completedTodayLoadPromise',a); // use exact helper section only
 const chunk=main.slice(a,main.indexOf('\n}',main.indexOf('try{return await promise}finally',a))+2);
 let calls=0,reply={branch:'NE1',start:'2026-12-23',end:'2026-12-29',rows:[{}],total:1,complete:true};
 const ctx=vm.createContext({state:{auth:{token:'QA'},branch:'NE1'},wtr010BangkokDay:()=> '2026-12-30',apiGetOnce:async(action,p)=>{assert.equal(action,'msDailyArchive');calls++;return {...reply}},Date,Map});
 vm.runInContext(chunk,ctx);const get=()=>vm.runInContext('ms023ReadArchive("NE1","2026-12-23","2026-12-29")',ctx);await Promise.all([get(),get()]);await get();assert.equal(calls,1);vm.runInContext('ms023ClearArchiveCache()',ctx);reply={...reply,complete:false};await assert.rejects(get(),/ไม่ครบ/);assert.equal(calls,2);
});
// MS023C: verify exact scope multi-range memory cache and fail-closed races.
test('MS023C seven preceding Bangkok days and date A/B/A reuse; filtering/export and TTL hits do not re-read',async()=>{
 const f=reportVM();f.advance(86400000);
 const days=(a,b=a)=>{f.elems['report-from'].value=a+'T00:00';f.elems['report-to'].value=b+'T23:59'};
 days('2026-12-24','2026-12-30');await f.run('load()');
 assert.equal(f.run('reportFilteredRows().length'),2);
 days('2026-12-30');await f.run('load()');
 days('2026-12-24','2026-12-30');await f.run('load()');
 assert.equal(f.calls.length,2);assert.equal(f.run('reportFilteredRows().length'),2);
 f.run('exportExcel()');assert.ok(f.ctx.written.bytes.length>1000);assert.equal(f.calls.length,2);
 f.advance(299000);await f.run('load()');assert.equal(f.calls.length,2);
 f.advance(1001);await f.run('load()');assert.equal(f.calls.length,3);
});
test('MS025 browser caches cannot extend remaining server freshness and filter/export stays offline',async()=>{
 const f=reportVM();f.defer(p=>({branch:p.branch,start:p.start,end:p.end,total:data.length,complete:true,rows:data,cacheRemainingMs:500}));
 await f.run('load()');f.advance(499);await f.run('load()');f.run('render();exportExcel()');assert.equal(f.calls.length,1);assert.ok(f.ctx.written.bytes.length>1000);
 f.advance(1);await f.run('load()');assert.equal(f.calls.length,2);
 f.defer(p=>({branch:p.branch,start:p.start,end:p.end,total:data.length,complete:true,rows:data,cacheRemainingMs:0}));f.advance(501);await f.run('load()');await f.run('load()');assert.equal(f.calls.length,4);
 const a=main.indexOf('let ms023ArchiveCache'),chunk=main.slice(a,main.indexOf('\n}',main.indexOf('try{return await promise}finally',a))+2);
 let now=1000,calls=0;
 const ctx=vm.createContext({state:{auth:{token:'QA'},branch:'NE1'},wtr010BangkokDay:()=> '2026-12-31',apiGetOnce:async()=>{calls++;return {branch:'NE1',start:'2026-12-24',end:'2026-12-30',rows:[{}],total:1,complete:true,cacheRemainingMs:500}},Date:class extends Date{static now(){return now}},Map});
 vm.runInContext(chunk,ctx);const get=()=>vm.runInContext('ms023ReadArchive("NE1","2026-12-24","2026-12-30")',ctx);
 await get();now+=499;await get();assert.equal(calls,1);now++;await get();assert.equal(calls,2);
});
test('MS023C A/B/A pending requests coalesce independently and only latest selection renders',async()=>{
 const f=reportVM();let resolves=[];f.defer(p=>new Promise(r=>resolves.push(()=>r({branch:p.branch,start:p.start,end:p.end,rows:data,total:data.length,complete:true}))));
 const a=f.run('load()');f.elems['report-from'].value='2026-12-29T00:00';const b=f.run('load()');
 f.elems['report-from'].value='2026-12-30T00:00';const c=f.run('load()');assert.equal(f.calls.length,2);
 resolves[1]();await b;assert.equal(f.elems['report-export'].disabled,true);
 resolves[0]();await Promise.all([a,c]);assert.equal(f.run('reportFilteredRows().length'),2);
 assert.equal(f.run('reportCache.size'),2);assert.equal(f.run('reportPending.size'),0);
});
test('MS023C invalid responses never cache; HUB and auth isolate; bounded LRU and no freshness renewal',async()=>{
 const f=reportVM();f.defer(p=>({branch:p.branch,start:p.start,end:p.end,total:1,complete:false,rows:[]}));
 await f.run('load()');assert.equal(f.run('reportCache.size'),0);
 f.defer(null);await f.run('load()');assert.equal(f.run('reportCache.size'),1);
 f.elems['report-hub'].value='EA2';await f.run('load()');assert.equal(f.calls.length,3);
 f.elems['report-hub'].value='NE1';await f.run('load()');assert.equal(f.calls.length,3);
 f.token('new');await f.run('load()');assert.equal(f.calls.length,4);assert.equal(f.run('reportCache.size'),1);
 for(let i=10;i<20;i++){f.elems['report-from'].value='2026-12-'+i+'T00:00';f.elems['report-to'].value='2026-12-'+i+'T23:59';await f.run('load()')}
 assert.equal(f.run('reportCache.size'),8);assert.equal(f.run('reportPending.size'),0);
});
test('MS023C cleared auth generation rejects late reports even if token returns',async()=>{
 const f=reportVM();let resolve;f.defer(p=>new Promise(r=>{resolve=()=>r({branch:p.branch,start:p.start,end:p.end,total:data.length,complete:true,rows:data})}));
 const pending=f.run('load()');f.run('clearReportCache();reportOwner++');resolve();await pending;
 assert.equal(f.run('reportCache.size'),0);assert.equal(f.elems['report-export'].disabled,true);assert.equal(f.run('reportPending.size'),0);
});
test('MS023C main archive cannot repopulate cache after reset, even with same auth and branch',async()=>{
 const a=main.indexOf('let ms023ArchiveCache'),chunk=main.slice(a,main.indexOf('\n}',main.indexOf('try{return await promise}finally',a))+2);
 let resolve,calls=0;const data={branch:'NE1',start:'2026-12-24',end:'2026-12-30',rows:[{}],total:1,complete:true};
 const ctx=vm.createContext({state:{auth:{token:'QA'},branch:'NE1'},wtr010BangkokDay:()=> '2026-12-31',apiGetOnce:()=>{calls++;return new Promise(r=>{resolve=r})},Date,Map});
 vm.runInContext(chunk,ctx);const get=()=>vm.runInContext('ms023ReadArchive("NE1","2026-12-24","2026-12-30")',ctx);
 const old=get();vm.runInContext('ms023ClearArchiveCache()',ctx);resolve(data);await assert.rejects(old,/เปลี่ยนบัญชี/);
 assert.equal(vm.runInContext('ms023ArchiveCache.size',ctx),0);const fresh=get();resolve(data);await fresh;
 assert.equal(vm.runInContext('ms023ArchiveCache.size',ctx),1);await get();assert.equal(calls,2);
});

}

// Hosted required browser lane: real Chromium, localhost fixture only. Local without
// Chrome reports NOT_RUN explicitly; it cannot be mistaken for the Hosted gate.
if(process.env.REQUIRE_NODE22==="1" || process.env.MS023B_REQUIRE_BROWSER==="1"){
 test('MS023B actual Chromium desktop/mobile report, XLSX and PNG download, no provider', {timeout:120000},async()=>{
  const {qualifyMs023bBrowser}=await import('./wtr010-ms008/ms023b-browser.mjs');
  const out=await qualifyMs023bBrowser(expected);assert.equal(out.length,2);
 });
}else console.log('MS023B_CHROMIUM_LOCAL_NOT_RUN');
