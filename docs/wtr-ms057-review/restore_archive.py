#!/usr/bin/env python3
"""Historical archive-only SQLite recovery, offline on authorized private POSIX host.
Never a current/source DB restore. No provider, credentials, upload or live writes.
"""
import argparse
import collections
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys

CONTRACT = Path(__file__).with_name("archive-contract.json")
PART = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])/[a-z0-9_]+/[0-9]{4}\.jsonl\.gz\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
INTEGER = re.compile(r"(?:0|-?[1-9][0-9]*)\Z")
MAX_COMP = 6*1024**2
MAX_RAW = 34*1024**2
JSON_COLS = {"ms_route_history":"payload_json", "ms_proof_events":"snapshot_json",
             "ms_proof_details_v2":"time_tables_json", "ms_proof_snapshots":"rows_json"}

class Blocked(Exception):
    pass

def need(ok, code):
    if not ok:
        raise Blocked(code)

def unique_json(pairs):
    out = {}
    for k,v in pairs:
        need(k not in out,"DUPLICATE_JSON_KEY")
        out[k] = v
    return out

def reject_constant(_):
    raise Blocked("NONSTANDARD_JSON")

def parse(raw, strict=True):
    return json.loads(raw, object_pairs_hook=unique_json if strict else None,
                      parse_constant=reject_constant)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def quote(name):
    need(re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*",name) is not None,"IDENTIFIER")
    return '"' + name + '"'

def private_dir(path):
    p = Path(os.path.abspath(path))
    need(p.resolve() == p and p.is_dir(),"UNSAFE_DIRECTORY")
    s = p.stat()
    need(s.st_uid == os.getuid() and stat.S_IMODE(s.st_mode) == 0o700,"DIRECTORY_MODE")
    need(all(not (a/".git").exists() and not (a/".git").is_symlink()
             for a in (p,*p.parents)),"GIT_TREE_DENIED")
    return p

def private_bytes(root, rel, n, pin):
    # Resolve every parent inside the owner-only tree and deny aliases.
    p = root / rel
    need(p.resolve() == p and p.is_relative_to(root),"UNSAFE_PATH")
    for parent in p.parents:
        if parent == root:
            break
        s = parent.lstat()
        need(stat.S_ISDIR(s.st_mode) and s.st_uid == os.getuid() and
             stat.S_IMODE(s.st_mode) == 0o700,"PART_DIRECTORY_MODE")
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s = os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and
             stat.S_IMODE(s.st_mode) == 0o600 and s.st_nlink == 1,"UNSAFE_INPUT")
        need(s.st_size == n,"BYTE_LENGTH")
        b = f.read(n+1)
        t = os.fstat(f.fileno())
        need((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns) ==
             (t.st_dev,t.st_ino,t.st_size,t.st_mtime_ns,t.st_ctime_ns),"INPUT_CHANGED")
    need(len(b) == n and sha(b) == pin,"BYTE_HASH")
    return b

def manifest(root,c):
    data = private_bytes(root,"manifest.json",c["manifest_bytes"],c["manifest_sha256"])
    m = parse(data.decode("utf-8","strict"))
    need(set(m) == {"bucket","excludedTables","parts","schemaVersion","sourceSha256","tables"},"MANIFEST_FIELDS")
    need(m["schemaVersion"] == c["schema_version"] and m["sourceSha256"] == c["source_sha256"],"MANIFEST_ID")
    need(set(m["tables"]) == set(c["tables"]),"TABLE_SET")
    for t,v in c["tables"].items():
        need(m["tables"][t] == {k:v[k] for k in ("columns","source","hot","archived")} and
             v["source"] == v["hot"] + v["archived"],"TABLE_CONTRACT")
    seen = set()
    rows,counts = collections.Counter(),collections.Counter()
    compressed = raw = 0
    need(isinstance(m["parts"],list) and len(m["parts"]) == c["parts"],"PART_COUNT")
    for p in m["parts"]:
        need(set(p) == {"key","bytes","rawBytes","rows","sha256","rawSha256"},"PART_FIELDS")
        k=p["key"]
        need(isinstance(k,str) and PART.fullmatch(k) and k not in seen,"PART_KEY")
        seen.add(k)
        t=k.split("/")[1]
        need(t in c["tables"],"PART_TABLE")
        need(all(type(p[i]) is int for i in ("bytes","rawBytes","rows")) and
             0 < p["bytes"] <= MAX_COMP and 0 < p["rawBytes"] <= MAX_RAW and
             0 < p["rows"] <= c["rows"],"PART_BOUND")
        need(all(isinstance(p[i],str) and HEX.fullmatch(p[i]) for i in ("sha256","rawSha256")),"PART_HASH_FIELD")
        rows[t]+=p["rows"];counts[t]+=1;compressed+=p["bytes"];raw+=p["rawBytes"]
    need(sum(rows.values()) == c["rows"] and compressed == c["compressed_bytes"] and raw == c["raw_bytes"],"TOTAL_CONTRACT")
    need(all(rows[t]==v["archived"] and counts[t]==v["parts"] for t,v in c["tables"].items()),"TABLE_TOTAL")
    actual=set()
    for path in root.rglob("*"):
        need(not path.is_symlink(),"SYMLINK_INPUT")
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
        else:
            need(path.is_dir(),"UNEXPECTED_INPUT_TYPE")
    need(actual == seen | {"manifest.json"},"INPUT_INVENTORY")
    return m["parts"]

