// MS039 review-only exact staged-source patch; never deploys or makes a
// provider request. Apply only to isolated local fixture composition.
import {readFileSync,writeFileSync,lstatSync,existsSync,renameSync,unlinkSync,realpathSync} from "node:fs";
import {dirname,basename,resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";

const here=dirname(fileURLToPath(import.meta.url));
const hash=b=>createHash("sha256").update(b).digest("hex");
const MARKER="MS039_HISTORY_COMPLETENESS_SENTINEL_V1";
const PATHS=["assets/ms.js","src/index.js","src/ms-history-pointer-v1.js"];
const BASELINE={
 "assets/ms.js":"b0351e0a2d6eb1d5392fd019ba445b65ad1aca88a5b1bf8b130818f8592faae0",
 "src/index.js":"3aba6bdb995e67a9789ab4745ad16dd8d688e50d9d2477fbc39850760028a7b0",
 "src/ms-history-pointer-v1.js":"215d19b32a80b3fd1224116b95635d656edb14751563a5a56efaca6bff3f9eb8",
};
function need(ok,code){if(!ok)throw Error("MS039_"+code)}
function once(source,old,next,label){
 const a=source.indexOf(old);need(a>=0&&a===source.lastIndexOf(old),"ANCHOR_"+label);
 return source.slice(0,a)+next+source.slice(a+old.length);
}
function section(source,a,b,fn,label){
 const s=source.indexOf(a),e=source.indexOf(b,s+a.length);
 need(s>=0&&e>s&&s===source.lastIndexOf(a),"SECTION_"+label);
 return source.slice(0,s)+fn(source.slice(s,e))+source.slice(e);
}
const limitMessage="ข้อมูลช่วงวันที่เกิน 5,000 รายการ กรุณาเลือกช่วงวันที่สั้นลง";
const incompleteMessage="ข้อมูลรายวันไม่ครบ กรุณาลองใหม่";
const markerValue="LIMIT_SENTINEL_V1";
const projectionChecks=(raw,fail)=>`
  // ${MARKER}: verify all returned rows before any complete response.
  if (rows.length !== ${raw}.length ||
      new Set(rows.map(row => String(row.id || ""))).size !== rows.length ||
      rows.some(row => !row.id || row.hub !== hub))
    ${fail}("${incompleteMessage}", "HISTORY_RESULT_INCOMPLETE", 503);
`;

export function patchPointer(source){
 // The pure date helper is scoped to this existing report module only.
 let s=once(source,'  return Date.parse(`'+'\${value}'+'T00:00:00+07:00`);',[
   '  const at = Date.parse(`'+'\${value}'+'T00:00:00+07:00`);',
   '  return Number.isFinite(at) && new Date(at + 7 * 3600000).toISOString().slice(0,10) === value ? at : NaN;'
 ].join('\n'),"POINTER_DATE");
 s=once(s,"      LIMIT 5000`","      LIMIT 5001`","POINTER_LIMIT");
 s=once(s,"  const cancellations = new Map(",`  // ${MARKER}: one sentinel row; never return an overflow prefix as complete.
  const historyRows = historyResult?.results;
  const cancellationRows = cancellationResult?.results;
  const reject = (message, code, status) => { throw Object.assign(new Error(message), { code, status }); };
  if (!Array.isArray(historyRows) || !Array.isArray(cancellationRows))
    reject("${incompleteMessage}", "HISTORY_RESULT_INCOMPLETE", 503);
  if (historyRows.length > 5000) reject("${limitMessage}", "HISTORY_RESULT_LIMIT", 413);
  const cancellations = new Map(`,"POINTER_SENTINEL");
 s=once(s,"(cancellationResult.results || []).map","cancellationRows.map","POINTER_CANCELLATIONS");
 s=once(s,"for (const item of historyResult.results || [])","for (const item of historyRows)","POINTER_ROWS");
 s=once(s,"  return {\n    rows,\n    total: rows.length,\n    complete: true,",projectionChecks("historyRows","reject")+`  return {
    rows,
    total: rows.length,
    complete: true,
    historyCompleteness: "${markerValue}",`,"POINTER_PROJECTION");
 s=once(s,'  } catch (cause) {\n    console.error(\n      JSON.stringify({\n        event: "ms_history_pointer_query_error",',`  } catch (cause) {
    if (cause?.code === "HISTORY_RESULT_LIMIT") return error("${limitMessage}", "HISTORY_RESULT_LIMIT", 413);
    if (cause?.code === "HISTORY_RESULT_INCOMPLETE") return error("${incompleteMessage}", "HISTORY_RESULT_INCOMPLETE", 503);
    console.error(
      JSON.stringify({
        event: "ms_history_pointer_query_error",`,"POINTER_HTTP");
 return s;
}
export function patchCore(source){
 let s=section(source,"async function msDailyArchive(env, actor, hub, startValue, endValue) {","\nasync function msArchiveTotal",daily=>{
   let v=once(daily,"async function msDailyArchive(env, actor, hub, startValue, endValue) {",
      "async function msDailyArchive(env, actor, hub, startValue, endValue, asOfValue = \"\") {","CORE_ASOF_ARG");
   v=once(v,`  const startMs = thaiDateBoundary(start, false),
    endMs = thaiDateBoundary(end, true);
  if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || endMs < startMs)`,
     `  const startMs = thaiDateBoundary(start, false),
    endStartMs = thaiDateBoundary(end, false);
  const validDay = (value, at) => Number.isFinite(at) && new Date(at + 7 * 3600000).toISOString().slice(0,10) === value;
  if (!validDay(start, startMs) || !validDay(end, endStartMs) || endStartMs < startMs)`,"CORE_DATE");
   v=once(v,"  if (endMs - startMs > 6 * 86400000)","  if (endStartMs - startMs > 6 * 86400000)","CORE_7_DAYS");
   v=once(v,"  const historyCutoff = new Date(endMs).toISOString();",`  const requestedAsOf = String(asOfValue || "");
  if (requestedAsOf && !Number.isFinite(Date.parse(requestedAsOf)))
    fail("ขอบเขตเวลาประวัติไม่ถูกต้อง", "INVALID_HISTORY_AS_OF");
  const historyCutoff = new Date(requestedAsOf ? Date.parse(requestedAsOf) : endStartMs + 86400000 - 1).toISOString();`,"CORE_ASOF");
   v=once(v,"      LIMIT 5000`","      LIMIT 5001`","CORE_LIMIT");
   v=once(v,"  // MS_COMPLETION_DAILY_HISTORY_TRUTH_V2:",`  // ${MARKER}: fail before the separate completion-history read on overflow.
  const historyRows = historyResult?.results;
  const cancellationRows = cancellationResult?.results;
  if (!Array.isArray(historyRows) || !Array.isArray(cancellationRows))
    fail("${incompleteMessage}", "HISTORY_RESULT_INCOMPLETE", 503);
  if (historyRows.length > 5000) fail("${limitMessage}", "HISTORY_RESULT_LIMIT", 413);

  // MS_COMPLETION_DAILY_HISTORY_TRUTH_V2:`,"CORE_SENTINEL");
   v=once(v,"cancellationResult.results.map","cancellationRows.map","CORE_CANCELLATIONS");
   v=once(v,"for (const item of historyResult.results)","for (const item of historyRows)","CORE_ROWS");
   v=once(v,"  return {\n    rows,\n    total: rows.length,\n    complete: true,",projectionChecks("historyRows","fail")+`  return {
    rows,
    total: rows.length,
    complete: true,
    historyCompleteness: "${markerValue}",`,"CORE_PROJECTION");
   return v;
 },"CORE_DAILY");
 s=section(s,'  if (action === "msDailyArchive") {','  if (action === "msHistory")',handler=>once(handler,'        url.searchParams.get("end"),','        url.searchParams.get("end"),\n        url.searchParams.get("asOf"),',"CORE_HANDLER_ASOF"),"CORE_HANDLER");
 return s;
}

const helper=`// ${MARKER}: accepted daily-history scope is separate from live/card hydration.
let ms039ArchiveReceipt = null, ms039ArchiveEpoch = 0, ms039ArchiveGeneration = 0;
const ms039ArchivePending = new Map();
function ms039Scope(branch, start, end) {
  return { auth: state.auth, token: state.auth?.token, branch, start, end, epoch: ms039ArchiveEpoch };
}
function ms039ScopeCurrent(scope) {
  const selectedStart = displayDateToIso(el("date-from")?.value);
  const selectedEnd = displayDateToIso(el("date-to")?.value);
  return Boolean(scope.token) && state.auth === scope.auth && state.auth?.token === scope.token &&
    state.branch === scope.branch && ms039ArchiveEpoch === scope.epoch &&
    (!selectedStart || selectedStart === scope.start) && (!selectedEnd || selectedEnd === scope.end);
}
function ms039ScopeKey(scope) { return JSON.stringify([scope.branch, scope.start, scope.end]); }
function ms039EqualScope(a, b) {
  return Boolean(a && b) && a.auth === b.auth && a.token === b.token && a.epoch === b.epoch &&
    ms039ScopeKey(a) === ms039ScopeKey(b);
}
function ms039ValidateDailyArchive(data, scope) {
  if (data?.branch !== scope.branch || data.start !== scope.start || data.end !== scope.end ||
      data.complete !== true || data.historyCompleteness !== "${markerValue}" ||
      data.historyMode !== "POINT_IN_TIME" || !Number.isFinite(Date.parse(data.asOf)) ||
      !Array.isArray(data.rows) || !Number.isSafeInteger(data.total) ||
      data.total < 0 || data.total !== data.rows.length || data.total > 5000 ||
      data.rows.some(row => !row || !row.id || row.hub !== scope.branch) ||
      new Set(data.rows.map(row => String(row.id))).size !== data.rows.length)
    throw new Error("ข้อมูลรายวันไม่ครบหรือไม่ตรงช่วงที่เลือก");
  return data;
}
async function ms039ReadDailyArchive(scope) {
  if (!ms039ScopeCurrent(scope)) throw new Error("เปลี่ยนบัญชี HUB หรือช่วงวันที่แล้ว");
  const startAt = Date.parse(scope.start + "T00:00:00+07:00"), endAt = Date.parse(scope.end + "T00:00:00+07:00");
  const validDay = (value, at) => Number.isFinite(at) && new Date(at + 7 * 3600000).toISOString().slice(0,10) === value;
  if (!validDay(scope.start, startAt) || !validDay(scope.end, endAt) || endAt < startAt || endAt - startAt > 6 * 86400000)
    throw new Error("กรุณาเลือกช่วงวันที่ไม่เกิน 7 วัน");
  const key = ms039ScopeKey(scope), existing = ms039ArchivePending.get(key);
  if (existing && ms039EqualScope(existing.scope, scope)) return existing.promise;
  if (ms039ArchivePending.size >= 4) throw new Error("กำลังอ่านข้อมูลหลายช่วง กรุณารอสักครู่");
  const promise = (async () => {
    const data = await apiGetOnce("msDailyArchive", { branch: scope.branch, start: scope.start, end: scope.end });
    if (!ms039ScopeCurrent(scope)) throw new Error("เปลี่ยนบัญชีหรือ HUB แล้ว");
    return ms039ValidateDailyArchive(data, scope);
  })();
  ms039ArchivePending.set(key, { scope, promise });
  try { return await promise; }
  finally { if (ms039ArchivePending.get(key)?.promise === promise) ms039ArchivePending.delete(key); }
}
function ms039RememberArchive(scope, data) {
  ms039ArchiveReceipt = { scope, data };
}
function ms039AcceptedArchive(scope) {
  if (!ms039ArchiveReceipt || !ms039ScopeCurrent(scope) ||
      !ms039EqualScope(ms039ArchiveReceipt.scope, scope) ||
      state.archiveRows !== ms039ArchiveReceipt.data.rows) return null;
  try { return ms039ValidateDailyArchive(ms039ArchiveReceipt.data, scope); }
  catch { return null; }
}
function ms039InvalidateArchive(scope) {
  if (ms039ArchiveReceipt && ms039EqualScope(ms039ArchiveReceipt.scope, scope)) ms039ArchiveReceipt = null;
}

`;
export function patchFrontend(source){
 let s=once(source,"function resetArchiveState() {",helper+`function resetArchiveState() {
  ms039ArchiveReceipt = null;
  ms039ArchiveEpoch++;
  ms039ArchiveGeneration++;
  ms039ArchivePending.clear();
  archiveLoadPromise = null;`,"FRONT_RESET");
 s=section(s,"async function ensureArchiveLoaded(userInitiated = false) {","\nfunction mergeLatest(",part=>{
   let v=once(part,`  if (state.archiveLoaded && state.archiveRangeKey === rangeKey) return true;`,
     `  const scope = ms039Scope(branch, start, end), generation = ms039ArchiveGeneration;
  if (state.archiveLoaded && state.archiveRangeKey === rangeKey && ms039AcceptedArchive(scope)) return true;`,"FRONT_ENSURE_RECEIPT");
   v=once(v,`  if (archiveLoadPromise?.rangeKey === rangeKey) return archiveLoadPromise.promise;`,
     `  if (archiveLoadPromise?.rangeKey === rangeKey && ms039EqualScope(archiveLoadPromise.scope, scope) &&
      archiveLoadPromise.generation === generation) return archiveLoadPromise.promise;`,"FRONT_ENSURE_DEDUPE");
   const begin=v.indexOf('      const archive = await apiGetOnce("msDailyArchive"');
   const end=v.indexOf('      state.archiveRows = archiveRows;',begin);
   need(begin>=0&&end>begin,"FRONT_ENSURE_ANCHOR");
   v=v.slice(0,begin)+`      const archive = await ms039ReadDailyArchive(scope);
      if (!ms039ScopeCurrent(scope) || generation !== ms039ArchiveGeneration) return false;
      const archiveRows = archive.rows, archiveTotal = archive.total;
      ms039RememberArchive(scope, archive);
`+v.slice(end);
   v=once(v,"  archiveLoadPromise = { branch, rangeKey, promise };","  archiveLoadPromise = { branch, rangeKey, scope, generation, promise };","FRONT_ENSURE_STORE");
   v=once(v,'      if (userInitiated) toast(`โหลดข้อมูลรายวันไม่สำเร็จ: ${error.message}`, true);',
      '      if (userInitiated && ms039ScopeCurrent(scope) && generation === ms039ArchiveGeneration) toast(`โหลดข้อมูลรายวันไม่สำเร็จ: ${error.message}`, true);',"FRONT_ENSURE_STALE");
   return v;
 },"FRONT_ENSURE");
 s=section(s,"async function loadRange() {","\nlet rangeTimer;",part=>{
   let v=once(part,"  try {\n    const result = await apiGetOnce(\"msDailyArchive\", {\n      branch: state.branch,\n      start,\n      end,\n    });",
     `  const scope = ms039Scope(state.branch, start, end), generation = ++ms039ArchiveGeneration;
  ms039InvalidateArchive(scope);
  try {
    const result = await ms039ReadDailyArchive(scope);
    if (!ms039ScopeCurrent(scope) || generation !== ms039ArchiveGeneration) return;`,"FRONT_RANGE_REQUEST");
   const begin=v.indexOf("    const rows = Array.isArray(result?.rows)");
   const end=v.indexOf("    state.dateFrom = start;",begin);
   need(begin>=0&&end>begin,"FRONT_RANGE_ANCHOR");
   v=v.slice(0,begin)+`    const rows = result.rows, total = result.total;
    ms039RememberArchive(scope, result);
`+v.slice(end);
   v=once(v,'  } catch (error) {\n    toast(error.message, true);','  } catch (error) {\n    if (ms039ScopeCurrent(scope) && generation === ms039ArchiveGeneration) toast(error.message, true);',"FRONT_RANGE_STALE");
   return v;
 },"FRONT_RANGE");
 s=section(s,"async function exportHistory() {","\nfunction dedupeRoutes(",part=>{
   let v=once(part,"  try {\n    const rangeKey = `"+'\${state.branch}|\${start}|\${end}'+"`;",`  const scope = ms039Scope(state.branch, start, end), generation = ms039ArchiveGeneration;
  try {
    const rangeKey = scope.branch + "|" + start + "|" + end;`,"FRONT_EXPORT_SCOPE");
   // Replace raw fetch/cache with a verified receipt. A changed live/card
   // array is not an accepted historical dataset; only explicit export rereads.
   const begin=v.indexOf("    if (!state.archiveLoaded");
   const end=v.indexOf("    downloadRows(",begin);
   need(begin>=0&&end>begin,"FRONT_EXPORT_ANCHOR");
   v=v.slice(0,begin)+`    let archive = ms039AcceptedArchive(scope);
    if (!archive) {
      archive = await ms039ReadDailyArchive(scope);
      if (!ms039ScopeCurrent(scope) || generation !== ms039ArchiveGeneration) return;
      state.archiveRows = archive.rows;
      state.archiveTotal = archive.total;
      state.archiveLoaded = true;
      state.archiveRangeKey = rangeKey;
      ms039RememberArchive(scope, archive);
    }
    if (!ms039ScopeCurrent(scope) || generation !== ms039ArchiveGeneration) return;
    const rows = archive.rows;
`+v.slice(end);
   v=once(v,'  } catch (error) {\n    toast(error.message, true);','  } catch (error) {\n    if (ms039ScopeCurrent(scope) && generation === ms039ArchiveGeneration) toast(error.message, true);',"FRONT_EXPORT_STALE");
   return v;
 },"FRONT_EXPORT");
 return s;
}

export function prepare(root){
  const exact=realpathSync(root);
  need(basename(exact)===".ms039-stage" && basename(dirname(exact))==="worker" &&
    basename(dirname(dirname(exact))).startsWith("wtr-ms039-candidate."),"ISOLATED_STAGE_ONLY");
  const inputs={},outputs={};
  const patches={"assets/ms.js":patchFrontend,"src/index.js":patchCore,"src/ms-history-pointer-v1.js":patchPointer};
  for(const p of PATHS){
    const file=join(exact,p),st=lstatSync(file);
    need(st.isFile()&&!st.isSymbolicLink()&&st.nlink===1,"REGULAR_FILE");
    const raw=readFileSync(file); const sha=hash(raw);
    need(sha===BASELINE[p],"BASELINE_"+p);
    inputs[p]=sha;
    const value=patches[p](raw.toString("utf8"));
    need(value.includes(MARKER),"MISSING_MARKER");
    outputs[p]=Buffer.from(value);
  }
  return {exact,inputs,outputs,outputSha256:Object.fromEntries(PATHS.map(p=>[p,hash(outputs[p])]))};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [mode,root]=process.argv.slice(2);
  need(mode==="--describe"||mode==="--apply-review","USAGE");
  const v=prepare(root);
  if(mode==="--describe"){
    console.log(JSON.stringify({inputs:v.inputs,outputs:v.outputSha256}));
  }else{
    const pin=JSON.parse(readFileSync(join(here,"candidate-contract.json"),"utf8"));
    need(JSON.stringify(v.inputs)===JSON.stringify(pin.inputs)&&JSON.stringify(v.outputSha256)===JSON.stringify(pin.outputs),"OUTPUT_PIN");
    const staged=[];
    try{
      for(const p of PATHS){
        const target=join(v.exact,p),tmp=target+".ms039-tmp";
        need(!existsSync(tmp),"TEMP_EXISTS");writeFileSync(tmp,v.outputs[p],{flag:"wx",mode:0o600});staged.push({tmp,target});
      }
      for(const x of staged)renameSync(x.tmp,x.target);
    }finally{for(const x of staged)if(existsSync(x.tmp))unlinkSync(x.tmp);}
    for(const p of PATHS)need(hash(readFileSync(join(v.exact,p)))===v.outputSha256[p],"FINAL_PIN");
    console.log(JSON.stringify({status:"LOCAL_REVIEW_APPLIED",inputs:v.inputs,outputs:v.outputSha256,activation_authorized:false}));
  }
}
