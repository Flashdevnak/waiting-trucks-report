/* Review-only exact source function integration. No provider/network. */
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {DatabaseSync} from "node:sqlite";
import vm from "node:vm";
import assert from "node:assert/strict";
import test from "node:test";

const spec = JSON.parse(execFileSync("python3",[fileURLToPath(new URL("runtime_review.py",import.meta.url))],{encoding:"utf8",maxBuffer:4*1024*1024}));
const originalRuntime = spec.original_function;
const patchedRuntime = spec.candidate_function;
// Exact P3 day expression from pinned legacy function's original module.
const expression = spec.candidate_runtime.match(/const BUS_TIME_P3_BUSINESS_DAY_SQL = `([\s\S]*?)`;/)[1];
const getFn = src => vm.runInNewContext(`(${src.trim()})`,{ BUS_TIME_P3_MAX_ROWS_PER_CYCLE:25, BUS_TIME_P3_BUSINESS_DAY_SQL:expression });
const legacy = getFn(originalRuntime), candidate = getFn(patchedRuntime);
function fixture(){
  const db = new DatabaseSync(":memory:");
  db.exec(spec.schema);
  db.exec("INSERT INTO ms_route_latest_meta(id,ready) VALUES(1,1)");
  const ins=db.prepare("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)");
  for(let i=0;i<62;i++){
    const route="R"+i;
    const hub=i===61?"B":"A";
    const payload=JSON.stringify({id:route,hub,attendanceType:"ต้นทาง",actualDepartureAt:"2026-12-30T19:00:00Z",estimatedDepartureAt:"2026-11-01T00:00:00Z"});
    ins.run("h"+i,route,hub,"UPDATED","2027-01-01T00:00:00Z",payload,"fixture");
  }
  db.exec(spec.ddl);
  db.exec(`INSERT INTO ${spec.prefix}_pages SELECT * FROM ${spec.prefix}_expected; UPDATE ${spec.prefix}_meta SET ready=1 WHERE id=1;`);
  const calls=[];
  const binding={
    prepare(sql){ const q=db.prepare(sql); calls.push(sql);
      return {
        async first(){return q.get()||null;},
        bind(...args){return {async all(){return {results:q.all(...args)}}}}
      };
    }
  };
  return {db,calls,env:{DB:binding},projected:{DB:binding,WTR_P3_PROJECTION_MODE:spec.mode}};
}
const first={startDay:"2026-12-25",endDay:"2026-12-31",cursorDay:"",cursorRowid:0};
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));
test("MS042 default branch byte-equivalent behavior and call count",async()=>{
  const f=fixture();try{
    const old=await legacy(f.env,"A",first);
    assert.equal(f.calls.length,2);f.calls.length=0;
    same(await candidate(f.env,"A",first),old);
    assert.equal(f.calls.length,2);
  }finally{f.db.close();}
});
test("MS042 opted-in indexed first and continuation pages match original parser",async()=>{
  const f=fixture();try{
    let cursor=first,total=0;
    for(let i=0;i<4;i++){
      const old=await legacy(f.env,"A",cursor); f.calls.length=0;
      const p=await candidate(f.projected,"A",cursor);same(p,old);assert.equal(f.calls.length,1);
      total+=p.length;
      if(!p.length)break;
      cursor={...first,cursorDay:p.at(-1).businessDay,cursorRowid:p.at(-1).cursorRowid};
    }
    assert.equal(total,61);
  }finally{f.db.close();}
});
test("MS042 dirty or missing readiness fails closed, never falls through to heavy query",async()=>{
  const f=fixture();try{
    f.db.exec(`UPDATE ${spec.prefix}_meta SET ready=0 WHERE id=1`);
    await assert.rejects(candidate(f.projected,"A",first),{code:"P3_PROJECTION_NOT_READY"});
    assert.equal(f.calls.length,1);f.calls.length=0;
    f.db.exec(`UPDATE ${spec.prefix}_meta SET ready=1; UPDATE ms_route_latest_meta SET ready=0`);
    await assert.rejects(candidate(f.projected,"A",first),{code:"P3_PROJECTION_NOT_READY"});
    assert.equal(f.calls.length,1);
  }finally{f.db.close();}
});
test("MS042 true zero distinct from malformed/truncated wire response",async()=>{
  const f=fixture();try{
    same(await candidate(f.projected,"Z",first),[]);
    for(const records of [[],null,[{ready:1,latest_rowid:null,route_id:"unexpected",business_day:null,payload_json:null,page_count:0}],
      [{ready:1,latest_rowid:0,route_id:"R0",business_day:"2026-12-31",payload_json:"{}",page_count:1}],
      [{ready:1,latest_rowid:1,route_id:"R0",business_day:"2026-12-31",payload_json:"{}",page_count:2}]]){
      let calls=0;
      const env={WTR_P3_PROJECTION_MODE:spec.mode,DB:{prepare(){calls++;return {bind(){return {async all(){return {results:records}}}}}}}};
      await assert.rejects(candidate(env,"A",first),/P3_PROJECTION_(NOT_READY|PAGE_INVALID|PAGE_COUNT_MISMATCH)/);
      assert.equal(calls,1);
    }
  }finally{f.db.close();}
});