def atom(a):
    need(isinstance(a,list) and 1 <= len(a) <= 2,"ATOM_SHAPE")
    kind=a[0]
    if kind=="null":
        need(len(a)==1 or a[1] is None,"NULL_ENCODING")
        return None
    need(len(a)==2 and isinstance(a[1],str),"ATOM_VALUE")
    v=a[1]
    if kind=="integer_decimal":
        need(len(v)<=20 and INTEGER.fullmatch(v),"INTEGER_CANONICAL")
        n=int(v)
        need(-(1<<63)<=n<(1<<63),"INT64_RANGE")
        return n
    need(kind=="text","UNKNOWN_TYPE")
    v.encode("utf-8","strict")
    return v

def iter_part(root,p,contract):
    compressed=private_bytes(root,p["key"],p["bytes"],p["sha256"])
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:
        raw=f.read(p["rawBytes"]+1)
    need(len(raw)==p["rawBytes"] and sha(raw)==p["rawSha256"],"RAW_HASH_OR_BOUND")
    need(raw.endswith(b"\n"),"FINAL_LF")
    t=p["key"].split("/")[1]
    cols=contract["columns"]
    rows=0
    for line in io.BytesIO(raw):
        need(line != b"\n","EMPTY_LINE")
        a=parse(line.decode("utf-8","strict"))
        need(isinstance(a,list) and len(a)==len(cols),"ROW_WIDTH")
        values=tuple(map(atom,a))
        need(type(values[0]) is int and all(type(values[cols.index(k)]) is str for k in contract["pk"]),"KEY_TYPE")
        if t in JSON_COLS:
            s=values[cols.index(JSON_COLS[t])]
            need(type(s) is str,"EMBEDDED_JSON_TYPE")
            j=parse(s,strict=False)
            v=dict(zip(cols,values))
            if t=="ms_route_history":
                need(isinstance(j,dict) and (not j.get("hub") or j["hub"]==v["hub"]) and
                     (not j.get("id") or j["id"]==v["route_id"]),"ROUTE_SCOPE")
            elif t=="ms_proof_events":
                need(isinstance(j,dict) and (not j.get("lineId") or j["lineId"]==v["line_id"]) and
                     (not j.get("proofId") or not v["proof_id"] or j["proofId"]==v["proof_id"]),"EVENT_SCOPE")
            elif t=="ms_proof_snapshots":
                need(isinstance(j,list) and type(v["total_count"]) is int and len(j)==v["total_count"],"SNAPSHOT_COUNT")
        rows+=1
        need(rows<=p["rows"],"ROW_COUNT")
        yield values
    need(rows==p["rows"],"ROW_COUNT")

def schemas(db,c):
    # BLOB affinity (no coercion) preserves TEXT/INTEGER/NULL separately.
    # This is an archive-only schema, NOT original DB schema or runtime.
    for t,v in c["tables"].items():
        cols=v["columns"]
        need(cols[0]=="rowid" and len(set(cols))==len(cols) and all(k in cols[1:] for k in v["pk"]),"COLUMN_CONTRACT")
        fields=['"rowid" INTEGER PRIMARY KEY']+[quote(k)+" BLOB"+(" NOT NULL" if k in v["pk"] else "") for k in cols[1:]]
        fields.append("UNIQUE("+",".join(map(quote,v["pk"]))+")")
        db.execute("CREATE TABLE "+quote(t)+" ("+",".join(fields)+")")

