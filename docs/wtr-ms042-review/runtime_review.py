#!/usr/bin/env python3
"""Produce a local review-only JS candidate/spec to stdout, never write runtime."""
import json
from p3_projection import source,P3_BLOB,SCHEMA_BLOBS,DDL,PREFIX,page_sql

PATH=".github/dev-tools/bus-time-hot-lane-v14-runtime.mjs"
START="  async function readP3Candidates(env, hub, checkpoint) {"
END="\n  async function persistP3Evidence"
MODE="QUALIFIED_P3_PROJECTION_V1"

def build():
    runtime=source(PATH,P3_BLOB)
    assert runtime.count(START)==1 and runtime.count(END)==1
    first=runtime.index(START);last=runtime.index(END,first)
    original=runtime[first:last]
    parse=original[original.index("    return (result?.results || []).map"):original.rindex("\n  }")]
    gate=f'''
    // MS042 REVIEW ONLY: existing legacy path remains default. The indexed
    // lane requires a separately qualified projection + explicit activation.
    if (env.WTR_P3_PROJECTION_MODE === {json.dumps(MODE)}) {{
      const hasCursor = Boolean(checkpoint.cursorDay);
      const sql = hasCursor ? {json.dumps(page_sql(True))} : {json.dumps(page_sql(False))};
      const bindings = hasCursor
        ? [hub, checkpoint.startDay, checkpoint.endDay, checkpoint.cursorDay, checkpoint.cursorRowid, BUS_TIME_P3_MAX_ROWS_PER_CYCLE]
        : [hub, checkpoint.startDay, checkpoint.endDay, BUS_TIME_P3_MAX_ROWS_PER_CYCLE];
      const reply = await env.DB.prepare(sql).bind(...bindings).all();
      const records = reply?.results;
      const reject = (code) => {{ throw Object.assign(new Error(code), {{code}}); }};
      if (!Array.isArray(records) || records.length === 0 || records.length > BUS_TIME_P3_MAX_ROWS_PER_CYCLE ||
          records.some(x => !x || Number(x.ready) !== 1))
        reject("P3_PROJECTION_NOT_READY");
      const expectedCount = records[0].latest_rowid === null ? 0 : records.length;
      if (records.some(x => x.page_count === null || x.page_count === undefined || Number(x.page_count) !== expectedCount))
        reject("P3_PROJECTION_PAGE_COUNT_MISMATCH");
      if (records[0].latest_rowid === null) {{
        if (records.length !== 1 || records[0].route_id !== null ||
            records[0].business_day !== null || records[0].payload_json !== null)
          reject("P3_PROJECTION_PAGE_INVALID");
        return [];
      }}
      if (records.some(x => !Number.isSafeInteger(Number(x.latest_rowid)) ||
          Number(x.latest_rowid) <= 0 || typeof x.route_id !== "string" || !x.route_id ||
          typeof x.business_day !== "string" || typeof x.payload_json !== "string"))
        reject("P3_PROJECTION_PAGE_INVALID");
      const result = {{results: records}};
'''+ "\n".join("  "+line for line in parse.splitlines()) + '''
    }
'''
    patched=original.replace(START,START+gate,1)
    assert original[original.index("\n    const meta ="):] == patched[patched.index("\n    const meta ="):]
    candidate=runtime[:first]+patched+runtime[last:]
    assert candidate[:first]==runtime[:first] and candidate[first+len(patched):]==runtime[last:]
    return {
        "candidate_runtime":candidate, "original_function":original,
        "candidate_function":patched,
        "mode":MODE,"ddl":DDL,"prefix":PREFIX,
        "schema":"\n".join(source("worker/migrations/"+name,sha) for name,sha in SCHEMA_BLOBS.items()),
    }

if __name__=="__main__":
    print(json.dumps(build(),ensure_ascii=False))
