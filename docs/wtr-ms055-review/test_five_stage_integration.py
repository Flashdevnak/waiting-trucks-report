"""One actual five-child subprocess execution on original 93-row synthetic
dependency fixture. Receipt is deliberately test-only; never provider proof."""
import hashlib,json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"wtr-ms035-038-review"))
import fixtures

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Integration(unittest.TestCase):
    def test_five_real_child_processes(self):
        with tempfile.TemporaryDirectory(prefix="ms055-integration-artificial-") as tmp:
            root=Path(tmp);inp=root/"input";out=root/"out"
            inp.mkdir(mode=0o700);out.mkdir(mode=0o700)
            snap=inp/"test.sqlite";rec=inp/"receipt.json";auth=inp/"authority.json"
            c=fixtures.make_fixture(snap);c.close()
            auth.write_text('{"scope":"ARTIFICIAL_SUBPROCESS_TEST_ONLY"}')
            source_pin="a"*64;before=digest(snap)
            rec.write_text(json.dumps({"format":"WTR_MS033_NORMALIZED_COPY_V1","scope":"CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT",
              "source_organization":"flashdevnak","source_database":"waiting-trucks-dev-turso-20260902192750",
              "generation":"artificial-test-only","captured_at_utc":"2026-12-30T18:00:00Z","snapshot_watermark":"fixture-only",
              "wal_disposition":"VERIFIED_NO_LOG_REQUIRED","size_bytes":snap.stat().st_size,"normalized_sha256":before,
              "authority_manifest_sha256":digest(auth),"source_receipt_sha256":source_pin,"input_unchanged":True,"integrity_check":"ok",
              "capture_kind":"ARTIFICIAL_TEST_ONLY"}))
            for p in (snap,rec,auth):p.chmod(0o600)
            cmd=[sys.executable,"-I",str(HERE/"run_private_qualification.py"),"--snapshot",str(snap),
                 "--receipt",str(rec),"--authority",str(auth),"--out",str(out),"--expected-authority",digest(auth),
                 "--expected-receipt",digest(rec),"--expected-source-receipt",source_pin]
            p=subprocess.run(cmd,capture_output=True,text=True,timeout=90,env={"PATH":os.environ["PATH"]})
            r=json.loads(p.stdout)
            if p.returncode:
                # Fixture-only diagnostics, never use this on actual data.
                for n in ("cold-restore","p3-audit","p3-write-replay","initial-seed","rolling-model"):
                    for suffix in (".stdout.json",".stderr.log"):
                        f=out/(n+suffix)
                        if f.exists():print(n,suffix,f.read_text()[:500])
            self.assertEqual(p.returncode,0,r)
            self.assertEqual(r["status"],"PRIVATE_QUALIFICATION_LOCAL_ONLY_PASS")
            self.assertEqual([x["name"] for x in r["stages"]],["cold-restore","p3-audit","p3-write-replay","initial-seed","rolling-model"])
            self.assertEqual(digest(snap),before)
            self.assertFalse(r["migration_authorized"])
            cold=json.loads((out/"cold-restore.stdout.json").read_text())
            p3=json.loads((out/"p3-audit.stdout.json").read_text())
            replay=json.loads((out/"p3-write-replay.stdout.json").read_text())
            self.assertTrue(replay["projection_parity_during_and_after"])
            self.assertTrue(replay["same_original_changes_in_transaction"])
            self.assertEqual(replay["legacy"]["artificial_inserts"],replay["projection"]["artificial_inserts"])
            init=json.loads((out/"initial-seed.stdout.json").read_text())
            rolling=json.loads((out/"rolling-model.stdout.json").read_text())
            self.assertEqual(init["selected_rows"],56);self.assertEqual(init["retained_rows"],37)
            self.assertEqual(rolling["selected_rows"],73);self.assertEqual(rolling["retained_rows"],20)
            self.assertTrue(cold["rollback_parity"]["exact_original_schema_and_typed_row_parity"])
            self.assertTrue(p3["parity"]["exact_original_schema_and_typed_row_parity"])
            # Negative on the actual disposable projection image: same row
            # count but altered canonical day. Gate must block before replay,
            # retaining both original and other clone unchanged.
            negative=out/"negative-projection";negative.mkdir(mode=0o700)
            cand=out/"p3-audit"/"qualification.sqlite";base=out/"cold-restore"/"restored.sqlite"
            base_before=digest(base)
            with sqlite3.connect(cand) as db:
                db.execute("UPDATE wtr_ms042_p3_pages SET business_day='1900-01-01' WHERE latest_rowid=(SELECT MIN(latest_rowid) FROM wtr_ms042_p3_pages)")
            tampered=digest(cand)
            bad=subprocess.run([sys.executable,"-I",str(HERE/"qualify_p3_replay.py"),"--snapshot",str(snap),"--receipt",str(rec),
              "--authority",str(auth),"--out",str(negative),"--baseline",str(base),"--projected",str(cand),
              "--expected-authority",digest(auth),"--expected-receipt",digest(rec),"--expected-source-receipt",source_pin],
              capture_output=True,text=True,timeout=90,env={"PATH":os.environ["PATH"]})
            self.assertEqual(bad.returncode,2)
            self.assertEqual(json.loads(bad.stdout)["status"],"BLOCKED_P3_WRITE_REPLAY")
            self.assertEqual((digest(snap),digest(base),digest(cand)),(before,base_before,tampered))
            print("ARTIFICIAL_INTEGRATION_AGGREGATES",json.dumps({"stages":len(r["stages"]),
                "cold_raw_seven":cold["queries"]["seven_first"]["raw_rows_returned_including_sentinel"],
                "cold_hubs":cold["queries"]["seven_first"]["hubs"],"cold_replay":cold["replay"],
                "backup_bytes":cold["backup"]["bytes"],"restore_bytes":cold["restore"]["bytes"],
                "p3_projection_rows":p3["projection_rows"],"p3_write_replay":{"legacy":replay["legacy"],"projection":replay["projection"]},"initial_selected":init["selected_rows"],
                "initial_retained":init["retained_rows"],"rolling_selected":rolling["selected_rows"],
                "rolling_retained":rolling["retained_rows"],"input_unchanged":True,"provider_calls":0,
                "migration_authorized":False,"tampered_projection_denied_before_replay":True},sort_keys=True))
if __name__=="__main__":unittest.main(verbosity=2)
