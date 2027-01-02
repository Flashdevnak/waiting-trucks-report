// Review-only contracts. No provider, storage, fetch, UI or production writes.
// Trusted normalized adapters MUST be independently qualified before use.
// "02 NE1" is a destination label, never a proof of receipt.
import {projectPnoEvidence,pnoProviderTime,PNO_SCAN_CLASSES} from "../../worker/src/pno-inbound-scan-evidence.js";

const keys=["hub","proofId","day","lineId","sourceStoreId","targetStoreId","pno"];
const exact=(v)=>typeof v==="string"&&v.length>0&&v===v.trim();
const zoned=(s)=>{
  if(typeof s!=="string"||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3})?(?:Z|[+-]\d\d:\d\d)$/.test(s))return NaN;
  const d=Date.parse(s);if(!Number.isFinite(d))return NaN;
  const local=s.slice(0,19).replace("T"," ");
  if(pnoProviderTime(local)!==local)return NaN;
  return d;
};
const dateOK=(s)=>typeof s==="string"&&pnoProviderTime(s+" 00:00:00")===s+" 00:00:00";
export function validOccurrence(x){
  return !!x&&keys.every(k=>exact(x[k]))&&dateOK(x.day)&&x.sourceStoreId!==x.targetStoreId;
}
const same=(a,b)=>validOccurrence(a)&&validOccurrence(b)&&keys.every(k=>a[k]===b[k]);
const occKey=(o)=>JSON.stringify(keys.map(k=>o[k]));
const known=(event,observed,asOf,arrival)=>Number.isFinite(event)&&Number.isFinite(observed)&&
  Number.isFinite(asOf)&&Number.isFinite(arrival)&&arrival<=event&&event<=observed&&observed<=asOf;
const providerMs=(t)=>pnoProviderTime(t)?Date.parse(pnoProviderTime(t).replace(" ","T")+"+07:00"):NaN;

export function classifyReceipt(row,asOf){
  const invalid={rawStatus:null,operationalStatus:"UNKNOWN",scanClass:PNO_SCAN_CLASSES.INSUFFICIENT,reason:"INVALID_ROW"};
  if(!validOccurrence(row?.occurrence)||!["PENDING","RECEIVED"].includes(row.rawStatus)||
    !Number.isFinite(zoned(asOf)))return invalid;
  const o=row.occurrence, cutoff=zoned(asOf), arrival=providerMs(row.arrivalAt), rawStatus=row.rawStatus;
  // Keep actual MS013+ PNO classification independent. A bag receipt is
  // never written as an individual ARRIVAL_WAREHOUSE_SCAN.
  const s=same(row.scanRecord?.occurrence,o)?projectPnoEvidence(row.scanRecord,{asOf}):
    {classification:PNO_SCAN_CLASSES.INSUFFICIENT,reason:"OCCURRENCE_UNVERIFIED"};
  const record=row.scanRecord;
  const scanConfirmed=s.classification===PNO_SCAN_CLASSES.CONFIRMED&&
    known(providerMs(s.scanInEventAt),zoned(s.scanInObservedAt),cutoff,arrival)&&
    record?.scanInStoreId===o.targetStoreId;
  const scanClass=s.classification===PNO_SCAN_CLASSES.CONFIRMED&&!scanConfirmed?PNO_SCAN_CLASSES.INSUFFICIENT:s.classification;
  // This is an input contract, NOT a claim that MS has these fields.
  // A trusted adapter must supply exact parcel membership + receiving event.
  const bagOk=e=>same(e?.occurrence,o)&&e.kind==="VERIFIED_BAG_HANDLING"&&
    exact(row.bagId)&&e.bagId===row.bagId&&e.memberPno===o.pno&&
    exact(e.originHub)&&e.originHub!==o.hub&&e.originStoreId===o.sourceStoreId&&
    e.destinationHub===o.hub&&e.receivingStoreId===o.targetStoreId&&
    e.membershipVerified===true&&e.receiptVerified===true&&
    known(providerMs(e.eventAt),zoned(e.observedAt),cutoff,arrival);
  const bagReceipt=Array.isArray(row.bagEvidence)&&row.bagEvidence.some(bagOk);
  if(rawStatus==="RECEIVED")return {rawStatus,operationalStatus:"RAW_RECEIVED",scanClass,reason:"SOURCE_RECEIVED"};
  if(scanConfirmed)return {rawStatus,operationalStatus:"SCAN_CONFIRMED",scanClass,reason:"VERIFIED_EXACT_SCAN"};
  if(bagReceipt)return {rawStatus,operationalStatus:"BAG_RECEIVED",scanClass,reason:"VERIFIED_BAG_HANDLING"};
  return {rawStatus,operationalStatus:"PENDING_UNVERIFIED",scanClass,reason:"NO_EXACT_RECEIPT_PROOF"};
}

