import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createContext,runInContext} from 'node:vm';
import {DatabaseSync} from 'node:sqlite';
import {webcrypto,randomUUID} from 'node:crypto';
import {digest,pins,replacePinned} from './tbr-review-patch.mjs';

const read=p=>readFileSync(new URL('../../'+p,import.meta.url),'utf8');
const source=read('worker/.dev-runtime/src/index.js');assert.equal(digest(source),pins.staged);
const policy=read('worker/.dev-runtime/src/sync-policy.js');assert.equal(digest(policy),pins.policy);
const imports=await import('data:text/javascript;base64,'+Buffer.from(policy).toString('base64'));
const candidate=replacePinned('staged',source);
const migrations={
 '0000_colossal_roland_deschain.sql':'03074e703c4b46d4d62e8a658f78f09d9a818d6cefc463298084920e2853628c',
 '0001_colorful_tattoo.sql':'afe2009dd9cb6e20efcf6c7d1878be64b7c7c356d4581b5c04a48954f169e984',
 '0002_safe_gambit.sql':'f8a975b71d6e317d13d7011a195f9e26943eedcd81f2d43739b27371005c70de',
 '0003_fluffy_forgotten_one.sql':'e7fa36e590edb101794834773275708648a72e7d975ce3fb28c0ea459d8243f2',
 '0004_ms_pairing.sql':'15ba18f644a41e34043b71eb452a699e258b35520334820ffe6ce3c6aedb35d4',
 '0005_preentry_parcels.sql':'d431a970c88b880f1447cb116c4dffcd448e309629c80f7493e9a62ee350966c',
 '0006_d1_read_cache.sql':'0f1ed47a2373e213e6f6d6ad60f24cb7c3e78ff0b9c0369a2451488664e023d8',
 '0007_ms_history_read_index.sql':'9f57702751c1a722ecc21f27e9cb0c7acadd9e002e8fe3a482bf3bebff5b0ad7',
 '0008_ms_sync_claims.sql':'8011cfce34c9be8eba919e1186b36b42b8fb345068689aee5628fcec21055c38',
 '0009_ms_route_cancellations.sql':'120647694ecfe8deed81c38d40ca362ecd47161b1485dda08edbe39f37394861',
 '0010_ms_daily_history_read_index.sql':'734b8931e22a46a9f286f302d748b18afe8d8ae61f77a78494c89dba1df3a53f',
 '0011_hbi_truck_photos.sql':'3a60ce35c7a75ee941afd447435607a77ed3a620b77edaae5470c930c70a65cb',
 '0012_ms_route_latest_pointer.sql':'24099c5944192bf8235e8964550f3b83e60c586a52bd4477cfc86409e2dda715'
};
function take(src,start,end){
 const a=src.indexOf(start);const b=src.indexOf(end,a+start.length);
 assert.ok(a>=0&&b>a);return src.slice(a,b);
}
function harness(t,src){
 const db=new DatabaseSync(':memory:');t.after(()=>db.close());
 for(const [file,pin] of Object.entries(migrations)){
  const sql=read('worker/migrations/'+file);assert.equal(digest(sql),pin);db.exec(sql);
 }
 const calls=[];let failNext=false,now=Date.parse('2026-12-31T16:30:00.000Z');
 class FixedDate extends Date {constructor(...args){super(...(args.length?args:[now]))}static now(){return now}}
 const wrapped={
  prepare(sql){return {bind(...args){return {sql,args,all:async()=>{calls.push('read:'+sql);return {results:db.prepare(sql).all(...args)}}}}}},
  async batch(stmts){db.exec('BEGIN');try{
    for(const s of stmts){db.prepare(s.sql).run(...s.args);calls.push('write:'+s.sql)}
    if(failNext){failNext=false;throw Error('injected batch failure')}
    db.exec('COMMIT');
   }catch(e){db.exec('ROLLBACK');throw e}
  }
 };
 const context=createContext({Date:FixedDate,TextEncoder,crypto:{subtle:webcrypto.subtle,randomUUID},console,
  ...imports,ensureMsCompletionRepair:async()=>{},msPhaseEnv:()=>{},audit:async()=>{calls.push('audit')},
 });
 const parts=[
  take(src,'function normalizeUnloadingStartIso(','async function syncMs('),
  take(src,'async function syncMs(','async function msRealtimeStream('),
  take(src,'function normalizeProofId(','function setEnrichmentAliases('),
  take(src,'function numberOrNull(','// BUS_TIME_TBR_FIELD_TRUTH_V28'),
  take(src,'function output(','// ADMIN_CANONICAL_HUB_V1'),
  take(src,'function access(','function mustAdmin('),
  take(src,'async function sha(v)','async function equal('),
  take(src,'function text(v, n = 500)','function ok('),
  take(src,'function fail(message,','function cors('),
 ];
 runInContext(parts.join('\n')+'\nthis.runSync=syncMs;',context);
 const actor={role:'admin',username:'SYNTHETIC',branches:['*']};
 return {db,calls,advance(ms){now+=ms},fail(){failNext=true},
  sync(rows,branch='A',options={}){return context.runSync({branch,rows,...options},actor,{DB:wrapped})},
  syncAs(rows,branch,actorOverride){return context.runSync({branch,rows},actorOverride,{DB:wrapped})},
  history(){return db.prepare('SELECT hub,event_type,payload_json FROM ms_route_history ORDER BY rowid').all().map(r=>({...r,payload:JSON.parse(r.payload_json)}))},
  stored(hub='A'){return db.prepare('SELECT * FROM ms_routes WHERE hub=? ORDER BY id').all(hub)},
  writes(){return calls.filter(x=>x.startsWith('write:')).length}
 };
}
const TBR='2026-12-31T16:45:00.000Z', NEW='2026-12-31T16:50:00.000Z', COMPLETE='2026-12-31T17:10:00.000Z';
const row=(extra={})=>({proofId:'SYNTH-1',attendanceType:'ปลายทาง',routeName:'Synthetic',estimatedArrivalAt:'2026-12-31T16:00:00.000Z',sourceUpdatedAt:'2026-12-31T16:15:00.000Z',unloadingState:1,...extra});
test('exact original reproduces TBR erasure and needless optional update',async t=>{
 const h=harness(t,source);await h.sync([row({scheduleTbrArrivalAt:TBR})]);const before=h.writes();
 const same=await h.sync([row()]);assert.equal(same.rows[0].scheduleTbrArrivalAt,'');assert.equal(h.stored()[0].schedule_tbr_arrival_at,'');assert.equal(h.writes()-before,1);assert.equal(h.history().length,1);
});
test('candidate preserves existing TBR when optional source absent or blank; zero extra update',async t=>{
 const h=harness(t,candidate);await h.sync([row({scheduleTbrArrivalAt:TBR})]);const before=h.writes();
 for(const empty of [undefined,'',null]){h.advance(4000);const result=await h.sync([row({scheduleTbrArrivalAt:empty})]);assert.equal(result.rows[0].scheduleTbrArrivalAt,TBR);assert.equal(result.changes,0)}
 assert.equal(h.writes(),before);assert.equal(h.history().length,1);assert.equal(h.stored()[0].schedule_tbr_arrival_at,TBR);
});
test('original completion across Bangkok midnight loses TBR even in history',async t=>{
 const h=harness(t,source);await h.sync([row({scheduleTbrArrivalAt:TBR})]);h.advance(40*60*1000);
 const result=await h.sync([row({unloadingState:2,scheduleUnloadingCompletedAt:COMPLETE})]);
 assert.equal(result.rows[0].scheduleTbrArrivalAt,'');assert.equal(h.history().at(-1).payload.scheduleTbrArrivalAt,'');
});
test('candidate completion across BKK midnight retains TBR in current + history + pointer',async t=>{
 const h=harness(t,candidate);const first=await h.sync([row({scheduleTbrArrivalAt:TBR})]);h.advance(40*60*1000);
 const result=await h.sync([row({unloadingState:2,scheduleUnloadingCompletedAt:COMPLETE})]);
 assert.equal(result.rows[0].id,first.rows[0].id);assert.equal(result.rows[0].scheduleTbrArrivalAt,TBR);assert.equal(result.rows[0].unloadingCompletedAt,COMPLETE);
 assert.equal(result.rows[0].completionSource,'SCHEDULE');assert.equal(result.changes,1);assert.equal(h.history().length,2);assert.equal(h.history().at(-1).payload.scheduleTbrArrivalAt,TBR);
 const latest=h.db.prepare('SELECT h.payload_json FROM ms_route_latest l JOIN ms_route_history h ON h.rowid=l.history_rowid').get();assert.equal(JSON.parse(latest.payload_json).scheduleTbrArrivalAt,TBR);
 assert.equal(h.stored()[0].schedule_tbr_arrival_at,TBR);
});
test('new accepted TBR supersedes prior and is preserved, no extra Route history',async t=>{
 const h=harness(t,candidate);await h.sync([row({scheduleTbrArrivalAt:TBR})]);await h.sync([row({scheduleTbrArrivalAt:NEW})]);assert.equal(h.history().length,1);
 assert.equal(h.stored()[0].schedule_tbr_arrival_at,NEW);const n=h.writes();const res=await h.sync([row()]);assert.equal(res.rows[0].scheduleTbrArrivalAt,NEW);assert.equal(h.writes(),n);
});
test('new trips, different HUB, changed planned occurrence do not inherit old TBR',async t=>{
 const h=harness(t,candidate);await h.sync([row({scheduleTbrArrivalAt:TBR})],'A');
 assert.equal((await h.sync([row()],'B')).rows[0].scheduleTbrArrivalAt,'');
 const res=await h.sync([row({estimatedArrivalAt:'2027-01-01T16:00:00.000Z'})],'A',{preserveMissing:true});assert.equal(res.rows[0].scheduleTbrArrivalAt,'');assert.equal(h.stored('A').length,2);
});
test('committed current wins over stale baseline cache and history',async t=>{
 const h=harness(t,candidate);const first=await h.sync([row({scheduleTbrArrivalAt:TBR})]);await h.sync([row({scheduleTbrArrivalAt:NEW})]);const res=await h.sync([row()], 'A',{baselineRows:first.rows});
 assert.equal(res.rows[0].scheduleTbrArrivalAt,NEW);assert.equal(h.stored()[0].schedule_tbr_arrival_at,NEW);
});
test('failed real SQLite transaction does not erase TBR or add history; retry commits once',async t=>{
 const h=harness(t,candidate);await h.sync([row({scheduleTbrArrivalAt:TBR})]);h.advance(40*60*1000);h.fail();
 const completion=row({unloadingState:2,scheduleUnloadingCompletedAt:COMPLETE});
 await assert.rejects(h.sync([completion]),/injected batch failure/);assert.equal(h.history().length,1);assert.equal(h.stored()[0].schedule_tbr_arrival_at,TBR);
 const retry=await h.sync([completion]);assert.equal(retry.rows[0].scheduleTbrArrivalAt,TBR);assert.equal(h.history().length,2);const n=h.writes();await h.sync([completion]);assert.equal(h.writes(),n);assert.equal(h.history().length,2);
});
test('scope/permissions and preserveMissing semantics unchanged',async t=>{
 const h=harness(t,candidate);await h.sync([row({scheduleTbrArrivalAt:TBR}),row({proofId:'SYNTH-2'})]);await h.sync([row()], 'A',{preserveMissing:true});assert.equal(h.stored().length,2);await h.sync([row()]);assert.equal(h.stored().length,1);assert.equal(h.history().at(-1).event_type,'REMOVED');assert.equal(h.stored()[0].schedule_tbr_arrival_at,TBR);
 const calls=h.calls.length;await assert.rejects(h.syncAs([row()],'A',{role:'operator',username:'SYNTHETIC',branches:['B']}),e=>e.code==='FORBIDDEN');assert.equal(h.calls.length,calls);
 assert.equal(h.db.prepare('PRAGMA integrity_check').get().integrity_check,'ok');
});
test('source generator and prior static assertion have exact one-anchor review changes',()=>{
 const generator=read('.github/dev-tools/patch-live-evidence-v29.mjs'), spec=read('.github/dev-tools/live-evidence-v29.test.mjs');
 const gen=replacePinned('generator',generator), checked=replacePinned('staticTest',spec);
 assert.equal(gen.replace('old?.scheduleTbrArrivalAt','old?.schedule_tbr_arrival_at'),generator);
 assert.equal(checked.replace('old\\?\\.scheduleTbrArrivalAt','old\\?\\.schedule_tbr_arrival_at'),spec);
 assert.equal(candidate.replace('old?.scheduleTbrArrivalAt','old?.schedule_tbr_arrival_at'),source);
 assert.throws(()=>replacePinned('staged',source+'\n'),/PIN_MISMATCH/);
 console.log('MS051_PATCH_PINS',JSON.stringify({staged:digest(candidate),generator:digest(gen),staticTest:digest(checked)}));
});
