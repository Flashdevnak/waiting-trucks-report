"""Focused artificial test inputs for MS055 local gate, never a DEV export."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
import qualify_cold_restore as m

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class ColdRestore(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(prefix="wtr-ms055-artificial-")
        self.addCleanup(self.t.cleanup)
        root=Path(self.t.name)
        self.input=root/"input";self.input.mkdir(mode=0o700)
        self.out=root/"out";self.out.mkdir(mode=0o700)
        self.db=self.input/"fixture.sqlite";self.receipt=self.input/"receipt.json";self.auth=self.input/"authority.json"
        self.auth.write_text('{"scope":"ARTIFICIAL_TEST_ONLY"}')
        self.q=m.module("p3");self.plan=json.loads(m.pinned("plan")[1])
        d=sqlite3.connect(self.db)
        try:
            self.q.module("p3").base_schema(d)
            # The p3 contract also expects an audit table; base schema has it.
            if not d.execute("SELECT name FROM sqlite_master WHERE name='audit_log'").fetchone():
                d.execute("CREATE TABLE audit_log(id INTEGER PRIMARY KEY,timestamp TEXT,action TEXT,record_id TEXT)")
            d.execute("CREATE TABLE artificial_typed(k TEXT PRIMARY KEY,v BLOB,n REAL) WITHOUT ROWID")
            d.execute("INSERT INTO artificial_typed VALUES('x',x'00FF',1.5)")
            d.execute("PRAGMA user_version=17")
            d.execute("PRAGMA application_id=1234")
            self.add(d,"a","SYNTH-A","2026-12-26T17:00:00.000Z","2026-12-27T01:00:00.000Z")
            self.add(d,"b","SYNTH-A","2026-12-26T16:59:59.999Z","2026-12-27T01:00:00.000Z")
            self.add(d,"a","SYNTH-B","2027-01-01T16:59:59.999Z","2027-01-01T17:01:00.000Z")
            self.add(d,"new-day","SYNTH-B","2027-01-01T17:00:00.000Z","2027-01-01T17:01:00.000Z")
            self.add(d,"corrected","SYNTH-A","2026-12-26T17:00:00.000Z","2026-12-27T01:00:00.000Z",history_id="before")
            self.add(d,"corrected","SYNTH-A","2027-01-01T17:00:00.000Z","2026-12-27T01:00:00.000Z",history_id="after")
            self.add(d,"invalid-newer","SYNTH-A","2026-12-28T00:00:00.000Z","2026-12-29T01:00:00.000Z")
            d.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",("bad","invalid-newer","SYNTH-A","UPDATED","2026-12-30T00:00:00Z","{bad","fixture"))
            # HUB with no histories must be explicit empty, not omitted.
            d.execute("INSERT INTO ms_route_registry(hub,route_id) VALUES('SYNTH-EMPTY','r')")
            d.commit()
        finally:d.close()
        self.bind()
    def add(self,d,rid,hub,finish,snapshot,history_id=None):
        payload=json.dumps({"id":rid,"hub":hub,"attendanceType":"ปลายทาง","unloadingCompletedAt":finish,"unloadingState":2,"proofId":"TEST"},ensure_ascii=False)
        d.execute("INSERT OR IGNORE INTO ms_route_registry(hub,route_id) VALUES(?,?)",(hub,rid))
        d.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",(history_id or hub+rid,rid,hub,"UPDATED",snapshot,payload,"fixture"))
    def bind(self):
        self.receipt.write_text(json.dumps({"format":"WTR_MS033_NORMALIZED_COPY_V1","scope":"CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT",
            "source_organization":"flashdevnak","source_database":"waiting-trucks-dev-turso-20260902192750","captured_at_utc":"2027-01-02T01:00:00Z",
            "snapshot_watermark":"fixture","generation":"artificial-only","wal_disposition":"VERIFIED_NO_LOG_REQUIRED",
            "size_bytes":self.db.stat().st_size,"normalized_sha256":digest(self.db),"source_receipt_sha256":"1"*64,
            "authority_manifest_sha256":digest(self.auth),"input_unchanged":True,"integrity_check":"ok","capture_kind":"ARTIFICIAL_TEST_ONLY"}))
        for p in (self.db,self.receipt,self.auth):p.chmod(0o600)
    def run_gate(self,**kw):
        args={"authority_pin":digest(self.auth),"receipt_pin":digest(self.receipt),"source_receipt_pin":"1"*64,"max_seconds":60}
        args.update(kw);return m.run(self.db,self.receipt,self.auth,self.out,**args)
    def test_complete_backup_restore_query_replay_rollback(self):
        h=digest(self.db)
        r=self.run_gate()
        self.assertEqual(r["status"],"PRIVATE_LOCAL_COLD_RESTORE_QUALIFICATION_PASS")
        self.assertEqual(r["queries"]["seven_first"]["hubs"],3)
        self.assertEqual(r["queries"]["seven_first"]["raw_rows_returned_including_sentinel"],4)
        self.assertEqual(r["queries"]["seven_repeat"]["raw_rows_returned_including_sentinel"],4)
        self.assertEqual(r["queries"]["day_1"]["from_bangkok"],"2026-12-26")
        self.assertEqual(r["queries"]["day_7"]["until_exclusive_bangkok"],"2027-01-02")
        self.assertEqual(sum(r["queries"]["day_"+str(i)]["raw_rows_returned_including_sentinel"] for i in range(1,8)),4)
        self.assertEqual(r["replay"]["legacy"]["artificial_history_inserts_rolled_back"],6)
        self.assertEqual(r["replay"]["legacy"]["sqlite_logical_changes_before_rollback"],12)
        self.assertEqual(r["replay"]["indexed"]["sqlite_logical_changes_before_rollback"],12)
        self.assertTrue(r["backup_parity"]["exact_original_schema_and_typed_row_parity"])
        self.assertTrue(r["rollback_parity"]["exact_original_schema_and_typed_row_parity"])
        self.assertFalse(r["actual_provider_restore_verified"]);self.assertFalse(r["activation_authorized"])
        self.assertEqual(digest(self.db),h)
        for name in ("backup.sqlite","restored.sqlite"):
            d=sqlite3.connect((self.out/name).as_uri()+"?mode=ro",uri=True)
            try:
                self.assertEqual(d.execute("PRAGMA user_version").fetchone(),(17,))
                self.assertEqual(d.execute("SELECT count(*) FROM ms_route_history").fetchone(),(8,))
                self.assertIsNone(d.execute("SELECT 1 FROM sqlite_master WHERE name=?",(self.plan["index_name"],)).fetchone())
            finally:d.close()
    def test_pin_mismatch(self):
        with self.assertRaisesRegex(ValueError,"FROZEN_INPUT_CHANGED"):self.run_gate(receipt_pin="0"*64)
        self.assertEqual(list(self.out.iterdir()),[])
    def test_original_receipt_pin_mismatch(self):
        with self.assertRaisesRegex(ValueError,"RECEIPT_BINDING"):self.run_gate(source_receipt_pin="0"*64)
    def test_sidecar_even_broken_symlink(self):
        Path(str(self.db)+"-wal").symlink_to(self.input/"missing")
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_SIDECAR"):self.run_gate()
    def test_nonempty_output(self):
        (self.out/"keep").touch()
        with self.assertRaisesRegex(ValueError,"EMPTY_OUTPUT_REQUIRED"):self.run_gate()
    def test_permissions(self):
        self.db.chmod(0o644)
        with self.assertRaisesRegex(ValueError,"PRIVATE_REGULAR_SINGLE_LINK_REQUIRED"):self.run_gate()
    def test_index_already_present(self):
        with sqlite3.connect(self.db) as d:d.execute(self.plan["ddl_review_only"])
        self.bind()
        with self.assertRaisesRegex(ValueError,"FINISH_INDEX_ALREADY_PRESENT"):self.run_gate()
    def test_stale_pointer(self):
        with sqlite3.connect(self.db) as d:d.execute("UPDATE ms_route_latest_meta SET ready=0")
        self.bind()
        with self.assertRaisesRegex(ValueError,"LATEST_POINTER_NOT_READY"):self.run_gate()
    def test_typed_restore_tamper_same_row_count(self):
        a=sqlite3.connect(":memory:");b=sqlite3.connect(":memory:")
        try:
            for db,val in ((a,b"old"),(b,b"new")):
                db.execute("CREATE TABLE t(id INTEGER PRIMARY KEY,v BLOB)")
                db.execute("INSERT INTO t VALUES(1,?)",(val,))
            with self.assertRaisesRegex(ValueError,"ORIGINAL_ROW_CONTENT_MISMATCH"):
                m.verify_restored(a,b,self.q,self.q.schema_objects(a),self.out,time.monotonic()+10)
        finally:a.close();b.close()
    def test_restore_extra_schema_denied(self):
        a=sqlite3.connect(":memory:");b=sqlite3.connect(":memory:")
        try:
            for db in (a,b):db.execute("CREATE TABLE t(x)")
            b.execute("CREATE TABLE extra(x)")
            with self.assertRaisesRegex(ValueError,"RESTORE_SCHEMA_MISMATCH"):
                m.verify_restored(a,b,self.q,self.q.schema_objects(a),self.out,time.monotonic()+10)
        finally:a.close();b.close()
    def test_query_pair_overflow_exact(self):
        a=sqlite3.connect(":memory:");b=sqlite3.connect(":memory:")
        try:
            for c in (a,b):
                c.execute("CREATE TABLE t(h,x,y)")
                c.executemany("INSERT INTO t VALUES('A',?,?)",((i,"z") for i in range(5002)))
            sql="SELECT x,y FROM t WHERE h=? AND x>=? AND x<? ORDER BY x LIMIT 5001"
            r=m.query_pair(a,b,{"legacy_sql":sql,"indexed_sql":sql,"limit":5001},("A",0,6000),self.q,self.out,time.monotonic()+10)
            self.assertEqual(r["returned_raw_rows"],5001);self.assertTrue(r["overflow"])
            b.execute("UPDATE t SET y='bad' WHERE x=5000")
            with self.assertRaisesRegex(ValueError,"COLD_QUERY_ORDERED_TYPED_MISMATCH"):
                m.query_pair(a,b,{"legacy_sql":sql,"indexed_sql":sql,"limit":5001},("A",0,6000),self.q,self.out,time.monotonic()+10)
        finally:a.close();b.close()
    def test_bangkok_midnight_boundary(self):
        self.assertEqual(m.windows("2027-01-01T16:59:59Z")[0][1].isoformat(),"2026-12-25")
        self.assertEqual(m.windows("2027-01-01T17:00:00Z")[0][1].isoformat(),"2026-12-26")
        self.assertEqual(m.iso(m.windows("2027-01-01T17:00:00Z")[0][1]),"2026-12-25T17:00:00.000Z")
if __name__=="__main__":unittest.main(verbosity=2)
