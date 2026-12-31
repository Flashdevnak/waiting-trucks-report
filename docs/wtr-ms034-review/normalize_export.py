#!/usr/bin/env python3
"""Offline SQLite export normalization. NEVER invokes a provider, source SQL,
or credential operations. Input must be a private, frozen, authorized export."""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib as P
import re
import shutil
import sqlite3
import stat
import struct
import tempfile

class Blocked(ValueError): pass

def need(ok, code):
    if not ok:
        raise Blocked(code)

HEX = re.compile(r"^[a-f0-9]{64}$")
CURRENT = "CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT"
SYNTHETIC = "SYNTHETIC_SELF_TEST_ONLY"
DEV_IDENTITY = ("flashdevnak", "waiting-trucks-dev-turso-20260902192750")
SIDES = ("-wal", "-shm", "-journal", "-log")
MAX_BYTES = 2 * 1024**3  # review-tool capacity bound, not a provider limit

def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for buf in iter(lambda: f.read(1024*1024), b""):
            h.update(buf)
    return h.hexdigest()

def regular(p):
    need(p.is_file() and not p.is_symlink(), "NOT_REGULAR_INPUT")

def exists(p):
    return os.path.lexists(p)

def private_dir(p):
    need(p.is_dir() and not p.is_symlink(), "PRIVATE_DIRECTORY_REQUIRED")
    need(p.stat().st_uid == os.getuid() and stat.S_IMODE(p.stat().st_mode) == 0o700,
         "PRIVATE_0700_DIRECTORY_REQUIRED")
    need(not any(exists(q/".git") for q in (p.resolve(), *p.resolve().parents)),
         "PRIVATE_DIRECTORY_OUTSIDE_GIT_REQUIRED")

def bound_string(v):
    return isinstance(v, str) and 0 < len(v) <= 200 and bool(v.strip())

def positive_int(v):
    return type(v) is int and v > 0

def binding(p, v):
    regular(p)
    need(isinstance(v, dict), "MISSING_FILE_BINDING")
    need(positive_int(v.get("size_bytes")) and v["size_bytes"] == p.stat().st_size,
         "SIZE_MISMATCH")
    need(isinstance(v.get("sha256"), str) and HEX.fullmatch(v["sha256"]), "BAD_SHA256")
    need(digest(p) == v["sha256"], "HASH_MISMATCH")

def load_receipt(receipt, authority, base, synthetic):
    for p in (receipt, authority, base):
        regular(p)
        private_dir(p.parent)
    need(receipt.stat().st_size <= 65536 and 0 < authority.stat().st_size <= 8*1024**2,
         "METADATA_SIZE_BOUND")
    try:
        r = json.loads(receipt.read_text())
    except (ValueError, UnicodeError):
        raise Blocked("INVALID_RECEIPT_JSON") from None
    need(isinstance(r, dict), "INVALID_RECEIPT_JSON")
    need(r.get("format") == "WTR_MS034_SQLITE_EXPORT_RECEIPT_V1", "RECEIPT_FORMAT")
    need(r.get("scope") == (SYNTHETIC if synthetic else CURRENT), "SCOPE_MISMATCH")
    need(r.get("engine") == "sqlite", "UNSUPPORTED_ENGINE_OR_LOG")
    need((r.get("source_organization"),r.get("source_database")) ==
         (("synthetic","synthetic-fixture") if synthetic else DEV_IDENTITY), "SOURCE_IDENTITY_MISMATCH")
    for k in ("snapshot_watermark", "generation"):
        need(bound_string(r.get(k)), "MISSING_GENERATION_OR_WATERMARK")
    t = r.get("captured_at_utc")
    need(isinstance(t, str) and t.endswith("Z"), "UTC_REQUIRED")
    try:
        parsed = dt.datetime.fromisoformat(t[:-1] + "+00:00")
        need(parsed.utcoffset() == dt.timedelta(0), "UTC_REQUIRED")
    except ValueError:
        raise Blocked("UTC_INVALID") from None
    need(isinstance(r.get("authority_manifest_sha256"), str) and
         HEX.fullmatch(r["authority_manifest_sha256"]) and
         digest(authority) == r["authority_manifest_sha256"], "AUTHORITY_HASH_MISMATCH")
    # This binds bytes to a receipt. It does not authenticate a provider's
    # generation/watermark or independently establish export permission.
    binding(base, r.get("base"))
    need(base.stat().st_size <= MAX_BYTES, "BASE_CAPACITY_BOUND")
    wal = P.Path(str(base) + "-wal")
    need(not any(exists(P.Path(str(base)+s)) for s in SIDES[1:]), "UNRESOLVED_SIDECAR")
    if r.get("log_state") == "WAL_EXPORTED":
        need(exists(wal), "MISSING_WAL")
        binding(wal, r.get("wal"))
        need(wal.stat().st_size <= MAX_BYTES, "WAL_CAPACITY_BOUND")
        need(positive_int(r.get("frame_count")) and
             r.get("last_commit_frame") == r["frame_count"] and
             positive_int(r.get("last_commit_frame")), "FRAME_RECEIPT_INVALID")
    elif r.get("log_state") == "NO_WAL_REQUIRED_VERIFIED":
        need(not exists(wal) and r.get("wal") is None and
             type(r.get("frame_count")) is int and r["frame_count"] == 0 and
             type(r.get("last_commit_frame")) is int and r["last_commit_frame"] == 0,
             "NO_WAL_INCONSISTENT")
    else:
        raise Blocked("UNVERIFIED_LOG_STATE")
    need(len({p.resolve() for p in (receipt, authority, base, wal)}) == 4, "INPUT_ALIAS")
    return r, wal

