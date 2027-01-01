"""Focused tests for CLI format ambiguity and independent receipt binding.
All SQLite rows and external receipt fields are artificial; not provider data.
"""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import tempfile
import unittest
import zlib
import inspect_cli_bundle as g

class Cases(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.private=self.root/"input";self.private.mkdir(mode=0o700)
        self.base=self.private/"fixture.db";self.wal=Path(str(self.base)+"-wal");self.info=Path(str(self.base)+"-info")
        self.receipt=self.private/"receipt.json";self.authority=self.private/"authority.json"
        self.n=g.normalizer()
        c=sqlite3.connect(self.root/"running.sqlite");self.addCleanup(c.close)
        c.execute("PRAGMA page_size=4096");c.execute("PRAGMA journal_mode=WAL");c.execute("PRAGMA wal_autocheckpoint=0")
        c.execute("CREATE TABLE example(k INTEGER PRIMARY KEY,v BLOB)");c.commit()
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        c.execute("INSERT INTO example VALUES(1,?)",(b"test-only",));c.commit()
        c.execute("UPDATE example SET v=? WHERE k=1",(b"updated",));c.commit()
        shutil.copyfile(self.root/"running.sqlite",self.base)
        shutil.copyfile(self.root/"running.sqlite-wal",self.wal)
        # CLI's documented version-0 metadata and emitted WAL header/chain.
        # Adapt synthetic SQLite-produced frames to its documented 4096,
        # checkpoint sequence 0 and little-endian checksum layout.
        buf=bytearray(self.wal.read_bytes())
        m,ver,page,seq,sa,sb,a,b=struct.unpack(">8I",buf[:32])
        self.frames=(len(buf)-32)//4120
        head=struct.pack(">6I",0x377f0682,3007000,4096,0,sa,sb)
        state=self.n.checksum(head,"<")
        buf[:32]=head+struct.pack(">2I",*state)
        for i in range(self.frames):
            start=32+i*4120
            frame=buf[start:start+4120]
            frame[8:16]=struct.pack(">2I",sa,sb)
            state=self.n.checksum(frame[24:],"<",self.n.checksum(frame[:8],"<",state))
            frame[16:24]=struct.pack(">2I",*state);buf[start:start+4120]=frame
        self.wal.write_bytes(buf)
        self.make_info(self.frames)
        self.authority.write_text('{"artificial_test_only":true}')
        for p in (self.base,self.wal,self.info,self.authority):p.chmod(0o600)
        self.make_receipt()
    def make_info(self,n,gen=17):
        m={"hash":zlib.crc32(struct.pack("<III",0,n,gen)),"version":0,"durable_frame_num":n,"generation":gen}
        self.info.write_text(json.dumps(m));self.info.chmod(0o600)
    def make_receipt(self,terminal=True,frame=None):
        count=self.frames if frame is None else frame
        self.r={"format":"WTR_MS034_SQLITE_EXPORT_RECEIPT_V1",
             "scope":self.n.CURRENT,"engine":"sqlite",
             "source_organization":self.n.DEV_IDENTITY[0],"source_database":self.n.DEV_IDENTITY[1],
             "generation":"17","snapshot_watermark":"ARTIFICIAL_TEST_ONLY",
             "captured_at_utc":"2027-01-01T00:00:00Z","authority_manifest_sha256":self.n.digest(self.authority),
             "log_state":"WAL_EXPORTED","frame_count":count,"last_commit_frame":count,
             "base":{"size_bytes":self.base.stat().st_size,"sha256":self.n.digest(self.base)},
             "wal":{"size_bytes":self.wal.stat().st_size,"sha256":self.n.digest(self.wal)}}
        if terminal:self.r["independent_cli_terminal_evidence"]={
            "format":"WTR_MS049_INDEPENDENT_TERMINAL_V1","provider_terminal_confirmed":True,
            "provider_observation_reference":"ARTIFICIAL_TEST_ONLY","provider_committed_frame":count,
            "generation":"17","snapshot_watermark":self.r["snapshot_watermark"],"cli_info_sha256":self.n.digest(self.info)}
        self.save()
    def save(self):
        self.receipt.write_text(json.dumps(self.r));self.receipt.chmod(0o600)
    def binding(self,sha=None):
        return g.run(self.base,self.receipt,self.authority,sha or self.n.digest(self.receipt),self.n.digest(self.authority))
    def test_valid_format_not_provenance(self):
        x=g.run(self.base)
        self.assertEqual(x["status"],"LOCAL_CLI_FORMAT_ONLY_PROVIDER_TERMINAL_UNVERIFIED")
        self.assertEqual(x["frame_count"],self.frames)
        self.assertFalse(x["provider_terminal_verified_by_tool"])
    def test_external_binding_not_authentication(self):
        x=self.binding();self.assertTrue(x["independent_receipt_binding_pass"])
        self.assertFalse(x["provider_terminal_verified_by_tool"])
        self.assertFalse(x["activation_authorized"])
    def test_missing_terminal(self):
        self.make_receipt(terminal=False)
        with self.assertRaisesRegex(g.Blocked,"INDEPENDENT_PROVIDER_TERMINAL_REQUIRED"):self.binding()
    def test_more_durable_frames_than_local(self):
        self.r["independent_cli_terminal_evidence"]["provider_committed_frame"]=self.frames+1;self.save()
        with self.assertRaisesRegex(g.Blocked,"INDEPENDENT_TERMINAL_BINDING_MISMATCH"):self.binding()
    def test_header_only_not_no_wal(self):
        self.wal.write_bytes(self.wal.read_bytes()[:32]);self.make_info(0);self.make_receipt(frame=0)
        x=g.run(self.base);self.assertTrue(x["wal_header_only"])
        self.assertFalse(x["independent_receipt_binding_pass"])
        with self.assertRaisesRegex(g.Blocked,"HEADER_ONLY_NEEDS_SEPARATE_STANDALONE_AUTHORITY"):self.binding()
    def test_info_crc(self):
        m=json.loads(self.info.read_text());m["hash"]^=1;self.info.write_text(json.dumps(m))
        with self.assertRaisesRegex(g.Blocked,"CLI_INFO_CRC"):g.run(self.base)
    def test_info_valid_crc_wrong_frame_count(self):
        self.make_info(self.frames+1)
        with self.assertRaisesRegex(g.Blocked,"CLI_LOCAL_FRAME_COUNT_MISMATCH"):g.run(self.base)
    def test_tampered_wal_page(self):
        b=bytearray(self.wal.read_bytes());b[-1]^=1;self.wal.write_bytes(b)
        with self.assertRaisesRegex(g.Blocked,"CLI_WAL_FRAME_CHECKSUM"):g.run(self.base)
    def test_incomplete_wal(self):
        b=self.wal.read_bytes();self.wal.write_bytes(b[:-1])
        with self.assertRaisesRegex(g.Blocked,"CLI_WAL_GEOMETRY"):g.run(self.base)
    def test_wrong_receipt_pin(self):
        with self.assertRaisesRegex(g.Blocked,"INDEPENDENT_PIN_MISMATCH"):self.binding("0"*64)
    def test_tampered_terminal_info_binding(self):
        self.r["independent_cli_terminal_evidence"]["cli_info_sha256"]="1"*64;self.save()
        with self.assertRaisesRegex(g.Blocked,"INDEPENDENT_TERMINAL_BINDING_MISMATCH"):self.binding()
    def test_duplicate_info_key(self):
        s=self.info.read_text();self.info.write_text(s[:-1]+',"version":0}')
        with self.assertRaisesRegex(g.Blocked,"DUPLICATE_JSON_KEY"):g.run(self.base)
    def test_unsafe_permission(self):
        self.info.chmod(0o644)
        with self.assertRaisesRegex(g.Blocked,"PRIVATE_FROZEN_FILE_REQUIRED"):g.run(self.base)
    def test_forbidden_unresolved_log(self):
        Path(str(self.base)+"-log").write_text("synthetic")
        with self.assertRaisesRegex(g.Blocked,"UNRESOLVED_SIDECAR"):g.run(self.base)

if __name__=="__main__":unittest.main(verbosity=2)
