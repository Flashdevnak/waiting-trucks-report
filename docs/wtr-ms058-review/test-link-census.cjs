const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const make=vm.runInNewContext(fs.readFileSync(__dirname+"/link-census.js","utf8")+"\nmakeCensus");
const route=(c,h,r,p,extra={})=>c.observe("ms_route_history",{hub:h,route_id:r,payload_json:JSON.stringify({proofId:p,...extra})});
const event=(c,h,d,l,p,q=p)=>c.observe("ms_proof_events",{hub:h,business_day:d,line_id:l,proof_id:p,snapshot_json:JSON.stringify({proofId:q})});
const snapshot=(c,h,d,lines)=>c.observe("ms_proof_snapshots",{hub:h,business_day:d,total_count:String(lines.length),rows_json:JSON.stringify(lines)});
test("same hub whitespace/case, route rows deduped into edges",()=>{
 const c=make();event(c,"A","2026-11-01","L1","a B\u0085c");route(c,"A","R","ABC");route(c,"A","R"," a b c ");
 const r=c.result();assert.equal(r.routeHistoryRows,undefined);assert.equal(r.count.routeHistoryRows,2);assert.equal(r.distinctRouteHubKeys,1);assert.equal(r.routeProofEdges,1);assert.equal(r.routesAllLinked,1);assert.equal(r.routeKeysMatchedUniqueGroup,1);
});
test("cross hub never links, collision explicitly reported",()=>{
 const c=make();event(c,"B","2026-11-01","L","SAME");route(c,"A","R","same");
 const r=c.result();assert.equal(r.routesNoLink,1);assert.equal(r.routeProofKeysOtherHubGroupOnly,1);assert.equal(r.proofIdsAcrossHubs,1);
});
test("same proof across multiple business days is ambiguous",()=>{
 const c=make();event(c,"A","2026-11-01","L1","P");event(c,"A","2026-11-02","L1","P");route(c,"A","R","P");
 const r=c.result();assert.equal(r.routeKeysMatchedAmbiguousGroup,1);assert.equal(r.proofGroupMultiDay,1);assert.equal(r.distinctLineGroups,2);
});
test("conflicting event proof ids preserved, partial route link reported",()=>{
 const c=make();event(c,"A","2026-11-01","L","P","Q");route(c,"A","R","P");route(c,"A","R","X");
 const r=c.result();assert.equal(r.count.eventProofConflictRows,1);assert.equal(r.groupMultiProof,1);assert.equal(r.routesPartial,1);assert.equal(r.routesMultiProof,1);
});
test("no proof and unsupported IDs do not become links",()=>{
 const c=make();route(c,"A","R","");route(c,"A","R2",123456789);route(c,"A","R3","ทดสอบ");route(c,"A","R4","\ufeffABC");
 const r=c.result();assert.equal(r.count.routeRowsWithoutProof,1);assert.equal(r.count.routeRowsUnsupportedProof,3);assert.equal(r.routesNoProof,4);assert.equal(r.distinctRouteProofKeys,0);
});
test("snapshot line groups are exact, malformed counted; metadata doesn't invent proof",()=>{
 const c=make();snapshot(c,"A","2026-11-01",[{lineId:"L",proofId:"P"},42,{proofId:"Q"}]);
 c.observe("ms_proof_details_v2",{hub:"A",business_day:"2026-11-01",line_id:"D"});route(c,"A","R","P");
 const r=c.result();assert.equal(r.count.snapshotLines,3);assert.equal(r.count.invalidSnapshotLines,2);assert.equal(r.distinctLineGroups,2);assert.equal(r.groupNoProof,1);assert.equal(r.routesAllLinked,1);
});
test("exact tuple prevents delimiter collision, invalid calendar date not linked",()=>{
 const c=make();event(c,"A|B","2026-11-01","L","P");route(c,"A","R","B|P");event(c,"A","2026-02-30","L","B|P");
 const r=c.result();assert.equal(r.routesNoLink,1);assert.equal(r.count.invalidGroupObservations,1);
});
test("KIT / TBR presence counts are row presence only",()=>{
 const c=make();route(c,"A","R",null,{scheduleKitArrivalAt:"a",scheduleTbrArrivalAt:"b"});route(c,"A","R",null,{scheduleTbrArrivalAt:"b"});
 const r=c.result();assert.equal(r.count.kitTimePresentRows,1);assert.equal(r.count.tbrTimePresentRows,2);assert.equal(r.count.bothTimePresentRows,1);assert.equal(r.fullHotArchiveClosureVerified,false);
});
test("snapshot size mismatch and malformed route JSON fail closed",()=>{
 const c=make();assert.throws(()=>c.observe("ms_proof_snapshots",{hub:"A",business_day:"2026-11-01",total_count:"2",rows_json:"[]"}),/SNAPSHOT_SHAPE/);
 assert.throws(()=>c.observe("ms_route_history",{hub:"A",route_id:"R",payload_json:"[]"}),/ROUTE_PAYLOAD_SHAPE/);
});