def init_file(p):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    os.close(fd)

def connect_ro(p):
    return sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True)

def integrity(db,c):
    need(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"SQLITE_INTEGRITY")
    for t,v in c["tables"].items():
        need(db.execute("SELECT COUNT(*) FROM "+quote(t)).fetchone()[0]==v["archived"],"SQLITE_COUNT")

def recover(root,out,c, *, test=False):
    root,out=private_dir(root),private_dir(out)
    need(not (root==out or root.is_relative_to(out) or out.is_relative_to(root)),"INPUT_OUTPUT_OVERLAP")
    need(not any(out.iterdir()),"OUTPUT_NOT_EMPTY")
    parts=manifest(root,c)
    need(shutil.disk_usage(out).free >= 4*c["raw_bytes"] + (1024**2 if test else 512*1024**2),"DISK_HEADROOM")
    original=out/"archive-building.partial.sqlite"
    restored=out/"archive-restored.partial.sqlite"
    init_file(original);init_file(restored)
    with contextlib.closing(sqlite3.connect(original)) as db:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA temp_store=MEMORY")
        schemas(db,c)
        db.commit()
        # No ignore/replace: table-wide rowid or tuple conflict fails closed.
        with db:
            for p in parts:
                t=p["key"].split("/")[1]
                v=c["tables"][t]
                s="INSERT INTO "+quote(t)+" VALUES ("+",".join("?" for _ in v["columns"])+")"
                db.executemany(s,iter_part(root,p,v))
        integrity(db,c)
        with contextlib.closing(sqlite3.connect(restored)) as dst:
            db.backup(dst)
            integrity(dst,c)
    # Reopen after backup/close, reread every original compressed part/hash,
    # compare every full typed tuple against both original and recovered SQLite.
    count=0
    with contextlib.closing(connect_ro(original)) as a,contextlib.closing(connect_ro(restored)) as b:
        integrity(a,c);integrity(b,c)
        for p in parts:
            t=p["key"].split("/")[1];v=c["tables"][t]
            q="SELECT "+",".join(map(quote,v["columns"]))+" FROM "+quote(t)+' WHERE "rowid"=?'
            for row in iter_part(root,p,v):
                for db in (a,b):
                    got=db.execute(q,(row[0],)).fetchone()
                    need(got==row and tuple(map(type,got))==tuple(map(type,row)),"TYPED_RESTORE_PARITY")
                count+=1
    need(count==c["rows"],"FINAL_TOTAL")
    manifest(root,c) # exact manifest and inventory pinned again
    # Rename only after successful checks, complete marker emitted last.
    a_final=out/"archive-reconstructed.sqlite"
    b_final=out/"archive-restored.sqlite"
    original.rename(a_final);restored.rename(b_final)
    receipt={"status":"ARCHIVE_ONLY_LOCAL_RESTORE_PASS","rows":count,"parts":len(parts),
             "tables":len(c["tables"]),"exact_typed_rowid_primary_key_parity":True,
             "backup_restore_integrity":True,"historical_archive_only":True,
             "full_source_schema_restored":False,"full_link_closure":False,
             "current_source_verified":False,"provider_restore_performed":False,
             "migration_authorized":False,"production_changed":False,
             "reconstructed_bytes":a_final.stat().st_size,"restored_bytes":b_final.stat().st_size}
    marker=out/"complete.json"
    fd=os.open(marker,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"w") as f:
        json.dump(receipt,f,sort_keys=True);f.write("\n");f.flush();os.fsync(f.fileno())
    return receipt

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archive-dir",required=True,type=Path)
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    os.umask(0o077)
    try:
        result=recover(args.archive_dir,args.out,parse(CONTRACT.read_text()))
    except Blocked as e:
        result={"status":"BLOCKED","reason":str(e),"current_source_verified":False}
    except (OSError,ValueError,sqlite3.Error,KeyError,TypeError,EOFError):
        # Do not print exception text containing private data or paths.
        result={"status":"BLOCKED","reason":"IO_FORMAT_OR_SQLITE","current_source_verified":False}
    print(json.dumps(result,sort_keys=True))
    return 0 if result["status"]=="ARCHIVE_ONLY_LOCAL_RESTORE_PASS" else 2

if __name__=="__main__":
    sys.exit(main())
