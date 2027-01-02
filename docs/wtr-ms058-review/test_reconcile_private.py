"""Focused synthetic tests of new classification and reconciliation, no real rows."""
import sqlite3
import unittest
from reconcile_private import Census, row_class, row_class as classify, table_contract, proof_id, Blocked

class Overlap(unittest.TestCase):
    def setUp(self):
        self.d=sqlite3.connect(":memory:")
        self.v={"columns":["rowid","id","v"],"pk":["id"]}
        self.d.execute("CREATE TABLE items(id TEXT PRIMARY KEY,v BLOB)")
        self.d.executemany("INSERT INTO items(rowid,id,v) VALUES(?,?,?)",[(1,"A","001"),(2,"B",2),(3,"C",None),(4,"D","old")])
    def tearDown(self):self.d.close()
    def test_exact_typed(self):
        table_contract(self.d,"items",self.v)
        self.assertEqual(classify(self.d,"items",self.v,(1,"A","001")),"identical")
        self.assertEqual(classify(self.d,"items",self.v,(2,"B","2")),"same_rowid_different_values")
    def test_relocated_same(self):
        self.assertEqual(classify(self.d,"items",self.v,(8,"C",None)),"relocated_same_values")
    def test_relocated_changed(self):
        self.assertEqual(classify(self.d,"items",self.v,(8,"D","new")),"relocated_different_values")
    def test_archive_only_free_vs_collision(self):
        self.assertEqual(classify(self.d,"items",self.v,(9,"E",None)),"archive_only_free_rowid")
        self.assertEqual(classify(self.d,"items",self.v,(1,"E",None)),"archive_only_rowid_collision")
    def test_schema_drift_denied(self):
        self.d.execute("ALTER TABLE items ADD COLUMN drift TEXT")
        with self.assertRaises(Blocked):table_contract(self.d,"items",self.v)

class Links(unittest.TestCase):
    def setUp(self):
        self.d=sqlite3.connect(":memory:");self.c=Census(self.d)
    def tearDown(self):self.d.close()
    def test_bidirectional_census_same_hub(self):
        c=self.c
        c.route(0,"A","a b c");c.route(0,"A","missing");c.route(0,"A","multi")
        c.group(0,"A","2026-01-01","L","archive")
        c.route(1,"A","archive")
        c.group(1,"A","2026-01-01","X","ABC")
        c.group(1,"B","2026-01-01","X","missing")
        c.group(1,"A","2026-01-01","X","multi")
        c.group(1,"A","2026-01-02","X","multi")
        r=c.result()
        self.assertEqual(r["archived_route_proof_keys_no_archive_group"],3)
        self.assertEqual(r["archive_missing_matched_current_same_hub"],2)
        self.assertEqual(r["archive_missing_current_multiple_groups"],1)
        self.assertEqual(r["archive_missing_unresolved_both"],1)
        self.assertEqual(r["archive_missing_unresolved_current_other_hub_only"],1)
        self.assertEqual(r["current_missing_matched_archive_same_hub"],1)
    def test_cross_hub_never_resolves(self):
        self.c.route(0,"A","proof");self.c.group(0,"B","2026-01-01","L","proof")
        r=self.c.result();self.assertEqual(r["archived_route_proof_keys_other_hub_archive_only"],1)
        self.assertEqual(r["archived_route_proof_keys_match_archive"],0)
    def test_unsupported_proof(self):
        with self.assertRaises(Blocked):proof_id(23456)
        with self.assertRaises(Blocked):proof_id("ไทย")
        self.assertEqual(proof_id("a \u0085b"),"AB")
    def test_invalid_snapshot_count(self):
        with self.assertRaises(Blocked):
            self.c.observe(0,"ms_proof_snapshots",dict(hub="A",business_day="2026-01-01",total_count=1,rows_json="[]"))

if __name__=="__main__":unittest.main()
