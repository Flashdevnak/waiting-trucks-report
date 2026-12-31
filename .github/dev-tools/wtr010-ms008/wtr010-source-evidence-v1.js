// WTR-010 DEV local candidate: passive observation, not an arrival authority.
// No fetch, DB, timers, auth, or provider configuration in this module.
import {wtr010ReviewCapture,wtr010ProofState,wtr010NormalizeProof} from "./wtr010-proof-gate-v1.js";
import {wtr010ProjectRoute,wtr010ExactReview,wtr010PublicReview,wtr010PublicationPreflight} from "./wtr010-live-review-v1.js";
// Raw Route observations are process-local, never serialized to cache or browser.
const exactRouteObservations=new WeakMap();
export const WTR010_SOURCE_EVIDENCE_VERSION = 1;
export const WTR010_SOURCE_MAX_AGE_MS = 16000;
// A labeled Route-only observation may remain visible for one existing cron interval.
// Exact KIT/TBR confirmation and durable publication keep the 16 second limit.
const ROUTE_REPORT_MAX_AGE_MS=60000;
const reportFresh=(v,now)=>{const t=asTime(v);return Number.isFinite(t)&&t<=now&&now-t<=ROUTE_REPORT_MAX_AGE_MS;};
const PAGE_SIZE=100, MAX_ROUTE_PAGES=20;
const iso=(x)=>Number.isFinite(x)&&Math.abs(x)<=8640000000000000?new Date(x).toISOString():"";
const asTime=(x)=>typeof x==="string"&&x?Date.parse(x):NaN;
const text=(x)=>String(x??"").trim();
const cleanHub=(x)=>text(x).toUpperCase();
const proof=wtr010NormalizeProof;
const attendance=(x)=>{const s=text(x);return s.includes("จุดดร")?"จุดดรอป":s.includes("ปลายทาง")?"ปลายทาง":s.includes("ต้นทาง")?"ต้นทาง":""};
const inbound=(r)=>["ปลายทาง","จุดดรอป"].includes(attendance(r?.attendanceType));
const hasDate=(v)=>Number.isFinite(asTime(v));
const count=(v)=>Number.isSafeInteger(v)&&v>=0?v:null;
function explicitTotal(value) {
  if (typeof value!=="number" && (typeof value!=="string" || !/^\d+$/.test(value))) return null;
  const parsed=Number(value);return count(parsed);
}
export function wtr010FreshObservation(value, now=Date.now()) {
  const at=asTime(value);
  return Number.isFinite(at)&&Number.isFinite(now)&&at<=now&&now-at<=WTR010_SOURCE_MAX_AGE_MS;
}
export function wtr010PageMeta({page,total,rawItems,responsePage,responseSize,observedAt=Date.now()}) {
  return {
    page:Number.isSafeInteger(page)&&page>0?page:null,
    explicitTotal:explicitTotal(total),
    responsePaginationVerified:explicitTotal(responsePage)===page&&explicitTotal(responseSize)===PAGE_SIZE,
    itemCount:Array.isArray(rawItems)?rawItems.length:null,
    observedAt:iso(observedAt),
  };
}
export function wtr010RouteCoverage({pages,rows,start,end,projectRoute}) {
  const list=Array.isArray(pages)?pages:[], data=Array.isArray(rows)?rows:[];
  const total=list[0]?.explicitTotal??null;
  const wanted=total===null?null:Math.max(1,Math.ceil(total/PAGE_SIZE));
  const times=list.map(p=>asTime(p?.observedAt));
  const validTimes=times.length>0&&times.every(Number.isFinite);
  const subsetObserved=validTimes&&list.length<=MAX_ROUTE_PAGES&&data.length<=MAX_ROUTE_PAGES*PAGE_SIZE&&
    list.every((p,i)=>p.page===i+1&&Number.isInteger(p.itemCount)&&p.itemCount>=0&&p.itemCount<=PAGE_SIZE)&&
    list.reduce((sum,p)=>sum+p.itemCount,0)===data.length;
  const uniqueIds=new Set();
  let identitiesComplete=true;
  for(const row of data) {
    const id=text(row?.id);
    if(!id||uniqueIds.has(id)){identitiesComplete=false;break;}
    uniqueIds.add(id);
  }
  const enumerationComplete=Boolean(wanted!==null&&wanted<=MAX_ROUTE_PAGES&&
    list.length===wanted&&data.length===total&&identitiesComplete&&validTimes&&times.every((t,i)=>i===0||t>=times[i-1])&&
    list.every((p,i)=>p.page===i+1&&p.explicitTotal===total&&
      p.itemCount===Math.max(0,Math.min(PAGE_SIZE,total-i*PAGE_SIZE))));
  const coverage={
    responsePaginationVerified:enumerationComplete&&list.every(p=>p.responsePaginationVerified===true),
    // Enumeration is not a proof that planned arrivals are all covered; the
    // provider supplies no atomic multi-page snapshot token or time-field contract.
    enumerationComplete,subsetObserved,
    singlePage:enumerationComplete&&list.length===1,
    atomicSnapshotQualified:false,
    plannedArrivalScopeQualified:false,
    reportedTotal:total,
    pagesRead:list.length,
    pagesExpected:wanted,
    rowCount:data.length,
    identitiesComplete,
    windowStart:iso(start),
    windowEnd:iso(end),
    observedAt:validTimes?iso(Math.min(...times)):"",
    lastPageAt:validTimes?iso(Math.max(...times)):"",
  };
  if(subsetObserved&&typeof projectRoute==="function"){
    try{exactRouteObservations.set(coverage,data.map(raw=>wtr010ProjectRoute(raw,projectRoute)));}catch{}
  }
  return coverage;
}
export function wtr010BusPage({hub,day,lane,meta,observations,exactRows}) {
  // Only callers on live P1 hot/background may create this metadata. An
  // explicit active-only one-page enumeration still does not prove non-arrival.
  if(!["HOT","BACKGROUND"].includes(lane)||!meta||!/^\d{4}-\d{2}-\d{2}$/.test(day)||!cleanHub(hub)) return null;
  const byKey=new Map();
  for(const v of Array.isArray(observations)?observations:[]) {
    const key=typeof v?.key==="string"?v.key:"";
    if(!key||key.length>220)continue;
    if(byKey.has(key))byKey.set(key,"AMBIGUOUS");
    else byKey.set(key,v.tbrObserved===true?"OBSERVED":"MISSING_UNCONFIRMED");
  }
  const singlePage=meta.page===1&&meta.explicitTotal!==null&&meta.explicitTotal<=PAGE_SIZE&&meta.itemCount===meta.explicitTotal;
  return {
    hub:cleanHub(hub), day,lane,filter:"ACTIVE_FLEET_ONLY",
    page:meta.page,reportedTotal:meta.explicitTotal,itemCount:meta.itemCount,
    singlePageEnumerationComplete:singlePage,
    responsePaginationVerified:meta.responsePaginationVerified===true,
    // Bounded internal normalized source fields only. They may transit the
    // existing optional coordinator Map but never the public allowlist.
    exactRows:Array.isArray(exactRows)&&exactRows.length<=PAGE_SIZE?exactRows.map(r=>({
      hub:r.hub,proofId:r.proofId,attendanceType:r.attendanceType,routeName:r.routeName,
      estimatedArrivalAt:r.estimatedArrivalAt,kit:r.kit,tbr:r.tbr,nextActual:r.nextActual,
      leaveType:r.leaveType,leaveHub:r.leaveHub,nextStore:r.nextStore,leavePlannedAt:r.leavePlannedAt,leaveActualAt:r.leaveActualAt
    })):null,
    negativeArrivalQualified:false,
    observedAt:meta.observedAt,
    // Internal only: no raw provider row/plate/name/session is retained.
    observations:[...byKey].slice(0,PAGE_SIZE).map(([key,state])=>({key,state})),
  };
}
function keyFor(row) {
  const p=proof(row?.proofId), a=attendance(row?.attendanceType);
  return p&&a?("P:"+p+"|A:"+a):"";
}
export function wtr010PositiveProgress(row) {
  return Boolean(hasDate(row?.actualArrivalAt)||hasDate(row?.scheduleKitArrivalAt)||hasDate(row?.scheduleTbrArrivalAt)||
    hasDate(row?.actualDepartureAt)||row?.queueCancelledAt||
    [1,2].includes(Number(row?.unloadingState))||
    hasDate(row?.scheduleUnloadingStartedAt)||hasDate(row?.scheduleUnloadingCompletedAt)||
    hasDate(row?.unloadingStartedAt)||hasDate(row?.unloadingStartedObservedAt)||
    hasDate(row?.unloadingCompletedAt));
}
// MS020: a veto is not automatically a completed handoff. Only evidence
// accepted by the existing operational queue/lifecycle may resolve a Route
// candidate that was removed. Schedule KIT/nextActual alone cannot admit it.
function wtr010AcceptedProgress(row) {
  return Boolean(hasDate(row?.actualArrivalAt)||hasDate(row?.scheduleTbrArrivalAt)||
    hasDate(row?.actualDepartureAt)||row?.queueCancelledAt||
    [1,2].includes(Number(row?.unloadingState))||
    hasDate(row?.scheduleUnloadingStartedAt)||hasDate(row?.unloadingStartedAt)||
    hasDate(row?.unloadingStartedObservedAt));
}
function busDiagnostic(bus,hub,rows,now) {
  const page=bus instanceof Map?bus.wtr010ActivePage:null;
  if(!page||page.hub!==hub||bus.sourceStale||bus.sourceFailed||bus.sourceCode||!["HOT","BACKGROUND"].includes(page.lane))return null;
  const fresh=wtr010FreshObservation(page.observedAt,now);
  const counts=new Map(), idCounts=new Map();
  for(const r of rows) {
    if(!inbound(r)||r?.hub&&cleanHub(r.hub)!==hub)continue;
    const k=keyFor(r), id=text(r?.id);
    if(k)counts.set(k,(counts.get(k)||0)+1);
    if(id)idCounts.set(id,(idCounts.get(id)||0)+1);
  }
  const byKey=new Map((Array.isArray(page.observations)?page.observations.slice(0,PAGE_SIZE):[]).filter(o=>o&&typeof o.key==="string").map(o=>[o.key,o.state]));
  let observedMatches=0, missingUnconfirmedMatches=0, ambiguousMatches=0, unmatched=0, excludedNoProof=0, invalidProof=0;
  for(const row of rows) {
    if(!inbound(row)||wtr010PositiveProgress(row)||row?.hub&&cleanHub(row.hub)!==hub)continue;
    const proofState=wtr010ProofState(row.proofId);
    if(proofState==="BLANK"){excludedNoProof++;continue;}
    if(proofState!=="PRESENT"){invalidProof++;ambiguousMatches++;continue;}
    const key=keyFor(row), id=text(row.id);
    if(!key||!id||counts.get(key)!==1||idCounts.get(id)!==1||(bus.ambiguousKeys instanceof Set&&bus.ambiguousKeys.has(key))||byKey.get(key)==="AMBIGUOUS"){
      ambiguousMatches++;continue;
    }
    if(!fresh){unmatched++;continue;}
    const value=byKey.get(key);
    if(value==="OBSERVED")observedMatches++;
    else if(value==="MISSING_UNCONFIRMED")missingUnconfirmedMatches++;
    else unmatched++;
  }
  return {
    day:page.day,lane:page.lane,filter:"ACTIVE_FLEET_ONLY",
    page:count(page.page),reportedTotal:count(page.reportedTotal),itemCount:count(page.itemCount),
    singlePageEnumerationComplete:page.singlePageEnumerationComplete===true,
    responsePaginationVerified:page.responsePaginationVerified===true,
    observedAt:page.observedAt,fresh,negativeArrivalQualified:false,
    observedMatches,missingUnconfirmedMatches,ambiguousMatches,unmatched,excludedNoProof,invalidProof,
  };
}
function reason(route,tbr) {
  if(!route?.accepted)return "ROUTE_NOT_ACCEPTED";
  if(!route.enumerationComplete)return "ROUTE_PAGES_INCOMPLETE";
  if(!route.fresh)return "ROUTE_OBSERVATION_STALE";
  if(!tbr)return "TBR_ACTIVE_PAGE_UNAVAILABLE";
  if(!tbr.fresh)return "TBR_ACTIVE_PAGE_STALE";
  if(tbr.ambiguousMatches>0)return "TBR_OCCURRENCE_AMBIGUOUS";
  if(tbr.missingUnconfirmedMatches>0)return "TBR_MISSING_UNCONFIRMED";
  return "TBR_NEGATIVE_AUTHORITY_UNVERIFIED";
}
// MS010: operational, per-occurrence lower bound from the same existing live
// Route and BusTime observations. Not a total or a durable publisher receipt.
// Only explicit pending Route + active Proof lifecycle + unique exact Bus match
// with three explicitly blank arrival fields qualifies. No missing-page inference.
const rowId=r=>text(r?.id);
const exactEta=r=>asTime(r?.estimatedArrivalAt);
const occurrence=r=>JSON.stringify([rowId(r),proof(r?.proofId),attendance(r?.attendanceType),exactEta(r)]);
// Route's provider row ID is NOT the accepted runtime row ID. syncMs hashes
// HUB + normalized Proof + attendance + ISO ETA. Join only exact natural
// occurrence and exact Route name; enforce each source's own ID uniqueness.
// The resulting envelope is still bound to the accepted persisted row ID.
function routeJoinKey(r){
  const p=proof(r?.proofId),a=attendance(r?.attendanceType),eta=exactEta(r),name=text(r?.routeName);
  return p&&a&&name&&Number.isFinite(eta)?JSON.stringify([p,a,eta,name]):"";
}
function routeJoin(raw,current){
  const byKey=new Map(),sourceKeys=countBy(raw,routeJoinKey),currentKeys=countBy(current,routeJoinKey);
  for(const r of raw){const key=routeJoinKey(r);if(key&&sourceKeys.get(key)===1)byKey.set(key,r);}
  return {find(r){const key=routeJoinKey(r);return key&&currentKeys.get(key)===1?byKey.get(key):undefined;}};
}

