#!/usr/bin/env python3
import datetime as dt
import gzip
import json
import pathlib
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import fixtures as f
import rehearsal as r

class Fixture(unittest.TestCase):
    def setUp(self):
        self.src=f.make_fixture()
        self.plan=r.plan_seed(self.src,f.TODAY)
        self.d1=f.empty()
    def tearDown(self):
        self.d1.close();self.src.close()
    def seed(self):return r.seed(self.d1,self.plan)
    def key(self,start="2026-12-30",end="2026-12-30",asof="2026-12-31T12:00:00.000Z",hub=f.HUB,watermark="SYNTHETIC-G1"):
        return r.report_key(hub,start,end,asof,watermark)
    def count(self,t):return self.d1.execute("SELECT count(*) FROM "+t).fetchone()[0]
    def get(self,t,id):
        return dict(self.d1.execute("SELECT rowid AS _rid,* FROM "+t+" WHERE id=?",(id,)).fetchone())

class TestMS035(Fixture):
    def test_exact_schema_pins(self):
        self.assertEqual(r.verify_sources(),23)
        self.assertEqual(len({x for k,v in r.CLASS.items() if k!="SQLITE_INTERNAL_NEVER_COPY" for x in v}),27)
        self.assertEqual(len(r.TRANSFER),13)
    def test_schema_drift(self):
        self.src.execute("CREATE TABLE unexpected(id INTEGER)")
        with self.assertRaisesRegex(r.Blocked,"TABLE_INVENTORY_DRIFT"):r.plan_seed(self.src,f.TODAY)
    def test_seed_bangkok_year_boundary(self):
        self.assertEqual({x.isoformat() for x in r.window(f.TODAY)},{"2026-12-30","2026-12-31","2027-01-01"})
    def test_seed_leap_day(self):
        self.assertEqual({x.isoformat() for x in r.window("2028-02-29")},{"2028-02-28","2028-02-29","2028-03-01"})
    def test_seven_past_days_exclude_today_tomorrow(self):
        self.assertEqual([x.isoformat() for x in r.historical(f.TODAY)],[f"2026-12-{i}" for i in range(24,31)])
    def test_bangkok_midnight_boundary(self):
        self.assertEqual(r.timestamp_day("2026-12-30T16:59:59.999Z"),dt.date(2026,12,30))
        self.assertEqual(r.timestamp_day("2026-12-30T17:00:00Z"),dt.date(2026,12,31))
    def test_invalid_calendar_day(self):
        with self.assertRaisesRegex(r.Blocked,"INVALID_DAY"):r.window("2026-02-30")
    def test_unzoned_timestamp(self):
        with self.assertRaisesRegex(r.Blocked,"TIMESTAMP_WITHOUT_ZONE"):r.timestamp("2026-12-30T01:00:00")
    def test_partition_exact_content_and_rowid(self):
        r.partition(self.plan,r.data(self.src))
        self.assertEqual(sum(map(len,self.plan.selected.values())),56)
        self.assertEqual(sum(map(len,self.plan.retained.values())),37)
    def test_cross_day_route_full_history(self):
        x=[v for v in self.plan.selected["ms_route_history"] if v["route_id"]=="cross"]
        self.assertEqual([v["_rid"] for v in x],[34,39,41])
        self.assertEqual(r.timestamp_day(json.loads(x[0]["payload_json"])["estimatedDepartureAt"]),dt.date(2026,12,30))
        self.assertEqual(r.timestamp_day(json.loads(x[2]["payload_json"])["actualArrivalAt"]),dt.date(2026,12,31))
    def test_tomorrow_not_far_future(self):
        self.assertIn((f.HUB,"tomorrow"),self.plan.routes)
        self.assertNotIn((f.HUB,"future-far"),self.plan.routes)
    def test_open_and_missing_enrichment_older_kept(self):
        self.assertIn((f.HUB,"older-open"),self.plan.routes)
        self.assertIn((f.HUB,"older-unresolved"),self.plan.routes)
        self.assertNotIn((f.HUB,"older-closed"),self.plan.routes)
    def test_schedule_kit_metadata_not_root(self):
        self.assertNotIn((f.HUB,"metadata-only"),self.plan.routes)
    def test_older_proof_all_linked_tables(self):
        for t in r.PROOF_LINES:
            self.assertTrue(any(x["line_id"]=="old-leg" for x in self.plan.selected[t]),t)
        self.assertTrue(any(x["business_day"]=="2026-12-21" for x in self.plan.selected["ms_proof_snapshots"]))
    def test_missing_proof_candidate_not_invented(self):
        f.route(self.src,"unknown-proof",proof="NOT-IN-FIXTURE",estimate=f.ts("2026-12-31"),state=0,
                current=True,rowid=500,snapshot=f.ts("2026-12-31"))
        self.src.commit()
        plan=r.plan_seed(self.src,f.TODAY)
        self.assertIn((f.HUB,"unknown-proof"),plan.routes)
        self.assertEqual(plan.proof_unresolved,1)
    def test_same_hub_ambiguous_retained_not_resolved(self):
        self.assertEqual(self.plan.proof_ambiguous,1)
        self.assertTrue({(f.HUB,"2026-12-21","old-leg"),(f.HUB,"2026-12-23","ambiguous-leg"),(f.HUB,"2026-12-31","today-leg")}<=self.plan.proof_lines)
    def test_same_proof_other_hub_isolation(self):
        self.assertNotIn((f.OTHER,"other-proof"),self.plan.routes)
        self.assertEqual(self.plan.cross_hub_candidates,1)
        self.assertFalse(any(x["hub"]==f.OTHER for x in self.plan.selected["ms_proof_events"]))
    def test_indivisible_snapshot_incidental_not_root(self):
        snap=next(x for x in self.plan.selected["ms_proof_snapshots"] if x["business_day"]=="2026-12-21")
        self.assertIn("incidental",snap["rows_json"])
        self.assertFalse(any(x["line_id"]=="incidental" for x in self.plan.selected["ms_proof_details_v2"]))
    def test_truck_history_cross_day_dependency(self):
        self.assertEqual({x["history_id"] for x in self.plan.selected["truck_history"]},{"truck-1","truck-3"})
    def test_cancellation_dependency(self):
        self.assertEqual([x["route_id"] for x in self.plan.selected["ms_route_cancellations"]],["cross"])
    def test_exact_seed_and_no_duplicate_writes(self):
        self.assertEqual(self.seed()["inserted"],56)
        self.assertEqual(self.seed(),{"inserted":0,"local_sqlite_change_count":0})
        r.verify_seed(self.d1,self.plan)
    def test_no_control_or_lease_rows_copied(self):
        self.seed()
        for group in ("CONTROL_RETAIN_SOURCE_NEVER_COPY","EPHEMERAL_REBUILD_NOT_COPY"):
            for t in r.CLASS[group]:
                self.assertGreater(self.src.execute("SELECT count(*) FROM "+t).fetchone()[0],0,t)
                self.assertEqual(self.count(t),0,t)
    def test_pointer_tie_and_ready_false(self):
        self.seed();self.assertEqual(self.d1.execute("SELECT history_rowid FROM ms_route_latest WHERE route_id='cross'").fetchone()[0],41)
        self.assertEqual(self.d1.execute("SELECT ready FROM ms_route_latest_meta").fetchone()[0],0)
    def test_lifetime_registry_not_false_global_total(self):
        self.seed()
        self.assertLess(self.count("ms_route_registry"),self.src.execute("SELECT count(*) FROM ms_route_registry").fetchone()[0])
        self.assertEqual(self.count("ms_route_registry"),len(self.plan.routes))
    def test_raw_json_preserved_not_reformatted(self):
        self.seed()
        src=self.src.execute("SELECT payload_json FROM ms_route_history WHERE rowid=39").fetchone()[0]
        self.assertEqual(self.d1.execute("SELECT payload_json FROM ms_route_history WHERE rowid=39").fetchone()[0],src)
        self.assertIn('": "',src)
    def test_rowid_conflict_fails_without_partial_copy(self):
        self.d1.execute("INSERT INTO ms_route_registry(rowid,hub,route_id) VALUES(1,'conflicting','other')")
        self.d1.commit()
        # rowid=1 may not be selected; use an actual selected rowid instead.
        self.d1.execute("DELETE FROM ms_route_registry");self.d1.commit()
        rid=self.plan.selected[r.REGISTRY][0]["_rid"]
        self.d1.execute("INSERT INTO ms_route_registry(rowid,hub,route_id) VALUES(?,'conflicting','other')",(rid,));self.d1.commit()
        with self.assertRaisesRegex(r.Blocked,"ROWID_CONTENT_CONFLICT"):self.seed()
        self.assertEqual(self.count("ms_route_history"),0)
        self.assertEqual(self.count("ms_route_registry"),1)
    def test_unique_collision_fails_rollback(self):
        a=self.plan.selected["ms_route_history"][0]
        copy=dict(a);copy["_rid"]+=10000
        with self.d1:r.put_exact(self.d1,"ms_route_history",copy)
        with self.assertRaisesRegex(r.Blocked,"PRIMARY_OR_UNIQUE_KEY_CONFLICT"):self.seed()
        self.assertEqual(self.count("ms_route_registry"),0)
        self.assertEqual(self.count("ms_route_history"),1)
    def test_missing_registry_rejected(self):
        self.src.execute("DELETE FROM ms_route_registry WHERE route_id='cross'")
        with self.assertRaisesRegex(r.Blocked,"MISSING_ROUTE_REGISTRY"):r.plan_seed(self.src,f.TODAY)
    def test_bad_history_payload_rejected(self):
        self.src.execute("UPDATE ms_route_history SET payload_json='bad' WHERE rowid=39")
        with self.assertRaisesRegex(r.Blocked,"INVALID_PAYLOAD_JSON"):r.plan_seed(self.src,f.TODAY)
    def test_mismatched_history_id_rejected(self):
        self.src.execute("UPDATE ms_route_history SET payload_json=json_set(payload_json,'$.id','wrong') WHERE rowid=39")
        with self.assertRaisesRegex(r.Blocked,"HISTORY_IDENTITY_MISMATCH"):r.plan_seed(self.src,f.TODAY)
    def test_nonnormalized_observation_timestamp_rejected(self):
        self.src.execute("UPDATE ms_route_history SET snapshot_at='2026-12-31T01:10:00+07:00' WHERE rowid=39")
        with self.assertRaisesRegex(r.Blocked,"SNAPSHOT_TIMESTAMP_NOT_CANONICAL"):
            r.plan_seed(self.src,f.TODAY)
    def test_invalid_proof_snapshot_rejected(self):
        self.src.execute("UPDATE ms_proof_snapshots SET rows_json='{}' WHERE business_day='2026-12-21'")
        with self.assertRaisesRegex(r.Blocked,"INVALID_PROOF_SNAPSHOT"):r.plan_seed(self.src,f.TODAY)
    def test_fixture_bound(self):
        with patch.object(r,"MAX_FIXTURE_ROWS",1):
            with self.assertRaisesRegex(r.Blocked,"FIXTURE_CAPACITY_BOUND"):r.plan_seed(self.src,f.TODAY)
    def test_source_hash_unchanged_on_disk(self):
        with tempfile.TemporaryDirectory(prefix="wtr-ms035-fixture-") as d:
            p=pathlib.Path(d)/"source.db";a=f.make_fixture(p);a.close()
            before=r.sha(p.read_bytes())
            c=sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True);c.row_factory=sqlite3.Row
            try:r.plan_seed(c,f.TODAY);r.exact_report(c,self.key())
            finally:c.close()
            self.assertEqual(r.sha(p.read_bytes()),before)
            self.assertEqual(list(pathlib.Path(d).iterdir()),[p])
    def test_rolling_seven_retains_extra_operational(self):
        roll=r.plan_seed(self.src,f.TODAY,rolling=True)
        self.assertIn((f.HUB,"historic-24"),roll.routes)
        self.assertIn((f.HUB,"older-open"),roll.routes)
        self.assertNotIn((f.HUB,"old-before-window"),roll.routes)
        self.assertNotIn((f.HUB,"future-far"),roll.routes)
        self.assertEqual(len(roll.root_dates),9)
    def test_rollover_no_premature_archive_open(self):
        a=r.plan_seed(self.src,f.TODAY,rolling=True);b=r.plan_seed(self.src,"2027-01-01",rolling=True)
        exp=r.expiring_rows(a,b)
        self.assertTrue(any(v["route_id"]=="historic-24" for v in exp["ms_route_history"]))
        self.assertFalse(any(v["route_id"]=="older-open" for v in exp["ms_route_history"]))
        self.assertIn((f.HUB,"older-open"),b.routes)
        r.partition(b,r.data(self.src))

