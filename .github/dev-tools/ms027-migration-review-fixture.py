"""MS027 review-only synthetic SQLite seed/retention contract. Never connects to a live DB.

Uses actual route history/registry/latest-pointer migrations. Explicit fixture eligibility is NOT
an implementation of operational Route/Proof/KIT/TBR classification or the hybrid production reader.
"""
import hashlib
import json
import sqlite3
import re
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path.cwd()
MIGRATIONS = ROOT / 'worker' / 'migrations'
BKK = ZoneInfo('Asia/Bangkok')
NOW = datetime(2026, 12, 31, 17, 0, tzinfo=BKK)
TODAY = NOW.date()
SEED_DAYS = {TODAY + timedelta(days=i) for i in (-1, 0, 1)}
HISTORY_DAYS = {TODAY - timedelta(days=i) for i in range(1, 8)}


def migration(db, name):
    db.executescript((MIGRATIONS / name).read_text())


def open_db():
    db = sqlite3.connect(':memory:')
    migration(db, '0001_colorful_tattoo.sql')
    migration(db, '0010_ms_daily_history_read_index.sql')
    migration(db, '0006_d1_read_cache.sql')
    migration(db, '0012_ms_route_latest_pointer.sql')
    # Exact Proof events schema from the approved runtime; do not infer KIT/TBR linkage.
    proof_src=(ROOT/'worker/src/proof-control.js').read_text()
    m=re.search(r'CREATE TABLE IF NOT EXISTS ms_proof_events \([\s\S]*?\n    \)',proof_src)
    if not m: raise ValueError('EXACT_PROOF_SCHEMA_MISSING')
    db.execute(m.group(0))
    return db


def ts(day, h=9, m=0):
    return datetime.combine(day, datetime.min.time(), tzinfo=BKK).replace(hour=h, minute=m).astimezone(timezone.utc).isoformat().replace('+00:00','Z')


def insert(db, rowid, hub, route, day, snap, proof, text='', business_h=9):
    payload=json.dumps({'attendanceType':'ต้นทาง', 'estimatedDepartureAt':ts(day,business_h),
                        'actualDepartureAt':ts(day,business_h),'proofId':proof,'fixtureText':text}, ensure_ascii=False, separators=(',',':'))
    db.execute('INSERT INTO ms_route_history(rowid,history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?,?)',
               (rowid, f'h-{rowid}',route,hub,'fixture',snap,payload,'fixture'))
    db.execute('INSERT OR IGNORE INTO ms_route_registry(hub,route_id,first_seen_at) VALUES(?,?,?)',(hub,route,snap))


def source_rows(db):
    return db.execute('SELECT rowid,* FROM ms_route_history ORDER BY rowid').fetchall()


def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def pointer_rows(db):
    return db.execute('SELECT hub,route_id,history_rowid,snapshot_at,business_day FROM ms_route_latest ORDER BY hub,route_id').fetchall()


def copy_seed(src, dst, selected):
    with dst:
        _copy_seed(src,dst,selected)


def _copy_seed(src, dst, selected):
    # Actual rowid is part of current pointer identity; insert exactly, never renumber.
    for row in reversed(source_rows(src)):
        if (row[3],row[2]) not in selected: continue
        existing=dst.execute('SELECT rowid,* FROM ms_route_history WHERE rowid=? OR history_id=?',(row[0],row[1])).fetchall()
        if existing and existing != [row]: raise ValueError('ROWID_OR_HISTORY_ID_CONFLICT')
        if not existing:
            dst.execute('INSERT INTO ms_route_history(rowid,history_id,route_id,hub,event_type,snapshot_at,payload_json,synced_by) VALUES(?,?,?,?,?,?,?,?)',row)
    for h,r,f in src.execute('SELECT hub,route_id,first_seen_at FROM ms_route_registry'):
        if (h,r) in selected:
            old=dst.execute('SELECT first_seen_at FROM ms_route_registry WHERE hub=? AND route_id=?',(h,r)).fetchone()
            if old and old!=(f,): raise ValueError('REGISTRY_CONFLICT')
            dst.execute('INSERT OR IGNORE INTO ms_route_registry VALUES(?,?,?)',(h,r,f))
    proof_keys={(r[3],json.loads(r[6])['proofId']) for r in source_rows(src) if (r[3],r[2]) in selected}
    for e in src.execute('SELECT * FROM ms_proof_events ORDER BY id'):
        if (e[1],e[4]) not in proof_keys: continue
        old=dst.execute('SELECT * FROM ms_proof_events WHERE id=?',(e[0],)).fetchone()
        if old and old!=e: raise ValueError('PROOF_EVENT_CONFLICT')
        if not old: dst.execute('INSERT INTO ms_proof_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',e)


