#!/usr/bin/env python3
"""Targeted local tool tests; deliberately artificial fixtures, NOT DEV evidence."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import unittest
from unittest.mock import patch
import intake as i

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"wtr-ms034-review"))
import test_normalize_export as old

class TestCapacity(unittest.TestCase):
    def test_above_old_cap(self):
        base = 2_160_000_000 // 4096 * 4096
        plan = i.capacity(base, 0, 4096, 18_000_000_000)
        self.assertGreater(base, 2*1024**3)
        self.assertTrue(plan["capacity_admitted"])
        self.assertEqual(plan["max_image_bytes"], base)
        self.assertEqual(plan["required_free_bytes_after_input"], 5*base+576*i.MIB)

    def test_wal_growth(self):
        plan = i.capacity(2_200_000_000//4096*4096,32+10000*4120,4096,18_000_000_000)
        self.assertEqual(plan["max_image_bytes"],plan["base_bytes"]+10000*4096)
        self.assertGreater(plan["required_free_bytes_after_input"],
                           5*plan["base_bytes"])

    def test_exact_free_boundary(self):
        plan = i.capacity(4096,0,4096,0)
        self.assertFalse(plan["capacity_admitted"])
        req=plan["required_free_bytes_after_input"]
        self.assertTrue(i.capacity(4096,0,4096,req)["capacity_admitted"])
        self.assertFalse(i.capacity(4096,0,4096,req-1)["capacity_admitted"])

    def test_hard_max(self):
        with self.assertRaisesRegex(i.Blocked,"LOCAL_REVIEW_CAPACITY_BOUND"):
            i.capacity(i.MAX_IMAGE_OR_LOG,32+4120,4096,90_000_000_000)

    def test_malformed_wal(self):
        for n in (1,32,32+4120+1):
            with self.subTest(n=n), self.assertRaisesRegex(i.Blocked,"INVALID_WAL_GEOMETRY"):
                i.capacity(4096,n,4096,18_000_000_000)

    def test_exact_pins_and_isolation(self):
        n = i.load_pinned("normalizer")
        n.MAX_BYTES=123
        self.assertEqual(i.load_pinned("normalizer").MAX_BYTES,2*1024**3)
        self.assertTrue(callable(i.load_pinned("preflight").normalized))

class TestIntake(unittest.TestCase):
    def setUp(self):
        # Reuse actual SQLite-generated WAL bytes from the previous fixture.
        # Emulate the expected scope string solely to exercise the local gate;
        # no authentic provider receipt/authority or real data exists here.
        self.f=old.TestNormalize("test_valid_wal_all_pages_rows")
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.f.r.update(scope="CURRENT_DEV_COMPLETE_AUTHORIZED_SNAPSHOT",
                        source_organization="flashdevnak",
                        source_database="waiting-trucks-dev-turso-20260902192750")
        self.f.rebind()

    def run_gate(self, execute=False, **kw):
        if execute:
            kw.setdefault("expected_authority", old.n.digest(self.f.authority))
            kw.setdefault("expected_receipt", old.n.digest(self.f.receipt))
        return i.run(self.f.base,self.f.receipt,self.f.authority,self.f.out,
                     execute=execute,**kw)

    def test_capacity_only_does_not_normalize(self):
        result=self.run_gate()
        self.assertEqual(result["status"],"CAPACITY_ONLY_NOT_ADMISSION")
        self.assertFalse(result["provider_provenance_verified"])
        self.assertEqual(list(self.f.out.iterdir()),[])

    def test_missing_independent_pin(self):
        with self.assertRaisesRegex(i.Blocked,"INDEPENDENT_AUTHORITY_AND_RECEIPT_PINS_REQUIRED"):
            self.run_gate(execute=True,expected_authority=None)
        self.assertEqual(list(self.f.out.iterdir()),[])

    def test_wrong_pin(self):
        with self.assertRaisesRegex(i.Blocked,"INDEPENDENT_PIN_MISMATCH"):
            self.run_gate(execute=True,expected_receipt="0"*64)
        self.assertEqual(list(self.f.out.iterdir()),[])

    def test_low_disk_blocks_before_normalization(self):
        with patch.object(i.shutil,"disk_usage",return_value=shutil._ntuple_diskusage(100,99,1)):
            with self.assertRaisesRegex(i.Blocked,"INSUFFICIENT_PRIVATE_SPACE"):
                self.run_gate(execute=True)
        self.assertEqual(list(self.f.out.iterdir()),[])

    def test_frozen_wal_and_pointer_preflight(self):
        original={p:old.n.digest(p) for p in (self.f.base,self.f.wal,self.f.receipt,self.f.authority)}
        result=self.run_gate(execute=True)
        self.assertEqual(result["status"],"LOCAL_NORMALIZATION_AND_POINTER_PREFLIGHT_PASS")
        self.assertEqual((result["history_rows"],result["latest_rows"]),(2,1))
        self.assertFalse(result["provider_provenance_verified"])
        self.assertFalse(result["full_migration_completeness_verified"])
        self.assertFalse(result["activation_authorized"])
        out=self.f.out/"normalized.sqlite"
        with sqlite3.connect(out.as_uri()+"?mode=ro&immutable=1",uri=True) as c:
            self.assertEqual(self.f.read_all(c),self.f.truth)
        self.assertEqual(original,{p:old.n.digest(p) for p in original})

    def test_standalone_no_wal(self):
        self.f.base=self.f.src/"standalone.sqlite"
        self.f.wal=Path(str(self.f.base)+"-wal")
        c=sqlite3.connect(self.f.base)
        self.f.running.backup(c)
        c.execute("PRAGMA journal_mode=DELETE")
        c.close()
        self.f.r.update(log_state="NO_WAL_REQUIRED_VERIFIED",frame_count=0,last_commit_frame=0)
        self.f.rebind()
        result=self.run_gate(execute=True)
        self.assertEqual(result["status"],"LOCAL_NORMALIZATION_AND_POINTER_PREFLIGHT_PASS")
        self.assertEqual(old.n.digest(self.f.base),old.n.digest(self.f.out/"normalized.sqlite"))

    def test_unknown_sidecar(self):
        Path(str(self.f.base)+"-shm").touch()
        with self.assertRaisesRegex(i.Blocked,"UNRESOLVED_SIDECAR"):
            self.run_gate()

    def test_hardlinked_input(self):
        os.link(self.f.base,self.f.src/"alias.sqlite")
        with self.assertRaisesRegex(i.Blocked,"PRIVATE_OWNED_NONALIASED_INPUT_REQUIRED"):
            self.run_gate()

    def test_nonempty_output(self):
        (self.f.out/"existing").touch()
        with self.assertRaisesRegex(i.Blocked,"EMPTY_EXCLUSIVE_OUTPUT_DIR_REQUIRED"):
            self.run_gate()

    def test_scope_cannot_be_arbitrary(self):
        self.f.r["scope"]="ARCHIVE_PART";self.f.rebind()
        with self.assertRaisesRegex(i.Blocked,"NOT_CURRENT_DEV_SQLITE_SCOPE"):
            self.run_gate()

    def test_wal_checksum_still_validated(self):
        with self.f.wal.open("r+b") as f:
            f.seek(32+24+5);f.write(b"X")
        self.f.rebind()
        with self.assertRaisesRegex(i.Blocked,"WAL_FRAME_CHECKSUM"):
            self.run_gate(execute=True)
        self.assertEqual(list(self.f.out.iterdir()),[])

    def test_preflight_failure_not_success(self):
        # Correctly normalized SQLite with intentionally unready pointer.
        self.f.running.execute("UPDATE ms_route_latest_meta SET ready=0")
        self.f.running.commit()
        running=self.f.root/"running.sqlite"
        shutil.copyfile(Path(str(running)+"-wal"),self.f.wal)
        count=(self.f.wal.stat().st_size-32)//1048
        self.f.r.update(frame_count=count,last_commit_frame=count)
        self.f.rebind()
        with self.assertRaisesRegex(i.Blocked,"LATEST_POINTER_NOT_READY"):
            self.run_gate(execute=True)
        # Output retained as private forensic bytes, not accepted as qualified.
        self.assertTrue((self.f.out/"normalized.sqlite").exists())
        with self.assertRaisesRegex(i.Blocked,"EMPTY_EXCLUSIVE_OUTPUT_DIR_REQUIRED"):
            self.run_gate(execute=True)

if __name__ == "__main__":
    unittest.main(verbosity=2)