function countBy(rows,key) {
  const m=new Map();for(const r of rows){const k=key(r);if(k)m.set(k,(m.get(k)||0)+1);}return m;
}
function buildOperationalPending({hub,result,route,tbr,rawRoute,rawBus,bus,now}) {
  if(!route?.accepted||!route.enumerationComplete||!route.fresh||!tbr?.fresh||
      !Array.isArray(rawRoute)||!Array.isArray(rawBus)||
      !wtr010FreshObservation(result.syncedAt,now)||rawRoute.length>2000||rawBus.length>100)return null;
  const current=result.rows, byId=countBy(current,rowId), byProof=countBy(current.filter(inbound),keyFor);
  const routeId=countBy(rawRoute,rowId), routeProof=countBy(rawRoute.filter(inbound),keyFor);
  const indexed=routeJoin(rawRoute,current);
  const decisions=wtr010ReviewCapture(rawRoute,rawBus).decisions;
  const matched=new Set(rawRoute.filter((r,i)=>decisions[i]==="CORRELATED_PENDING_REVIEW"&&[2,3,7].includes(r.proofState)).map(routeJoinKey));
  const rows=[];
  for(const r of current){
    if(!inbound(r)||wtr010PositiveProgress(r)||r.hub&&cleanHub(r.hub)!==hub)continue;
    const k=occurrence(r),p=keyFor(r),id=rowId(r),src=indexed.find(r);
    if(!id||id.startsWith("TBR:")||!p||!src||!matched.has(routeJoinKey(src))||byId.get(id)!==1||byProof.get(p)!==1||
      routeId.get(rowId(src))!==1||routeProof.get(p)!==1||bus?.ambiguousKeys?.has(p)||
      text(r.routeName)!==text(src.routeName)||r.vehicleStatus!=="ยังมาไม่ถึง"||
      r.unloadingState!==0&&r.unloadingState!=="0")continue;
    rows.push({id,proofId:proof(r.proofId),attendanceType:attendance(r.attendanceType),
      estimatedArrivalAt:iso(exactEta(r)),occurrenceId:k,eligible:true});
  }
  return {version:1,authority:"OBSERVED_MATCHED_OCCURRENCES",hub,snapshotAt:result.syncedAt,
    routeObservedAt:route.observedAt,tbrObservedAt:tbr.observedAt,windowStart:route.windowStart,
    windowEnd:route.windowEnd,scopeComplete:false,rows};
}
function publicOperationalPending(p,hub,result,route,tbr,now) {
  if(p?.version!==1||p.authority!=="OBSERVED_MATCHED_OCCURRENCES"||p.scopeComplete!==false||
    p.hub!==hub||p.snapshotAt!==result.syncedAt||!wtr010FreshObservation(p.snapshotAt,now)||
    p.routeObservedAt!==route?.observedAt||p.tbrObservedAt!==tbr?.observedAt||
    !route?.accepted||!route.fresh||!tbr?.fresh||
    p.windowStart!==route.windowStart||p.windowEnd!==route.windowEnd||
    !Array.isArray(p.rows)||p.rows.length>100)return null;
  const actual=new Map(result.rows.map(r=>[occurrence(r),r]));
  const counts=countBy(result.rows,occurrence), ids=countBy(result.rows,rowId), proofs=countBy(result.rows.filter(inbound),keyFor);
  const seen=new Set(), rows=[];
  for(const v of p.rows) {
    const k=occurrence(v),r=actual.get(k);
    if(v.occurrenceId!==k||seen.has(k)||!r||!inbound(r)||wtr010PositiveProgress(r)||
      v.eligible!==true||!rowId(r)||!keyFor(r)||counts.get(k)!==1||ids.get(rowId(r))!==1||
      proofs.get(keyFor(r))!==1||r.hub&&cleanHub(r.hub)!==hub||
      r.vehicleStatus!=="ยังมาไม่ถึง"||r.unloadingState!==0&&r.unloadingState!=="0")return null;
    seen.add(k);rows.push({id:rowId(r),proofId:proof(r.proofId),attendanceType:attendance(r.attendanceType),
      estimatedArrivalAt:iso(exactEta(r)),occurrenceId:k,eligible:true});
  }
  return {version:1,authority:p.authority,hub,snapshotAt:p.snapshotAt,routeObservedAt:p.routeObservedAt,
    tbrObservedAt:p.tbrObservedAt,windowStart:p.windowStart,windowEnd:p.windowEnd,scopeComplete:false,rows};
}
// MS011: a fresh, explicitly reported Route status is useful even when the
// independent BusTime shared lane is between pages. This is not negative arrival
// authority. Keep confirmed matches distinct and veto all observed positive
// progress (including cached TBR/KIT). Never infer status from an absent time.
const routePending=r=>r?.sourceCarState===3&&r.vehicleStatus==="ยังมาไม่ถึง"&&
  r.unloadingState===0&&r.actualArrivalAt===""&&r.actualDepartureAt===""&&
  [2,3,7].includes(r.proofState)&&Number.isFinite(exactEta(r))&&
  wtr010ProofState(r.proofId)==="PRESENT";
