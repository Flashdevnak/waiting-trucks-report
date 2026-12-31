#!/usr/bin/env python3
"""Review-only local intake gate for an independently authorized, normalized
standalone SQLite copy. Never exports, restores WAL, writes to the input,
contacts a provider, or proves remote provenance by itself."""
import argparse
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import sqlite3
import tempfile

REQUIRED={"ms_route_history","ms_route_latest","ms_route_latest_meta","ms_route_registry"}
HEX=re.compile(r"^[a-f0-9]{64}$")
class IntakeBlocked(ValueError): pass

def require(condition,reason):
    if not condition:raise IntakeBlocked(reason)

def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""): h.update(block)
    return h.hexdigest()

def normalized(path,receipt,authority_manifest):
    for p in (path,receipt,authority_manifest):
        require(p.is_file() and not p.is_symlink(),"INPUT_NOT_REGULAR_LOCAL_FILE")
    # Receipt contains only an independent provenance claim; this tool verifies
    # its binding/hash, not signature or external authorization.
    r=json.loads(receipt.read_text())
    require(r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1","RECEIPT_FORMAT")
    require(r.get("scope")=="CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT","NOT_CURRENT_COMPLETE_SCOPE")
    require(r.get("wal_disposition") in {"VERIFIED_APPLIED_AND_CHECKPOINTED","VERIFIED_NO_LOG_REQUIRED"},"WAL_DISPOSITION_UNVERIFIED")
    require(isinstance(r.get("snapshot_watermark"),str) and 0<len(r["snapshot_watermark"])<=200,"WATERMARK_REQUIRED")
    t=r.get("captured_at_utc")
    require(isinstance(t,str) and t.endswith("Z"),"CAPTURE_UTC_REQUIRED")
    try: datetime.datetime.fromisoformat(t.replace("Z","+00:00"))
    except (ValueError,TypeError):raise IntakeBlocked("CAPTURE_UTC_INVALID") from None
    for k in ["normalized_sha256","authority_manifest_sha256"]:
        require(isinstance(r.get(k),str) and HEX.fullmatch(r[k]) is not None,"MISSING_SHA256")
    require(digest(authority_manifest)==r["authority_manifest_sha256"],"AUTHORITY_MANIFEST_HASH_MISMATCH")
    require(type(r.get("size_bytes")) is int and r["size_bytes"]==path.stat().st_size,"FILE_SIZE_MISMATCH")
    # Refuse even empty sidecars: do not use immutable=1 with unmerged WAL/log.
    def no_sidecars():
        require(not any(pathlib.Path(str(path)+s).exists() for s in ("-wal","-shm","-journal","-log")),"UNRESOLVED_SIDECAR")
    no_sidecars()
    require(digest(path)==r["normalized_sha256"],"COPY_HASH_MISMATCH")
    with path.open("rb") as f: require(f.read(16)==b"SQLite format 3\x00","NOT_SQLITE_FORMAT")
    # No write connection to supplied file. immutable only after sidecar gate
    # and pinned standalone snapshot; free-space estimate for working copy.
    require(shutil.disk_usage(path.parent).free>=4*path.stat().st_size+64*1024*1024,"INSUFFICIENT_WORKSPACE")
    source=sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    try:
        source.execute("PRAGMA query_only=ON")
        tables={x[0] for x in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require(REQUIRED<=tables,"MISSING_REQUIRED_HISTORY_TABLE")
        require(source.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"INTEGRITY_FAILED")
        require(source.execute("SELECT ready FROM ms_route_latest_meta WHERE id=1").fetchone()==(1,),"LATEST_POINTER_NOT_READY")
        # Check exact valid history latest pointer including same-time rowid.
        # Offline only: scan this local authorized copy; no source I/O/SQL.
        mismatches=source.execute("""WITH ranked AS (
          SELECT hub,route_id,rowid AS history_rowid,snapshot_at,
           ROW_NUMBER() OVER(PARTITION BY hub,route_id ORDER BY snapshot_at DESC,rowid DESC) AS n
          FROM ms_route_history WHERE json_valid(payload_json)=1),
         winners AS (SELECT hub,route_id,history_rowid,snapshot_at FROM ranked WHERE n=1),
         missing AS (SELECT * FROM winners EXCEPT SELECT hub,route_id,history_rowid,snapshot_at FROM ms_route_latest),
         extra AS (SELECT hub,route_id,history_rowid,snapshot_at FROM ms_route_latest EXCEPT SELECT * FROM winners)
         SELECT (SELECT count(*) FROM missing)+(SELECT count(*) FROM extra)""").fetchone()[0]
        require(mismatches==0,"LATEST_POINTER_MISMATCH")
        counts=source.execute("SELECT (SELECT COUNT(*) FROM ms_route_history),(SELECT COUNT(*) FROM ms_route_latest)").fetchone()
        require(counts[0]>0,"EMPTY_HISTORY_SCOPE")
    finally:source.close()
    no_sidecars()
    require(path.stat().st_size==r["size_bytes"] and digest(path)==r["normalized_sha256"],"INPUT_CHANGED")
    return {"status":"LOCAL_BYTE_AND_HISTORY_POINTER_PREFLIGHT_PASS","sha256":r["normalized_sha256"],
            "size_bytes":r["size_bytes"],"history_rows":counts[0],"latest_rows":counts[1],
            "exact_latest_pointer_parity":True,"integrity_check":"ok","input_unchanged":True,
            "remote_provenance_independently_verified":False,"full_migration_completeness_verified":False,
            "provider_calls":0,"source_writes":0,"activation_authorized":False}

def self_test():
    tests=0
    with tempfile.TemporaryDirectory(prefix="wtr-ms033-intake-test-") as tmp:
        root=pathlib.Path(tmp);dbp=root/"fixture.sqlite";receipt=root/"receipt.json";authority=root/"authority.json"
        authority.write_text('{"scope":"SYNTHETIC_SELF_TEST_ONLY"}')
        def create_fixture(bad_pointer=False,not_ready=False):
            if dbp.exists():dbp.unlink()
            with sqlite3.connect(dbp) as db:
                db.executescript("""
                CREATE TABLE ms_route_history(hub TEXT,route_id TEXT,snapshot_at TEXT,payload_json TEXT);
                CREATE TABLE ms_route_latest(hub TEXT,route_id TEXT,history_rowid INTEGER,snapshot_at TEXT);
                CREATE TABLE ms_route_latest_meta(id INTEGER,ready INTEGER);
                CREATE TABLE ms_route_registry(hub TEXT,route_id TEXT);
                INSERT INTO ms_route_history VALUES('SYNTH','r1','2026-12-30T01:00:00Z','{}');
                INSERT INTO ms_route_history VALUES('SYNTH','r1','2026-12-30T01:00:00Z','{}');
                INSERT INTO ms_route_history VALUES('SYNTH','r1','2026-12-30T01:00:01Z','{broken');
                INSERT INTO ms_route_registry VALUES('SYNTH','r1');
                """)
                db.execute("INSERT INTO ms_route_latest VALUES('SYNTH','r1',?,'2026-12-30T01:00:00Z')",(1 if bad_pointer else 2,))
                db.execute("INSERT INTO ms_route_latest_meta VALUES(1,?)",(0 if not_ready else 1,))
            return {"format":"WTR_MS033_NORMALIZED_COPY_V1","scope":"CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT",
             "wal_disposition":"VERIFIED_NO_LOG_REQUIRED","capture_kind":"SYNTHETIC_SELF_TEST_ONLY",
             "snapshot_watermark":"synthetic-only","captured_at_utc":"2026-12-31T00:00:00Z",
             "normalized_sha256":digest(dbp),"size_bytes":dbp.stat().st_size,"authority_manifest_sha256":digest(authority)}
        def write(r):receipt.write_text(json.dumps(r))
        def check(r,reason=None):
            nonlocal tests
            write(r)
            try:
                out=normalized(dbp,receipt,authority)
                assert reason is None and out["activation_authorized"] is False
            except IntakeBlocked as e:
                assert reason==str(e),(reason,str(e))
            tests+=1
        r=create_fixture();check(r)
        check({**r,"scope":"ARCHIVE_PART"},"NOT_CURRENT_COMPLETE_SCOPE")
        check({**r,"wal_disposition":"UNVERIFIED"},"WAL_DISPOSITION_UNVERIFIED")
        check({**r,"normalized_sha256":"0"*64},"COPY_HASH_MISMATCH")
        check({**r,"authority_manifest_sha256":"0"*64},"AUTHORITY_MANIFEST_HASH_MISMATCH")
        check({**r,"snapshot_watermark":""},"WATERMARK_REQUIRED")
        check({**r,"captured_at_utc":"invalidZ"},"CAPTURE_UTC_INVALID")
        check({**r,"size_bytes":0},"FILE_SIZE_MISMATCH")
        for s in ("-wal","-shm","-journal","-log"):
            side=pathlib.Path(str(dbp)+s);side.touch()
            check(r,"UNRESOLVED_SIDECAR");side.unlink()
        check(create_fixture(bad_pointer=True),"LATEST_POINTER_MISMATCH")
        check(create_fixture(not_ready=True),"LATEST_POINTER_NOT_READY")
    print(json.dumps({"self_test":"PASS","asserted_cases":tests,"scope":"SYNTHETIC_INTAKE_GATE_ONLY","provider_calls":0,"source_writes":0}))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--snapshot",type=pathlib.Path)
    ap.add_argument("--receipt",type=pathlib.Path)
    ap.add_argument("--authority-manifest",type=pathlib.Path)
    a=ap.parse_args()
    try:
        if a.self_test and not any((a.snapshot,a.receipt,a.authority_manifest)):self_test()
        elif not a.self_test and all((a.snapshot,a.receipt,a.authority_manifest)):print(json.dumps(normalized(a.snapshot,a.receipt,a.authority_manifest),indent=2))
        else:ap.error("Use either --self-test or all 3 local input paths")
    except IntakeBlocked as e:
        print(json.dumps({"status":"BLOCKED","reason":str(e),"activation_authorized":False}))
        raise SystemExit(2)