class TestMS036(Fixture):
    def setUp(self):super().setUp();self.seed()
    def test_seven_day_initial_gap_fallback_full_request(self):
        key=self.key("2026-12-24","2026-12-30",asof="2026-12-30T16:59:59.999Z")
        self.assertIsNone(r.certify_scope(self.src,self.d1,key))
        out=r.hybrid_read(self.src,self.d1,key)
        self.assertEqual(out["backend"],"TURSO_RETAINED");self.assertEqual(len(out["data"]["rows"]),7)
        self.assertTrue(out["complete"])
    def test_day_one_full_seven_day_matrix(self):
        for day in r.historical(f.TODAY):
            daystr=day.isoformat()
            boundary=dt.datetime.combine(day+dt.timedelta(days=1),dt.time.min,r.BKK)-dt.timedelta(milliseconds=1)
            cutoff=boundary.astimezone(dt.timezone.utc).isoformat()
            k=self.key(daystr,daystr,asof=cutoff)
            actual=r.hybrid_read(self.src,self.d1,k)
            self.assertTrue(actual["complete"])
            self.assertEqual(actual["backend"],"TURSO_RETAINED")
            self.assertEqual(actual["data"],r.exact_report(self.src,k))
            cert=r.certify_scope(self.src,self.d1,k)
            if cert is not None:
                self.assertEqual(r.hybrid_read(self.src,self.d1,k,cert)["data"],actual["data"])
    def test_seed_day_certified_exact(self):
        k=self.key();cert=r.certify_scope(self.src,self.d1,k)
        self.assertIsNotNone(cert);self.assertFalse(cert["authorization"])
        self.assertEqual(r.hybrid_read(self.src,self.d1,k,cert)["backend"],"D1")
    def test_empty_day_requires_scope_proof(self):
        k=self.key("2026-12-26","2026-12-26",asof="2026-12-26T16:59:59.999Z")
        got=r.hybrid_read(self.src,self.d1,k)
        self.assertEqual(got["backend"],"TURSO_RETAINED");self.assertEqual(got["data"]["rows"],[])
        cert=r.certify_scope(self.src,self.d1,k)
        self.assertEqual(cert["count"],0)
        self.assertEqual(r.hybrid_read(self.src,self.d1,k,cert)["backend"],"D1")
    def test_changed_watermark_invalidates_cert(self):
        cert=r.certify_scope(self.src,self.d1,self.key())
        self.assertEqual(r.hybrid_read(self.src,self.d1,self.key(watermark="SYNTHETIC-G2"),cert)["backend"],"TURSO_RETAINED")
    def test_changed_asof_invalidates_cert(self):
        cert=r.certify_scope(self.src,self.d1,self.key())
        self.assertEqual(r.hybrid_read(self.src,self.d1,self.key(asof="2026-12-31T13:00:00Z"),cert)["backend"],"TURSO_RETAINED")
    def test_wrong_hub_invalidates_cert(self):
        cert=r.certify_scope(self.src,self.d1,self.key())
        self.assertEqual(r.hybrid_read(self.src,self.d1,self.key(hub=f.OTHER),cert)["backend"],"TURSO_RETAINED")
    def test_corrupt_seed_falls_back(self):
        key=self.key();cert=r.certify_scope(self.src,self.d1,key)
        self.d1.execute("UPDATE ms_route_history SET payload_json=json_set(payload_json,'$.routeName','wrong') WHERE route_id='yesterday'")
        self.assertEqual(r.hybrid_read(self.src,self.d1,key,cert)["backend"],"TURSO_RETAINED")
    def test_unavailable_not_fake_empty(self):
        out=r.hybrid_read(self.src,self.d1,self.key("2026-12-24","2026-12-30"),source_unavailable=True)
        self.assertEqual(out["status"],"SOURCE_UNAVAILABLE");self.assertIsNone(out["data"]);self.assertFalse(out["complete"])
    def test_certified_hot_available_when_source_unavailable(self):
        k=self.key();cert=r.certify_scope(self.src,self.d1,k)
        out=r.hybrid_read(self.src,self.d1,k,cert,source_unavailable=True)
        self.assertEqual(out["backend"],"D1")
    def test_stale_cache_exact_key_only(self):
        k=self.key("2026-12-24","2026-12-30");data=r.exact_report(self.src,k)
        cache={"key":k,"data":data}
        got=r.hybrid_read(self.src,self.d1,k,source_unavailable=True,cached=cache)
        self.assertEqual(got["status"],"STALE_FIXTURE");self.assertFalse(got["complete"])
        self.assertIsNone(r.hybrid_read(self.src,self.d1,self.key(watermark="other"),source_unavailable=True,cached=cache)["data"])
    def test_query_dates_limit(self):
        with self.assertRaisesRegex(r.Blocked,"DATE_RANGE"):self.key("2026-12-23","2026-12-30")
    def test_report_no_mixed_union_no_duplicates(self):
        out=r.hybrid_read(self.src,self.d1,self.key("2026-12-24","2026-12-30"))
        ids=[x["route_id"] for x in out["data"]["rows"]]
        self.assertEqual(len(ids),len(set(ids)))
    def test_late_enrichment_does_not_rewrite_asof(self):
        old=self.key("2026-12-31","2026-12-31",asof="2026-12-31T00:00:00Z")
        new=self.key("2026-12-31","2026-12-31",asof="2026-12-31T12:00:00Z")
        self.assertIn("late",[x["route_id"] for x in r.exact_report(self.src,old)["rows"]])
        self.assertNotIn("late",[x["route_id"] for x in r.exact_report(self.src,new)["rows"]])
        earlier=self.key("2026-12-30","2026-12-30",asof="2026-12-31T12:00:00Z")
        self.assertIn("late",[x["route_id"] for x in r.exact_report(self.src,earlier)["rows"]])
    def test_cancel_asof(self):
        earlier=self.key("2026-12-31","2026-12-31",asof="2026-12-31T06:59:59Z")
        later=self.key("2026-12-31","2026-12-31",asof="2026-12-31T07:00:01Z")
        self.assertEqual(r.exact_report(self.src,earlier)["selected_cancellations"],[])
        self.assertEqual([x["route_id"] for x in r.exact_report(self.src,later)["selected_cancellations"]],["cross"])
    def test_canonical_origin_not_eta(self):
        out=r.exact_report(self.src,self.key("2026-12-30","2026-12-30"))
        self.assertIn("origin",[x["route_id"] for x in out["rows"]])
        out=r.exact_report(self.src,self.key("2026-12-31","2026-12-31"))
        self.assertNotIn("origin",[x["route_id"] for x in out["rows"]])
        self.assertNotIn("tomorrow",[x["route_id"] for x in out["rows"]])
    def test_report_caps_without_completeness_claim(self):
        # Temporarily lower test bound by replacing SQL with a query returning
        # more than 5000 rows; do not call provider or alter pinned source.
        class Mock:
            def execute(self,*args):return [dict(route_id=str(i)) for i in range(5001)] if "WITH latest" in args[0] else []
        with self.assertRaisesRegex(r.Blocked,"REPORT_LIMIT_UNPROVEN"):r.exact_report(Mock(),self.key())
    def test_real_sql_limit_guard_and_runtime_cap(self):
        # Actual SQLite and actual JS function at exact 5000/5001 boundary;
        # no private source/local production DB. This is a synthetic finding.
        with tempfile.TemporaryDirectory(prefix="wtr-ms035-fixture-") as d:
            p=pathlib.Path(d);(p/"SYNTHETIC_ONLY").write_text("WTR_MS035_SYNTHETIC_ONLY")
            c=f.empty(p/"bulk.sqlite")
            hub="TEST-BULK";at="2026-12-30T01:00:00.000Z"
            with c:
                c.executemany("INSERT INTO ms_route_registry(hub,route_id,first_seen_at) VALUES(?,?,?)",[(hub,str(i),at) for i in range(5001)])
                c.executemany("INSERT INTO ms_route_history(history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?)",
                    [(str(i),str(i),hub,"FIRST_SEEN",at,json.dumps({"id":str(i),"hub":hub,"attendanceType":"ปลายทาง","actualArrivalAt":at}),"fixture") for i in range(5001)])
            k=self.key(hub=hub)
            with self.assertRaisesRegex(r.Blocked,"REPORT_LIMIT_UNPROVEN"):r.exact_report(c,k)
            self.assertFalse(r.hybrid_read(c,c,k)["complete"])
            c.close();before=r.sha((p/"bulk.sqlite").read_bytes())
            (p/"cases.json").write_text(json.dumps([(hub,"2026-12-30","2026-12-30","2026-12-31T12:00:00Z",True)]))
            out=subprocess.run(["node",str(r.HERE/"runtime_parity.mjs"),str(p/"bulk.sqlite"),str(p/"bulk.sqlite"),str(p/"cases.json")],capture_output=True,text=True)
            self.assertEqual(out.returncode,0,out.stderr);v=json.loads(out.stdout)
            self.assertEqual(v["report_counts"],[{"source":5000,"seed":5000,"source_complete":True,"seed_complete":True}])
            self.assertEqual(before,r.sha((p/"bulk.sqlite").read_bytes()))
            (p/"scope.json").write_text(json.dumps({"hub":hub,"start":"2026-12-30","end":"2026-12-30",
                "asOf":"2026-12-31T12:00:00Z","watermark":"SYNTHETIC-G1"}))
            full=subprocess.run(["node",str(r.HERE/"offline_report.mjs"),str(p/"bulk.sqlite"),str(p/"scope.json")],capture_output=True,text=True)
            self.assertEqual(full.returncode,0,full.stderr);obs=json.loads(full.stdout)
            self.assertEqual((obs["legacy_rows"],obs["full_rows"],obs["pages"]),(5000,5001,21))
            self.assertEqual(obs["page_sizes"],[250]*20+[1])
            self.assertTrue(obs["ordered_prefix_equal"])
            self.assertTrue(obs["capacity_blocked"]);self.assertTrue(obs["bytes_blocked"])
            self.assertEqual((obs["local_report_queries"],obs["provider_calls"],obs["source_writes"]),(2,0,0))
            self.assertFalse(obs["activation_authorized"])
            self.assertEqual(before,r.sha((p/"bulk.sqlite").read_bytes()))
            print("COMPLETE_REPORT_EVIDENCE",json.dumps(obs,sort_keys=True))
            c=r.connect(p/"bulk.sqlite")
            try:
                # synthetic fixture only; stage exact physical source rows
                # at 5000 after removing the final test row and registry link.
                with c:
                    c.execute("DELETE FROM ms_route_history WHERE route_id='5000'")
                    c.execute("DELETE FROM ms_route_registry WHERE route_id='5000'")
                self.assertEqual(len(r.exact_report(c,k)["rows"]),5000)
            finally:c.close()
            print("LIMIT_EVIDENCE",json.dumps({"fixture_source_rows":5001,"runtime_rows":5000,
                "runtime_complete":True,"candidate_guard":"OVERFLOW_BLOCKED","exact_5000_guard":"PASS"}))
    def test_exact_runtime_function_node(self):
        with tempfile.TemporaryDirectory(prefix="wtr-ms035-fixture-") as d:
            p=pathlib.Path(d);(p/"SYNTHETIC_ONLY").write_text("WTR_MS035_SYNTHETIC_ONLY")
            src=f.make_fixture(p/"source.sqlite");st=f.empty(p/"seed.sqlite")
            r.seed(st,r.plan_seed(src,f.TODAY))
            cases=[
              (f.HUB,"2026-12-24","2026-12-30","2026-12-30T16:59:59.999Z",False),
              (f.HUB,"2026-12-30","2026-12-30","2026-12-31T12:00:00.000Z",True),
              (f.HUB,"2026-12-31","2026-12-31","2026-12-31T06:00:00.000Z",True),
              (f.HUB,"2026-12-26","2026-12-26","2026-12-26T16:59:59.999Z",True),
              (f.OTHER,"2026-12-20","2026-12-20","2026-12-20T16:59:59.999Z",False),
              (f.HUB,"2027-01-01","2027-01-01","2026-12-31T12:00:00.000Z",True)]
            src.close();st.close()
            (p/"cases.json").write_text(json.dumps(cases))
            hashes={n:r.sha((p/n).read_bytes()) for n in ("source.sqlite","seed.sqlite")}
            run=subprocess.run(["node",str(r.HERE/"runtime_parity.mjs"),str(p/"source.sqlite"),str(p/"seed.sqlite"),str(p/"cases.json")],capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stderr)
            data=json.loads(run.stdout)
            self.assertEqual((data["checked"],data["equal"],data["fallback"],data["provider_calls"],data["source_writes"]),(6,4,2,0,0))
            self.assertEqual(hashes,{n:r.sha((p/n).read_bytes()) for n in hashes})
            print("RUNTIME_EVIDENCE",json.dumps(data,sort_keys=True))

