"""Tests use synthetic local fixtures only. No live data or account authorization."""
from pathlib import Path
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import seed_capacity as s
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"wtr-ms035-038-review"))
import fixtures as f
import rehearsal as r

class Trial(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.src=f.make_fixture()
        self.addCleanup(self.src.close)
    def run_model(self,rolling=False,today=f.TODAY):
        self.src.commit();self.src.execute("PRAGMA query_only=ON")
        self.ledger=sqlite3.connect(self.root/"ledger.sqlite")
        self.target=sqlite3.connect(self.root/"model.sqlite")
        self.addCleanup(self.ledger.close);self.addCleanup(self.target.close)
        return s.build(self.src,self.ledger,self.target,s.pinned("r"),today,rolling,s.Guard(self.root))
    def assert_same(self,rolling=False,today=f.TODAY):
        old=r.plan_seed(self.src,today,rolling)
        stats,digests=self.run_model(rolling,today)
        for t in r.TRANSFER:
            self.assertEqual(r.table_hash(r.rows(self.target,t)),r.table_hash(old.selected[t]),t)
            self.assertEqual(stats["tables"][t]["retained"],len(old.retained[t]))
            for rows,kind in ((old.selected[t],"selected"),(old.retained[t],"retained")):
                h=hashlib.sha256()
                for row in sorted(rows,key=lambda x:x["_rid"]):s.append_digest(h,r.canonical(r.row_values(row)))
                self.assertEqual(digests[t][kind+"_sha256"],h.hexdigest())
            if t!=r.REGISTRY:self.assertEqual(stats["tables"][t]["dependency"],old.dependency_rows[t])
        self.assertEqual(stats["proof_ambiguous"],old.proof_ambiguous)
        self.assertEqual(stats["proof_unresolved"],old.proof_unresolved)
        self.assertEqual(stats["cross_hub_candidates"],old.cross_hub_candidates)
        self.assertEqual(stats["root_dates"],sorted(x.isoformat() for x in old.root_dates))
        return stats
    def test_initial_exact(self):
        x=self.assert_same()
        self.assertEqual((x["source_rows"],x["selected_rows"],x["retained_rows"]),(93,56,37))
    def test_rolling_exact(self):
        x=self.assert_same(True)
        self.assertEqual(len(x["root_dates"]),9)
    def test_january_boundary(self):
        x=self.assert_same(today="2027-01-01")
        self.assertEqual(x["root_dates"],["2026-12-31","2027-01-01","2027-01-02"])
    def test_link_chain(self):
        f.route(self.src,"older-chain",proof="CHAIN",actual=f.ts("2026-12-20"),tbr=f.ts("2026-12-20"),rowid=150)
        # Group links two different Proof IDs transitively from selected root.
        self.src.execute("UPDATE ms_proof_events SET snapshot_json=? WHERE line_id='old-leg'",
                         (json.dumps({"lineId":"old-leg","proofId":"CHAIN"}),))
        x=self.assert_same()
        self.assertEqual(self.target.execute("SELECT count(*) FROM ms_route_history WHERE route_id='older-chain'").fetchone()[0],1)
        self.assertGreater(x["selected_rows"],56)
    def test_ambiguous_hub_no_merge(self):
        x=self.assert_same()
        self.assertEqual((x["proof_ambiguous"],x["cross_hub_candidates"]),(1,1))
        self.assertEqual(self.target.execute("SELECT count(*) FROM ms_route_registry WHERE hub=?",(f.OTHER,)).fetchone()[0],0)
        self.assertEqual(self.target.execute("SELECT count(*) FROM ms_proof_details_v2 WHERE line_id='incidental'").fetchone()[0],0)
    def test_typed_blob_and_text(self):
        self.src.execute("UPDATE truck_history SET status=? WHERE id='active-old'",(b"\x00\xff\x10",))
        self.assert_same()
        self.assertEqual(self.target.execute("SELECT typeof(status),status FROM truck_history WHERE id='active-old'").fetchone()[1],b"\x00\xff\x10")
    def test_missing_registry(self):
        self.src.execute("DELETE FROM ms_route_registry WHERE route_id='cross'")
        with self.assertRaisesRegex(s.Blocked,"MISSING_ROUTE_REGISTRY"):self.run_model()
    def test_schema_drift(self):
        self.src.execute("ALTER TABLE ms_routes ADD COLUMN unexpected TEXT")
        with self.assertRaisesRegex(s.Blocked,"TRANSFER_SCHEMA_DRIFT"):self.run_model()
    def test_unknown_table(self):
        self.src.execute("CREATE TABLE unexpected(x)")
        with self.assertRaisesRegex(s.Blocked,"TABLE_INVENTORY_DRIFT"):self.run_model()
    def test_malformed_payload(self):
        self.src.execute("UPDATE ms_route_history SET payload_json='not json' WHERE rowid=41")
        with self.assertRaisesRegex(ValueError,"INVALID_PAYLOAD_JSON"):self.run_model()
    def test_noncanonical_snapshot(self):
        self.src.execute("UPDATE ms_route_history SET snapshot_at='2026-12-30T18:10:00Z' WHERE rowid=41")
        with self.assertRaisesRegex(ValueError,"SNAPSHOT_TIMESTAMP_NOT_CANONICAL"):self.run_model()
    def test_pointer_business_day_and_controls(self):
        x=self.assert_same()
        self.assertEqual(x["latest_pointer_ready"],False)
        for k in ("CONTROL_RETAIN_SOURCE_NEVER_COPY","EPHEMERAL_REBUILD_NOT_COPY"):
            for t in r.CLASS[k]:self.assertEqual(self.target.execute("SELECT count(*) FROM "+r.q(t)).fetchone()[0],0)
        self.target.execute("UPDATE ms_route_latest SET business_day='1900-01-01'")
        with self.assertRaisesRegex(s.Blocked,"LATEST_POINTER_MISMATCH"):s.verify_pointer(self.target)
    def test_over_old_row_ceiling(self):
        # 55,000 added history rows; mix selected and retained, same route
        # closure as existing data. This is not a multi-GB/load qualification.
        chosen=self.src.execute("SELECT payload_json FROM ms_route_history WHERE rowid=41").fetchone()[0]
        other=self.src.execute("SELECT payload_json FROM ms_route_history WHERE rowid=3").fetchone()[0]
        self.src.executemany("""INSERT INTO ms_route_history
          (history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by)
          VALUES(?,?,?,?,?,?,?)""",((f"bulk-{i}","cross" if i%2==0 else "old-before-window",f.HUB,
          "UPDATED",f.ts("2026-12-30","18:10:00") if i%2==0 else f.ts("2026-12-20"),
          chosen if i%2==0 else other,"fixture") for i in range(55000)))
        self.src.commit()
        with self.assertRaisesRegex(r.Blocked,"FIXTURE_CAPACITY_BOUND"):r.plan_seed(self.src,f.TODAY)
        x,_=self.run_model()
        self.assertEqual((x["source_rows"],x["selected_rows"],x["retained_rows"]),(55093,27556,27537))
        self.assertEqual(x["tables"]["ms_route_history"]["selected"],27511)
        self.assertGreater(x["local_sqlite_image_bytes"],0)
        print("LARGE_FIXTURE",json.dumps({k:x[k] for k in ("source_rows","selected_rows","retained_rows","local_sqlite_image_bytes","local_sqlite_changes")},sort_keys=True))
    def test_many_distinct_graph_nodes(self):
        # Distinct identities and a long connected chain exercise recursive
        # deduplication, not merely many repeats of the same identity.
        chain_count=2400
        for i in range(chain_count):
            ident=f"chain-{i}"
            proof=f"CHAIN-{i}"
            f.route(self.src,ident,proof=proof,actual=f.ts("2026-12-30" if i==0 else "2026-12-20"),
                    tbr=f.ts("2026-12-30" if i==0 else "2026-12-20"),rowid=1000+i)
            if i+1<chain_count:
                f.insert(self.src,"ms_proof_events",id=f"chain-event-{i}",hub=f.HUB,
                         business_day="2026-12-20",line_id=f"chain-group-{i}",
                         proof_id=proof,new_state=2,changed_at=f.ts("2026-12-20"),
                         snapshot_json=json.dumps({"lineId":f"chain-group-{i}","proofId":f"CHAIN-{i+1}"}))
        self.src.commit()
        x=self.assert_same()
        self.assertEqual(x["route_keys"],2408)
        self.assertEqual(x["proof_groups"],2403)
        self.assertEqual(x["selected_rows"],7255)
        print("DISTINCT_GRAPH_FIXTURE",json.dumps({k:x[k] for k in ("source_rows","selected_rows","retained_rows","route_keys","proof_groups")},sort_keys=True))
    def test_capacity_bound(self):
        self.assertEqual(s.disk_required(2_159_996_928),11_403_964_416)
        with self.assertRaises(s.Blocked):s.disk_required(s.MAX_IMAGE+1)
    def test_time_bound(self):
        g=s.Guard(self.root,seconds=-1)
        with self.assertRaisesRegex(s.Blocked,"LOCAL_TIME_BOUND"):g.check()
    def test_private_wrapper_bad_scope_and_pin(self):
        self.src.close()
        root=self.root;inp=root/"in";out=root/"out";inp.mkdir(mode=0o700);out.mkdir(mode=0o700)
        snap=inp/"normalized.sqlite";rec=inp/"receipt.json";auth=inp/"authority.json"
        c=f.make_fixture(snap);c.close()
        auth.write_text("{}");rec.write_text('{"scope":"ARCHIVE_PART"}')
        n=s.pinned("n")
        with self.assertRaisesRegex(s.Blocked,"NOT_MS044_CURRENT_NORMALIZED_RECEIPT"):
            s.run(snap,rec,auth,out,n.digest(auth),n.digest(rec),"a"*64)
        with self.assertRaisesRegex(s.Blocked,"INDEPENDENT_PIN_MISMATCH"):
            s.run(snap,rec,auth,out,"b"*64,n.digest(rec),"a"*64)
    def test_private_wrapper_synthetic_admission(self):
        self.src.close()
        inp=self.root/"in";out=self.root/"out";inp.mkdir(mode=0o700);out.mkdir(mode=0o700)
        snap=inp/"normalized.sqlite";rec=inp/"receipt.json";auth=inp/"authority.json"
        c=f.make_fixture(snap);c.close()
        # Deliberately fabricated receipt for isolated wrapper exercise ONLY;
        # no actual provider identity or authorization is certified by this test.
        n=s.pinned("n");auth.write_text('{"TEST_ONLY":true}')
        source_pin="a"*64
        rd={"format":"WTR_MS033_NORMALIZED_COPY_V1","scope":n.CURRENT,
            "source_organization":n.DEV_IDENTITY[0],"source_database":n.DEV_IDENTITY[1],
            "generation":"fixture","source_receipt_sha256":source_pin,
            "captured_at_utc":"2026-12-30T18:00:00Z","snapshot_watermark":"fixture",
            "wal_disposition":"VERIFIED_NO_LOG_REQUIRED","normalized_sha256":n.digest(snap),
            "size_bytes":snap.stat().st_size,"authority_manifest_sha256":n.digest(auth),
            "integrity_check":"ok","input_unchanged":True}
        rec.write_text(json.dumps(rd))
        result=s.run(snap,rec,auth,out,n.digest(auth),n.digest(rec),source_pin)
        self.assertEqual(result["status"],"LOCAL_SEED_CAPACITY_MODEL_PASS")
        self.assertEqual(result["selected_rows"],56)
        self.assertNotIn("tables",result)
        self.assertFalse(result["activation_authorized"])
        self.assertFalse(result["remote_provenance_verified_by_tool"])
        evidence=json.loads((out/"private-evidence.json").read_text())
        self.assertEqual(evidence["private_bindings"]["seed_model_sha256"],n.digest(out/"seed-model.sqlite"))
        self.assertEqual(evidence["private_bindings"]["normalized_sha256"],n.digest(snap))
        self.assertEqual((out/"seed-model.sqlite").stat().st_mode&0o777,0o600)

if __name__=="__main__":unittest.main(verbosity=2)