def page_size(base):
    with base.open("rb") as f:
        h = f.read(100)
    need(len(h) == 100 and h[:16] == b"SQLite format 3\0", "NOT_SQLITE")
    p = int.from_bytes(h[16:18], "big")
    p = 65536 if p == 1 else p
    need(512 <= p <= 65536 and (p & (p-1)) == 0 and base.stat().st_size % p == 0,
         "INVALID_DB_PAGE_SIZE")
    return p

def checksum(buf, order, state=(0,0)):
    need(len(buf) % 8 == 0, "CHECKSUM_ALIGNMENT")
    a,b = state
    for x,y in struct.iter_unpack(order+"II", buf):
        a = (a+x+b) & 0xffffffff
        b = (b+y+a) & 0xffffffff
    return a,b

def replay_wal(base, wal, image, receipt):
    """Independent physical reconstruction, separate from SQLite checkpoint.
    Refuses partial/trailing frames (including valid but uncommitted tails)."""
    p = page_size(base)
    with base.open("rb") as db:
        db.seek(18)
        need(db.read(2) == b"\x02\x02", "BASE_NOT_WAL_MODE")
    size = wal.stat().st_size
    need(size >= 32 and (size-32) % (p+24) == 0, "WAL_FRAME_LENGTH")
    count = (size-32)//(p+24)
    need(count == receipt["frame_count"], "FRAME_COUNT_MISMATCH")
    cap_pages = min(MAX_BYTES//p, base.stat().st_size//p+count)
    shutil.copyfile(base, image)
    with wal.open("rb") as log, image.open("r+b") as out:
        header = log.read(32)
        magic, ver, ps, _, salt1, salt2, ck1, ck2 = struct.unpack(">8I", header)
        need(magic in (0x377f0682,0x377f0683), "WAL_MAGIC")
        need(ver == 3007000 and ps == p, "WAL_FORMAT_OR_PAGE_SIZE")
        order = "<" if magic == 0x377f0682 else ">"
        state = checksum(header[:24], order)
        need(state == (ck1,ck2), "WAL_HEADER_CHECKSUM")
        last_commit = 0
        pages = 0
        # Bound every random write: a malformed receipt cannot create a huge
        # sparse file. Retain only latest page image up to each commit size.
        for i in range(1, count+1):
            h = log.read(24)
            data = log.read(p)
            need(len(h) == 24 and len(data) == p, "WAL_TRUNCATED")
            pg, n, s1, s2, c1, c2 = struct.unpack(">6I", h)
            need(0 < pg <= cap_pages and n <= cap_pages, "WAL_PAGE_BOUND")
            need((s1,s2)==(salt1,salt2), "WAL_SALT_MISMATCH")
            state = checksum(data,order,checksum(h[:8],order,state))
            need(state == (c1,c2), "WAL_FRAME_CHECKSUM")
            out.seek((pg-1)*p)
            out.write(data)
            if n:
                last_commit, pages = i,n
                out.truncate(n*p)
        need(last_commit == count == receipt["last_commit_frame"], "UNCOMMITTED_WAL_TAIL")
        need(log.read(1)==b"", "WAL_TRAILING_BYTES")
    return {"frame_count":count,"committed_pages":pages,"page_size":p}

def integrity(conn):
    conn.execute("PRAGMA trusted_schema=OFF")
    need(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "INTEGRITY_FAILED")

def standalone_check(p):
    need(not any(exists(P.Path(str(p)+s)) for s in SIDES), "CHECKPOINT_SIDECAR_REMAINS")
    c = sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)
    try:
        c.execute("PRAGMA query_only=ON")
        integrity(c)
    finally:
        c.close()

