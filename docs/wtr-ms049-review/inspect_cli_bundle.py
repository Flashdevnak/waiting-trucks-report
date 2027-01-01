#!/usr/bin/env python3
"""Offline Turso CLI v1.0.34 SQLite export format/receipt binding gate.
Does not export, authenticate external assertions, mint tokens, open SQLite,
modify input, normalize, contact providers or authorize migration.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import struct
import time
import types
import zlib

DOCS=Path(__file__).resolve().parent.parent
PIN="b99f8d05cb85001e1c198b8666258c9b35c5d69a71160f7d8ac142c9da974290"
MAX_BYTES=4*1024**3
FRAME_BYTES=4120
class Blocked(ValueError):pass
def need(ok,code):
    if not ok:raise Blocked(code)
def normalizer():
    p=DOCS/"wtr-ms034-review/normalize_export.py"
    b=p.read_bytes()
    need(hashlib.sha256(b).hexdigest()==PIN,"NORMALIZER_PIN")
    m=types.ModuleType("wtr_ms049_normalizer");m.__file__=str(p)
    exec(compile(b,str(p),"exec"),m.__dict__)
    m.MAX_BYTES=MAX_BYTES
    return m
def unique_json(p,max_bytes):
    need(0<p.stat().st_size<=max_bytes,"METADATA_SIZE")
    def pairs(xs):
        d={}
        for k,v in xs:
            need(k not in d,"DUPLICATE_JSON_KEY");d[k]=v
        return d
    try:return json.loads(p.read_bytes(),object_pairs_hook=pairs)
    except (ValueError,UnicodeError) as e:
        if isinstance(e,Blocked):raise
        raise Blocked("INVALID_JSON") from None
def uint(v):
    return type(v) is int and 0<=v<=0xffffffff
def parse_info(p):
    m=unique_json(p,4096)
    need(isinstance(m,dict) and set(m)=={"hash","version","durable_frame_num","generation"},"CLI_INFO_SCHEMA")
    need(all(uint(m[k]) for k in m) and m["version"]==0,"CLI_INFO_VERSION_OR_RANGE")
    expected=zlib.crc32(struct.pack("<III",m["version"],m["durable_frame_num"],m["generation"]))
    need(expected==m["hash"],"CLI_INFO_CRC")
    return m

def frozen(n,p):
    n.regular(p);n.private_dir(p.parent)
    st=p.stat()
    need(st.st_uid==os.getuid() and st.st_nlink==1 and st.st_mode&0o077==0,
         "PRIVATE_FROZEN_FILE_REQUIRED")
    need(0<st.st_size<=MAX_BYTES,"IMAGE_BOUND")
    return st.st_size,st.st_mtime_ns,st.st_ino,st.st_dev

def scan(n,base,wal,info,seconds=1800):
    start=time.monotonic()
    files=(base,wal,info)
    before={p:frozen(n,p) for p in files}
    need(len({(st[2],st[3]) for st in before.values()})==3,"INPUT_ALIAS")
    need(not any(n.exists(Path(str(base)+s)) for s in n.SIDES[1:]),"UNRESOLVED_SIDECAR")
    meta_hash=n.digest(info)
    m=parse_info(info)
    p=n.page_size(base)
    need(p==4096,"CLI_PAGE_SIZE")
    with base.open("rb") as b:
        b.seek(18);need(b.read(2)==b"\x02\x02","BASE_NOT_WAL_MODE")
    size=before[wal][0]
    need(size>=32 and (size-32)%FRAME_BYTES==0,"CLI_WAL_GEOMETRY")
    count=(size-32)//FRAME_BYTES
    need(count==m["durable_frame_num"],"CLI_LOCAL_FRAME_COUNT_MISMATCH")
    cap=min(MAX_BYTES//p,before[base][0]//p+count)
    last=0;wal_hash=hashlib.sha256()
    base_hash=n.digest(base)
    with wal.open("rb") as f:
        head=f.read(32);wal_hash.update(head);magic,version,page,seq,salt1,salt2,c0,c1=struct.unpack(">8I",head)
        need((magic,version,page,seq)==(0x377f0682,3007000,4096,0),"CLI_WAL_HEADER")
        state=n.checksum(head[:24],"<")
        need(state==(c0,c1),"CLI_WAL_HEADER_CHECKSUM")
        for i in range(1,count+1):
            if i%1024==1:need(time.monotonic()-start<seconds,"LOCAL_SCAN_TIME_BOUND")
            h=f.read(24);data=f.read(4096)
            need(len(h)==24 and len(data)==4096,"CLI_WAL_TRUNCATED")
            wal_hash.update(h);wal_hash.update(data)
            pg,committed,sa,sb,ca,cb=struct.unpack(">6I",h)
            need(0<pg<=cap and committed<=cap,"CLI_WAL_PAGE_BOUND")
            need((sa,sb)==(salt1,salt2),"CLI_WAL_SALT")
            state=n.checksum(data,"<",n.checksum(h[:8],"<",state))
            need(state==(ca,cb),"CLI_WAL_FRAME_CHECKSUM")
            if committed:last=i
        need(f.read(1)==b"","CLI_WAL_TRAILING")
    need(count==last,"CLI_UNCOMMITTED_TAIL")
    need(before=={p:frozen(n,p) for p in files} and n.digest(info)==meta_hash,"INPUT_CHANGED")
    need(not any(n.exists(Path(str(base)+s)) for s in n.SIDES[1:]),"UNRESOLVED_SIDECAR")
    return {"_private_hashes":{"base":base_hash,"wal":wal_hash.hexdigest(),"info":meta_hash},"generation":m["generation"],"frame_count":count,"last_commit_frame":last,
            "wal_header_only":count==0,"base_size_bytes":before[base][0],"wal_size_bytes":size,
            "local_cli_crc_and_wal_structure_pass":True,"provider_terminal_verified_by_tool":False,
            "provider_provenance_verified_by_tool":False,"activation_authorized":False,
            "normalization_run":False,"source_writes":0,"provider_calls":0}

def bind(n,base,wal,info,result,receipt,authority,pin_receipt,pin_authority):
    # No fabricated receipt or terminal count. This checks binding to an
    # authority supplied by an independent authorized source; authenticity
    # and the actual provider terminal observation must be established
    # outside this utility, not by reading local CLI metadata.
    files=(base,wal,info,receipt,authority)
    before={p:frozen(n,p) for p in files}
    need(len({(st[2],st[3]) for st in before.values()})==5,"INPUT_ALIAS")
    need(all(isinstance(x,str) and n.HEX.fullmatch(x) for x in (pin_receipt,pin_authority)),"INDEPENDENT_PINS_REQUIRED")
    need(n.digest(receipt)==pin_receipt and n.digest(authority)==pin_authority,"INDEPENDENT_PIN_MISMATCH")
    r=unique_json(receipt,65536)
    need(isinstance(r,dict),"RECEIPT_SCHEMA")
    ev=r.get("independent_cli_terminal_evidence")
    need(isinstance(ev,dict) and ev.get("format")=="WTR_MS049_INDEPENDENT_TERMINAL_V1"
         and ev.get("provider_terminal_confirmed") is True
         and isinstance(ev.get("provider_observation_reference"),str)
         and 0<len(ev["provider_observation_reference"])<=500,
         "INDEPENDENT_PROVIDER_TERMINAL_REQUIRED")
    need(type(ev.get("provider_committed_frame")) is int
         and ev["provider_committed_frame"]==result["frame_count"]
         and ev.get("generation")==str(result["generation"])
         and ev.get("snapshot_watermark")==r.get("snapshot_watermark")
         and ev.get("cli_info_sha256")==n.digest(info),"INDEPENDENT_TERMINAL_BINDING_MISMATCH")
    need(result["frame_count"]>0,"HEADER_ONLY_NEEDS_SEPARATE_STANDALONE_AUTHORITY")
    hashes=result["_private_hashes"]
    need(isinstance(r.get("base"),dict) and isinstance(r.get("wal"),dict)
         and r["base"].get("sha256")==hashes["base"] and r["wal"].get("sha256")==hashes["wal"]
         and ev["cli_info_sha256"]==hashes["info"],"SCAN_RECEIPT_BYTE_MISMATCH")
    need(r.get("generation")==str(result["generation"])
         and r.get("frame_count")==result["frame_count"]
         and r.get("last_commit_frame")==result["last_commit_frame"],"CLI_RECEIPT_MISMATCH")
    # Header-only even with an independent declaration still cannot be
    # passed to MS034 as WAL_EXPORTED; preserve originals and obtain a
    # separately independently bound standalone input, not an amputated log.
    checked,found=n.load_receipt(receipt,authority,base,False)
    need(found==wal and checked["log_state"]=="WAL_EXPORTED","MS034_WRONG_LOG")
    # Bind all file bytes through the normalizer, then verify metadata/stats
    # again. This is a frozen-file gate, not concurrent-writer isolation.
    need(n.digest(receipt)==pin_receipt and n.digest(authority)==pin_authority
         and n.digest(info)==ev["cli_info_sha256"],"INDEPENDENT_PIN_CHANGED")
    need(before=={p:frozen(n,p) for p in files},"INPUT_CHANGED")
    result["independent_receipt_binding_pass"]=True
    result["status"]="LOCAL_FORMAT_AND_EXTERNAL_RECEIPT_BINDING_PASS_NOT_PROVENANCE"
    return result

def run(base,receipt=None,authority=None,pin_receipt=None,pin_authority=None):
    n=normalizer()
    info=Path(str(base)+"-info");wal=Path(str(base)+"-wal")
    result=scan(n,base,wal,info)
    auth=(receipt,authority,pin_receipt,pin_authority)
    need(not any(x is not None for x in auth) or all(x is not None for x in auth),"PARTIAL_AUTHORITY_ARGUMENTS")
    if receipt is not None:return bind(n,base,wal,info,result,receipt,authority,pin_receipt,pin_authority)
    result["independent_receipt_binding_pass"]=False
    result["status"]="LOCAL_CLI_FORMAT_ONLY_PROVIDER_TERMINAL_UNVERIFIED"
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",required=True,type=Path)
    p.add_argument("--receipt",type=Path);p.add_argument("--authority",type=Path)
    p.add_argument("--expected-receipt-sha256");p.add_argument("--expected-authority-sha256")
    a=p.parse_args()
    try:
        result=run(a.base,a.receipt,a.authority,a.expected_receipt_sha256,a.expected_authority_sha256)
    except Exception as e:
        print(json.dumps({"status":"BLOCKED","reason":str(e) if isinstance(e,Blocked) else "PRIVATE_INPUT_OR_RECEIPT_FAILURE",
                          "activation_authorized":False,"provider_calls":0,"source_writes":0},sort_keys=True));return 2
    # Generation is private provenance; omit from public stdout. Never emit
    # any path, hash, source identity, row data or credentials.
    result.pop("generation",None);result.pop("_private_hashes",None)
    print(json.dumps(result,sort_keys=True));return 0
if __name__=="__main__":raise SystemExit(main())
