// WTR010 MS008: final DEV staging source, exact baseline only. Not a publisher.
// Never run against canonical source; unchanged legacy owner/publisher gates deliberate.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const here=path.dirname(fileURLToPath(import.meta.url));
const data=path.join(here,'wtr010-ms008');
const contract=JSON.parse(fs.readFileSync(path.join(data,'stage-contract.json'),'utf8'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const fail=why=>{throw Error('WTR010_MS008_'+why)};
function secureTree(root){
  for(let p=root;;p=path.dirname(p)){
    const st=fs.lstatSync(p);if(st.isSymbolicLink()||!st.isDirectory())fail('UNSAFE_DIRECTORY');
    if(p===path.dirname(p))break;
  }
}
function read(p){
 const s=fs.lstatSync(p);if(!s.isFile()||s.isSymbolicLink()||s.nlink!==1)fail('UNSAFE_FILE');
 return fs.readFileSync(p);
}
function inventory(root){
 const output={};
 for(const item of fs.readdirSync(root,{withFileTypes:true})){
  if(!item.isFile()||item.isSymbolicLink())fail('NONREGULAR_STAGE_ENTRY');
  const bytes=read(path.join(root,item.name));
  output[item.name]={size:bytes.length,sha256:sha(bytes)};
 }
 return output;
}
function same(a,b){
 const ak=Object.keys(a).sort(),bk=Object.keys(b).sort();
 return JSON.stringify(ak)===JSON.stringify(bk)&&ak.every(k=>a[k].size===b[k].size&&a[k].sha256===b[k].sha256);
}
function matches(roots,expected){return Object.keys(roots).every(k=>same(inventory(roots[k]),expected[k]));}
export function applyWtr010Stage(assetsArg,runtimeArg){
 const assets=path.resolve(assetsArg),src=path.resolve(runtimeArg);
 const worker=path.dirname(assets);
 if(path.basename(worker)!=='worker'||assets!==path.join(worker,'.dev-assets')||src!==path.join(worker,'.dev-runtime','src'))fail('DEV_STAGE_PATH_REQUIRED');
 const roots={assets,src};
 for(const p of Object.values(roots))secureTree(p);
 if(matches(roots,contract.candidate))return {status:'ALREADY_APPLIED',files:58};
 if(!matches(roots,contract.baseline))fail('BASELINE_FILE_SET_OR_BYTES');
 // Precompute and verify every output before any write. A partial/crashed stage is rejected on retry.
 const outputs=[];
 for(const [rel,patch] of Object.entries(contract.patches)){
  const [group,name,...rest]=rel.split('/');
  if(rest.length||!Object.hasOwn(roots,group)||!name||name==='.'||name==='..'||name.includes('\\'))fail('PATCH_PATH');
  const file=path.join(roots[group],name);
  let bytes;
  if(patch.template){
   if(patch.template!==name||Object.hasOwn(contract.baseline[group],name)||fs.existsSync(file))fail('NEW_FILE_CONFLICT');
   bytes=read(path.join(data,name));
  }else{
   bytes=read(file);
   let last=bytes.length;
   for(const h of [...patch.hunks].reverse()){
    const old=Buffer.from(h.before),next=Buffer.from(h.after),end=h.start+old.length;
    if(!Number.isSafeInteger(h.start)||h.start<0||end>last||!bytes.subarray(h.start,end).equals(old))fail('PATCH_ANCHOR');
    bytes=Buffer.concat([bytes.subarray(0,h.start),next,bytes.subarray(end)]);
    last=h.start;
   }
  }
  const expected=contract.candidate[group][name];
  if(bytes.length!==expected.size||sha(bytes)!==expected.sha256)fail('OUTPUT_PIN');
  outputs.push({file,bytes});
 }
 for(const {file,bytes} of outputs){
  const temp=file+'.wtr010-ms008-tmp';
  const fd=fs.openSync(temp,'wx',0o644);
  try{fs.writeFileSync(fd,bytes);fs.fsyncSync(fd)}finally{fs.closeSync(fd)}
  fs.renameSync(temp,file);
 }
 if(!matches(roots,contract.candidate))fail('FINAL_ARTIFACT_PIN');
 return {status:'APPLIED',files:58};
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 if(process.argv.length!==4)fail('USAGE_EXPECTS_DEV_ASSETS_AND_RUNTIME_SRC');
 console.log('WTR010_MS008_STAGE='+JSON.stringify(applyWtr010Stage(process.argv[2],process.argv[3])));
}
