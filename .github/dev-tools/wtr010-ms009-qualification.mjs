// Runs only offline pre-publication qualification, no credentials or provider calls.
import fs from 'node:fs';import path from 'node:path';import os from 'node:os';import {fileURLToPath} from 'node:url';import {spawnSync} from 'node:child_process';import {sha,loadSelectedIdentity,verifyWtr010PublisherScope,verifyArtifacts,verifyServedProjection} from './verify-wtr009-dev-identity.mjs';
const root=fileURLToPath(new URL('../../',import.meta.url)),worker=path.join(root,'worker');
for(const k of ['CLOUDFLARE_API_TOKEN','CLOUDFLARE_ACCOUNT_ID','WTR_TRUSTED_NPM_DIR'])if(process.env[k])throw Error('Provider credentials forbidden during qualification');
if(process.env.REQUIRE_NODE22==='1'&&process.versions.node!=='22.16.0')throw Error('NODE22_REQUIRED');
const ip=sha(fs.readFileSync(path.join(root,'.github/dev-tools/wtr010-ms009-dev-identity.json'))),sp=sha(fs.readFileSync(path.join(root,'.github/dev-tools/wtr010-ms009-dev-scope.json')));
const env={...process.env,WTR_DEV_IDENTITY_KIND:'wtr010',WTR_APPROVED_IDENTITY_SHA256:ip,WTR_APPROVED_PUBLISHER_SCOPE_SHA256:sp};
const id=loadSelectedIdentity(root,env);verifyWtr010PublisherScope(root,id,sp);
console.log('LOCAL_REVIEW_PINS_ONLY',process.versions.node,ip,sp);
const w=fs.readFileSync(path.join(root,'.github/workflows/deploy-worker-dev.yml'),'utf8');
function run(command,override={}){
 const r=spawnSync('bash',['-e','-o','pipefail','-c',command],{cwd:worker,env:{...env,...override},stdio:'inherit'});if(r.status!==0)throw Error('OFFLINE_STEP_FAILED '+command.slice(0,150));
}
function block(name){
 const start=w.indexOf('      - name: '+name+'\n');if(start<0)throw Error('STEP_NOT_FOUND '+name);
 const at=w.indexOf('        run: |\n',start),end=w.indexOf('\n      - ',at);
 const out=w.slice(at+'        run: |\n'.length,end<0?undefined:end).split('\n').map(x=>x.startsWith('          ')?x.slice(10):x).join('\n');
 return out;
}
const phase=process.env.WTR010_QUALIFICATION_PHASE||'all';
if(!['all','npm','remaining'].includes(phase))throw Error('BAD_QUALIFICATION_PHASE');
if(phase!=='remaining')run('npm run check');
if(phase==='npm'){console.log('NPM_PHASE_PASS; REMAINING_REQUIRED');process.exit(0);}

run('node --test ../.github/dev-tools/wtr011p-dependency-trust.test.mjs');
// Exact offline test commands already required by the existing DEV workflow (never run npm ci here or provider steps).
const approved=w.slice(w.indexOf('      - name: Verify DEV ref guard contract'),w.indexOf('      - name: Reject D1 and verify DEV cron'));
for(const x of approved.matchAll(/^\s*(?:- run: |run: )?(node (?:--test |\.\.\/\.github\/dev-tools\/patch-dev-origin-manifest-session-v2\.mjs --self-test)[^\n]*)$/gm))run(x[1]);
run(block('Reject D1 and verify DEV cron'));
const stage=block('Stage DEV runtime and enforce checkpoint contracts');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'wtr010-stage-baseline-')),baseline=path.join(tmp,'worker');
try{
 run(stage,{WTR_DEV_IDENTITY_KIND:'candidate'});
 fs.mkdirSync(baseline);for(const n of ['.dev-assets','.dev-runtime'])fs.cpSync(path.join(worker,n),path.join(baseline,n),{recursive:true});
 run(stage);
 verifyArtifacts(path.join(worker,'.dev-assets'),path.join(worker,'.dev-runtime/src'),id);
 await verifyServedProjection(path.join(worker,'.dev-assets'),path.join(worker,'.dev-runtime/src'),id);
 run('node --test ../.github/dev-tools/wtr010-ms008-stage.test.mjs',{WTR010_BASELINE_WORKER:baseline,WTR010_CANDIDATE_WORKER:worker});
 run('node --test ../.github/dev-tools/wtr009-dev-identity.test.mjs ../.github/dev-tools/wtr010-ms009-scope.test.mjs');
 console.log('OFFLINE_FULL_WORKFLOW_QUALIFICATION=PASS; NO_DEPLOY_AUTHORITY');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
