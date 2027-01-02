// Execute only in already-authorized read-only Cloudflare provider tool.
// Concatenate after link-census.js inside async ()=>{...;return scanArchiveLinks();}
async function scanArchiveLinks(){
  let partsDone=0,gets=0,stage="LIST";
  const require=(ok,code)=>{if(!ok)throw Error(code);};
  const hash=async b=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),x=>x.toString(16).padStart(2,"0")).join("");
  const expected={ms_proof_acknowledgements_v2:[1,3],ms_proof_details_v2:[3,3938],ms_proof_events:[3,46233],ms_proof_print_log:[1,16],ms_proof_route_meta_v15:[3,2147],ms_proof_seen_v2:[3,4828],ms_proof_snapshots:[3,129],ms_route_history:[39,785186]};
  try{
    const root="/accounts/"+accountId+"/r2/buckets/wtr-dev-7day-archive-20261201/objects";
    const l=await cloudflare.request({method:"GET",path:root,query:{per_page:100}});
    const a=Array.isArray(l.result)?l.result:l.result?.objects;
    require(Array.isArray(a)&&a.length===58,"LIST_COUNT");
    require(a.every(o=>o.storage_class==="Standard"),"STORAGE_CLASS");
    const m=a.filter(o=>typeof(o.key??o.name)==="string"&&(o.key??o.name).endsWith("/manifest.json")&&o.size===16477);
    require(m.length===1,"MANIFEST_LIST");
    const key=m[0].key??m[0].name,prefix=key.slice(0,-"manifest.json".length);
    stage="MANIFEST";gets++;
    const mb=await cloudflare.request({method:"GET",path:root+"/"+key});
    const raw=mb instanceof Uint8Array?mb:typeof mb==="string"?new TextEncoder().encode(mb):null;
    require(raw&&raw.length===16477&&await hash(raw)==="57ada191f09613a9ae4ba7c625cb15b8468e37cea8b6618fdd7f2ad514fc52b1","MANIFEST_PIN");
    const d=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
    require(d.schemaVersion===1&&d.parts.length===57&&new Set(d.parts.map(p=>p.key)).size===57,"MANIFEST_SHAPE");
    const census=makeCensus();
    const listed=new Map(a.map(o=>[o.key,o.size]));
    require(listed.size===58&&d.parts.every(p=>listed.get(prefix+p.key)===p.bytes),"LIST_MANIFEST_PARITY");
    const ps=d.parts.filter(p=>Object.hasOwn(expected,p.key.split("/")[1]));
    require(ps.length===56,"PART_COUNT");
    // Proof first so later reporting can distinguish same-HUB groups.
    for(const [t,[n,target]] of Object.entries(expected)){
      const parts=ps.filter(p=>p.key.split("/")[1]===t),cols=d.tables[t].columns;
      require(parts.length===n&&d.tables[t].archived===target&&cols[0]==="rowid"&&new Set(cols).size===cols.length,"TABLE_CONTRACT");
      let total=0;
      for(const p of parts){
        stage="PART";
        require(/^[0-9]{4}-[0-9]{2}\/[a-z0-9_]+\/[0-9]{4}\.jsonl\.gz$/.test(p.key)&&
          p.bytes>0&&p.bytes<=6*1024**2&&p.rawBytes>0&&p.rawBytes<=34*1024**2&&
          Number.isSafeInteger(p.rows)&&p.rows>0,"PART_BOUND");
        gets++;const b=await cloudflare.request({method:"GET",path:root+"/"+prefix+p.key});
        require(b instanceof Uint8Array&&b.length===p.bytes&&await hash(b)===p.sha256,"COMP_HASH");
        const reader=new Blob([b]).stream().pipeThrough(new DecompressionStream("gzip")).getReader(),buff=new Uint8Array(p.rawBytes);
        let at=0;try{for(;;){const x=await reader.read();if(x.done)break;require(at+x.value.length<=buff.length,"RAW_BOUND");buff.set(x.value,at);at+=x.value.length;}}finally{await reader.cancel().catch(()=>{});}
        require(at===p.rawBytes&&await hash(buff)===p.rawSha256,"RAW_HASH");
        const s=new TextDecoder("utf-8",{fatal:true}).decode(buff);require(s.endsWith("\n"),"FINAL_LF");
        let pos=0,rows=0;
        while(pos<s.length){
          const end=s.indexOf("\n",pos);require(end>pos,"ROW");const v=JSON.parse(s.slice(pos,end));pos=end+1;
          require(Array.isArray(v)&&v.length===cols.length,"ROW_WIDTH");
          // Pinned MS056 typed admission. Values remain strings for integer
          // decimal to avoid JS rounding. No raw business data returned.
          const row=Object.fromEntries(cols.map((k,i)=>{
            const a=v[i];require(Array.isArray(a)&&
              ((a[0]==="null"&&(a.length===1||(a.length===2&&a[1]===null)))||
               ((a[0]==="text"||a[0]==="integer_decimal")&&a.length===2&&typeof a[1]==="string")),"ATOM");
            return [k,a[0]==="null"?null:a[1]];
          }));
          census.observe(t,row);rows++;require(rows<=p.rows,"ROW_COUNT");
        }
        require(rows===p.rows,"ROW_COUNT");total+=rows;partsDone++;
      }
      require(total===target,"TABLE_COUNT");
    }
    const result=census.result();
    require(Object.values(result.tableRows).reduce((x,y)=>x+y,0)===842480,"TOTAL");
    return {status:"ACTUAL_ARCHIVE_LINK_CENSUS_COMPLETE",partsDone,gets,listCalls:1,...result};
  }catch(e){
    const safe=["LIST_COUNT","STORAGE_CLASS","LIST_MANIFEST_PARITY","MANIFEST_LIST","MANIFEST_PIN","MANIFEST_SHAPE","PART_COUNT","TABLE_CONTRACT","PART_BOUND","COMP_HASH","RAW_BOUND","RAW_HASH","FINAL_LF","ROW","ROW_WIDTH","ATOM","ROW_COUNT","TABLE_COUNT","TOTAL","IDENTITY_BOUND","ROUTE_PAYLOAD_SHAPE","EVENT_PAYLOAD_SHAPE","SNAPSHOT_SHAPE","CENSUS_PARTITION"];
    return {status:"BLOCKED_ARCHIVE_LINK_CENSUS",stage,reason:safe.includes(e?.message)?e.message:"PROVIDER_OR_PARSE",partsDone,gets,rawBusinessDataReturned:false,currentSourceVerified:false};
  }
}