export function summarizeTrip(rows,asOf){
  // Only rows already belonging to one fully scoped trip/segment.
  if(!Array.isArray(rows)||rows.length>20000||!Number.isFinite(zoned(asOf)))return {status:"BLOCKED"};
  const seen=new Map();let trip=null;
  for(const row of rows){
    const o=row?.occurrence;if(!validOccurrence(o))return {status:"BLOCKED"};
    const tripKey=JSON.stringify(keys.slice(0,-1).map(k=>o[k]));
    if(trip!==null&&tripKey!==trip)return {status:"BLOCKED_MIXED_TRIP"};
    trip=tripKey;
    const k=occKey(o),v=classifyReceipt(row,asOf);
    if(!v.rawStatus)return {status:"BLOCKED"};
    if(seen.has(k)&&JSON.stringify(seen.get(k))!==JSON.stringify(v))return {status:"BLOCKED_CONFLICT"};
    seen.set(k,v);
  }
  const vals=[...seen.values()];
  const rawReceived=vals.filter(v=>v.rawStatus==="RECEIVED").length;
  const bagCorrection=vals.filter(v=>v.operationalStatus==="BAG_RECEIVED").length;
  const scanCorrection=vals.filter(v=>v.operationalStatus==="SCAN_CONFIRMED").length;
  const operationalReceived=rawReceived+bagCorrection+scanCorrection;
  return {status:"REVIEW_ONLY",total:vals.length,rawReceived,rawPending:vals.length-rawReceived,
    bagCorrection,scanCorrection,operationalReceived,operationalPending:vals.length-operationalReceived,
    suspectedScanGaps:vals.filter(v=>v.scanClass===PNO_SCAN_CLASSES.SUSPECTED).length,
    insufficientScanHistory:vals.filter(v=>v.scanClass===PNO_SCAN_CLASSES.INSUFFICIENT).length};
}

// Separate 24-hour analysis view. The approved policy and events must be
// explicit; never substitute a departure/arrival/scan by guessing.
export function evaluate24h(row,policy,asOf){
  const unknown=reason=>({status:"UNKNOWN",reason});
  if(!validOccurrence(row?.occurrence)||!exact(policy?.id)||
    !exact(policy?.startKind)||!exact(policy?.endKind)||policy.startKind===policy.endKind||
    typeof policy.inclusive!=="boolean"||policy.hours!==24)return unknown("RULE_UNDEFINED");
  const cutoff=zoned(asOf);if(!Number.isFinite(cutoff))return unknown("INVALID_AS_OF");
  const trusted=e=>same(e?.occurrence,row.occurrence)&&e.verified===true&&
    Number.isFinite(zoned(e.eventAt))&&Number.isFinite(zoned(e.observedAt))&&
    zoned(e.eventAt)<=zoned(e.observedAt)&&zoned(e.observedAt)<=cutoff;
  if(!trusted(row.start)||row.start.kind!==policy.startKind)return unknown("START_UNVERIFIED");
  const start=zoned(row.start.eventAt);
  if(row.end!=null&&(!trusted(row.end)||row.end.kind!==policy.endKind||zoned(row.end.eventAt)<start))
    return unknown("END_UNVERIFIED");
  if(row.end==null&&(row.openVerified!==true||row.coverageAsOf!==asOf))
    return unknown("OPEN_STATE_UNVERIFIED");
  const end=row.end?zoned(row.end.eventAt):cutoff;
  const elapsedMs=end-start;
  const overdue=policy.inclusive?elapsedMs>=86400000:elapsedMs>86400000;
  return {status:row.end?(overdue?"COMPLETED_OVER_THRESHOLD":"COMPLETED_WITHIN_THRESHOLD"):
    (overdue?"OPEN_OVER_THRESHOLD":"OPEN_WITHIN_THRESHOLD"),elapsedMs,policyId:policy.id,asOf};
}
