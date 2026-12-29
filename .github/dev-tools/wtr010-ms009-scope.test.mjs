import test from 'node:test';import assert from 'node:assert/strict';import fs from 'node:fs';import path from 'node:path';import os from 'node:os';import {fileURLToPath} from 'node:url';
import {sha,loadSelectedIdentity,loadIdentity,verifySource,verifyArtifacts,verifyServedProjection,verifyWtr010PublisherScope,assertDispatch} from './verify-wtr009-dev-identity.mjs';
const root=fileURLToPath(new URL('../../',import.meta.url)),mp='.github/dev-tools/wtr010-ms009-dev-identity.json',sp='.github/dev-tools/wtr010-ms009-dev-scope.json',pp='.github/dev-tools/wtr011p-dev-candidate-identity.json';
const identityPin=process.env.WTR_APPROVED_IDENTITY_SHA256,scopePin=sha(fs.readFileSync(path.join(root,sp))),id=loadSelectedIdentity(root);
const assets=path.join(root,'worker/.dev-assets'),runtime=path.join(root,'worker/.dev-runtime/src');
test('new candidate exact full source and artifact inventories, previous Golden and H-only preserved',async()=>{
 assert.equal(id.version,'WTR010_MS009_DEV_CANDIDATE_V1');assert.equal(verifySource(root,id).files,id.sourceCount-1);
 const r=verifyArtifacts(assets,runtime,id);assert.equal(r.assets.files,28);assert.equal(r.runtime.files,30);
 await verifyServedProjection(assets,runtime,id);
 assert.equal(sha(fs.readFileSync(path.join(root,pp))),id.priorHOnlyIdentitySha256);
 assert.equal(sha(fs.readFileSync(path.join(root,'.github/dev-tools/wtr009-dev-identity.json'))),id.goldenSha256);
});
test('new mode requires exact external pin and rejects old H-only hash',()=>{
 for(const pin of [undefined,'','0'.repeat(64),id.priorHOnlyIdentitySha256])assert.throws(()=>loadSelectedIdentity(root,{WTR_DEV_IDENTITY_KIND:'wtr010',WTR_APPROVED_IDENTITY_SHA256:pin}),/WTR010_/);
 assert.throws(()=>loadSelectedIdentity(root,{WTR_DEV_IDENTITY_KIND:'candidate',WTR_APPROVED_IDENTITY_SHA256:id.priorHOnlyIdentitySha256}),/IDENTITY_/);
});
test('scope requires independent external scope hash; old scope cannot authorize new candidate',()=>{
 assert.equal(verifyWtr010PublisherScope(root,id,scopePin).releaseGates.releaseApproval,false);
 for(const pin of [undefined,'','0'.repeat(64),id.priorHOnlyScopeSha256])assert.throws(()=>verifyWtr010PublisherScope(root,id,pin),/WTR010_SCOPE_/);
});
test('only exact Node 22.16.0 manual DEV ref and owner source match qualifies for dispatch',()=>{
 const e={GITHUB_EVENT_NAME:'workflow_dispatch',GITHUB_REF:'refs/heads/'+id.branch,GITHUB_SHA:'a'.repeat(40),WTR_APPROVED_SOURCE_SHA:'a'.repeat(40),WTR_ACTUAL_NODE_VERSION:'22.16.0'};
 assert.doesNotThrow(()=>assertDispatch(e,id));
 for(const x of [{GITHUB_EVENT_NAME:'push'},{GITHUB_REF:'refs/heads/main'},{GITHUB_REF:'refs/heads/feature/wtr-010-ms009-dev-candidate'},{WTR_APPROVED_SOURCE_SHA:'b'.repeat(40)},{WTR_ACTUAL_NODE_VERSION:'24.24.0'},{WTR_ACTUAL_NODE_VERSION:'22.17.0'}])assert.throws(()=>assertDispatch({...e,...x},id),/IDENTITY_/);
});
test('actual expanded stage rejected by old H-only and Golden artifact manifests',()=>{
 const prior=JSON.parse(fs.readFileSync(path.join(root,pp))),golden=loadIdentity(root,id.goldenSha256);
 assert.throws(()=>verifyArtifacts(assets,runtime,prior),/IDENTITY_/);assert.throws(()=>verifyArtifacts(assets,runtime,golden),/IDENTITY_/);
});
test('changed staged module rejected before publication, unexpected runtime extra rejected',t=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'wtr010-guard-'));t.after(()=>fs.rmSync(tmp,{recursive:true,force:true}));
 fs.cpSync(runtime,path.join(tmp,'src'),{recursive:true});const rt=path.join(tmp,'src'),p=path.join(rt,'wtr010-proof-gate-v1.js');
 const original=fs.readFileSync(p);fs.appendFileSync(p,'\n');assert.throws(()=>verifyArtifacts(assets,rt,id),/IDENTITY_CONTENT/);
 fs.writeFileSync(p,original);fs.writeFileSync(path.join(rt,'unplanned.js'),'export {}');assert.throws(()=>verifyArtifacts(assets,rt,id),/EXACT_FILE_SET/);
});
test('new mode does not authorize a mutated source or additional source file',t=>{
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'wtr010-source-'));t.after(()=>fs.rmSync(tmp,{recursive:true,force:true}));
 for(const n of [...Object.keys(id.source),mp]){const f=path.join(tmp,n);fs.mkdirSync(path.dirname(f),{recursive:true});fs.copyFileSync(path.join(root,n),f);}
 assert.equal(loadSelectedIdentity(tmp).sourceCount,id.sourceCount);
 const f=path.join(tmp,'.github/dev-tools/patch-wtr010-ms008-stage.mjs'),b=fs.readFileSync(f);fs.appendFileSync(f,'\n');
 assert.throws(()=>loadSelectedIdentity(tmp),/CONTENT/);fs.writeFileSync(f,b);fs.writeFileSync(path.join(tmp,'unapproved.txt'),'x');
 assert.throws(()=>loadSelectedIdentity(tmp),/EXACT_FILE_SET/);
});
test('new publisher remains distinct with root, exact Node, independent pin, dependency trust and DEV target',()=>{
 const s=fs.readFileSync(path.join(root,'.github/dev-tools/wtr010-ms009-sealed-publisher.mjs'),'utf8');
 for(const marker of ['ROOT_SEALED_LAUNCHER_REQUIRED','22.16.0','verifyWtr010PublisherScope','guard.assertDispatch','snapshot.size!==61','populatePublisherDependencies','--no-new-privs','waiting-trucks-report-api-dev','guard.verifyServedProjection'])assert.ok(s.includes(marker),marker);
 assert.ok(s.includes('if(process.env.WTR_DEV_IDENTITY_KIND!=="wtr010"'));
});
