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
test('exact five changed, three added, fifty preserved',()=>{
 const old=Object.keys(baselineInventory),next=Object.keys(expectedInventory);
 assert.equal(old.length,55);assert.equal(next.length,58);
 assert.equal(old.filter(n=>baselineInventory[n]===expectedInventory[n]).length,50);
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

}
