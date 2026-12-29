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
