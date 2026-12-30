// MS023B offline actual Chromium browser qualification. No provider/auth credentials.
// All application requests use a localhost fixture; external DNS/network is blocked.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {spawn,execFileSync} from 'node:child_process';
import {createServer} from 'node:http';
import {pathToFileURL} from 'node:url';

const pause=ms=>new Promise(r=>setTimeout(r,ms));
const types={'.html':'text/html;charset=utf-8','.js':'text/javascript;charset=utf-8','.css':'text/css;charset=utf-8','.svg':'image/svg+xml','.json':'application/json'};
const rows=[
 {id:'fixture-cross',hub:'NE1',proofId:'00123',routeName:'Fixture A',attendanceType:'ปลายทาง',unloadingState:2,completionObservedLive:true,unloadingCompletedAt:'2026-12-29T17:20:00.000Z',actualArrivalAt:'2026-12-29T16:00:00.000Z',estimatedArrivalAt:'2026-12-29T16:00:00.000Z',vehicleType:'6W',routeAttribute:'ปกติ',supplier:'Fixture A',driverPhone:'001002003'},
 {id:'fixture-drop',hub:'NE1',proofId:'00123',routeName:'Fixture B',attendanceType:'จุดดรอป',actualDepartureAt:'2026-12-30T16:59:59.999Z',actualArrivalAt:'2026-12-30T12:00:00.000Z',vehicleType:'4WJ',routeAttribute:'ปกติ',supplier:'Fixture B',driverPhone:'004005006'}
];
class CDP{
 constructor(url){this.socket=new WebSocket(url);this.seq=0;this.pending=new Map();this.events=[];}
 async connect(){await new Promise((r,j)=>{this.socket.onopen=r;this.socket.onerror=j});this.socket.onmessage=e=>{const m=JSON.parse(e.data);if(!m.id){this.events.push(m);return;}const p=this.pending.get(m.id);if(p){clearTimeout(p.timer);this.pending.delete(m.id);m.error?p.reject(Error(JSON.stringify(m.error))):p.resolve(m.result)}}}
 call(method,params={},sessionId){return new Promise((resolve,reject)=>{const id=++this.seq;const timer=setTimeout(()=>{this.pending.delete(id);reject(Error('CDP_TIMEOUT '+method))},25000);this.pending.set(id,{resolve,reject,timer});this.socket.send(JSON.stringify({id,method,params,...(sessionId?{sessionId}:{})}))})}
 close(){this.socket.close()}
}
async function waitFor(fn,label){const until=Date.now()+20000;while(Date.now()<until){const v=await fn();if(v)return v;await pause(100)}throw Error('BROWSER_WAIT '+label)}
async function evalJS(c,s,expression){const r=await c.call('Runtime.evaluate',{expression,awaitPromise:true,returnByValue:true,userGesture:true},s);if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result?.value}
function chromePath(){
 for(const name of ['google-chrome','google-chrome-stable','chromium','chromium-browser']){
  try{const p=execFileSync('bash',['-lc','command -v '+name],{encoding:'utf8'}).trim();if(p)return p}catch{}
 }
 throw Error('MS023B actual Chrome unavailable');
}
export async function qualifyMs023bBrowser(worker){
 const assets=path.join(worker,'.dev-assets'),runtime=path.join(worker,'.dev-runtime/src');
 const transform=await import(pathToFileURL(path.join(runtime,'origin-manifest-v1.js')));
 const served=Buffer.from(await (await transform.appendOriginManifestFrontend(new Response(fs.readFileSync(path.join(assets,'ms.js'))))).arrayBuffer());
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'wtr-ms023b-')),profile=path.join(tmp,'profile'),download=path.join(tmp,'download');fs.mkdirSync(download);
 let server,child,c;
 const apiCalls=[];
 try{
  server=createServer((req,res)=>{
   const u=new URL(req.url,'http://127.0.0.1');
   if(u.pathname==='/api'){
    const action=u.searchParams.get('action');apiCalls.push(action);
    res.setHeader('Content-Type','application/json');
    if(action==='msCompletionReport')return res.end(JSON.stringify({ok:true,data:{branch:'NE1',start:'2026-12-30',end:'2026-12-30',rows,total:2,complete:true}}));
    res.statusCode=400;return res.end(JSON.stringify({ok:false,code:'OFFLINE_FIXTURE',message:'offline fixture'}));
   }
   const name=u.pathname.slice(1);
   if(!/^[a-zA-Z0-9_.-]+$/.test(name)||!fs.existsSync(path.join(assets,name))){res.statusCode=404;return res.end('');}
   res.setHeader('Content-Type',types[path.extname(name)]||'application/octet-stream');
   return res.end(name==='ms.js'?served:fs.readFileSync(path.join(assets,name)));
  });
  await new Promise((r,j)=>{server.once('error',j);server.listen(0,'127.0.0.1',r)});
  const origin='http://127.0.0.1:'+server.address().port;
  child=spawn(chromePath(),['--headless=new','--no-sandbox','--disable-gpu','--disable-dev-shm-usage','--disable-background-networking','--disable-sync','--disable-extensions','--no-first-run','--no-default-browser-check','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:['ignore','ignore','pipe']});
  const ws=await new Promise((r,j)=>{let s='';const t=setTimeout(()=>j(Error('CHROME_START '+s.slice(-1000))),18000);child.stderr.on('data',b=>{s+=b;const m=s.match(/DevTools listening on (ws:\/\/\S+)/);if(m){clearTimeout(t);r(m[1])}});child.once('error',e=>{clearTimeout(t);j(e)});child.once('exit',x=>{clearTimeout(t);j(Error('CHROME_EXIT '+x+' '+s.slice(-400)))})});
  c=new CDP(ws);await c.connect();
  const outputs=[];
  for(const [label,width,height] of [['desktop',1440,900],['mobile',390,844]]){
   const browserContextId=(await c.call('Target.createBrowserContext')).browserContextId;
   const targetId=(await c.call('Target.createTarget',{url:'about:blank',browserContextId})).targetId;
   const sessionId=(await c.call('Target.attachToTarget',{targetId,flatten:true})).sessionId;
   await c.call('Page.enable',{},sessionId);await c.call('Runtime.enable',{},sessionId);
   await c.call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:label==='mobile'},sessionId);
   await c.call('Emulation.setTimezoneOverride',{timezoneId:'America/Los_Angeles'},sessionId);
   await c.call('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download,browserContextId});
   // Localhost only. Reports exercise the real fetch to the fixture; MS
   // background networking is disabled rather than hitting a live service.
   await c.call('Page.addScriptToEvaluateOnNewDocument',{source:`(()=>{const nativeFetch=window.fetch.bind(window);window.fetch=(input,init)=>{let u=new URL(typeof input==='string'||input instanceof URL?input:input.url,location.href);if(u.protocol==='blob:'||u.origin===location.origin)return nativeFetch(input,init);return Promise.reject(Error('OFFLINE_NO_PROVIDER'))};if(location.pathname==='/ms-report.html')localStorage.setItem('bnak_operator_auth_v2',JSON.stringify({token:'QA',username:'QA',role:'admin'}));else localStorage.removeItem('bnak_operator_auth_v2');try{navigator.serviceWorker.register=()=>Promise.resolve({})}catch{};if(location.pathname==='/ms.html')window.setInterval=()=>0;window.__qaCaptureRows=[];const ser=XMLSerializer.prototype.serializeToString;XMLSerializer.prototype.serializeToString=function(node){if(node?.classList?.contains('capture-stage'))window.__qaCaptureRows.push(node.querySelectorAll('tbody tr').length);return ser.call(this,node)};})()`},sessionId);
   const before=apiCalls.length;
   await c.call('Page.navigate',{url:origin+'/ms-report.html'},sessionId);
   await waitFor(()=>evalJS(c,sessionId,"document.readyState==='complete'&&!!document.querySelector('#report-load')?.onclick"),'report ready');
   await evalJS(c,sessionId,`document.querySelector('#report-from').value='2026-12-30T00:00';document.querySelector('#report-to').value='2026-12-30T23:59';document.querySelector('#report-load').click();true`);
   await waitFor(()=>evalJS(c,sessionId,"document.querySelector('#report-note').textContent.includes('2 เที่ยว')"),'report 2 trips');
   await evalJS(c,sessionId,"document.querySelector('#report-load').click();true");
   await waitFor(()=>evalJS(c,sessionId,"document.querySelector('#report-note').textContent.includes('2 เที่ยว')"),'repeat report');
   assert.deepEqual(apiCalls.slice(before),['msCompletionReport']);
   await evalJS(c,sessionId,`(()=>{const box=document.querySelector('[data-filter-key="supplier"]');box.open=true;const input=box.querySelector('[data-option][value="Fixture B"]');input.click();return document.querySelector('#report-note').textContent})()`);
   assert.match(await evalJS(c,sessionId,"document.querySelector('#report-note').textContent"),/1 เที่ยว/);
   assert.deepEqual(apiCalls.slice(before),['msCompletionReport']);
   await evalJS(c,sessionId,"document.querySelector('#report-export').click();true");
   const xlsx=await waitFor(()=>fs.readdirSync(download).find(f=>f.endsWith('.xlsx')),'XLSX download');
   const xb=fs.readFileSync(path.join(download,xlsx));assert.equal(xb.readUInt32LE(0),0x04034b50);const xml=xb.toString('utf8');assert.ok(xml.includes('00123')&&xml.includes('001002003')&&xml.includes('สรุปรายชั่วโมง')&&xml.includes('รายการรถ'));assert.ok(!xml.includes('004005006'));fs.unlinkSync(path.join(download,xlsx));
   await c.call('Page.navigate',{url:origin+'/ms.html'},sessionId);
   await waitFor(()=>evalJS(c,sessionId,"document.readyState==='complete'&&typeof captureVisibleTable==='function'&&!!document.querySelector('#capture-table-btn')?.onclick"),'MS ready');
   const setup=await evalJS(c,sessionId,`(()=>{Object.assign(state,{auth:{token:'QA',username:'QA',role:'admin'},branch:'NE1',currentRows:${JSON.stringify(rows)},rows:${JSON.stringify(rows)},queue:'all',summary:'all',status:'all',dateFrom:'',dateTo:'',query:'',attendance:'all',attribute:'all',region:'all',route:'all',archiveView:false,standards:{}});document.querySelector('#table-body').innerHTML='';return {count:filteredRows().length,table:!!document.querySelector('#desktop-table .ms-table')}})()`);
   assert.deepEqual(setup,{count:2,table:true});
   const captured=await evalJS(c,sessionId,"(async()=>{await captureVisibleTable();return {toast:document.querySelector('#toast').textContent,serialized:window.__qaCaptureRows}})()");
   console.log('MS023B_CAPTURE_RESULT '+label+' '+JSON.stringify(captured));
   assert.match(captured.toast,/บันทึกภาพตาราง/);
   assert.deepEqual(captured.serialized,[2]);
   const png=await waitFor(()=>fs.readdirSync(download).find(f=>f.endsWith('.png')),'PNG download '+JSON.stringify(captured));
   const pb=fs.readFileSync(path.join(download,png));assert.equal(pb.subarray(0,8).toString('hex'),'89504e470d0a1a0a');assert.equal(pb.readUInt32BE(16),1800);assert.ok(pb.readUInt32BE(20)>100&&pb.length>10000);assert.deepEqual(await evalJS(c,sessionId,'window.__qaCaptureRows'),[2]);fs.unlinkSync(path.join(download,png));
   outputs.push({viewport:label,width,height,xlsxBytes:xb.length,pngBytes:pb.length,pngWidth:pb.readUInt32BE(16),pngHeight:pb.readUInt32BE(20),rows:2,reportRequests:1});
   await c.call('Target.disposeBrowserContext',{browserContextId});
  }
  console.log('MS023B_CHROMIUM_ACTUAL_FIXTURES_PASS '+JSON.stringify(outputs));return outputs;
 }finally{c?.close();if(child){child.kill('SIGTERM');await pause(150);if(child.exitCode===null)child.kill('SIGKILL')}if(server)await new Promise(r=>server.close(r));fs.rmSync(tmp,{recursive:true,force:true,maxRetries:3,retryDelay:100});}
}
