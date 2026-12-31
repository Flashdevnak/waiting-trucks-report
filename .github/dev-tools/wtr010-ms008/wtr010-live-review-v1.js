// MS007 bounded exact observation projection, not a live eligibility issuer.
// No network, persistent storage, raw response export, proof-state enum inference.
import {wtr010ReviewCapture} from "./wtr010-proof-gate-v1.js";
const present=(o,k)=>Object.prototype.hasOwnProperty.call(o??{},k);
const val=(r,k,i=0)=>Array.isArray(r?.[k])&&present(r[k][i],"value")?r[k][i].value:undefined;
const safeText=(v,max=500)=>typeof v==="string"&&v.length<=max?v:undefined;
const date=v=>typeof v==="string"&&Number.isFinite(Date.parse(v))?v:undefined;
const blank=v=>v===null||typeof v==="string"&&["","-"].includes(v.trim());
function rawTime(v,msDate) {
  if(v===undefined)return undefined;
  if(blank(v))return "";
  try{return date(msDate(v))}catch{return undefined}
}
function labelled(v,label,msDate) {
  if(v===undefined)return undefined;
  if(blank(v))return "";
  if(typeof v!=="string"||!v.trim().startsWith(label+":"))return undefined;
  return rawTime(v.trim().slice(label.length+1).trim(),msDate);
}
function routeTime(raw,k,parsed) {
  if(!present(raw,k))return undefined;
  if(blank(raw[k]))return "";
  return date(parsed);
}
const enumValue=v=>typeof v==="number"&&Number.isInteger(v)?v:typeof v==="string"&&/^[0-9]$/.test(v)?Number(v):undefined;
export function wtr010ProjectRoute(raw,mapRow) {
  const m=mapRow(raw);
  const prev=mapRow({...raw,estimate_start_time:raw.previous_estimate_start_time,actual_start_time:raw.previous_actual_start_time});
  return {id:typeof m.id==="number"?m.id:safeText(m.id,220),proofId:raw.proof_id===null?"":safeText(raw.proof_id,220),
    attendanceType:safeText(m.attendanceType),routeName:safeText(m.routeName),
    estimatedArrivalAt:routeTime(raw,"estimate_end_time",m.estimatedArrivalAt),
    actualArrivalAt:routeTime(raw,"actual_end_time",m.actualArrivalAt),
    actualDepartureAt:routeTime(raw,"actual_start_time",m.actualDepartureAt),
    previousPlannedAt:routeTime(raw,"previous_estimate_start_time",prev.estimatedDepartureAt),
    previousActualAt:routeTime(raw,"previous_actual_start_time",prev.actualDepartureAt),
    sourceCarState:enumValue(raw.car_state),
    proofState:enumValue(raw.proof_state),
    unloadingState:enumValue(raw.unloading_state),
    vehicleStatus:safeText(m.vehicleStatus)};
}
export function wtr010ProjectBus(raw,{msDate,extractTbr,hub}) {
  const tbr=extractTbr(raw.fleet_sign_info,msDate),first=val(raw,"fleet_sign_info");
  // A parser returning "" is not enough to prove the observed field was blank.
  const explicitBlank=blank(first)||(typeof first==="string"&&/^TBR\s*:\s*-?\s*$/i.test(first));
  return {hub:safeText(hub,30),proofId:safeText(val(raw,"proof_id"),220),attendanceType:safeText(val(raw,"next_store_info",1)),
    routeName:safeText(val(raw,"line_info")),estimatedArrivalAt:labelled(val(raw,"next_store_info",3),"P",msDate),
    kit:rawTime(val(raw,"kit_arrive_time"),msDate),tbr:date(tbr)||(explicitBlank?"":undefined),
    nextActual:labelled(val(raw,"next_store_info",4),"A",msDate),
    leaveType:val(raw,"leave_store_info",1)==="attendanceรถออกจากคลังต้นทาง"?"ORIGIN":val(raw,"leave_store_info",1)==="attendanceรถออกจากจุดดรอป"?"DROP":"",
    leaveHub:safeText(val(raw,"leave_store_info",0),100),nextStore:safeText(val(raw,"next_store_info",0),100),
    leavePlannedAt:labelled(val(raw,"leave_store_info",3),"P",msDate),
    leaveActualAt:labelled(val(raw,"leave_store_info",4),"A",msDate)};
}
const n=(x)=>Number.isSafeInteger(x)&&x>=0?x:null;
const REVIEW_KEYS=["NOT_INBOUND","POSITIVE_ROUTE","NOT_EXPLICIT_PENDING","NO_PROOF","INVALID_PROOF","AMBIGUOUS_ROUTE","PROOF_NOT_IN_BUS","NO_UNIQUE_BUS_OCCURRENCE","BUS_HUB_MISMATCH","POSITIVE_BUS","INVALID_BUS_TIMES","CORRELATED_PENDING_REVIEW"];
export function wtr010ExactReview(route,bus,{routeObservedAt,busObservedAt}) {
  if(!Array.isArray(route)||route.length>2000||!Array.isArray(bus)||bus.length>100)return null;
  const out=wtr010ReviewCapture(route,bus);
  return {version:1,authority:"OBSERVED_PAGE_REVIEW_ONLY",routeRows:route.length,busRows:bus.length,
    routeObservedAt,busObservedAt,counts:Object.fromEntries(REVIEW_KEYS.map(k=>[k,out.counts[k]||0])),
    pendingAvailable:false};
}
export function wtr010PublicReview(review,route,bus,now,fresh) {
  if(review?.version!==1||!route?.accepted||!route.fresh||!bus?.fresh||
    review.routeObservedAt!==route.observedAt||review.busObservedAt!==bus.observedAt||
    !fresh(review.routeObservedAt,now)||!fresh(review.busObservedAt,now))return null;
  const counts=Object.fromEntries(REVIEW_KEYS.map(k=>[k,n(review.counts?.[k])]));
  const nr=n(review.routeRows),nb=n(review.busRows);
  if(nr===null||nb===null||nr>2000||nb>100||Object.values(counts).some(x=>x===null)||Object.values(counts).reduce((a,b)=>a+b,0)!==nr)return null;
  return {version:1,authority:"OBSERVED_PAGE_REVIEW_ONLY",routeRows:nr,busRows:nb,routeObservedAt:review.routeObservedAt,busObservedAt:review.busObservedAt,counts,pendingAvailable:false};
}
// Hard fail-closed boundary: these diagnostics are not publisher acceptance.
// No caller-provided booleans may elevate them to eligibility/authority.
export function wtr010PublicationPreflight(route,bus,review) {
  const reasons=[];
  if(!route?.accepted)reasons.push("ROUTE_NOT_ACCEPTED");
  if(!route?.enumerationComplete)reasons.push("ROUTE_PAGES_INCOMPLETE");
  if(!route?.responsePaginationVerified)reasons.push("ROUTE_RESPONSE_PAGINATION_UNVERIFIED");
  if(!route?.fresh)reasons.push("ROUTE_STALE");
  if(!bus?.fresh)reasons.push("BUS_PAGE_MISSING_OR_STALE");
  if(!bus?.responsePaginationVerified)reasons.push("BUS_RESPONSE_PAGINATION_UNVERIFIED");
  if(!review)reasons.push("EXACT_REVIEW_UNAVAILABLE");
  reasons.push("ATOMIC_CROSS_SOURCE_SCOPE_UNVERIFIED","HUB_OCCURRENCE_BINDING_UNVERIFIED","NEGATIVE_ARRIVAL_AUTHORITY_UNVERIFIED","DURABLE_PUBLISHER_RECEIPT_UNAVAILABLE");
  return {version:1,canPublish:false,authority:"BLOCKED",reasons};
}