const busOccurrence=r=>JSON.stringify([proof(r?.proofId),attendance(r?.attendanceType),text(r?.routeName),exactEta(r)]);
// Match observations from the existing bounded P1 pages, never an implicit
// absence, proof-only hit, stale source, or negative arrival authority.
function observedBusRows(bus,hub,now){
  if(!(bus instanceof Map)||bus.sourceStale||bus.sourceFailed||bus.sourceCode)return [];
  const pages=Array.isArray(bus.wtr010ObservedPages)?bus.wtr010ObservedPages.slice(-12):[bus.wtr010ActivePage];
  if(!pages.length&&bus.wtr010ActivePage)pages.push(bus.wtr010ActivePage);
  return pages.filter(p=>p&&p.hub===hub&&["HOT","BACKGROUND"].includes(p.lane)&&p.filter==="ACTIVE_FLEET_ONLY"&&
    /^\d{4}-\d{2}-\d{2}$/.test(p.day)&&Number.isSafeInteger(p.page)&&p.page>=1&&
    reportFresh(p.observedAt,now)&&Array.isArray(p.exactRows)&&p.exactRows.length<=100)
    .flatMap(p=>p.exactRows.filter(r=>r.hub===hub).map(r=>({...r,observedAt:p.observedAt})));
}
const explicitEmpty=v=>v===""||v===null;
function busWitness(row,busRows){
  const same=busRows.filter(b=>busOccurrence(b)===busOccurrence(row));
  if(same.length!==1||![same[0].kit,same[0].tbr,same[0].nextActual].every(explicitEmpty))return null;
  return same[0];
}
// MS024: Route and BusTime are independent observations of the same
// prior-stop departure. Use each source's own observation clock, preserve
// the Route witness independently, and never use response order as event time.
const validDeparture=(v,observedAt)=>hasDate(v)&&asTime(v)<=asTime(observedAt)?iso(asTime(v)):"";
const planMatches=(a,b)=>hasDate(a)&&hasDate(b)&&Math.abs(asTime(a)-asTime(b))<1000;
function departureSelection(routeActualAt,busActualAt) {
  return routeActualAt&&busActualAt?(asTime(busActualAt)<asTime(routeActualAt)?busActualAt:routeActualAt):routeActualAt||busActualAt||"";
}
function previousDeparture(src,row,route,b,now){
  const planned=asTime(src.previousPlannedAt),eta=exactEta(row);
  if(!Number.isFinite(planned)||planned>eta||!reportFresh(route.observedAt,now))return null;
  const key=occurrence(row),plannedAt=iso(planned),routeActualAt=validDeparture(src.previousActualAt,route.observedAt);
  // Route exposes previous-stop times, not a previous-store ID. The existing
  // unique exact inbound occurrence (Proof + route + attendance + ETA) plus
  // identical full planned leave time and a distinct named Bus leave/next
  // stop are the observed matching contract. No proof-only or time-only join.
  const leave=cleanHub(b?.leaveHub),next=cleanHub(b?.nextStore);
  const sameStop=b&&busOccurrence(b)===busOccurrence(row)&&reportFresh(b.observedAt,now)&&
    planMatches(b.leavePlannedAt,plannedAt)&&leave&&next&&leave!==next&&
    ["ORIGIN","DROP"].includes(b.leaveType);
  const busActualAt=sameStop?validDeparture(b.leaveActualAt,b.observedAt):"";
  // A missing actual is not a timestamp; an invalid/future Bus actual cannot
  // establish departure or overwrite a valid Route witness.
  const busDeparture=sameStop&&(busActualAt||explicitEmpty(b.leaveActualAt))?
    {occurrenceId:key,plannedAt:iso(asTime(b.leavePlannedAt)),actualAt:busActualAt,observedAt:b.observedAt,stopType:b.leaveType}:null;
  return {occurrenceId:key,plannedAt,routeActualAt,busDeparture,
    actualAt:departureSelection(routeActualAt,busDeparture?.actualAt),observedAt:route.observedAt,
    stopType:busDeparture?.stopType||"PREVIOUS",source:"ROUTE_PREVIOUS_STOP",etaBaseAt:iso(eta)};
}
function publicPrevious(v,row,route,now,correlation){
  if(v?.source!=="ROUTE_PREVIOUS_STOP"||v.occurrenceId!==occurrence(row)||v.observedAt!==route?.observedAt||
    !reportFresh(v.observedAt,now)||!hasDate(v.plannedAt)||asTime(v.plannedAt)>exactEta(row)||
    v.etaBaseAt!==iso(exactEta(row))||!["PREVIOUS","ORIGIN","DROP"].includes(v.stopType))return null;
  // Old serialized envelopes contain Route actualAt only. New envelopes
  // retain it separately so a later Bus page cannot relabel its own actual
  // as a Route observation on optional merge.
  const legacy=!Object.hasOwn(v,"routeActualAt")&&!Object.hasOwn(v,"busDeparture");
  const routeActualAt=validDeparture(legacy?v.actualAt:v.routeActualAt,v.observedAt);
  if((legacy?v.actualAt:v.routeActualAt)!==""&&!routeActualAt)return null;
  const b=v.busDeparture;
  const busDeparture=b&&correlation&&b.occurrenceId===v.occurrenceId&&
    b.observedAt===correlation.observedAt&&reportFresh(b.observedAt,now)&&planMatches(b.plannedAt,v.plannedAt)&&
    ["ORIGIN","DROP"].includes(b.stopType)&&(b.actualAt===""||validDeparture(b.actualAt,b.observedAt))?
    {occurrenceId:b.occurrenceId,plannedAt:b.plannedAt,actualAt:validDeparture(b.actualAt,b.observedAt),observedAt:b.observedAt,stopType:b.stopType}:null;
  return {occurrenceId:v.occurrenceId,plannedAt:v.plannedAt,routeActualAt,busDeparture,
    actualAt:departureSelection(routeActualAt,busDeparture?.actualAt),observedAt:v.observedAt,
    stopType:busDeparture?.stopType||(legacy&&correlation?v.stopType:"PREVIOUS"),source:v.source,etaBaseAt:v.etaBaseAt};
}
function publicCorrelation(v,row,now){
  return v?.occurrenceId===occurrence(row)&&v.source==="EXACT_P1_BUS_OCCURRENCE"&&reportFresh(v.observedAt,now)?
    {occurrenceId:v.occurrenceId,source:v.source,observedAt:v.observedAt}:null;
}
function buildRouteReportedPending({hub,result,route,rawRoute,rawBus,bus,operationalPending,now,review}) {
  const reject=reason=>{review.reason=reason;return null;};
  if(!route?.accepted)return reject("ROUTE_NOT_ACCEPTED");
  if(!route.subsetObserved||!Array.isArray(rawRoute)||rawRoute.length>2000)return reject("ROUTE_OBSERVATION_MISSING");
  if(!route.reportFresh||!reportFresh(result.syncedAt,now))return reject("ROUTE_OBSERVATION_STALE");
  review.observed=rawRoute.length;
  review.active=rawRoute.filter(r=>inbound(r)&&routePending(r)).length;
  const current=result.rows,ids=countBy(current,rowId),proofs=countBy(current.filter(inbound),keyFor),
    sourceIds=countBy(rawRoute,rowId),sourceProofs=countBy(rawRoute.filter(inbound),keyFor);
  const byOccurrence=routeJoin(rawRoute,current);
  // Positive Bus evidence vetoes the same exact occurrence even if its page
  // isn't fresh enough for the stricter matched view.
  const busRows=observedBusRows(bus,hub,now);
  const observedPositive=new Set([...(Array.isArray(rawBus)?rawBus:[]),...busRows].filter(b=>
    b.hub===hub&&[b.kit,b.tbr,b.nextActual].some(hasDate)).map(busOccurrence));
  const matched=new Set((operationalPending?.rows||[]).map(occurrence));
  const acceptedNatural=new Set(current.filter(r=>inbound(r)&&(!r.hub||cleanHub(r.hub)===hub)&&!rowId(r).startsWith("TBR:")&&byOccurrence.find(r)).map(routeJoinKey));
  const sourceUnmapped=rawRoute.filter(r=>inbound(r)&&routePending(r)&&sourceIds.get(rowId(r))===1&&
    sourceProofs.get(keyFor(r))===1&&!acceptedNatural.has(routeJoinKey(r))).length;
  review.unmapped=sourceUnmapped;
  // An active-looking Route row with malformed/ambiguous identity is unknown,
  // not a real zero. Explicitly blank Proof and known terminal/inactive Proof
  // states stay outside the pending population.
  const uncertainRaw=rawRoute.filter(r=>inbound(r)&&r.sourceCarState===3&&r.vehicleStatus==="ยังมาไม่ถึง"&&
    ![1,4,5,6].includes(r.proofState)&&wtr010ProofState(r.proofId)!=="BLANK"&&
    ![1,2].includes(r.unloadingState)&&!hasDate(r.actualArrivalAt)&&!hasDate(r.actualDepartureAt)&&!routePending(r)).length;
  const rows=[],shownNatural=new Set(),positiveNatural=new Set();
  for(const r of current){
    if(!inbound(r)||r.hub&&cleanHub(r.hub)!==hub)continue;
    const k=occurrence(r),key=keyFor(r),id=rowId(r),src=byOccurrence.find(r);
    if(!id||id.startsWith("TBR:")||!key||!src||!routePending(src)||
      ids.get(id)!==1||proofs.get(key)!==1||sourceIds.get(rowId(src))!==1||sourceProofs.get(key)!==1||
      text(r.routeName)!==text(src.routeName))continue;
    // Existing accepted progress is positive evidence, independent of a
    // current empty Bus field. Do not convert other identity failures to zero.
    const cached=bus instanceof Map?bus.get(key):null,natural=routeJoinKey(src);
    if(wtr010PositiveProgress(r)||observedPositive.has(busOccurrence(src))||
      (cached&&wtr010PositiveProgress(cached))){
      // An observed positive but not-yet-admitted trip stays outside pending,
      // and outside the resolved set. Never silently report a scoped zero.
      if(wtr010AcceptedProgress(r))positiveNatural.add(natural);
      else review.handoffUnresolved++;
      continue;
    }
    if(r.vehicleStatus!=="ยังมาไม่ถึง"||r.unloadingState!==0&&r.unloadingState!=="0"||
      bus?.ambiguousKeys?.has(key))continue;
    shownNatural.add(natural);
    rows.push({id,proofId:proof(r.proofId),attendanceType:attendance(r.attendanceType),
      estimatedArrivalAt:iso(exactEta(r)),occurrenceId:k,eligible:true,
      matchedAt:matched.has(k)?operationalPending.tbrObservedAt:"",
      correlation:((b)=>b?{occurrenceId:k,source:"EXACT_P1_BUS_OCCURRENCE",observedAt:b.observedAt}:null)(busWitness(src,busRows)),
      previousDeparture:previousDeparture(src,r,route,busWitness(src,busRows),now)});
  }
  // A source candidate that did not survive the accepted-response join must
  // never be presented as a confirmed empty list. Preserve positive results
  // as an explicitly incomplete Route-reported subset.
  review.shown=rows.length;
  review.unresolved=uncertainRaw+rawRoute.filter(r=>inbound(r)&&routePending(r)&&
    (!shownNatural.has(routeJoinKey(r))&&!positiveNatural.has(routeJoinKey(r)))).length;
  if(!rows.length&&review.unresolved>0)return reject("ROUTE_JOIN_INCOMPLETE");
  if(!rows.length&&!route.enumerationComplete)return reject("ROUTE_PAGES_INCOMPLETE");
  review.reason="ROUTE_REPORT_AVAILABLE";
  return {version:1,authority:"ROUTE_REPORTED_PENDING_ONLY",hub,snapshotAt:result.syncedAt,
    routeObservedAt:route.observedAt,windowStart:route.windowStart,windowEnd:route.windowEnd,
    scopeComplete:false,rows};
}
function publicRouteReportedPending(p,hub,result,route,tbr,matched,now){
  if(p?.version!==1||p.authority!=="ROUTE_REPORTED_PENDING_ONLY"||p.scopeComplete!==false||
    p.hub!==hub||p.snapshotAt!==result.syncedAt||!reportFresh(p.snapshotAt,now)||
    p.routeObservedAt!==route?.observedAt||!route?.accepted||!route.subsetObserved||!route.reportFresh||
    p.windowStart!==route.windowStart||p.windowEnd!==route.windowEnd||
    !Array.isArray(p.rows)||p.rows.length>2000||(!p.rows.length&&!route.enumerationComplete)||
    !reportFresh(route.observedAt,now)||!reportFresh(route.lastPageAt,now))return null;
  const actual=new Map(result.rows.map(r=>[occurrence(r),r])),counts=countBy(result.rows,occurrence),
    ids=countBy(result.rows,rowId),proofs=countBy(result.rows.filter(inbound),keyFor);
  const verified=new Set((matched?.rows||[]).map(occurrence)),seen=new Set(),rows=[];
  for(const v of p.rows){
    const k=occurrence(v),r=actual.get(k);
    if(v.occurrenceId!==k||seen.has(k)||!r||!inbound(r)||
      v.eligible!==true||!rowId(r)||!keyFor(r)||counts.get(k)!==1||ids.get(rowId(r))!==1||
      proofs.get(keyFor(r))!==1||r.hub&&cleanHub(r.hub)!==hub||
      (!wtr010PositiveProgress(r)&&(r.vehicleStatus!=="ยังมาไม่ถึง"||r.unloadingState!==0&&r.unloadingState!=="0")))return null;
    seen.add(k);
    if(wtr010PositiveProgress(r))continue;
    const correlation=publicCorrelation(v.correlation,r,now);
    rows.push({id:rowId(r),proofId:proof(r.proofId),attendanceType:attendance(r.attendanceType),
      estimatedArrivalAt:iso(exactEta(r)),occurrenceId:k,eligible:true,
      matchedAt:verified.has(k)&&v.matchedAt===tbr?.observedAt&&wtr010FreshObservation(v.matchedAt,now)?v.matchedAt:"",
      correlation,previousDeparture:publicPrevious(v.previousDeparture,r,route,now,correlation)});
  }
  if(p.rows.length&&!rows.length)return null;
  return {version:1,authority:p.authority,hub,snapshotAt:p.snapshotAt,routeObservedAt:p.routeObservedAt,
    windowStart:p.windowStart,windowEnd:p.windowEnd,scopeComplete:false,rows};
}
export function wtr010BuildSourceEvidence(input) {
  // A diagnostic-sidecar failure must not disrupt the existing business refresh.
  try { return buildSourceEvidence(input); } catch { return null; }
}
function buildSourceEvidence({hub,result,routeCoverage,routeAccepted,bus,now=Date.now()}) {
  const branch=cleanHub(hub);
  if(!branch||result?.status!=="synced"||result.error||!hasDate(result.syncedAt)||!Array.isArray(result.rows))return null;
  const route=routeCoverage?{
    accepted:routeAccepted===true,
    enumerationComplete:routeCoverage.enumerationComplete===true,subsetObserved:routeCoverage.subsetObserved===true,
    responsePaginationVerified:routeCoverage.responsePaginationVerified===true,
    singlePage:routeCoverage.singlePage===true,
    atomicSnapshotQualified:false,plannedArrivalScopeQualified:false,
    reportedTotal:count(routeCoverage.reportedTotal),pagesRead:count(routeCoverage.pagesRead),pagesExpected:count(routeCoverage.pagesExpected),
    rowCount:count(routeCoverage.rowCount),identitiesComplete:routeCoverage.identitiesComplete===true,
    windowStart:routeCoverage.windowStart||"",windowEnd:routeCoverage.windowEnd||"",
    observedAt:routeCoverage.observedAt||"",lastPageAt:routeCoverage.lastPageAt||"",
    fresh:wtr010FreshObservation(routeCoverage.observedAt,now)&&wtr010FreshObservation(routeCoverage.lastPageAt,now),
    reportFresh:reportFresh(routeCoverage.observedAt,now)&&reportFresh(routeCoverage.lastPageAt,now)
  }:null;
  const rawRoute=routeCoverage&&exactRouteObservations.get(routeCoverage);
  if(route&&rawRoute)exactRouteObservations.set(route,rawRoute);
  const tbr=busDiagnostic(bus,branch,result.rows,now);
  const rawBus=bus instanceof Map?bus.wtr010ActivePage?.exactRows:null;
  const reviewed=route?.accepted&&route.fresh&&tbr?.fresh&&rawRoute&&Array.isArray(rawBus)?
    wtr010ExactReview(rawRoute,rawBus,{routeObservedAt:route.observedAt,busObservedAt:tbr.observedAt}):null;
  let operationalPending=buildOperationalPending({hub:branch,result,route,tbr,rawRoute,rawBus,bus,now});
  const routeReview={reason:"ROUTE_OBSERVATION_MISSING",observed:0,active:0,unmapped:0,unresolved:0,handoffUnresolved:0,shown:0};
  const routeReportedPending=buildRouteReportedPending({hub:branch,result,route,rawRoute,rawBus,bus,operationalPending,now,review:routeReview});
  // A later blank page is not a negative arrival authority. It must not bypass
  // the Route-reported handoff veto via the legacy matched fallback view.
  if(routeReview.handoffUnresolved>0&&operationalPending){
    if(!routeReportedPending)operationalPending=null;
    else {
      const retained=new Set(routeReportedPending.rows.map(occurrence));
      operationalPending.rows=operationalPending.rows.filter(r=>retained.has(occurrence(r)));
    }
  }
  const gate={version:1,excludedNoProof:0,invalidProof:0,nonemptyProof:0};
  for(const row of result.rows){
    if(!inbound(row)||wtr010PositiveProgress(row)||row?.hub&&cleanHub(row.hub)!==branch)continue;
    const state=wtr010ProofState(row.proofId);
    gate[state==="BLANK"?"excludedNoProof":state==="PRESENT"?"nonemptyProof":"invalidProof"]++;
  }
  return {
    version:WTR010_SOURCE_EVIDENCE_VERSION,hub:branch,snapshotAt:result.syncedAt,
    route,tbr,proofGate:gate,exactReview:reviewed,operationalPending,routeReportedPending,routeReview,publicationGate:wtr010PublicationPreflight(route,tbr,reviewed),
    reasonCode:reason(route,tbr),
    pendingAvailable:false, negativeArrivalAuthority:"UNVERIFIED", originLinkage:"UNVERIFIED",
  };
}
export function wtr010MergeSourceEvidence(hub,input,output,bus,now=Date.now()) {
  const prev=input?.wtr010SourceEvidence;
  const exact=prev?.version===1&&prev.hub===cleanHub(hub)&&prev.snapshotAt===output?.syncedAt;
  const next=wtr010BuildSourceEvidence({hub,result:output,
    routeCoverage:exact?prev.route:null,routeAccepted:exact&&prev.route?.accepted===true,bus,now});
  // MS020: an empty/withheld handoff envelope has no permission to create
  // candidates on an optional-only refresh of the same Route snapshot.
  if(exact&&next&&prev.routeReview?.handoffUnresolved>0&&!prev.routeReportedPending){
    next.routeReportedPending=null;
    next.operationalPending=null;
    next.routeReview={...prev.routeReview,reason:"ROUTE_JOIN_INCOMPLETE",shown:0};
    return next;
  }
  // Neither a rotating Bus page nor a transient empty enrichment can revive
  // an occurrence withheld in the same accepted Route snapshot. A new Route
  // observation is required for any new candidate. Missing positive history
  // becomes unresolved, not a fabricated zero.
  if(exact&&next?.routeReportedPending&&prev.routeReportedPending){
    const previousKeys=new Set(prev.routeReportedPending.rows.map(occurrence));
    const kept=next.routeReportedPending.rows.filter(r=>previousKeys.has(occurrence(r)));
    const withheld=next.routeReportedPending.rows.length-kept.length;
    next.routeReview.unresolved=Math.max(next.routeReview.unresolved,prev.routeReview?.unresolved||0)+withheld;
    // Same snapshot cannot promote an earlier unknown handoff to complete by
    // forgetting it. New accepted Route observation can resolve the scope.
    next.routeReview.handoffUnresolved=Math.max(next.routeReview.handoffUnresolved||0,prev.routeReview?.handoffUnresolved||0);
    next.routeReview.shown=kept.length;
    if(!kept.length&&next.routeReview.unresolved>0){
      next.routeReview.reason="ROUTE_JOIN_INCOMPLETE";next.routeReportedPending=null;
    }else next.routeReportedPending.rows=kept;
  }
  // A coordinator serialization boundary may discard the process-local
  // WeakMap, but does not invalidate an already accepted bounded witness.
  // Preserve only the prior positively identified source subset, never
  // create new candidates without a new complete Route observation.
  if(exact&&next&&!next.routeReportedPending&&!exactRouteObservations.has(prev.route)){
    const previous=publicRouteReportedPending(prev.routeReportedPending,cleanHub(hub),input,prev.route,null,null,now);
    if(previous&&next.route?.accepted&&next.route.subsetObserved&&next.route.reportFresh){
      const oldRows=new Map(input.rows.map(r=>[occurrence(r),r]));
      const newRows=new Map(output.rows.map(r=>[occurrence(r),r]));
      const counts=countBy(output.rows,occurrence),ids=countBy(output.rows,rowId),proofs=countBy(output.rows.filter(inbound),keyFor);
      const rawBus=bus instanceof Map?bus.wtr010ActivePage?.exactRows:null;
      const busRows=observedBusRows(bus,cleanHub(hub),now);
      const positive=new Set([...(Array.isArray(rawBus)?rawBus:[]),...busRows].filter(b=>b.hub===cleanHub(hub)&&[b.kit,b.tbr,b.nextActual].some(hasDate)).map(busOccurrence));
      const retained=[];
      let complete=true,unresolved=prev.routeReview?.unresolved??1,handoffUnresolved=prev.routeReview?.handoffUnresolved||0;
      for(const item of previous.rows){
        const k=occurrence(item),old=oldRows.get(k),row=newRows.get(k),key=keyFor(row);
        if(!old||!row||counts.get(k)!==1||ids.get(rowId(row))!==1||proofs.get(key)!==1||
            routeJoinKey(old)!==routeJoinKey(row)||row.hub&&cleanHub(row.hub)!==cleanHub(hub)){complete=false;break;}
        if(wtr010PositiveProgress(row)||positive.has(busOccurrence(row))||
            (bus instanceof Map&&wtr010PositiveProgress(bus.get(key)))){
          if(!wtr010AcceptedProgress(row)){unresolved++;handoffUnresolved++;}
          continue;
        }
        if(row.vehicleStatus!=="ยังมาไม่ถึง"||row.unloadingState!==0&&row.unloadingState!=="0"||
            bus?.ambiguousKeys?.has(key)){unresolved++;continue;}
        const b=busWitness(row,busRows);
        // Re-correlate only the accepted exact occurrence, never a new candidate.
        // Preserve Route previous-stop witness from the same accepted snapshot;
        // Keep Route's actual independent of the selected earliest Bus time.
        // Re-evaluate only using an exact current bounded Bus witness.
        const prior=item.previousDeparture;
        const dep=prior?previousDeparture({previousPlannedAt:prior.plannedAt,previousActualAt:prior.routeActualAt},row,next.route,b,now):null;
        retained.push({...item,matchedAt:"",
          correlation:b?{occurrenceId:k,source:"EXACT_P1_BUS_OCCURRENCE",observedAt:b.observedAt}:null,
          previousDeparture:dep});
      }
      if(complete&&(retained.length||next.route.enumerationComplete&&unresolved===0)){
        next.routeReportedPending={...previous,rows:retained};
        next.routeReview={...prev.routeReview,reason:"ROUTE_REPORT_AVAILABLE",shown:retained.length,unresolved,handoffUnresolved};
      }else if(complete&&unresolved>0){
        next.routeReview={...prev.routeReview,reason:"ROUTE_JOIN_INCOMPLETE",shown:0,unresolved,handoffUnresolved};
      }
    }
  }
  // The fallback partial view must not re-admit any prior withheld handoff.
  // Same Route snapshot may only retain candidates already accepted by it.
  if(exact&&next&&prev.routeReview?.handoffUnresolved>0&&next.operationalPending){
    const keys=new Set((prev.routeReportedPending?.rows||[]).map(occurrence));
    next.operationalPending.rows=next.operationalPending.rows.filter(r=>keys.has(occurrence(r)));
  }
  return next;
}
export function wtr010PublicSourceEvidence(hub,result,now=Date.now()) {
  try {
    const e=result?.wtr010SourceEvidence;
    if(result?.status!=="synced"||result.error||!Array.isArray(result.rows)||
      e?.version!==1||e.hub!==cleanHub(hub)||e.snapshotAt!==result.syncedAt||!hasDate(e.snapshotAt))return null;
    // Explicit public allowlist. Never pass raw/internal observation keys or
    // arbitrary data from a remembered/internal coordinator response.
    const r=e.route, b=e.tbr;
    const route=r?{
      accepted:r.accepted===true,enumerationComplete:r.enumerationComplete===true,subsetObserved:r.subsetObserved===true,
      responsePaginationVerified:r.responsePaginationVerified===true,
      singlePage:r.singlePage===true,atomicSnapshotQualified:false,plannedArrivalScopeQualified:false,
      reportedTotal:count(r.reportedTotal),pagesRead:count(r.pagesRead),pagesExpected:count(r.pagesExpected),
      rowCount:count(r.rowCount),identitiesComplete:r.identitiesComplete===true,
      windowStart:iso(asTime(r.windowStart)),windowEnd:iso(asTime(r.windowEnd)),
      observedAt:iso(asTime(r.observedAt)),lastPageAt:iso(asTime(r.lastPageAt)),
      fresh:wtr010FreshObservation(r.observedAt,now)&&wtr010FreshObservation(r.lastPageAt,now),
      reportFresh:reportFresh(r.observedAt,now)&&reportFresh(r.lastPageAt,now),
    }:null;
    const tbr=b&&["HOT","BACKGROUND"].includes(b.lane)&&/^\d{4}-\d{2}-\d{2}$/.test(b.day)?{
      day:b.day,lane:b.lane,filter:"ACTIVE_FLEET_ONLY",page:count(b.page),
      reportedTotal:count(b.reportedTotal),itemCount:count(b.itemCount),
      singlePageEnumerationComplete:b.singlePageEnumerationComplete===true,
      responsePaginationVerified:b.responsePaginationVerified===true,
      observedAt:iso(asTime(b.observedAt)),fresh:wtr010FreshObservation(b.observedAt,now),
      negativeArrivalQualified:false,
      observedMatches:count(b.observedMatches),missingUnconfirmedMatches:count(b.missingUnconfirmedMatches),
      ambiguousMatches:count(b.ambiguousMatches),unmatched:count(b.unmatched),
      excludedNoProof:count(b.excludedNoProof),invalidProof:count(b.invalidProof),
    }:null;
    const g=e.proofGate;
    const proofGate=g?.version===1?{version:1,excludedNoProof:count(g.excludedNoProof),
      invalidProof:count(g.invalidProof),nonemptyProof:count(g.nonemptyProof)}:null;
    const exactReview=wtr010PublicReview(e.exactReview,route,tbr,now,wtr010FreshObservation);
    const operationalPending=publicOperationalPending(e.operationalPending,cleanHub(hub),result,route,tbr,now);
    const routeReportedPending=publicRouteReportedPending(e.routeReportedPending,cleanHub(hub),result,route,tbr,operationalPending,now);
    // A newer accepted-row overlay can veto an originally projected candidate.
    // Re-check that this veto actually has the admission/lifecycle evidence.
    const actualRows=new Map(result.rows.map(row=>[occurrence(row),row]));
    const projectionHandoffs=(e.routeReportedPending?.rows||[]).filter(item=>{
      const row=actualRows.get(occurrence(item));
      return row&&wtr010PositiveProgress(row)&&!wtr010AcceptedProgress(row);
    }).length;
    return {version:1,hub:cleanHub(hub),snapshotAt:result.syncedAt,route,tbr,proofGate,exactReview,
      operationalPending,routeReportedPending,
      routeReview:e.routeReview&&["ROUTE_NOT_ACCEPTED","ROUTE_OBSERVATION_MISSING","ROUTE_OBSERVATION_STALE","ROUTE_JOIN_INCOMPLETE","ROUTE_PAGES_INCOMPLETE","ROUTE_REPORT_AVAILABLE"].includes(e.routeReview.reason)?{
        reason:e.routeReview.reason,observed:count(e.routeReview.observed),active:count(e.routeReview.active),unmapped:count(e.routeReview.unmapped),unresolved:count(e.routeReview.unresolved)===null?null:e.routeReview.unresolved+projectionHandoffs,
        handoffUnresolved:(count(e.routeReview.handoffUnresolved)??0)+projectionHandoffs,shown:count(e.routeReview.shown),
        publicRows:routeReportedPending?routeReportedPending.rows.length:null,
        publicState:routeReportedPending?"PUBLISHED_SUBSET":e.routeReportedPending?"PROJECTION_REJECTED":"NO_PRODUCER_ENVELOPE"}:null,
      publicationGate:wtr010PublicationPreflight(route,tbr,exactReview),
      reasonCode:reason(route,tbr),pendingAvailable:false,
      negativeArrivalAuthority:"UNVERIFIED",originLinkage:"UNVERIFIED"};
  } catch { return null; }
}
