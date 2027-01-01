"""Small artificial tests of real-copy runner interlocks only; never DEV data."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import qualify_private_p3 as q

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class TestRunner(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.input=root/"input";self.input.mkdir(mode=0o700)
        self.out=root/"out";self.out.mkdir(mode=0o700)
        self.snapshot=self.input/"normalized.sqlite"
        self.receipt=self.input/"normalized-receipt.json"
        self.authority=self.input/"authority.json"
        self.authority.write_text('{"scope":"ARTIFICIAL_TOOL_TEST_ONLY"}')
        p3=q.module("p3")
        c=sqlite3.connect(self.snapshot)
        p3.base_schema(c)
        c.execute("CREATE TABLE audit_log(id INTEGER PRIMARY KEY,timestamp TEXT,action TEXT,record_id TEXT)")
        for j in range(58):
            day=25+j%7
            r=f"artificial-{j}"
            payload=json.dumps({"id":r,"attendanceType":"ต้นทาง","actualDepartureAt":f"2026-12-{day:02d}T00:00:00Z"},ensure_ascii=False)
            c.execute("INSERT INTO ms_route_history VALUES(?,?,?,?,?,?,?)",
                      (r,r,"SYNTH","UPDATED","2026-12-31T04:00:00Z",payload,"test"))
        c.execute("INSERT INTO ms_route_registry(hub,route_id) VALUES('SYNTH','artificial-0')")
        c.executemany("INSERT INTO audit_log(timestamp,action,record_id) VALUES(?,?,?)",
                      [("2026-12-31T00:00:00Z","SYNC_MS_ROUTES","SYNTH"),
                       ("2027-01-01T00:00:00Z","SYNC_MS_ROUTES","SYNTH"),
                       ("2027-01-02T00:00:00Z","OTHER","SYNTH"),
                       ("2027-01-01T00:00:00Z","SYNC_MS_ROUTES",None)])
        c.commit();c.close()
        self.bind()

    def bind(self):
        self.receipt.write_text(json.dumps({
          "format":"WTR_MS033_NORMALIZED_COPY_V1",
          "scope":"CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT",
          "source_organization":"flashdevnak",
          "source_database":"waiting-trucks-dev-turso-20260902192750",
          "captured_at_utc":"2027-01-01T00:00:00Z",
          "snapshot_watermark":"fixture-only",
          "generation":"artificial-fixture-only",
          "wal_disposition":"VERIFIED_NO_LOG_REQUIRED",
          "size_bytes":self.snapshot.stat().st_size,
          "normalized_sha256":digest(self.snapshot),
          "source_receipt_sha256":"1"*64,
          "authority_manifest_sha256":digest(self.authority),
          "input_unchanged":True,"integrity_check":"ok",
          "capture_kind":"ARTIFICIAL_TOOL_TEST_ONLY"
        }))

    def run_gate(self,**override):
        kw=dict(authority_pin=digest(self.authority),receipt_pin=digest(self.receipt),max_seconds=60)
        kw.update(override)
        return q.run(self.snapshot,self.receipt,self.authority,self.out,**kw)

    def test_full_private_clone_runner(self):
        before=digest(self.snapshot)
        result=self.run_gate()
        self.assertEqual(result["status"],"PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS")
        self.assertEqual(result["windows"]["previous_seven"]["exact_ordered_rows"],58)
        self.assertEqual(result["windows"]["previous_seven"]["nonempty_pages"],3)
        self.assertEqual(result["windows"]["p3_window"]["start"],"2026-12-24")
        self.assertEqual(result["windows"]["p3_window"]["end"],"2026-12-30")
        self.assertEqual(result["audit"]["actual_nonnull_keys_checked"],1)
        self.assertTrue(result["parity"]["exact_original_schema_and_typed_row_parity"])
        self.assertFalse(result["activation_authorized"])
        self.assertFalse(result["full_report_and_link_closure_verified"])
        self.assertEqual(before,digest(self.snapshot))
        with sqlite3.connect(self.snapshot.as_uri()+"?mode=ro&immutable=1",uri=True) as c:
            self.assertFalse(any(r[0].startswith("wtr_ms042_p3_") for r in c.execute("SELECT name FROM sqlite_master")))
        with sqlite3.connect((self.out/"qualification.sqlite").as_uri()+"?mode=ro",uri=True) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM wtr_ms042_p3_pages").fetchone(),(58,))

    def test_wrong_independent_pin(self):
        with self.assertRaisesRegex(q.Blocked,"INDEPENDENT_PIN_MISMATCH"):
            self.run_gate(receipt_pin="0"*64)
        self.assertEqual(list(self.out.iterdir()),[])

    def test_missing_receipt_pin(self):
        with self.assertRaisesRegex(q.Blocked,"INDEPENDENT_PINS_REQUIRED"):
            self.run_gate(receipt_pin="")
        self.assertEqual(list(self.out.iterdir()),[])

    def test_stale_pointer_gate(self):
        with sqlite3.connect(self.snapshot) as c:
            c.execute("UPDATE ms_route_latest_meta SET ready=0")
        self.bind()
        with self.assertRaisesRegex(q.Blocked,"LATEST_POINTER_NOT_READY"):
            self.run_gate()
        self.assertEqual(list(self.out.iterdir()),[])

    def test_sidecar_denial(self):
        Path(str(self.snapshot)+"-wal").touch()
        with self.assertRaisesRegex(q.Blocked,"UNRESOLVED_SIDECAR"):
            self.run_gate()
        self.assertEqual(list(self.out.iterdir()),[])

    def test_original_data_tamper_denied_by_authorizer(self):
        clone=self.out/"clone.sqlite"
        clone.touch()
        c=sqlite3.connect(str(clone.resolve()))
        try:
            c.execute("CREATE TABLE original(x)")
            q.guard_candidate(c,clone,"wtr_ms042_p3","idx_audit_sync_ms_routes_record_timestamp",float("inf"))
            with self.assertRaises(sqlite3.DatabaseError):
                c.execute("INSERT INTO original VALUES(1)")
            self.assertEqual(c.execute("SELECT * FROM original").fetchall(),[])
        finally:c.close()

    def test_all_table_parity_detects_unchanged_count_but_changed_bytes(self):
        a=sqlite3.connect(":memory:");b=sqlite3.connect(":memory:")
        try:
            for db in (a,b):db.execute("CREATE TABLE example(id INTEGER PRIMARY KEY,value BLOB)")
            a.execute("INSERT INTO example VALUES(1,?)",(b"before",))
            b.execute("INSERT INTO example VALUES(1,?)",(b"after",))
            with self.assertRaisesRegex(q.Blocked,"ORIGINAL_ROW_CONTENT_MISMATCH"):
                q.original_parity(a,b,q.schema_objects(a),float("inf"))
        finally:a.close();b.close()

    def test_dirty_output_denial(self):
        (self.out/"exists").touch()
        with self.assertRaisesRegex(q.Blocked,"EMPTY_PRIVATE_OUTPUT_REQUIRED"):
            self.run_gate()

    def test_bangkok_capture_boundary(self):
        self.assertEqual(q.windows("2026-12-31T17:00:00Z")["previous_seven"],("2026-12-25","2026-12-31"))
        self.assertEqual(q.windows("2026-12-31T16:59:59Z")["previous_seven"],("2026-12-24","2026-12-30"))

if __name__=="__main__":unittest.main(verbosity=2)
