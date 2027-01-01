#!/usr/bin/env python3
"""Consistency-check the sanitized MS046 archive receipt, never fetch raw data."""
import collections
import json
import pathlib
import re
import sys

HEX=re.compile(r"^[a-f0-9]{64}$")
KEY=re.compile(r"^2026-(?:0[1-9]|1[0-2])/[A-Za-z0-9_]+/[0-9]+\.jsonl\.gz$")
MANIFEST="57ada191f09613a9ae4ba7c625cb15b8468e37cea8b6618fdd7f2ad514fc52b1"
SOURCE="a452e7c4e23e0adbc1d8798a9ea758ffcbb0f3fd3ec8452b7fca15bb35b0b70b"
def require(ok,code):
    if not ok:raise ValueError(code)

def verify(r):
    m,a=r["manifest"],r["archive"]
    require(m["object_body_sha256"]==MANIFEST and m["internal_original_source_sha256"]==SOURCE
            and m["identity_bound"] is True,"MANIFEST_IDENTITY")
    require(m["bytes"]==16477 and m["parts"]==57 and m["table_count"]==9
            and m["excluded_tables_count"]==9,"MANIFEST_GEOMETRY")
    parts=a["parts"]
    require(len(parts)==57 and all(p["index"]==i for i,p in enumerate(parts))
            and len({p["key"] for p in parts})==57,"PART_IDENTITY_OR_COUNT")
    sums=collections.defaultdict(lambda:[0,0,0,0])
    for p in parts:
        require(KEY.fullmatch(p["key"]) and p["status"]=="PASS"
                and HEX.fullmatch(p["expected_compressed_sha256"])
                and HEX.fullmatch(p["expected_raw_sha256"])
                and p["compressed_sha256_match"] is True and p["raw_sha256_match"] is True
                and p["final_newline_verified"] is True,"PART_HASH_OR_LINE_DISPOSITION")
        nums=[p[k] for k in ("rows","compressed_bytes","raw_bytes")]
        require(all(type(n) is int and n>0 for n in nums),"PART_SIZE_OR_ROW_COUNT")
        s=sums[p["key"].split("/")[1]]
        for i,n in enumerate([1,*nums]):s[i]+=n
    require(len(sums)==9,"TABLE_COUNT")
    tables=a["table_parity"]
    require(len(tables)==9 and set(sums)=={t["table"] for t in tables},"TABLE_IDENTITY")
    for t in tables:
        count,rows,b,raw=sums[t["table"]]
        require((count,rows,b,raw)==(t["parts"],t["actual_verified_archive_rows"],
                 t["compressed_bytes"],t["raw_bytes"]),"TABLE_RECEIPT_SUM")
        require(t["source_manifest_rows"]==t["hot_manifest_rows"]+t["archive_manifest_rows"]
                and rows==t["archive_manifest_rows"] and t["source_equals_hot_plus_archive"] is True,
                "TABLE_COUNT_RECONCILIATION")
    totals=tuple(sum(s[i] for s in sums.values()) for i in range(4))
    require(totals==(57,842484,182883444,1281851348)
            and totals==(a["verified_parts"],a["rows"],a["compressed_bytes"],a["raw_bytes"])
            and a["failed_parts"]==0 and a["all_hashes_and_line_counts_matched"] is True,
            "ARCHIVE_TOTALS")
    require(r["r2_config"]["storage_classes"]=={"Standard":58}
            and r["r2_config"]["listed_objects"]==58
            and r["r2_config"]["total_listed_bytes"]==totals[2]+m["bytes"],
            "R2_LIST_TOTAL")
    require(r["calls"]["archive_part_gets"]==57 and r["calls"]["r2_object_gets"]==60
            and r["calls"]["manifest_gets"]==3 and r["calls"]["r2_list_objects"]==1
            and all(r["calls"][k]==0 for k in ("r2_object_writes","d1_sql","d1_restore","provider_mutations","new_paid_commitments")),
            "READ_ONLY_CALL_BOUNDARY")
    require(r["d1"]["listed"]==5 and len(r["d1"]["project"])==4
            and all(x["current_bookmark_status"]=="RETURNED" for x in r["d1"]["project"])
            and sum(x.get("historical_bookmark_status")=="RETURNED" for x in r["d1"]["project"])==1
            and r["d1"]["restore_invoked"] is False,"BOOKMARK_RECEIPT")
    require(a["raw_records_returned_or_persisted"] is False
            and a["full_typed_row_restore_done"] is False
            and r["current_turso_snapshot"]=="NOT_RECEIVED"
            and r["activation_authorized"] is False and r["production"]=="RELEASE HOLD",
            "SCOPE_PROMOTION_FORBIDDEN")
    return {"status":"SANITIZED_RECEIPT_CONSISTENCY_PASS","parts":totals[0],
            "tables":len(sums),"rows":totals[1],"compressed_bytes":totals[2],"raw_bytes":totals[3],
            "provider_receipt_signature_verified":False,
            "current_source_or_full_restore_verified":False,"activation_authorized":False}

if __name__=="__main__":
    try:
        path=pathlib.Path(__file__).with_name("archive-verification.json")
        print(json.dumps(verify(json.loads(path.read_text())),sort_keys=True))
    except (ValueError,KeyError,TypeError,OSError):
        print(json.dumps({"status":"BLOCKED_RECEIPT_INVALID","activation_authorized":False}))
        sys.exit(2)