class TestMS037(Fixture):
    def setUp(self):super().setUp();self.seed()
    def test_lossless_archive_roundtrip(self):
        z,m=r.archive_pack(self.plan.retained);out=r.archive_unpack(z,m)
        self.assertEqual({t:r.table_hash(v) for t,v in out.items()},{t:r.table_hash(v) for t,v in self.plan.retained.items()})
        self.assertEqual(r.archive_pack(self.plan.retained),(z,m))
        self.assertEqual(r.archive_restore(self.d1,out),37)
        for t,v in r.data(self.src).items():self.assertEqual(r.table_hash(r.rows(self.d1,t)),r.table_hash(v),t)
        self.assertEqual(r.archive_restore(self.d1,out),0)
    def test_backup_restore_byte_identical_separate_file(self):
        with tempfile.TemporaryDirectory(prefix="wtr-ms035-fixture-") as d:
            p=pathlib.Path(d);(p/"SYNTHETIC_ONLY").write_text("WTR_MS035_SYNTHETIC_ONLY")
            stage=f.empty(p/"stage.sqlite");r.seed(stage,self.plan);stage.close()
            baseline=r.sha((p/"stage.sqlite").read_bytes())
            receipt=r.fixture_backup(p/"stage.sqlite",p/"backup.sqlite")
            self.assertEqual(receipt["sha256"],baseline)
            stage=r.connect(p/"stage.sqlite")
            with stage:stage.execute("UPDATE ms_routes SET route_name='after' WHERE id='cross'")
            stage.close()
            changed=r.sha((p/"stage.sqlite").read_bytes());self.assertNotEqual(changed,baseline)
            restored=r.fixture_backup(p/"backup.sqlite",p/"restored.sqlite",receipt)
            self.assertEqual(restored["sha256"],baseline)
            self.assertEqual(r.sha((p/"stage.sqlite").read_bytes()),changed)
            c=r.connect(p/"restored.sqlite")
            try:r.verify_seed(c,self.plan)
            finally:c.close()
    def test_backup_tamper_no_overwrite_and_sidecar(self):
        with tempfile.TemporaryDirectory(prefix="wtr-ms035-fixture-") as d:
            p=pathlib.Path(d);(p/"SYNTHETIC_ONLY").write_text("WTR_MS035_SYNTHETIC_ONLY")
            stage=f.empty(p/"stage.sqlite");r.seed(stage,self.plan);stage.close()
            receipt=r.fixture_backup(p/"stage.sqlite",p/"backup.sqlite")
            with self.assertRaisesRegex(r.Blocked,"BACKUP_NO_OVERWRITE"):
                r.fixture_backup(p/"stage.sqlite",p/"backup.sqlite")
            with self.assertRaisesRegex(r.Blocked,"BACKUP_HASH_MISMATCH"):
                r.fixture_backup(p/"backup.sqlite",p/"restore.sqlite",receipt|{"sha256":"0"*64})
            side=p/"backup.sqlite-wal";side.touch()
            with self.assertRaisesRegex(r.Blocked,"UNRESOLVED_FIXTURE_SIDECAR"):
                r.fixture_backup(p/"backup.sqlite",p/"restore.sqlite",receipt)
            self.assertFalse((p/"restore.sqlite").exists())
    def test_archive_corruption_rejected(self):
        z,m=r.archive_pack(self.plan.retained)
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_COMPRESSED_HASH"):r.archive_unpack(z[:-1]+bytes([z[-1]^1]),m)
    def test_archive_wrong_raw_hash(self):
        z,m=r.archive_pack(self.plan.retained);m["raw_sha256"]="0"*64
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_RAW_HASH"):r.archive_unpack(z,m)
    def test_archive_duplicate_rowid_rejected(self):
        z,m=r.archive_pack(self.plan.retained)
        payload=json.loads(gzip.decompress(z))
        table=payload["tables"]["ms_route_history"];table["rows"].append(table["rows"][0]);table["count"]+=1
        raw=r.canonical(payload);z=gzip.compress(raw,mtime=0);m.update(bytes=len(z),raw_bytes=len(raw),sha256=r.sha(z),raw_sha256=r.sha(raw))
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_TABLE_HASH"):r.archive_unpack(z,m)
    def test_archive_unauthorized_table_rejected(self):
        z,m=r.archive_pack(self.plan.retained)
        payload=json.loads(gzip.decompress(z));payload["tables"]["users"]={}
        raw=r.canonical(payload);z=gzip.compress(raw,mtime=0);m.update(bytes=len(z),raw_bytes=len(raw),sha256=r.sha(z),raw_sha256=r.sha(raw))
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_TABLE_SCOPE"):r.archive_unpack(z,m)
    def test_archive_schema_mismatch(self):
        z,m=r.archive_pack(self.plan.retained);m["schema_contract_sha256"]="0"*64
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_SCHEMA_MISMATCH"):r.archive_unpack(z,m)
    def test_archive_pack_rejects_unauthorized_table(self):
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_TABLE_SCOPE"):
            r.archive_pack(self.plan.retained|{"users":[]})
    def test_archive_scope_no_external_claim(self):
        z,m=r.archive_pack(self.plan.retained);m["scope"]="CURRENT"
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_SCOPE"):r.archive_unpack(z,m)
    def test_archive_growth_bound(self):
        z,m=r.archive_pack(self.plan.retained);m["raw_bytes"]=r.MAX_FIXTURE_BYTES+1
        with self.assertRaisesRegex(r.Blocked,"ARCHIVE_SIZE_BOUND"):r.archive_unpack(z,m)
    def test_typed_codec(self):
        for x in (None,0,-7,1.25,-0.0,"รถ🚚\n","1",b"\0\xff"):
            self.assertEqual(r.atom(r.unatom(r.atom(x))),r.atom(x))
    def test_restore_conflict_rollback(self):
        target=next(iter(self.plan.retained["ms_route_history"]))
        wrong=target.copy();wrong["payload_json"]="{}"
        with self.d1:r.put_exact(self.d1,"ms_route_history",wrong)
        before={t:r.table_hash(r.rows(self.d1,t)) for t in r.TRANSFER}
        with self.assertRaisesRegex(r.Blocked,"ROWID_CONTENT_CONFLICT"):r.archive_restore(self.d1,self.plan.retained)
        self.assertEqual(before,{t:r.table_hash(r.rows(self.d1,t)) for t in r.TRANSFER})
    def test_append_ledger_gap_and_idempotency(self):
        r.ledger(self.d1)
        row=self.plan.retained["ms_route_history"][0]
        reg=next(x for x in self.plan.retained[r.REGISTRY] if x["hub"]==row["hub"] and x["route_id"]==row["route_id"])
        events=[r.event(1,r.REGISTRY,reg),r.event(2,"ms_route_history",row)]
        self.assertGreater(r.replay(self.d1,events),0)
        self.assertEqual(r.replay(self.d1,events),0)
        with self.assertRaisesRegex(r.Blocked,"EVENT_SEQUENCE_GAP"):r.replay(self.d1,[r.event(4,"ms_route_history",row)])
    def test_append_orphan_registry_rolled_back(self):
        r.ledger(self.d1);row=self.plan.retained["ms_route_history"][0]
        with self.assertRaisesRegex(r.Blocked,"MISSING_ROUTE_REGISTRY"):
            r.replay(self.d1,[r.event(1,"ms_route_history",row)])
        self.assertEqual(self.count("fixture_replay_ledger"),0)
        self.assertIsNone(self.d1.execute("SELECT history_id FROM ms_route_history WHERE rowid=?",(row["_rid"],)).fetchone())
    def test_append_event_conflict(self):
        r.ledger(self.d1);row=self.plan.retained["ms_route_history"][0]
        reg=next(x for x in self.plan.retained[r.REGISTRY] if x["hub"]==row["hub"] and x["route_id"]==row["route_id"])
        r.replay(self.d1,[r.event(1,r.REGISTRY,reg),r.event(2,"ms_route_history",row)])
        changed=row|{"synced_by":"conflict"}
        with self.assertRaisesRegex(r.Blocked,"EVENT_REPLAY_CONFLICT"):r.replay(self.d1,[r.event(2,"ms_route_history",changed)])
    def tx(self):
        r.tx_ledger(self.d1)
        old=self.get("ms_routes","cross")
        new=old|{"unloading_state":2,"unloading_completed_at":"2026-12-31T08:00:00.000Z"}
        history=dict(self.d1.execute("SELECT rowid AS _rid,* FROM ms_route_history WHERE rowid=41").fetchone())
        payload=json.loads(history["payload_json"]);payload["unloadingCompletedAt"]=new["unloading_completed_at"]
        history.update(_rid=201,history_id="late-cross-201",snapshot_at=new["unloading_completed_at"],payload_json=json.dumps(payload),event_type="UPDATED")
        batch=r.transaction(1,[r.mutation("ms_routes",old,new),r.mutation("ms_route_history",None,history)])
        return batch,old,new,history
    def test_transaction_late_cas_and_idempotent(self):
        batch,old,new,h=self.tx()
        self.assertGreater(r.replay_transactions(self.d1,[batch]),0)
        self.assertEqual(self.get("ms_routes","cross"),new)
        self.assertEqual(self.d1.execute("SELECT history_rowid FROM ms_route_latest WHERE route_id='cross'").fetchone()[0],201)
        self.assertEqual(r.replay_transactions(self.d1,[batch]),0)
    def test_transaction_batch_partial_failure_atomic(self):
        batch,old,new,h=self.tx()
        h["history_id"]="history-41" # unique-key collision after mutable update
        bad=r.transaction(1,[r.mutation("ms_routes",old,new),r.mutation("ms_route_history",None,h)])
        with self.assertRaisesRegex(r.Blocked,"PRIMARY_OR_UNIQUE_KEY_CONFLICT"):r.replay_transactions(self.d1,[bad])
        self.assertEqual(self.get("ms_routes","cross"),old)
        self.assertEqual(self.count("fixture_tx_ledger"),0)
        self.assertEqual(self.d1.execute("SELECT history_rowid FROM ms_route_latest WHERE route_id='cross'").fetchone()[0],41)
    def test_transaction_missing_sequence(self):
        batch,old,new,h=self.tx();bad=r.transaction(2,batch["mutations"])
        with self.assertRaisesRegex(r.Blocked,"TX_SEQUENCE_GAP"):r.replay_transactions(self.d1,[bad])
        self.assertEqual(self.get("ms_routes","cross"),old)
    def test_transaction_conflicting_replay(self):
        batch,old,new,h=self.tx();r.replay_transactions(self.d1,[batch])
        bad=r.transaction(1,[r.mutation("ms_routes",new,new|{"route_name":"different"})])
        with self.assertRaisesRegex(r.Blocked,"TX_REPLAY_CONFLICT"):r.replay_transactions(self.d1,[bad])
    def test_transaction_wrong_before(self):
        batch,old,new,h=self.tx()
        bad=r.transaction(1,[r.mutation("ms_routes",old|{"route_name":"wrong"},new)])
        with self.assertRaisesRegex(r.Blocked,"MUTATION_BEFORE_CONFLICT"):r.replay_transactions(self.d1,[bad])
    def test_transaction_bad_hash(self):
        batch,old,new,h=self.tx();batch["sha256"]="0"*64
        with self.assertRaisesRegex(r.Blocked,"TX_HASH"):r.replay_transactions(self.d1,[batch])
    def test_transaction_primary_key_changed(self):
        batch,old,new,h=self.tx()
        with self.assertRaisesRegex(r.Blocked,"MUTATION_PRIMARY_KEY_CHANGED"):
            r.replay_transactions(self.d1,[r.transaction(1,[r.mutation("ms_routes",old,new|{"id":"wrong"})])])
    def test_transaction_rowid_changed(self):
        batch,old,new,h=self.tx()
        with self.assertRaisesRegex(r.Blocked,"MUTATION_ROWID_CHANGED"):
            r.replay_transactions(self.d1,[r.transaction(1,[r.mutation("ms_routes",old,new|{"_rid":999})])])
    def test_delete_without_history_blocked(self):
        batch,old,new,h=self.tx()
        with self.assertRaisesRegex(r.Blocked,"DELETE_WITHOUT_REMOVED_HISTORY"):
            r.replay_transactions(self.d1,[r.transaction(1,[r.mutation("ms_routes",old,None)])])
    def test_fixture_delete_has_durable_removed_history(self):
        batch,old,new,h=self.tx()
        h["event_type"]="REMOVED"
        r.replay_transactions(self.d1,[r.transaction(1,[r.mutation("ms_routes",old,None),r.mutation("ms_route_history",None,h)])])
        self.assertIsNone(self.d1.execute("SELECT id FROM ms_routes WHERE id='cross'").fetchone())
        self.assertEqual(self.d1.execute("SELECT event_type FROM ms_route_history WHERE rowid=201").fetchone()[0],"REMOVED")
    def test_append_only_mutation_rejected(self):
        row=self.plan.selected["ms_route_history"][0]
        with self.assertRaisesRegex(r.Blocked,"APPEND_ONLY_MUTATION"):r.mutation("ms_route_history",row,row)
    def test_fixture_transaction_scope_reject_control(self):
        with self.assertRaisesRegex(r.Blocked,"MUTATION_SCOPE"):r.mutation("users",None,{"_rid":1})
    def test_capacity_missing_actual_admission(self):
        self.assertEqual(r.capacity_admission({})["reason"],"ACTUAL_PROVIDER_ADMISSION_UNVERIFIED")
    def budget(self):
        d={"scope":"SYNTHETIC_BUDGET_FIXTURE","independent_measurements_verified":True,
           "free_plan_verified":True,"paid_operations_required":False}
        for a,b in (("target_peak_bytes","target_db_limit_bytes"),("account_additional_peak_bytes","account_free_remaining_bytes"),
                    ("writes_peak_day","writes_remaining_day"),("reads_peak_day","reads_remaining_day"),
                    ("archive_peak_bytes","archive_remaining_bytes"),("egress_peak_bytes","egress_remaining_bytes")):
            d.update({a:80,b:100})
        return d
    def test_capacity_headroom_pass_not_authority(self):
        self.assertEqual(r.capacity_admission(self.budget()),{"status":"SYNTHETIC_ARITHMETIC_PASS","activation":False})
    def test_capacity_over_budget(self):
        d=self.budget();d["writes_peak_day"]=91
        self.assertEqual(r.capacity_admission(d)["metric"],"writes_peak_day")
    def test_capacity_missing_metric(self):
        d=self.budget();del d["egress_remaining_bytes"]
        self.assertEqual(r.capacity_admission(d)["reason"],"MISSING_OR_INVALID_BUDGET_METRIC")
    def test_capacity_paid_rejected(self):
        d=self.budget();d["paid_operations_required"]=True
        self.assertEqual(r.capacity_admission(d)["reason"],"ZERO_PAID_NOT_VERIFIED")

if __name__=="__main__":unittest.main(verbosity=2)