def normalize(base, receipt, authority, out_dir, *, synthetic=False):
    private_dir(out_dir)
    r, wal = load_receipt(receipt, authority, base, synthetic)
    use_wal = r["log_state"] == "WAL_EXPORTED"
    out = out_dir/"normalized.sqlite"
    out_receipt = out_dir/"normalized-receipt.json"
    for p in (out,out_receipt,*(P.Path(str(out)+s) for s in SIDES)):
        need(not exists(p), "OUTPUT_ALREADY_EXISTS")
    inputs = [base,receipt,authority] + ([wal] if use_wal else [])
    original = {p:(p.stat().st_size,digest(p)) for p in inputs}
    need(shutil.disk_usage(out_dir).free >=
         4*(base.stat().st_size+(wal.stat().st_size if use_wal else 0))+64*1024**2,
         "INSUFFICIENT_PRIVATE_SPACE")
    with tempfile.TemporaryDirectory(prefix=".ms034-", dir=out_dir) as work:
        work = P.Path(work)
        copied = work/"working.sqlite"
        expected = work/"expected.sqlite"
        shutil.copyfile(base,copied)
        os.chmod(copied,0o600)
        page_size(copied)
        need(digest(copied)==r["base"]["sha256"], "SOURCE_COPY_HASH")
        result = {"frame_count":0,"committed_pages":copied.stat().st_size//page_size(copied),
                  "page_size":page_size(copied)}
        if use_wal:
            copied_wal = P.Path(str(copied)+"-wal")
            shutil.copyfile(wal,copied_wal)
            os.chmod(copied_wal,0o600)
            need(digest(copied_wal)==r["wal"]["sha256"], "WAL_COPY_HASH")
            result = replay_wal(copied,copied_wal,expected,r)
            c = sqlite3.connect(copied, timeout=1)
            try:
                c.execute("PRAGMA wal_autocheckpoint=0")
                need(c.execute("PRAGMA journal_mode").fetchone()==("wal",), "WAL_MODE_UNEXPECTED")
                integrity(c)
                n=result["frame_count"]
                need(c.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()==(0,n,n),
                     "SQLITE_DID_NOT_CHECKPOINT_ALL_FRAMES")
                need(c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()==(0,0,0),
                     "SQLITE_TRUNCATE_FAILED")
            finally:
                c.close()
            need(digest(expected)==digest(copied), "REPLAY_PAGE_IMAGE_MISMATCH")
        else:
            need(digest(copied)==r["base"]["sha256"], "NO_WAL_IMAGE_MISMATCH")
        # No immutable read until all frames are reconciled. Standalone DB
        # can retain a WAL-mode header; there must be no required sidecars.
        standalone_check(copied)
        for p, v in original.items():
            regular(p)
            need((p.stat().st_size,digest(p))==v,"INPUT_CHANGED")
        load_receipt(receipt,authority,base,synthetic)
        result.update({
            "format":"WTR_MS033_NORMALIZED_COPY_V1",
            "scope":r["scope"],
            "captured_at_utc":r["captured_at_utc"],
            "snapshot_watermark":r["snapshot_watermark"],
            "generation":r["generation"],
            "source_organization":r["source_organization"],"source_database":r["source_database"],
            "wal_disposition":"VERIFIED_APPLIED_AND_CHECKPOINTED" if use_wal else "VERIFIED_NO_LOG_REQUIRED",
            "normalized_sha256":digest(copied),"size_bytes":copied.stat().st_size,
            "authority_manifest_sha256":r["authority_manifest_sha256"],
            "source_receipt_sha256":original[receipt][1],
            "integrity_check":"ok","input_unchanged":True,
            "independent_replay_byte_parity":True if use_wal else None,
            "provider_provenance_verified":False,"activation_authorized":False,
            "provider_calls":0,"source_writes":0,
        })
        rec = work/"result.json"
        rec.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        os.chmod(rec,0o600)
        # No overwrites, and no partially accepted output on normal failure.
        published=[]
        try:
            for src,dst in ((copied,out),(rec,out_receipt)):
                os.link(src,dst)
                published.append(dst)
        except OSError:
            for p in published:
                p.unlink()
            raise Blocked("PUBLISH_FAILED") from None
        return result

def main():
    a=argparse.ArgumentParser(description=__doc__)
    for name in ("base","receipt","authority-manifest","out-dir"):
        a.add_argument("--"+name,type=P.Path,required=True)
    v=a.parse_args()
    try:
        result=normalize(v.base,v.receipt,v.authority_manifest,v.out_dir)
    except (Blocked, sqlite3.Error, OSError, ValueError) as e:
        # Only known fixed gate codes, no private names, data or SQL errors.
        print(json.dumps({"status":"BLOCKED","reason":str(e) if isinstance(e,Blocked)
                          else "LOCAL_IO_OR_SQLITE_FAILURE"}))
        raise SystemExit(1)
    print(json.dumps({"status":"LOCAL_NORMALIZATION_PASS",
        "frame_count":result["frame_count"],"size_bytes":result["size_bytes"],
        "provider_provenance_verified":False,"activation_authorized":False}))

if __name__=="__main__":
    main()
