import sys, pathlib, unittest, sqlite3, json, tempfile
HERE=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"wtr-ms035-038-review"))
import fixtures, rehearsal as oracle
from scoped_seed import build,projection,r,m

class SeedTests(unittest.TestCase):
    def run_model(self,c,today=fixtures.TODAY,**kw):
        c.commit();c.execute("PRAGMA query_only=ON")
        target=sqlite3.connect(":memory:");ledger=sqlite3.connect(":memory:")
        result=build(c,ledger,target,today,**kw)
        return result,target
    def test_exact_oracle_and_no_old_payload_fetch(self):
        c=fixtures.make_fixture();want=oracle.plan_seed(c,fixtures.TODAY)
        trace=[];c.set_trace_callback(trace.append)
        result,t=self.run_model(c)
        for tab in r.TRANSFER:
            self.assertEqual(r.table_hash(r.rows(t,tab)),r.table_hash(want.selected[tab]),tab)
            self.assertEqual(result["tables"][tab]["retained"],len(want.retained[tab]),tab)
        whole=[sql for sql in trace if sql.startswith("SELECT rowid AS _rid,* FROM")]
        self.assertTrue(whole)
        self.assertTrue(all(" WHERE rowid IN (" in s for s in whole))
        self.assertEqual(result["full_payload_rows"],56)
        self.assertEqual(result["retained_rows"],37)
        self.assertFalse(c.in_transaction)
    def test_shift_window(self):
        c=fixtures.make_fixture();want=oracle.plan_seed(c,"2027-01-02")
        result,t=self.run_model(c,"2027-01-02")
        self.assertEqual(result["root_dates"],["2027-01-01","2027-01-02","2027-01-03"])
        for tab in r.TRANSFER:self.assertEqual(r.table_hash(r.rows(t,tab)),r.table_hash(want.selected[tab]))
    def test_old_large_payload_is_not_returned_in_projection(self):
        c=fixtures.make_fixture()
        c.execute("UPDATE ms_route_history SET payload_json=json_set(payload_json,'$.unneeded',?) WHERE rowid=3",("x"*200000,))
        v=c.execute(projection("ms_route_history")).fetchall()[0]["payload_json"]
        self.assertLess(len(v),1000); self.assertNotIn("unneeded",v)
        result,t=self.run_model(c)
        self.assertIsNone(t.execute("SELECT 1 FROM ms_route_history WHERE rowid=3").fetchone())
    def test_source_unchanged(self):
        c=fixtures.make_fixture();before={t:r.table_hash(r.rows(c,t)) for t in r.TRANSFER}
        self.run_model(c)
        self.assertEqual(before,{t:r.table_hash(r.rows(c,t)) for t in r.TRANSFER})
        self.assertEqual(c.execute("PRAGMA query_only").fetchone()[0],1)
    def test_single_snapshot_despite_concurrent_writer(self):
        with tempfile.TemporaryDirectory() as d:
            db=str(pathlib.Path(d)/"synthetic.sqlite")
            c=fixtures.make_fixture(db);c.execute("PRAGMA journal_mode=WAL")
            writer=sqlite3.connect(db)
            want=oracle.plan_seed(c,fixtures.TODAY)
            fired=[]
            def concurrent(sql):
                if not fired and sql.startswith("SELECT rowid AS _rid,hub,route_id,snapshot_at"):
                    writer.execute("UPDATE ms_route_history SET payload_json=json_set(payload_json,'$.expectedParcels',999) WHERE rowid=41")
                    writer.commit();fired.append(True)
            c.set_trace_callback(concurrent)
            result,t=self.run_model(c)
            self.assertEqual(fired,[True])
            for tab in r.TRANSFER:self.assertEqual(r.table_hash(r.rows(t,tab)),r.table_hash(want.selected[tab]))
            self.assertIn("999",c.execute("SELECT payload_json FROM ms_route_history WHERE rowid=41").fetchone()[0])
            c.close();writer.close()
    def test_schema_drift(self):
        c=fixtures.make_fixture();c.execute("ALTER TABLE ms_route_history ADD COLUMN unexpected TEXT")
        with self.assertRaisesRegex(ValueError,"TRANSFER_SCHEMA_DRIFT"):self.run_model(c)
    def test_duplicate_json_key_blocks(self):
        c=fixtures.make_fixture()
        c.execute("UPDATE ms_route_history SET payload_json=? WHERE rowid=3",('{"id":"old-before-window","proofId":"A","proofId":"B"}',))
        with self.assertRaises(sqlite3.DatabaseError):self.run_model(c)
    def test_nonstring_json_id_blocks(self):
        c=fixtures.make_fixture()
        c.execute("UPDATE ms_route_history SET payload_json=json_set(payload_json,'$.proofId',123) WHERE rowid=3")
        with self.assertRaises(sqlite3.DatabaseError):self.run_model(c)
    def test_invalid_snapshot_blocks(self):
        c=fixtures.make_fixture()
        c.execute("UPDATE ms_proof_snapshots SET rows_json='[12]' WHERE business_day='2026-12-31'")
        with self.assertRaises(sqlite3.DatabaseError):self.run_model(c)
    def test_row_cap(self):
        c=fixtures.make_fixture()
        with self.assertRaisesRegex(ValueError,"WORK_BOUND"):self.run_model(c,max_rows=1)
        self.assertFalse(c.in_transaction)
    def test_payload_bound_rolls_back(self):
        c=fixtures.make_fixture();c.execute("PRAGMA query_only=ON");t=sqlite3.connect(":memory:")
        with self.assertRaisesRegex(ValueError,"PAYLOAD_BOUND"):build(c,sqlite3.connect(":memory:"),t,fixtures.TODAY,max_payload_bytes=1)
        self.assertEqual(t.execute("SELECT count(*) FROM ms_route_registry").fetchone()[0],0)
    def test_writable_rejected(self):
        c=fixtures.make_fixture()
        with self.assertRaisesRegex(ValueError,"SOURCE_NOT_READ_ONLY"):build(c,sqlite3.connect(":memory:"),sqlite3.connect(":memory:"),fixtures.TODAY)
    def test_unapproved_tables(self):
        for t in ["users","ms_connections","ms_live_cache","ms_route_history; DROP TABLE users"]:
            with self.assertRaisesRegex(ValueError,"UNAUTHORIZED_TABLE"):projection(t)

if __name__=="__main__":unittest.main(verbosity=2)
