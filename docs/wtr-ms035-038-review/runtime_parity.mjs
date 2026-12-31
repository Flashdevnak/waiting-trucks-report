// MS036: exact DEV report function using a minimal local read-only SQLite
// adapter; synthetic fixtures only, no deployment/network/export screenshot.
import { DatabaseSync } from "node:sqlite";
import { readFileSync, realpathSync } from "node:fs";
import { createHash } from "node:crypto";
import { basename, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { queryMsDailyArchivePointer } from "../../worker/src/ms-history-pointer-v1.js";
const [sourceArg, seedArg, casesArg] = process.argv.slice(2);
const paths=[sourceArg,seedArg,casesArg].map(x=>realpathSync(x));
const folder=dirname(paths[0]);
if(!basename(folder).startsWith("wtr-ms035-fixture-") || paths.some(x=>dirname(x)!==folder) ||
    readFileSync(resolve(folder,"SYNTHETIC_ONLY"),"utf8")!=="WTR_MS035_SYNTHETIC_ONLY") throw Error("FIXTURE_ONLY");
const here=dirname(fileURLToPath(import.meta.url));
const root=resolve(here,"../..");
const contract=JSON.parse(readFileSync(resolve(here,"schema-contract.json"),"utf8"));
for(const p of ["worker/src/ms-history-pointer-v1.js","worker/src/ms-operational-truth-v1.js"]){
  const h=createHash("sha256").update(readFileSync(resolve(root,p))).digest("hex");
  if(h!==contract.source_files_sha256[p])throw Error("SOURCE_PIN");
}
globalThis.fetch=()=>{throw Error("NETWORK_FORBIDDEN")};
class Adapter{
  constructor(path){
    this.db=new DatabaseSync(path,{readOnly:true});
    this.db.exec("PRAGMA query_only=ON");
    const n=this.db.prepare("SELECT count(*) AS n FROM ms_route_history WHERE synced_by <> 'fixture'").get().n;
    if(n!==0)throw Error("FIXTURE_ACTOR");
    this.queries=0;
  }
  prepare(sql){
    if(!/^\s*(SELECT|WITH)\b/i.test(sql))throw Error("READ_ONLY");
    return {bind:(...params)=>({all:async()=>{
      this.queries++;
      return {results:this.db.prepare(sql).all(...params)};
    }})};
  }
  close(){this.db.close();}
}
const source=new Adapter(paths[0]), seed=new Adapter(paths[1]);
try {
  const cases=JSON.parse(readFileSync(paths[2],"utf8"));
  let checked=0, fallback=0, equal=0, empty=0;
  const reportCounts=[];
  for(const q of cases){
    const [hub,start,end,asOf,expected]=q;
    const src=await queryMsDailyArchivePointer({DB:source},hub,start,end,asOf);
    const hot=await queryMsDailyArchivePointer({DB:seed},hub,start,end,asOf);
    // exact runtime rows, total, source, asOf and flags; route by parity only
    // in this synthetic test. No production coverage receipt is created.
    const same=JSON.stringify(src)===JSON.stringify(hot);
    if(same!==expected)throw Error("RUNTIME_PARITY_EXPECTATION");
    if(src.upstreamMsCalls!==0 || hot.upstreamMsCalls!==0 || src.historyWrites!==0 || hot.historyWrites!==0)throw Error("RUNTIME_IO_CONTRACT");
    if(!same)fallback++;else equal++;
    if(src.total===0)empty++;
    reportCounts.push({source:src.total,seed:hot.total,source_complete:src.complete,seed_complete:hot.complete});
    checked++;
  }
  console.log(JSON.stringify({scope:"SYNTHETIC_EXACT_RUNTIME_READ_FUNCTION",checked,equal,fallback,empty,
    sqlite_read_queries:source.queries+seed.queries,provider_calls:0,source_writes:0,report_counts:reportCounts}));
} finally {source.close();seed.close();}
