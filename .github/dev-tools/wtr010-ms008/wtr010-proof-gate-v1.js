// WTR-010-MS-006. Pure, bounded, local review/diagnostic; never a source authority.
// Do not interpret proof_state enums or proof presence as evidence of physical printing.
export const WTR010_PROOF_GATE_VERSION=1;
export function wtr010ProofState(value) {
  if(typeof value!=="string")return "INVALID";
  if(!value.trim())return "BLANK";
  if(/^[-—]+$|^(null|undefined)$/i.test(value.trim()))return "INVALID";
  return "PRESENT";
}
export function wtr010NormalizeProof(value) {
  return wtr010ProofState(value)==="PRESENT"?value.trim().toUpperCase().replace(/\s+/g,""):"";
}
const attendance=v=>{const s=String(v??"").trim();return s.includes("จุดดร")?"จุดดรอป":s.includes("ปลายทาง")?"ปลายทาง":s.includes("ต้นทาง")?"ต้นทาง":""};
const inbound=r=>["ปลายทาง","จุดดรอป"].includes(attendance(r?.attendanceType));
const time=v=>typeof v==="string"&&v.trim()?Date.parse(v):NaN;
const empty=v=>v===""||v===null;
const validTime=v=>empty(v)||Number.isFinite(time(v));
const pos=v=>Number.isFinite(time(v));
const hub=v=>typeof v==="string"?v.trim().toUpperCase():"";
const id=r=>typeof r?.id==="string"||typeof r?.id==="number"?String(r.id).trim():"";
function occurrenceKey(r) {
  const p=wtr010NormalizeProof(r?.proofId), a=attendance(r?.attendanceType);
  const route=typeof r?.routeName==="string"?r.routeName.trim():"", eta=time(r?.estimatedArrivalAt);
  return p&&a&&route&&Number.isFinite(eta)?JSON.stringify([p,a,route,eta]):"";
}
function table(rows,key) {
  const m=new Map();
  for(let i=0;i<rows.length;i++){const k=key(rows[i]);if(!k)continue;const a=m.get(k)||[];a.push(i);m.set(k,a);}
  return m;
}
// Input is normalized *captured* raw fields, not enriched/remembered schedule aliases.
// Each source occurrence must be a unique exact match. No proof-only fallback.
// Positive evidence is a veto even if a source reports negative state concurrently.
// Review results are per input index only: never construct/publish an eligibility envelope.
export function wtr010ReviewCapture(route,bus) {
  if(!Array.isArray(route)||!Array.isArray(bus)||route.length>20000||bus.length>20000)throw Error("CAPTURE_LIMIT");
  const byR=table(route,occurrenceKey), byB=table(bus,occurrenceKey), byId=table(route,id);
  const bp=new Set(bus.map(b=>wtr010NormalizeProof(b?.proofId)).filter(Boolean));
  const counts={}; const decisions=[];
  for(const r of route){
    let code;
    if(!inbound(r))code="NOT_INBOUND";
    else if(pos(r.actualArrivalAt)||pos(r.actualDepartureAt)||[1,2].includes(r.unloadingState)||r.progressed===true)code="POSITIVE_ROUTE";
    else if(r.sourceCarState!==3||r.vehicleStatus!=="ยังมาไม่ถึง"||r.unloadingState!==0||
      !empty(r.actualArrivalAt)||!empty(r.actualDepartureAt)||!pos(r.estimatedArrivalAt))code="NOT_EXPLICIT_PENDING";
    else if(wtr010ProofState(r.proofId)==="BLANK")code="NO_PROOF";
    else if(wtr010ProofState(r.proofId)!=="PRESENT")code="INVALID_PROOF";
    else {
      const key=occurrenceKey(r), rowId=id(r), matches=byB.get(key)||[];
      if(!key||!rowId||rowId.startsWith("TBR:")||byId.get(rowId)?.length!==1||byR.get(key)?.length!==1)code="AMBIGUOUS_ROUTE";
      else if(!bp.has(wtr010NormalizeProof(r.proofId)))code="PROOF_NOT_IN_BUS";
      else if(matches.length!==1)code="NO_UNIQUE_BUS_OCCURRENCE";
      else {
        const b=bus[matches[0]], values=[b.kit,b.tbr,b.nextActual];
        if(hub(r.hub)&&hub(b.hub)&&hub(r.hub)!==hub(b.hub))code="BUS_HUB_MISMATCH";
        else if(values.some(pos))code="POSITIVE_BUS";
        else if(!values.every(validTime))code="INVALID_BUS_TIMES";
        else code="CORRELATED_PENDING_REVIEW";
      }
    }
    counts[code]=(counts[code]||0)+1;decisions.push(code);
  }
  return {version:1,counts,decisions,authoritative:false,canActivate:false};
}
