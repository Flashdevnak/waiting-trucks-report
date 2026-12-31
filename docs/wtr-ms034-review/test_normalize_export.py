#!/usr/bin/env python3
"""Real SQLite-generated WAL fixtures, explicitly synthetic; no remote calls."""
import json
import sys
import os
import pathlib as P
import shutil
import sqlite3
import struct
import tempfile
import unittest
import normalize_export as n
sys.path.insert(0,str(P.Path(__file__).resolve().parents[1]/"wtr-ms033-review"))
import preflight_normalized_copy as preflight

class TestNormalize(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="wtr-ms034-test-")
        self.root=P.Path(self.temp.name)
        self.src=self.root/"input"; self.src.mkdir(mode=0o700)
        self.out=self.root/"out"; self.out.mkdir(mode=0o700)
        self.base=self.src/"export.sqlite"
        self.wal=P.Path(str(self.base)+"-wal")
        self.receipt=self.src/"receipt.json"; self.authority=self.src/"authority.json"
        self.authority.write_text('{"scope":"SYNTHETIC_SELF_TEST_ONLY"}')
        running=self.root/"running.sqlite"
        self.running=sqlite3.connect(running)
        self.running.execute("PRAGMA page_size=1024")
        self.running.execute("PRAGMA journal_mode=WAL")
        self.running.execute("PRAGMA wal_autocheckpoint=0")
        self.running.executescript("""
            CREATE TABLE ms_route_history(hub TEXT,route_id TEXT,snapshot_at TEXT,payload_json TEXT);
            CREATE TABLE ms_route_latest(hub TEXT,route_id TEXT,history_rowid INTEGER,snapshot_at TEXT);
            CREATE TABLE ms_route_latest_meta(id INTEGER,ready INTEGER);
            CREATE TABLE ms_route_registry(hub TEXT,route_id TEXT);
            CREATE TABLE linked(id INTEGER PRIMARY KEY, data BLOB);
            INSERT INTO ms_route_history VALUES('h','r','2026-12-30T00:00:00Z','{}');
            INSERT INTO ms_route_latest VALUES('h','r',1,'2026-12-30T00:00:00Z');
            INSERT INTO ms_route_latest_meta VALUES(1,1);
            INSERT INTO ms_route_registry VALUES('h','r');
        """)
        self.assertEqual(self.running.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone(),(0,0,0))
        self.running.executemany("INSERT INTO linked VALUES(?,?)", [(i,bytes([i%256])*80) for i in range(1,263)])
        self.running.execute("DELETE FROM linked WHERE id=27")
        self.running.execute("INSERT INTO ms_route_history(rowid,hub,route_id,snapshot_at,payload_json) VALUES(7,'h','r','2026-12-30T01:00:00Z','{\"x\":1}')")
        self.running.execute("UPDATE ms_route_latest SET history_rowid=7,snapshot_at='2026-12-30T01:00:00Z'")
        self.running.commit()
        self.running.execute("UPDATE linked SET data=? WHERE id=120",(b"late",))
        self.running.commit()
        self.truth=self.read_all(self.running)
        shutil.copyfile(running,self.base)
        shutil.copyfile(P.Path(str(running)+"-wal"),self.wal)
        self.frame_count=(self.wal.stat().st_size-32)//1048
        self.r={"format":"WTR_MS034_SQLITE_EXPORT_RECEIPT_V1","scope":n.SYNTHETIC,
                "engine":"sqlite","source_organization":"synthetic","source_database":"synthetic-fixture","snapshot_watermark":"fixture-only","generation":"synthetic-generation",
                "captured_at_utc":"2026-12-31T00:00:00Z",
                "authority_manifest_sha256":n.digest(self.authority),
                "log_state":"WAL_EXPORTED","frame_count":self.frame_count,
                "last_commit_frame":self.frame_count}
        self.rebind()
    def tearDown(self):
        self.running.close()
        self.temp.cleanup()
    def read_all(self,c):
        return {table:c.execute('SELECT rowid,* FROM "'+table+'" ORDER BY rowid').fetchall()
                for table in ("ms_route_history","ms_route_latest","ms_route_latest_meta","ms_route_registry","linked")}
    def save(self):
        self.receipt.write_text(json.dumps(self.r))
    def rebind(self):
        for p,k in ((self.base,"base"),(self.wal,"wal")):
            self.r[k]={"size_bytes":p.stat().st_size,"sha256":n.digest(p)} if p.exists() else None
        self.save()
    def normalize(self, synthetic=True):
        return n.normalize(self.base,self.receipt,self.authority,self.out,synthetic=synthetic)
    def reject(self, code):
        with self.assertRaisesRegex(n.Blocked,code):
            self.normalize()
        self.assertEqual(list(self.out.iterdir()),[])
    def mutate(self,offset,b):
        with self.wal.open("r+b") as f:
            f.seek(offset);f.write(b)
        self.rebind()
    def test_valid_wal_all_pages_rows(self):
        before={p:n.digest(p) for p in (self.base,self.wal,self.receipt,self.authority)}
        result=self.normalize()
        self.assertEqual(result["frame_count"],self.frame_count)
        self.assertTrue(result["independent_replay_byte_parity"])
        self.assertFalse(result["provider_provenance_verified"])
        output=self.out/"normalized.sqlite"
        self.assertEqual(result["normalized_sha256"],n.digest(output))
        self.assertEqual(output.stat().st_mode & 0o777,0o600)
        self.assertEqual((self.out/"normalized-receipt.json").stat().st_mode & 0o777,0o600)
        self.assertEqual(result["scope"],n.SYNTHETIC)
        c=sqlite3.connect(output.as_uri()+"?mode=ro&immutable=1",uri=True)
        try: self.assertEqual(self.read_all(c),self.truth)
        finally: c.close()
        self.assertEqual(before,{p:n.digest(p) for p in before})
    def test_verified_no_wal(self):
        # Produce a genuinely separate standalone SQLite backup, not a base
        # whose required WAL was discarded. Fixture only.
        self.base=self.src/"standalone.sqlite"
        self.wal=P.Path(str(self.base)+"-wal")
        with sqlite3.connect(self.base) as c:
            self.running.backup(c)
            self.assertEqual(c.execute("PRAGMA journal_mode=DELETE").fetchone(),("delete",))
        c.close()
        self.r.update(log_state="NO_WAL_REQUIRED_VERIFIED",frame_count=0,last_commit_frame=0)
        self.rebind()
        result = self.normalize()
        self.assertEqual(n.digest(self.base),result["normalized_sha256"])
        self.assertIsNone(result["independent_replay_byte_parity"])
        c=sqlite3.connect((self.out/"normalized.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True)
        try: self.assertEqual(self.read_all(c),self.truth)
        finally: c.close()
    def test_ms033_contract_and_synthetic_rejection(self):
        result=self.normalize()
        self.assertTrue({"format","scope","wal_disposition","snapshot_watermark",
                         "captured_at_utc","normalized_sha256","size_bytes",
                         "authority_manifest_sha256"}<=result.keys())
        with self.assertRaisesRegex(preflight.IntakeBlocked,"NOT_CURRENT_COMPLETE_SCOPE"):
            preflight.normalized(self.out/"normalized.sqlite",self.out/"normalized-receipt.json",self.authority)
    def test_wrong_identity(self):
        self.r["source_database"]="other-db";self.save();self.reject("SOURCE_IDENTITY_MISMATCH")
    def test_big_endian_checksum(self):
        # Recompute every checksum using the documented alternate word order.
        with self.wal.open("r+b") as f:
            header=f.read(32)
            header=struct.pack(">I",0x377f0683)+header[4:24]
            state=n.checksum(header,">")
            f.seek(0);f.write(header+struct.pack(">2I",*state))
            for _ in range(self.frame_count):
                pos=f.tell();h=f.read(24);page=f.read(1024)
                state=n.checksum(page,">",n.checksum(h[:8],">",state))
                f.seek(pos+16);f.write(struct.pack(">2I",*state));f.seek(pos+24+1024)
        self.rebind()
        self.assertTrue(self.normalize()["independent_replay_byte_parity"])
    def test_missing_wal(self):
        self.wal.unlink(); self.reject("MISSING_WAL")
    def test_corrupt_frame(self):
        self.mutate(32+24+5,b"X");self.reject("WAL_FRAME_CHECKSUM")
    def test_bad_salt(self):
        self.mutate(32+8,b"\x00\x00\x00\x00");self.reject("WAL_SALT_MISMATCH")
    def test_header_magic(self):
        self.mutate(0,b"BAD!");self.reject("WAL_MAGIC")
    def test_header_checksum(self):
        with self.wal.open("r+b") as f:
            f.seek(24); b=f.read(1); f.seek(24);f.write(bytes([b[0]^1]))
        self.rebind();self.reject("WAL_HEADER_CHECKSUM")
    def test_wrong_page(self):
        self.mutate(8,struct.pack(">I",4096));self.reject("WAL_FORMAT_OR_PAGE_SIZE")
    def test_truncated(self):
        with self.wal.open("r+b") as f:f.truncate(self.wal.stat().st_size-1)
        self.rebind();self.reject("WAL_FRAME_LENGTH")
    def test_extra_trailing_bytes(self):
        with self.wal.open("ab") as f:f.write(b"trailing")
        self.rebind();self.reject("WAL_FRAME_LENGTH")
    def test_valid_checksum_uncommitted_tail(self):
        with self.wal.open("r+b") as f:
            hdr=f.read(32); order="<" if int.from_bytes(hdr[:4],"big")==0x377f0682 else ">"
            state=n.checksum(hdr[:24],order)
            for _ in range(self.frame_count):
                h=f.read(24);p=f.read(1024)
                state=n.checksum(p,order,n.checksum(h[:8],order,state))
            tail=h[:4]+b"\x00"*4+h[8:16]
            final=n.checksum(p,order,n.checksum(tail[:8],order,state))
            f.write(tail+struct.pack(">2I",*final)+p)
        self.r.update(frame_count=self.frame_count+1,last_commit_frame=self.frame_count+1)
        self.rebind();self.reject("UNCOMMITTED_WAL_TAIL")
    def test_receipt_frame_count(self):
        self.r.update(frame_count=1,last_commit_frame=1)
        self.save();self.reject("FRAME_COUNT_MISMATCH")
    def test_receipt_wrong_commit(self):
        self.r["last_commit_frame"]=0;self.save();self.reject("FRAME_RECEIPT_INVALID")
    def test_unmerged_shm(self):
        P.Path(str(self.base)+"-shm").touch();self.reject("UNRESOLVED_SIDECAR")
    def test_unmerged_log(self):
        P.Path(str(self.base)+"-log").touch();self.reject("UNRESOLVED_SIDECAR")
    def test_unmerged_journal(self):
        P.Path(str(self.base)+"-journal").touch();self.reject("UNRESOLVED_SIDECAR")
    def test_no_wal_with_wal(self):
        self.r.update(log_state="NO_WAL_REQUIRED_VERIFIED",frame_count=0,last_commit_frame=0,wal=None)
        self.save();self.reject("NO_WAL_INCONSISTENT")
    def test_wrong_base_hash(self):
        self.r["base"]["sha256"]="0"*64;self.save();self.reject("HASH_MISMATCH")
    def test_wrong_wal_hash(self):
        self.r["wal"]["sha256"]="0"*64;self.save();self.reject("HASH_MISMATCH")
    def test_wrong_authority_hash(self):
        self.authority.write_text("different");self.reject("AUTHORITY_HASH_MISMATCH")
    def test_generation_missing(self):
        self.r["generation"]="";self.save();self.reject("MISSING_GENERATION_OR_WATERMARK")
    def test_logical_log_engine(self):
        self.r["engine"]="tursodb";self.save();self.reject("UNSUPPORTED_ENGINE_OR_LOG")
    def test_synthetic_not_real(self):
        with self.assertRaisesRegex(n.Blocked,"SCOPE_MISMATCH"):
            self.normalize(synthetic=False)
        self.assertEqual(list(self.out.iterdir()),[])
    def test_wrong_scope(self):
        self.r["scope"]="partial";self.save();self.reject("SCOPE_MISMATCH")
    def test_no_overwrite(self):
        p=self.out/"normalized.sqlite";p.write_bytes(b"keep")
        with self.assertRaisesRegex(n.Blocked,"OUTPUT_ALREADY_EXISTS"):
            self.normalize()
        self.assertEqual(p.read_bytes(),b"keep")
    def test_directory_not_private(self):
        self.out.chmod(0o755)
        with self.assertRaisesRegex(n.Blocked,"PRIVATE_0700_DIRECTORY_REQUIRED"):
            self.normalize()
    def test_symlink_wal(self):
        p=self.src/"original-wal";self.wal.rename(p);self.wal.symlink_to(p)
        self.reject("NOT_REGULAR_INPUT")
    def test_unsupported_log_state(self):
        self.r["log_state"]="unknown";self.save();self.reject("UNVERIFIED_LOG_STATE")
    def test_wrong_database_header(self):
        with self.base.open("r+b") as f:f.write(b"WRONG")
        self.rebind();self.reject("NOT_SQLITE")
    def test_mutated_base_unbound(self):
        with self.base.open("r+b") as f:f.write(b"WRONG")
        self.reject("HASH_MISMATCH")
    def test_oversized_page_number(self):
        self.mutate(32,struct.pack(">I",0xffffffff));self.reject("WAL_PAGE_BOUND")

if __name__=="__main__":
    unittest.main(verbosity=2)
