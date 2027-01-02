// Archive-only link census. Never returns business identifiers or payloads.
// Deliberately does not coerce unexpected proof/line ID shapes.
// Join scope: exact hub + normalized ASCII proof ID, same as MS047
// for admitted ASCII identifiers; unsupported values remain unresolved.
function makeCensus() {
  const groupTables = new Map(), groupProofs = new Map(), proofGroups = new Map();
  const routes = new Map(), proofRoutes = new Map(), proofHubs = new Map();
  const tableRows = {}, tableMissingIdentity = {};
  const count = {routeHistoryRows:0, routeRowsWithProof:0, routeRowsWithoutProof:0,
    routeRowsUnsupportedProof:0, routeRowsInvalidIdentity:0,
    kitTimePresentRows:0,tbrTimePresentRows:0,bothTimePresentRows:0,
    proofRowsWithoutProofId:0,unsupportedProofValues:0,invalidGroupObservations:0,
    eventProofConflictRows:0,snapshotLines:0,invalidSnapshotLines:0,
    snapshotNonObjectLines:0};
  const key = (...x) => JSON.stringify(x);
  const validText = x => typeof x === "string" && x.length>0;
  const day = x => {
    if(typeof x!=="string" || !/^\d{4}-\d{2}-\d{2}$/.test(x))return false;
    const d=new Date(x+"T00:00:00.000Z");return !Number.isNaN(d.getTime())&&d.toISOString().slice(0,10)===x;
  };
  // Explicit Python whitespace set used by MS047 (including U+0085 and
  // U+001C..1F, excluding BOM). Case handling limited to ASCII so no
  // unverified Unicode case-fold difference or number rounding.
  function proofId(x) {
    if(x===null||x===undefined||x==="")return {kind:"empty"};
    if(typeof x!=="string")return {kind:"unsupported"};
    const p=x.replace(/[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/g,"");
    if(!p)return {kind:"empty"};
    if(!/^[\x21-\x7e]+$/.test(p)||p.length>512)return {kind:"unsupported"};
    return {kind:"proof",id:p.toUpperCase()};
  }
  function add(map,k,v) {
    if(!map.has(k))map.set(k,new Set());
    map.get(k).add(v);
    // Hard bounds for historical corpus; no unbounded ID collection.
    if(map.size>850000)throw Error("IDENTITY_BOUND");
  }
  function noteProof(h,p) {add(proofHubs,p.id,h);return key(h,p.id);}
  function group(h,d,l,t) {
    if(!validText(h)||!day(d)||!validText(l)) {
      count.invalidGroupObservations++;
      tableMissingIdentity[t]=(tableMissingIdentity[t]??0)+1;
      return null;
    }
    const g=key(h,d,l);add(groupTables,g,t);return g;
  }
  function edge(h,g,val) {
    const p=proofId(val);
    if(p.kind==="unsupported"){count.unsupportedProofValues++;return p;}
    if(p.kind==="proof"&&g!==null) {
      const k=noteProof(h,p);add(groupProofs,g,k);add(proofGroups,k,g);
    }
    return p;
  }
  function observe(t,v) {
    tableRows[t]=(tableRows[t]??0)+1;
    if(t==="ms_route_history"){
      count.routeHistoryRows++;
      const p=JSON.parse(v.payload_json);
      if(!p||typeof p!=="object"||Array.isArray(p))throw Error("ROUTE_PAYLOAD_SHAPE");
      const kit=validText(p.scheduleKitArrivalAt),tbr=validText(p.scheduleTbrArrivalAt);
      count.kitTimePresentRows+=Number(kit);count.tbrTimePresentRows+=Number(tbr);
      count.bothTimePresentRows+=Number(kit&&tbr);
      const proof=proofId(p.proofId);
      if(proof.kind==="proof")count.routeRowsWithProof++;
      else if(proof.kind==="empty")count.routeRowsWithoutProof++;
      else {count.routeRowsUnsupportedProof++;count.unsupportedProofValues++;}
      if(!validText(v.hub)||!validText(v.route_id)){
        count.routeRowsInvalidIdentity++;return;
      }
      const route=key(v.hub,v.route_id);
      if(!routes.has(route))routes.set(route,new Set());
      if(routes.size>850000)throw Error("IDENTITY_BOUND");
      if(proof.kind==="proof"){
        const k=noteProof(v.hub,proof);add(routes,route,k);add(proofRoutes,k,route);
      }
      return;
    }
    if(t==="ms_proof_snapshots"){
      const a=JSON.parse(v.rows_json);
      if(!Array.isArray(a)||typeof v.total_count!=="string"||BigInt(v.total_count)!==BigInt(a.length))throw Error("SNAPSHOT_SHAPE");
      for(const row of a){
        count.snapshotLines++;
        if(!row||typeof row!=="object"||Array.isArray(row)){
          count.snapshotNonObjectLines++;count.invalidSnapshotLines++;continue;
        }
        const g=group(v.hub,v.business_day,row.lineId,t);
        if(g===null)count.invalidSnapshotLines++;
        edge(v.hub,g,row.proofId);
      }
      return;
    }
    const g=group(v.hub,v.business_day,v.line_id,t);
    if(t==="ms_proof_events"){
      const a=JSON.parse(v.snapshot_json);
      if(!a||typeof a!=="object"||Array.isArray(a))throw Error("EVENT_PAYLOAD_SHAPE");
      const p=edge(v.hub,g,v.proof_id),q=edge(v.hub,g,a.proofId);
      if(p.kind==="empty"&&q.kind==="empty")count.proofRowsWithoutProofId++;
      if(p.kind==="proof"&&q.kind==="proof"&&p.id!==q.id)count.eventProofConflictRows++;
    }else if(t==="ms_proof_print_log"){
      const p=edge(v.hub,g,v.proof_id);if(p.kind==="empty")count.proofRowsWithoutProofId++;
    }
  }
  function result(){
    let groupNoProof=0,groupMultiProof=0,proofGroupMultiDay=0,proofGroupAmbiguous=0,
        routesNoProof=0,routesAllLinked=0,routesPartial=0,routesNoLink=0,routesMultiProof=0,
        routeProofEdges=0,routeProofKeysWithGroup=0,routeProofKeysNoGroup=0,
        routeProofKeysOtherHubGroupOnly=0,proofGroupKeysNoRoute=0,
        routeKeysMatchedUniqueGroup=0,routeKeysMatchedAmbiguousGroup=0,proofIdsAcrossHubs=0;
    const groupHubById=new Map();
    for(const [k,groups] of proofGroups){
      const [h,id]=JSON.parse(k);add(groupHubById,id,h);
      if(groups.size>1)proofGroupAmbiguous++;
      if(new Set([...groups].map(g=>JSON.parse(g)[1])).size>1)proofGroupMultiDay++;
      if(!proofRoutes.has(k))proofGroupKeysNoRoute++;
    }
    for(const g of groupTables.keys()){
      const n=groupProofs.get(g)?.size??0;
      if(!n)groupNoProof++;if(n>1)groupMultiProof++;
    }
    for(const [k,r] of proofRoutes){
      routeProofEdges+=r.size;
      if(proofGroups.has(k)){
        routeProofKeysWithGroup++;
        if(proofGroups.get(k).size===1)routeKeysMatchedUniqueGroup++;
        else routeKeysMatchedAmbiguousGroup++;
      }else{
        routeProofKeysNoGroup++;
        const [h,id]=JSON.parse(k),hs=groupHubById.get(id);
        if(hs&&[...hs].some(x=>x!==h))routeProofKeysOtherHubGroupOnly++;
      }
    }
    for(const ps of routes.values()){
      if(!ps.size){routesNoProof++;continue;}
      if(ps.size>1)routesMultiProof++;
      let n=0;for(const k of ps)if(proofGroups.has(k))n++;
      if(n===ps.size)routesAllLinked++;else if(n)routesPartial++;else routesNoLink++;
    }
    for(const hs of proofHubs.values())if(hs.size>1)proofIdsAcrossHubs++;
    const groupsByTable={};
    for(const ts of groupTables.values())for(const t of ts)groupsByTable[t]=(groupsByTable[t]??0)+1;
    if(routesNoProof+routesAllLinked+routesPartial+routesNoLink!==routes.size||
       routeProofKeysWithGroup+routeProofKeysNoGroup!==proofRoutes.size||
       routeKeysMatchedUniqueGroup+routeKeysMatchedAmbiguousGroup!==routeProofKeysWithGroup||
       count.routeRowsWithProof+count.routeRowsWithoutProof+count.routeRowsUnsupportedProof!==count.routeHistoryRows)
      throw Error("CENSUS_PARTITION");
    return {tableRows,tableMissingIdentity,count,distinctRouteHubKeys:routes.size,
      distinctLineGroups:groupTables.size,groupsByTable,groupNoProof,groupMultiProof,
      distinctRouteProofKeys:proofRoutes.size,distinctGroupProofKeys:proofGroups.size,
      routeProofEdges,routeProofKeysWithGroup,routeProofKeysNoGroup,routeProofKeysOtherHubGroupOnly,
      routeKeysMatchedUniqueGroup,routeKeysMatchedAmbiguousGroup,proofGroupKeysNoRoute,
      proofGroupAmbiguous,proofGroupMultiDay,proofIdsAcrossHubs,routesNoProof,routesAllLinked,routesPartial,routesNoLink,routesMultiProof,
      scope:"HISTORICAL_ARCHIVE_ONLY",fullHotArchiveClosureVerified:false,
      currentSourceVerified:false,rawBusinessDataReturned:false};
  }
  return {observe,result};
}
