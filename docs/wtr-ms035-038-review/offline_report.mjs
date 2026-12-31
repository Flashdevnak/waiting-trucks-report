// MS038: synthetic-only local complete report spool using actual DEV
// projection. No live D1/Turso, no provider pagination or UI activation.
import { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import { readFileSync,realpathSync,statSync } from "node:fs";
import { basename,dirname,resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { queryMsDailyArchivePointer } from "../../worker/src/ms-history-pointer-v1.js";
const here=dirname(fileURLToPath(import.meta.url));
const root=resolve(here,"../..");
const contract=JSON.parse(readFileSync(resolve(here,"schema-contract.json"),"utf8"));
const hash=v=>createHash("sha256").update(typeof v==="string"||Buffer.isBuffer(v)?v:JSON.stringify(v)).digest("hex");
function need(ok,code){if(!ok)throw Error(code)}
function pins(){
  for(const p of ["worker/src/ms-history-pointer-v1.js","worker/src/ms-operational-truth-v1.js"])
    need(hash(readFileSync(resolve(root,p)))===contract.source_files_sha256[p],"PIN_MISMATCH");
}
function validateScope(hub,start,end,asOf,watermark){
  need(typeof hub==="string"&&hub.length>0&&hub===hub.trim().toUpperCase(),"HUB_SCOPE");
  function date(value){
    need(/^\d{4}-\d{2}-\d{2}$/.test(value),"DATE_SCOPE");
    const n=Date.parse(value+"T00:00:00Z");
    need(Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===value,"DATE_SCOPE");return n;
  }
  const a=date(start),b=date(end);
  need(b>=a&&b-a<=6*86400000,"DATE_RANGE");
  need(typeof asOf==="string"&&/(Z|[+-]\d{2}:\d{2})$/.test(asOf)&&Number.isFinite(Date.parse(asOf)),"AS_OF");
  need(typeof watermark==="string"&&watermark.startsWith("SYNTHETIC-"),"SYNTHETIC_WATERMARK_REQUIRED");
}
function fixturePath(path){
  const p=realpathSync(path),dir=dirname(p);
  need(basename(dir).startsWith("wtr-ms035-fixture-")&&
       readFileSync(resolve(dir,"SYNTHETIC_ONLY"),"utf8")==="WTR_MS035_SYNTHETIC_ONLY","FIXTURE_ONLY");
  need(statSync(p).size<=128*1024*1024,"FIXTURE_FILE_BOUND");
  return p;
}
class LocalAdapter {
  constructor(path,{maxRows,maxBytes,expand}){
    this.db=new DatabaseSync(path,{readOnly:true});
    this.db.exec("PRAGMA query_only=ON");
    this.maxRows=maxRows;this.maxBytes=maxBytes;this.expand=expand;
    this.queries=0;this.bytes=0;this.expansions=0;
    const bad=this.db.prepare("SELECT COUNT(*) AS n FROM ms_route_history WHERE synced_by<>'fixture'").get().n;
    need(bad===0,"FIXTURE_ACTOR");
  }
  prepare(sql){
    need(/^\s*(WITH|SELECT)\b/i.test(sql),"READ_ONLY");
    const isReport=/^\s*WITH latest AS \(/.test(sql)&&/LIMIT 5000\s*$/.test(sql);
    const isCancellation=/^SELECT route_id,cancelled_at,cancelled_by,reason FROM ms_route_cancellations WHERE hub=\? AND active=1 AND cancelled_at<=\?$/.test(sql);
    need(isReport||isCancellation,"UNEXPECTED_SQL");
    let expanded=sql;
    if(isReport&&this.expand){expanded=sql.replace(/LIMIT 5000\s*$/, "LIMIT "+(this.maxRows+1));this.expansions++;}
    return {bind:(...params)=>({all:async()=>{
      this.queries++;const output=[];
      for(const row of this.db.prepare(expanded).iterate(...params)){
        if(output.length>=this.maxRows)throw Error("REPORT_CAPACITY_EXCEEDED");
        this.bytes+=Buffer.byteLength(JSON.stringify(row));
        need(this.bytes<=this.maxBytes,"REPORT_BYTE_CAPACITY_EXCEEDED");
        output.push(row);
      }
      return {results:output};
    }})};
  }
  close(){this.db.close();}
}
export async function localCompleteReport(path,scope,options={}){
  pins();
  const {hub,start,end,asOf,watermark}=scope;
  validateScope(hub,start,end,asOf,watermark);
  const maxRows=options.maxRows??20000,pageSize=options.pageSize??250,maxBytes=options.maxBytes??64*1024*1024;
  need(Number.isInteger(maxRows)&&maxRows>0&&maxRows<=20000&&
       Number.isInteger(pageSize)&&pageSize>0&&pageSize<=500&&
       Number.isInteger(maxBytes)&&maxBytes>0&&maxBytes<=64*1024*1024,"REPORT_CAPACITY_ARGUMENT");
  const p=fixturePath(path),before=hash(readFileSync(p));
  const db=new LocalAdapter(p,{maxRows,maxBytes,expand:options.legacy!==true});
  let report;
  try {
    // Pure existing query/projector. Only local adapter changes report cap.
    report=await queryMsDailyArchivePointer({DB:db},hub,start,end,asOf);
    need(db.queries===2&&db.expansions===(options.legacy===true?0:1),"SQL_SHAPE");
    need(report.total===report.rows.length&&report.upstreamMsCalls===0&&report.historyWrites===0,"REPORT_SHAPE");
    need(new Set(report.rows.map(x=>x.id)).size===report.rows.length,"DUPLICATE_ROUTE_ID");
    need(Buffer.byteLength(JSON.stringify(report.rows))<=maxBytes,"PROJECTED_BYTE_CAPACITY_EXCEEDED");
  } finally {db.close();}
  need(hash(readFileSync(p))===before,"SOURCE_CHANGED");
  const pages=[];
  for(let start=0;start<report.rows.length;start+=pageSize){
    const rows=report.rows.slice(start,start+pageSize);
    pages.push({index:pages.length,count:rows.length,sha256:hash(rows),rows});
  }
  need(hash(pages.flatMap(x=>x.rows))===hash(report.rows),"PAGE_ASSEMBLY");
  return {scope:"SYNTHETIC_LOCAL_ONLY",report,pages,receipt:{scope:"SYNTHETIC_LOCAL_ONLY",
    hub,start,end,asOf:report.asOf,watermark,source_sha256:before,count:report.rows.length,
    sha256:hash(report.rows),pages:pages.map(({index,count,sha256})=>({index,count,sha256})),
    local_report_queries:db.queries,report_sql_expansions:db.expansions,
    provider_calls:0,source_writes:0,activation_authorized:false,
    completeness_qualified: options.legacy!==true}};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  // CLI emits aggregate observations only (never raw report rows).
  const [path,scopeFile]=process.argv.slice(2);
  globalThis.fetch=()=>{throw Error("NETWORK_FORBIDDEN")};
  const p=fixturePath(path);
  need(dirname(realpathSync(scopeFile))===dirname(p),"FIXTURE_ONLY");
  const scope=JSON.parse(readFileSync(scopeFile,"utf8"));
  const legacy=await localCompleteReport(p,scope,{legacy:true});
  const full=await localCompleteReport(p,scope);
  const samePrefix=JSON.stringify(full.report.rows.slice(0,legacy.report.total))===JSON.stringify(legacy.report.rows);
  let capacityBlocked=false,bytesBlocked=false;
  try{await localCompleteReport(p,scope,{maxRows:5000});}catch(e){capacityBlocked=e.message==="REPORT_CAPACITY_EXCEEDED";}
  try{await localCompleteReport(p,scope,{maxBytes:1});}catch(e){bytesBlocked=e.message==="REPORT_BYTE_CAPACITY_EXCEEDED";}
  console.log(JSON.stringify({scope:"SYNTHETIC_LOCAL_ONLY",legacy_rows:legacy.report.total,
    legacy_claimed_complete:legacy.report.complete,full_rows:full.report.total,
    pages:full.pages.length,page_sizes:full.pages.map(x=>x.count),
    ordered_prefix_equal:samePrefix,local_report_queries:full.receipt.local_report_queries,
    capacity_blocked:capacityBlocked,bytes_blocked:bytesBlocked,provider_calls:0,source_writes:0,
    activation_authorized:false}));
}
