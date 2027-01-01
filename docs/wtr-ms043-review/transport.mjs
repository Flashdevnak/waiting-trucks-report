// Review-only Hrana v2 same-stream, bounded read-only transport.
// Candidate caller must inject the existing adapter's fetch and guards.
import {LIMITS,QUERIES,COLUMNS,READ_GUARD,err} from "./ms043-archive-snapshot.mjs";
const utf8=new TextEncoder();
const size=x=>utf8.encode(x).length;
function uint(x){
  if((typeof x!=="number"&&(typeof x!=="string"||!/^\d+$/.test(x)))||!Number.isSafeInteger(Number(x))||Number(x)<0)
    throw err("HISTORY_SNAPSHOT_METRICS_UNKNOWN");
  return Number(x);
}
function canonicalRoot(raw){
  let u;try{u=new URL(raw)}catch{throw err("HISTORY_SNAPSHOT_ENDPOINT")}
  if(u.protocol!=="https:"||u.username||u.password||u.search||u.hash||(u.pathname!=="/"&&u.pathname!==""))
    throw err("HISTORY_SNAPSHOT_ENDPOINT");
  return u.origin;
}
function value(v){
  if(typeof v==="string")return {type:"text",value:v};
  if(Number.isSafeInteger(v))return {type:"integer",value:String(v)};
  throw err("HISTORY_SNAPSHOT_BINDING");
}
function decode(v){
  if(!v||typeof v!=="object")throw err("HISTORY_SNAPSHOT_WIRE");
  if(v.type==="null")return null;
  if(v.type==="text"&&typeof v.value==="string")return v.value;
  if(v.type==="integer"&&typeof v.value==="string"&&/^-?\d+$/.test(v.value)&&Number.isSafeInteger(Number(v.value)))return Number(v.value);
  throw err("HISTORY_SNAPSHOT_WIRE");
}
const stmt=(sql,args=[])=>({type:"execute",stmt:{sql,...(args.length?{args:args.map(value)}:{})}});
function executeResult(entry,providerError){
  if(entry?.type==="error"){providerError?.(entry.error);throw err("HISTORY_SNAPSHOT_PROVIDER_ERROR");}
  if(entry?.type!=="ok"||entry.response?.type!=="execute"||!entry.response.result)
    throw err("HISTORY_SNAPSHOT_WIRE");
  return entry.response.result;
}
async function boundedJson(response){
  const reader=response.body?.getReader();
  if(!reader)throw err("HISTORY_SNAPSHOT_WIRE");
  const decoder=new TextDecoder("utf-8",{fatal:true});let count=0,text="";
  try{
    for(;;){
      const {done,value}=await reader.read();if(done)break;
      count+=value.byteLength;
      if(count>LIMITS.wireBytes)throw err("HISTORY_SNAPSHOT_WIRE_BYTES",413);
      text+=decoder.decode(value,{stream:true});
    }
    text+=decoder.decode();
    return JSON.parse(text);
  }catch(e){
    // Cancel this one response. Never retry a consumed/unknown baton.
    await reader.cancel().catch(()=>{});
    throw e?.code?.startsWith("HISTORY_SNAPSHOT")?e:err("HISTORY_SNAPSHOT_WIRE");
  }finally{reader.releaseLock();}
}
export async function withMs043ReadSnapshot(options,task){
  const {url,authToken,fetchImpl,assertReadAllowed,observeStatement,observeRead,
    providerError,onRequest,onError}=options;
  if(typeof fetchImpl!=="function"||typeof assertReadAllowed!=="function"||
     typeof observeStatement!=="function"||typeof observeRead!=="function"||
     typeof authToken!=="string"||!authToken||typeof task!=="function")
    throw err("HISTORY_SNAPSHOT_UNAVAILABLE");
  const origin=canonicalRoot(url),endpoint=origin+"/v2/pipeline",deadline=Date.now()+LIMITS.timeoutMs;
  let baton=null,inFlight=false,closed=false,requests=0,reads=0,active=false,failed=false,cleanupAttempted=false;
  const guard=sql=>{
    try{assertReadAllowed(READ_GUARD);assertReadAllowed(sql)}
    catch(e){providerError?.(e);throw err("HISTORY_SNAPSHOT_READ_GUARD")}
  };
  async function pipeline(items,cleanup=false){
    if(inFlight||closed)throw err("HISTORY_SNAPSHOT_STREAM");
    if(!cleanup&&Date.now()>=deadline)throw err("HISTORY_SNAPSHOT_TIMEOUT");
    if(!cleanup&&requests>=LIMITS.pages+3)throw err("HISTORY_SNAPSHOT_CALL_LIMIT",413);
    const previous=baton;
    // After sending, the previous baton cannot safely be reused.
    const body=JSON.stringify({baton:previous,requests:items});
    if(size(body)>LIMITS.bindingBytes+65536)throw err("HISTORY_SNAPSHOT_BINDING_LIMIT",413);
    const controller=new AbortController(),ms=cleanup?LIMITS.closeTimeoutMs:Math.max(1,deadline-Date.now());
    const timer=setTimeout(()=>controller.abort(),ms);
    inFlight=true;baton=null;requests++;onRequest?.();
    try{
      const response=await fetchImpl(endpoint,{method:"POST",redirect:"error",
        headers:{Authorization:"Bearer "+authToken,"Content-Type":"application/json"},
        body,signal:controller.signal});
      if(!response?.ok){
        // V2 protocol invalidates the stream on HTTP 4xx/5xx.
        // Best effort read the bounded error solely for existing quota guard.
        try{const e=await boundedJson(response);providerError?.(e.error||e)}
        catch{}
        throw err("HISTORY_SNAPSHOT_PROVIDER_ERROR");
      }
      const reply=await boundedJson(response);
      if(!reply||typeof reply!=="object"||!("baton" in reply))throw err("HISTORY_SNAPSHOT_WIRE");
      // Restrict credentials to configured exact HTTPS origin. No redirect,
      // guessed alternate host, or replay of a stale/rotated baton.
      if(reply.base_url!=null&&canonicalRoot(reply.base_url)!==origin)
        throw err("HISTORY_SNAPSHOT_ENDPOINT");
      if(reply.baton!==null&&(typeof reply.baton!=="string"||!reply.baton||reply.baton===previous))
        throw err("HISTORY_SNAPSHOT_STREAM");
      baton=reply.baton;
      if(!Array.isArray(reply.results)||reply.results.length!==items.length)
        throw err("HISTORY_SNAPSHOT_WIRE");
      return reply.results;
    }catch(e){
      if(e?.code?.startsWith("HISTORY_SNAPSHOT"))throw e;
      throw err(controller.signal.aborted?"HISTORY_SNAPSHOT_TIMEOUT":"HISTORY_SNAPSHOT_NETWORK");
    }finally{clearTimeout(timer);inFlight=false;}
  }
  async function release(){
    if(closed)return;
    if(cleanupAttempted)throw err("HISTORY_SNAPSHOT_CLOSE_UNVERIFIED");
    cleanupAttempted=true;
    if(inFlight||!baton)throw err("HISTORY_SNAPSHOT_CLOSE_UNVERIFIED");
    // Closing on the latest known baton only, not a new session.
    const results=await pipeline([stmt("ROLLBACK"),{type:"close"}],true);
    const result=executeResult(results[0],providerError);
    observeStatement(result);
    if((result.rows_written!=null&&uint(result.rows_written)!==0)||
       (result.affected_row_count!=null&&uint(result.affected_row_count)!==0)||
       results[1]?.type!=="ok"||results[1].response?.type!=="close"||baton!==null)
      throw err("HISTORY_SNAPSHOT_CLOSE_UNVERIFIED");
    closed=true;active=false;
  }
  async function query(key,args){
    try{
      if(!active||failed||inFlight||!baton||!Object.hasOwn(QUERIES,key)||!Array.isArray(args))
        throw err("HISTORY_SNAPSHOT_STREAM");
      if(Date.now()>=deadline)throw err("HISTORY_SNAPSHOT_TIMEOUT");
      if(reads>=LIMITS.reads)throw err("HISTORY_SNAPSHOT_READ_LIMIT");
      const sql=QUERIES[key];
      guard(sql);
      const entries=await pipeline([stmt(sql,args)]);
      const result=executeResult(entries[0],providerError);
      // Account for a provider-completed statement even if its response is bad.
      observeStatement(result);
      const rowReads=uint(result.rows_read),rowWrites=uint(result.rows_written);
      observeRead(sql,result);
      reads+=rowReads;
      if(rowWrites!==0||uint(result.affected_row_count??0)!==0)throw err("HISTORY_SNAPSHOT_WRITE_DETECTED");
      if(reads>=LIMITS.reads){
        // Preserve aggregate protection when many small pages would otherwise
        // bypass the existing per-statement heavy-read limit.
        observeRead(READ_GUARD,{rows_read:reads});
        throw err("HISTORY_SNAPSHOT_READ_LIMIT");
      }
      if(!baton)throw err("HISTORY_SNAPSHOT_STREAM");
      const cols=result.cols?.map(c=>typeof c==="string"?c:c?.name);
      if(JSON.stringify(cols)!==JSON.stringify(COLUMNS[key])||!Array.isArray(result.rows))
        throw err("HISTORY_SNAPSHOT_WIRE");
      return result.rows.map(row=>{
        if(!Array.isArray(row)||row.length!==cols.length)throw err("HISTORY_SNAPSHOT_WIRE");
        return Object.fromEntries(cols.map((col,i)=>[col,decode(row[i])]));
      });
    }catch(e){failed=true;throw e;}
  }
  try{
    guard(READ_GUARD);
    const begin=executeResult((await pipeline([stmt("BEGIN TRANSACTION READONLY")]))[0],providerError);
    observeStatement(begin);
    if(!baton||(begin.rows_written!=null&&uint(begin.rows_written)!==0)||
       (begin.affected_row_count!=null&&uint(begin.affected_row_count)!==0))
      throw err("HISTORY_SNAPSHOT_STREAM");
    active=true;
    const result=await task(query);
    // Release proof required before any result can leave this method.
    if(failed||inFlight||Date.now()>=deadline)throw err("HISTORY_SNAPSHOT_INCOMPLETE");
    await release();
    return result;
  }catch(e){
    failed=true;onError?.();
    // Exactly one cleanup attempt if a fresh, same-origin baton is available.
    // If previous call failed without baton, stream state unknown, no retry.
    if(!closed&&!cleanupAttempted&&baton&&!inFlight)try{await release()}catch{}
    throw e?.code?.startsWith("HISTORY_SNAPSHOT")?e:err("HISTORY_SNAPSHOT_INCOMPLETE");
  }
}
