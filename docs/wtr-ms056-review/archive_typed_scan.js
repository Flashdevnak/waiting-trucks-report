// Read-only Cloudflare tool-side scanner for existing immutable historical archive.
// Input: manifest-verified part metadata and table contracts; only aggregates
// leave this function. Never outputs raw row values or identifiers.
// No SQLite restore, provider mutation, retry, or new storage.
// Publication redacts the private manifest locator/bucket; the executed scan
// used the exact privately verified pin and bucket, not caller-supplied locators.
// Invoke only in an already authorized read-only provider tool after verifying
// the exact pinned private manifest, storage class, and bounded request budget.
async function scanArchiveParts(parts,tables,privatePrefix,privateBucket) {
  const prefix=privatePrefix;
  const root="/accounts/"+accountId+"/r2/buckets/"+privateBucket+"/objects/";
  const keys={
    ms_route_history:["history_id"],ms_proof_events:["id"],ms_proof_print_log:["id"],
    ms_proof_acknowledgements_v2:["hub","business_day","line_id","alert_key"],
    ms_proof_details_v2:["hub","business_day","line_id"],ms_proof_route_meta_v15:["hub","business_day","line_id"],
    ms_proof_seen_v2:["hub","business_day","line_id"],ms_proof_snapshots:["hub","business_day"],
    truck_history:["history_id"]
  };
  const knownJson={ms_route_history:["payload_json"],ms_proof_events:["snapshot_json"],
    ms_proof_details_v2:["time_tables_json"],ms_proof_snapshots:["rows_json"]};
  const require=(ok,code)=>{if(!ok)throw new Error(code);};
  const hash=async v=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",v)),x=>x.toString(16).padStart(2,"0")).join("");
  const canonicalInteger=x=>typeof x==="string"&&/^(0|-?[1-9][0-9]*)$/.test(x)&&x.length<=20&&BigInt(x)>=-(1n<<63n)&&BigInt(x)<(1n<<63n);
  const cleanText=x=>typeof x==="string"&&!/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/u.test(x);
  const count=(o,k,n=1)=>{o[k]=(o[k]??0)+n;};
  const safeError=new Set(["PART_METADATA","COMPRESSED_LENGTH","COMPRESSED_HASH","RAW_BOUND","RAW_LENGTH","RAW_HASH","UTF8","FINAL_LF","ROW_JSON","ROW_WIDTH","ATOM_SHAPE","UNKNOWN_ATOM","INTEGER_CANONICAL","TEXT_INVALID","NULL_ENCODING","ROWID_TYPE","ROWID_DUPLICATE","PRIMARY_KEY_TYPE","PRIMARY_KEY_DUPLICATE","ROW_COUNT","COLUMN_CONTRACT","DECOMPRESS","PROVIDER_GET"]);
  const results=[];
  require(Array.isArray(parts)&&parts.length>=1&&parts.length<=3,"PART_METADATA");
  for(const part of parts){
    let stage="PART_METADATA",rows=0;
    const types={},jsonFields={},shape={routeObjects:0,routeScopeMismatch:0,routeNonObject:0,
      proofEventObjects:0,proofLineMismatch:0,proofNonObject:0,snapshotArrays:0,snapshotCountMismatch:0,snapshotOther:0};
    const table=part.key?.split("/")[1],contract=tables[table];
    try{
      require(/^[0-9]{4}-[0-9]{2}\/[a-z0-9_]+\/[0-9]{4}\.jsonl\.gz$/.test(part.key)
        &&Object.hasOwn(keys,table)&&contract&&part.bytes>0&&part.bytes<=6*1024**2
        &&part.rawBytes>0&&part.rawBytes<=34*1024**2&&Number.isSafeInteger(part.rows)&&part.rows>0
        &&/^[a-f0-9]{64}$/.test(part.sha256)&&/^[a-f0-9]{64}$/.test(part.rawSha256),"PART_METADATA");
      const cols=contract.columns;
      require(Array.isArray(cols)&&cols[0]==="rowid"&&new Set(cols).size===cols.length&&keys[table].every(k=>cols.includes(k)),"COLUMN_CONTRACT");
      stage="PROVIDER_GET";const binary=await cloudflare.request({method:"GET",path:root+prefix+part.key});
      stage="COMPRESSED_LENGTH";require(binary instanceof Uint8Array&&binary.length===part.bytes,"COMPRESSED_LENGTH");
      stage="COMPRESSED_HASH";require(await hash(binary)===part.sha256,"COMPRESSED_HASH");
      stage="DECOMPRESS";
      const reader=new Blob([binary]).stream().pipeThrough(new DecompressionStream("gzip")).getReader();
      const raw=new Uint8Array(part.rawBytes);let offset=0;
      try{while(true){const item=await reader.read();if(item.done)break;require(offset+item.value.length<=raw.length,"RAW_BOUND");raw.set(item.value,offset);offset+=item.value.length;}}finally{await reader.cancel().catch(()=>{});}
      stage="RAW_LENGTH";require(offset===part.rawBytes,"RAW_LENGTH");
      stage="RAW_HASH";require(await hash(raw)===part.rawSha256,"RAW_HASH");
      stage="UTF8";const lines=new TextDecoder("utf-8",{fatal:true}).decode(raw);
      stage="FINAL_LF";require(lines.endsWith("\n"),"FINAL_LF");
      const rowids=new Set(),primary=new Set();
      let pos=0;
      while(pos<lines.length){
        const end=lines.indexOf("\n",pos);require(end>pos,"ROW_JSON");
        let arr;stage="ROW_JSON";try{arr=JSON.parse(lines.slice(pos,end));}catch{throw new Error("ROW_JSON");}
        pos=end+1;
        require(Array.isArray(arr)&&arr.length===cols.length,"ROW_WIDTH");
        const atoms=[];
        for(const atom of arr){
          require(Array.isArray(atom)&&typeof atom[0]==="string"&&atom.length>=1&&atom.length<=2,"ATOM_SHAPE");
          const kind=atom[0],value=atom[1];
          if(kind==="integer_decimal"){require(atom.length===2&&canonicalInteger(value),"INTEGER_CANONICAL");}
          else if(kind==="text"){require(atom.length===2&&cleanText(value),"TEXT_INVALID");}
          else if(kind==="null"){require(atom.length===1||(atom.length===2&&value===null),"NULL_ENCODING");}
          else throw new Error("UNKNOWN_ATOM");
          count(types,kind==="null"?(atom.length===1?"null_single":"null_explicit"):kind);
          atoms.push(atom);
        }
        require(atoms[0][0]==="integer_decimal","ROWID_TYPE");
        require(!rowids.has(atoms[0][1]),"ROWID_DUPLICATE");rowids.add(atoms[0][1]);
        const pk=keys[table].map(k=>atoms[cols.indexOf(k)]);
        require(pk.every(a=>a[0]==="text"),"PRIMARY_KEY_TYPE");
        const pkStr=JSON.stringify(pk.map(a=>a[1]));require(!primary.has(pkStr),"PRIMARY_KEY_DUPLICATE");primary.add(pkStr);
        const value=k=>atoms[cols.indexOf(k)]?.[1];
        for(const col of knownJson[table]??[]){
          const j=jsonFields[col]??={valid:0,invalid:0};
          let data;try{require(typeof value(col)==="string","ROW_JSON");data=JSON.parse(value(col));j.valid++;}catch{j.invalid++;continue;}
          if(table==="ms_route_history"){
            if(data&&typeof data==="object"&&!Array.isArray(data)){
              shape.routeObjects++;
              if((data.hub&&data.hub!==value("hub"))||(data.id&&data.id!==value("route_id")))shape.routeScopeMismatch++;
            }else shape.routeNonObject++;
          }else if(table==="ms_proof_events"){
            if(data&&typeof data==="object"&&!Array.isArray(data)){
              shape.proofEventObjects++;
              if((data.lineId&&data.lineId!==value("line_id"))||(data.proofId&&value("proof_id")&&data.proofId!==value("proof_id")))shape.proofLineMismatch++;
            }else shape.proofNonObject++;
          }else if(table==="ms_proof_snapshots"){
            if(Array.isArray(data)){
              shape.snapshotArrays++;
              if(atoms[cols.indexOf("total_count")][0]!=="integer_decimal"||BigInt(value("total_count"))!==BigInt(data.length))shape.snapshotCountMismatch++;
            }else shape.snapshotOther++;
          }
        }
        rows++;require(rows<=part.rows,"ROW_COUNT");
      }
      require(rows===part.rows,"ROW_COUNT");
      results.push({part:part.key,table,rows,compressedBytes:part.bytes,rawBytes:part.rawBytes,hashesMatch:true,
        typedShapeValid:true,uniqueRowidWithinPart:true,uniquePrimaryKeyWithinPart:true,types,jsonFields,shape});
    }catch(e){
      // Never return parser exception strings that may include raw data.
      return {status:"BLOCKED",completed:results,failed:{part:part.key,table,rowsCheckedBeforeFailure:rows,
        reason:safeError.has(e?.message)?e.message:safeError.has(stage)?stage:"SCAN_FAILED"},noRawData:true};
    }
  }
  return {status:"PASS_PARTS_ONLY",completed:results,noRawData:true};
}