class SeedReview(unittest.TestCase):
    def setUp(self):
        self.src=open_db();self.dst=open_db()
        for i in range(1,12):
            d=date(2026,12,23)+timedelta(days=i-1)
            insert(self.src,100+i,'NE1',f'day-{d}',d,ts(d,12),f'p{i}',f'ข้อมูล {i}')
        # Independent source occurrences with same route ID in two HUBs.
        insert(self.src,200,'NE1','shared',date(2026,12,30),ts(date(2026,12,30),12),'p-shared-ne1')
        insert(self.src,201,'EA2','shared',date(2026,12,25),ts(date(2026,12,25),12),'p-shared-ea2')
        insert(self.src,202,'NE1','new-year-midnight',date(2027,1,1),ts(date(2027,1,1),0),'p-midnight',business_h=0)
        # Older open and cross-day roots identified by fixture eligibility only.
        insert(self.src,300,'NE1','old-open',date(2026,12,20),ts(date(2026,12,20),12),'p-open')
        insert(self.src,301,'NE1','old-open',date(2026,12,20),ts(date(2026,12,29),23,59),'p-open','snapshot A')
        insert(self.src,302,'NE1','old-open',date(2026,12,20),ts(date(2026,12,29),23,59),'p-open','snapshot B same time')
        insert(self.src,303,'NE1','cross-day',date(2026,12,29),ts(date(2026,12,30),1),'p-cross')
        for ident,hub,proof,day in [('e-open','NE1','p-open','2026-12-19'),('e-cross','NE1','p-cross','2026-12-29'),('e-other-hub','EA2','p-open','2026-12-19'),('e-closed','NE1','p1','2026-12-23')]:
            self.src.execute('INSERT INTO ms_proof_events VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,hub,day,ident,proof,0,1,'','fixture',ts(date.fromisoformat(day)),'{}'))
        self.closure={('NE1','old-open'),('NE1','cross-day')}
        self.selected={(h,r) for h,r,_,_,d in pointer_rows(self.src) if date.fromisoformat(d) in SEED_DAYS}|self.closure
        self.source_before=digest(source_rows(self.src));copy_seed(self.src,self.dst,self.selected)
    def tearDown(self): self.src.close();self.dst.close()
    def test_cross_year_seed(self): self.assertEqual(sorted(SEED_DAYS),[date(2026,12,30),date(2026,12,31),date(2027,1,1)])
    def test_new_year_midnight_bangkok_not_utc_day(self):
        self.assertTrue(ts(date(2027,1,1),0).startswith('2026-12-31T17:00'))
        self.assertEqual(self.dst.execute("SELECT business_day FROM ms_route_latest WHERE hub='NE1' AND route_id='new-year-midnight'").fetchone(),('2027-01-01',))
    def test_7_historical_days_separate_from_tomorrow(self):
        self.assertEqual(sorted(HISTORY_DAYS),[date(2026,12,24)+timedelta(days=i) for i in range(7)])
        self.assertNotIn(TODAY+timedelta(days=1),HISTORY_DAYS)
    def test_seed_excludes_unrelated_older_and_future(self):
        self.assertIn(('NE1','day-2027-01-02'),{(r[0],r[1]) for r in pointer_rows(self.src)})
        self.assertNotIn(('NE1','day-2026-12-23'),self.selected);self.assertNotIn(('NE1','day-2027-01-02'),self.selected)
        self.assertNotIn(('EA2','shared'),self.selected);self.assertIn(('NE1','shared'),self.selected)
    def test_older_open_cross_day_dependency_closure(self):
        self.assertTrue(self.closure<=self.selected)
        self.assertEqual([r[0] for r in source_rows(self.dst) if r[2]=='old-open'],[300,301,302])
        self.assertEqual([r[0] for r in source_rows(self.dst) if r[2]=='cross-day'],[303])
    def test_older_linked_proof_events_exact_and_hub_isolated(self):
        actual=self.dst.execute('SELECT * FROM ms_proof_events ORDER BY id').fetchall()
        expected=self.src.execute("SELECT * FROM ms_proof_events WHERE id IN ('e-open','e-cross') ORDER BY id").fetchall()
        self.assertEqual(actual,expected);self.assertEqual(len(actual),2)
    def test_exact_rows_payload_and_rowid(self):
        expected=[r for r in source_rows(self.src) if (r[3],r[2]) in self.selected]
        self.assertEqual(source_rows(self.dst),expected);self.assertEqual(digest(source_rows(self.dst)),digest(expected))
    def test_latest_pointer_equal_and_tie_break(self):
        self.assertEqual(pointer_rows(self.dst),[r for r in pointer_rows(self.src) if (r[0],r[1]) in self.selected])
        self.assertEqual(self.dst.execute("SELECT history_rowid FROM ms_route_latest WHERE hub='NE1' AND route_id='old-open'").fetchone(),(302,))
    def test_all_pointer_targets_valid(self):
        self.assertEqual(self.dst.execute('SELECT COUNT(*) FROM ms_route_latest p LEFT JOIN ms_route_history h ON h.rowid=p.history_rowid AND h.hub=p.hub AND h.route_id=p.route_id WHERE h.rowid IS NULL').fetchone(),(0,))
    def test_idempotent_replay(self):
        old=digest(source_rows(self.dst));proof=self.dst.execute('SELECT * FROM ms_proof_events ORDER BY id').fetchall();copy_seed(self.src,self.dst,self.selected);self.assertEqual(digest(source_rows(self.dst)),old);self.assertEqual(self.dst.execute('SELECT * FROM ms_proof_events ORDER BY id').fetchall(),proof)
    def test_conflicting_rowid_fails_closed(self):
        isolated=open_db();insert(isolated,302,'EA2','conflict',date(2026,12,30),ts(date(2026,12,30)),'x');isolated.commit()
        before=digest(source_rows(isolated))
        with self.assertRaisesRegex(ValueError,'ROWID_OR_HISTORY_ID_CONFLICT'): copy_seed(self.src,isolated,self.selected)
        self.assertEqual(digest(source_rows(isolated)),before);isolated.close()
    def test_conflicting_proof_event_rolls_back_prior_seed_inserts(self):
        isolated=open_db();isolated.execute("INSERT INTO ms_proof_events VALUES(?,?,?,?,?,?,?,?,?,?,?)",('e-open','EA2','2026-12-19','x','wrong',0,1,'','fixture',ts(date(2026,12,19)),'{}'));isolated.commit()
        with self.assertRaisesRegex(ValueError,'PROOF_EVENT_CONFLICT'):copy_seed(self.src,isolated,self.selected)
        self.assertEqual(source_rows(isolated),[]);self.assertEqual(isolated.execute('SELECT COUNT(*) FROM ms_proof_events').fetchone(),(1,));isolated.close()
    def test_day_one_union_fallback_not_three_day_retention(self):
        # Conceptual coverage-only merge from two sources, not the production hybrid reader.
        def hist(db): return {(h,r):(h,r,rowid,s,d) for h,r,rowid,s,d in pointer_rows(db) if date.fromisoformat(d) in HISTORY_DAYS}
        turso=hist(self.src);d1=hist(self.dst);combined={**turso,**d1}
        self.assertEqual(combined,turso);self.assertEqual(len({v[4] for v in combined.values()}),7)
        self.assertIn(('EA2','shared'),combined);self.assertNotIn(('NE1','day-2027-01-01'),combined)
    def test_source_unchanged_and_no_deletes(self):
        self.assertEqual(len(source_rows(self.src)),18);self.assertTrue(len(source_rows(self.dst))<len(source_rows(self.src)));self.assertEqual(digest(source_rows(self.src)),self.source_before)
        self.assertEqual(self.src.execute('PRAGMA integrity_check').fetchone(),('ok',));self.assertEqual(self.dst.execute('PRAGMA integrity_check').fetchone(),('ok',))


if __name__=='__main__': unittest.main(verbosity=2)
