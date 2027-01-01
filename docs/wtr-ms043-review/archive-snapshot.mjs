// MS043 review-only: imported only in an isolated staged candidate.
import {MS_CANONICAL_BUSINESS_DAY_SQL,canonicalMsBusinessDay} from "./ms-operational-truth-v1.js";
import {COMPLETION_SQL} from "./ms043-completion-query.mjs";
export const MODE="QUALIFIED_HISTORY_SNAPSHOT_V1";
export const LIMITS=Object.freeze({
  page:1024,pages:32,registry:32768,rows:10000,
  rawRowBytes:128*1024,outputBytes:12*1024*1024,wireBytes:4*1024*1024,
  bindingBytes:1024*1024,reads:100000,timeoutMs:20000,closeTimeoutMs:2000
});
const encoder=new TextEncoder();
export function err(code,status=503){return Object.assign(new Error(code),{code,status});}
const bytes=x=>encoder.encode(x).length;
export const READ_GUARD="SELECT MS043_HISTORY_SNAPSHOT_AGGREGATE_GUARD";
function registrySQL(next){
  return `WITH registry_page AS MATERIALIZED (
    SELECT route_id FROM ms_route_registry
      WHERE hub=? ${next?"AND route_id COLLATE BINARY>?":""}
      ORDER BY route_id COLLATE BINARY LIMIT ?
  ), latest AS MATERIALIZED (
    SELECT r.route_id AS registry_id,h.route_id,h.payload_json,h.snapshot_at,h.synced_by,h.event_type,
      CASE WHEN json_valid(h.payload_json)=1 THEN ${MS_CANONICAL_BUSINESS_DAY_SQL} END AS business_day
    FROM registry_page r
    LEFT JOIN ms_route_history h ON h.rowid=(
      SELECT h2.rowid FROM ms_route_history h2 INDEXED BY idx_ms_route_history_hub_route_snapshot
      WHERE h2.hub=? AND h2.route_id=r.route_id AND h2.snapshot_at<=?
      ORDER BY h2.snapshot_at DESC,h2.rowid DESC LIMIT 1
    ) AND h.hub=?
  ), scoped AS MATERIALIZED (
    SELECT *,CASE WHEN business_day>=? AND business_day<=? THEN 1 ELSE 0 END AS eligible
    FROM latest
  ), tally AS (SELECT COUNT(*) AS page_count FROM registry_page)
  SELECT tally.page_count,s.registry_id,s.eligible,
    CASE WHEN s.eligible=1 THEN s.route_id END AS route_id,
    CASE WHEN s.eligible=1 AND length(CAST(s.payload_json AS BLOB))<=${LIMITS.rawRowBytes} THEN s.payload_json END AS payload_json,
    CASE WHEN s.eligible=1 THEN s.snapshot_at END AS snapshot_at,
    CASE WHEN s.eligible=1 THEN s.business_day END AS business_day,
    CASE WHEN s.eligible=1 AND length(CAST(s.payload_json AS BLOB))>${LIMITS.rawRowBytes} THEN 1 ELSE 0 END AS oversize,
    c.route_id AS cancelled_id,c.cancelled_at,c.cancelled_by,c.reason
  FROM tally LEFT JOIN scoped s ON 1=1
  LEFT JOIN ms_route_cancellations c ON s.eligible=1 AND c.hub=? AND c.route_id=s.registry_id
    AND c.active=1 AND c.cancelled_at<=?
  ORDER BY s.registry_id COLLATE BINARY`;
}
export const QUERIES=Object.freeze({
  ready:"SELECT ready FROM ms_route_latest_meta WHERE id=1 LIMIT 1",
  first:registrySQL(false),next:registrySQL(true),completion:COMPLETION_SQL
});
export const COLUMNS=Object.freeze({
  ready:["ready"],
  first:["page_count","registry_id","eligible","route_id","payload_json","snapshot_at","business_day","oversize","cancelled_id","cancelled_at","cancelled_by","reason"],
  next:["page_count","registry_id","eligible","route_id","payload_json","snapshot_at","business_day","oversize","cancelled_id","cancelled_at","cancelled_by","reason"],
  completion:["page_count","route_id"]
});
function cmp(a,b){
  // SQLite BINARY order on a UTF-8 source; no locale collation / JS UTF-16 sort.
  const x=encoder.encode(a),y=encoder.encode(b);
  for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return x[i]-y[i];
  return x.length-y.length;
}
function checkedDay(value){
  const at=Date.parse(value+"T00:00:00+07:00");
  return /^\d{4}-\d{2}-\d{2}$/.test(value)&&Number.isFinite(at)&&new Date(at+7*3600000).toISOString().slice(0,10)===value?at:NaN;
}
function checkedCount(rows,key,max){
  if(!Array.isArray(rows)||!rows.length)throw err("HISTORY_SNAPSHOT_INCOMPLETE");
  const n=rows[0].page_count;
  if(!Number.isSafeInteger(n)||n<0||n>max||rows.some(r=>r.page_count!==n)||
     (n===0?(rows.length!==1||rows[0][key]!==null):(rows.length!==n||rows.some(r=>typeof r[key]!=="string"))))
    throw err("HISTORY_SNAPSHOT_PAGE_COUNT");
  return n;
}
function project(item,hub){
  if(item.oversize===1)throw err("HISTORY_SNAPSHOT_ROW_BYTES",413);
  if(item.registry_id!==item.route_id||typeof item.payload_json!=="string"||
     typeof item.snapshot_at!=="string"||typeof item.business_day!=="string")
    throw err("HISTORY_SNAPSHOT_INCOMPLETE");
  let row;
  try{row=JSON.parse(item.payload_json)}catch{throw err("HISTORY_SNAPSHOT_INCOMPLETE")}
  if(!row||typeof row!=="object"||Array.isArray(row))throw err("HISTORY_SNAPSHOT_INCOMPLETE");
  row.id=row.id||item.route_id;row.hub=row.hub||hub;row.archivedAt=item.snapshot_at;
  if(!row.id||row.hub!==hub)throw err("HISTORY_SNAPSHOT_SCOPE");
  const truth=canonicalMsBusinessDay(row);
  row.businessDay=truth.businessDay;row.businessDayAuthority=truth.authority;
  row.businessDayValueTimestamp=truth.valueTimestamp;
  if(item.cancelled_id!==null){
    if(item.cancelled_id!==item.route_id)throw err("HISTORY_SNAPSHOT_SCOPE");
    row.queueCancelledAt=item.cancelled_at;row.queueCancelledBy=item.cancelled_by;row.queueCancelReason=item.reason;
  }
  return {row,day:item.business_day,snapshot:item.snapshot_at,route:item.route_id};
}
export async function readMs043Archive(env,hub,start,end,asOf,{requirePointer=false,completion=false}={}){
  const a=checkedDay(start),b=checkedDay(end),when=asOf?Date.parse(asOf):b+86400000-1;
  if(!hub||!Number.isFinite(a)||!Number.isFinite(b)||b<a||b-a>6*86400000||!Number.isFinite(when))
    throw err("HISTORY_SNAPSHOT_SCOPE",400);
  const cutoff=new Date(when).toISOString();
  if(typeof env.DB?.withMs043ReadSnapshot!=="function")throw err("HISTORY_SNAPSHOT_UNAVAILABLE");
  // Callback is internal. No browser cursor / partial result ever returned.
  return env.DB.withMs043ReadSnapshot(async query=>{
    if(requirePointer){
      const ready=await query("ready",[]);
      if(ready.length!==1||ready[0].ready!==1)throw err("HISTORY_SNAPSHOT_POINTER_NOT_READY");
    }
    let cursor=null,scanned=0,ended=false,outputSize=0;
    const records=[],ids=new Set();
    for(let p=0;p<LIMITS.pages;p++){
      const args=cursor===null?[hub,LIMITS.page,hub,cutoff,hub,start,end,hub,cutoff]:
        [hub,cursor,LIMITS.page,hub,cutoff,hub,start,end,hub,cutoff];
      const page=await query(cursor===null?"first":"next",args);
      const n=checkedCount(page,"registry_id",LIMITS.page);
      if(n===0){ended=true;break;}
      const previous=cursor;
      scanned+=n;
      if(scanned>LIMITS.registry)throw err("HISTORY_SNAPSHOT_REGISTRY_LIMIT",413);
      for(const item of page){
        if(cursor!==null&&cmp(item.registry_id,cursor)<=0)throw err("HISTORY_SNAPSHOT_CURSOR");
        cursor=item.registry_id;
        if(item.eligible!==0&&item.eligible!==1)throw err("HISTORY_SNAPSHOT_INCOMPLETE");
        if(!item.eligible){
          // Ineligible entries are scan progress only, with no returned payload.
          if(item.payload_json!==null||item.route_id!==null||item.oversize!==0)
            throw err("HISTORY_SNAPSHOT_INCOMPLETE");
          continue;
        }
        if(item.business_day<start||item.business_day>end)throw err("HISTORY_SNAPSHOT_SCOPE");
        const projected=project(item,hub),id=String(projected.row.id);
        if(ids.has(id))throw err("HISTORY_SNAPSHOT_DUPLICATE");
        ids.add(id);records.push(projected);
        outputSize+=bytes(JSON.stringify(projected.row))+1;
        if(records.length>LIMITS.rows||outputSize>LIMITS.outputBytes)throw err("HISTORY_SNAPSHOT_RESULT_LIMIT",413);
      }
      if(previous!==null&&cmp(cursor,previous)<=0)throw err("HISTORY_SNAPSHOT_CURSOR");
      if(n<LIMITS.page){ended=true;break;}
    }
    if(!ended)throw err("HISTORY_SNAPSHOT_PAGE_LIMIT",413);
    // Fallback completion evidence has a HUB-global legacy-burst rule. Compute
    // original truth once, bounded only at the FINAL result by selected IDs.
    // Never move selected-ID filter into the input/history window.
    if(completion&&records.length){
      const selected=JSON.stringify([...ids]);
      if(bytes(selected)>LIMITS.bindingBytes)throw err("HISTORY_SNAPSHOT_BINDING_LIMIT",413);
      const proof=await query("completion",[hub,cutoff,cutoff,selected]);
      const n=checkedCount(proof,"route_id",ids.size);
      const verified=new Set();
      if(n)for(const row of proof){
        if(!ids.has(row.route_id)||verified.has(row.route_id))throw err("HISTORY_SNAPSHOT_COMPLETION_SCOPE");
        verified.add(row.route_id);
      }
      for(const item of records){
        const row=item.row;
        row.completionObservedLive=Boolean(row.unloadingCompletedAt)&&verified.has(String(row.id));
        if(row.unloadingCompletedAt&&!row.completionObservedLive)row.unloadingCompletedAt="";
      }
    }
    records.sort((x,y)=>cmp(y.day,x.day)||cmp(y.snapshot,x.snapshot)||cmp(y.route,x.route));
    const rows=records.map(x=>x.row);
    const data={rows,total:rows.length,complete:true,historyCompleteness:"SNAPSHOT_KEYSET_V1",
      branch:hub,start,end,source:"TURSO_DAILY_HISTORY",historyMode:"POINT_IN_TIME",asOf:cutoff,
      upstreamMsCalls:0,historyWrites:0};
    if(bytes(JSON.stringify(data))>LIMITS.outputBytes)throw err("HISTORY_SNAPSHOT_RESULT_LIMIT",413);
    return data; // transport releases snapshot before this can leave the request
  });
}
