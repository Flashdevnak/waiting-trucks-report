"""Focused regression of NEW restore gate; synthetic tiny inputs only."""
import copy
import gzip
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from restore_archive import recover, sha, Blocked, parse

def enc(v):
    if v is None:return ["null",None]
    if type(v) is int:return ["integer_decimal",str(v)]
    return ["text",v]

class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.src=self.base/"input";self.src.mkdir(mode=0o700)
        self.out=self.base/"output";self.out.mkdir(mode=0o700)
        self.cols=["rowid","history_id","route_id","hub","event_type","snapshot_at","payload_json","synced_by"]
        self.pk=["history_id"]
        self.rows=[[-9223372036854775808,"H1","R1","HUB","event","2026-01-01",'{"id":"R1","hub":"HUB"}',None],
                   [9223372036854775807,"H2","R2","HUB","event","2026-01-02",'{"id":"R2","hub":"HUB","nested":"ไทย😀"}',"001"]]
        self.build([[self.rows[0]],[self.rows[1]]])

    def tearDown(self):
        self.tmp.cleanup()

    def write(self,p,b):
        p.write_bytes(b);p.chmod(0o600)

    def build(self,parts, *, transform=None, mutation=None):
        for p in self.src.rglob("*.gz"):p.unlink()
        tab="ms_route_history"
        metadata=[]
        for i,rows in enumerate(parts):
            key=f"2026-0{i+1}/{tab}/0001.jsonl.gz"
            p=self.src/key
            p.parent.mkdir(parents=True,exist_ok=True)
            p.parent.chmod(0o700);p.parent.parent.chmod(0o700)
            b=b"".join((json.dumps(list(map(enc,r)),ensure_ascii=False)+"\n").encode() for r in rows)
            if transform:b=transform(b,i)
            z=gzip.compress(b,mtime=0)
            self.write(p,z)
            metadata.append(dict(key=key,bytes=len(z),rawBytes=len(b),rows=len(rows),sha256=sha(z),rawSha256=sha(b)))
        n=sum(map(len,parts))
        manifest={"schemaVersion":1,"sourceSha256":"a"*64,"bucket":"synthetic","excludedTables":[],
                  "tables":{tab:dict(columns=self.cols,source=n,hot=0,archived=n)},"parts":metadata}
        if mutation:mutation(manifest)
        b=json.dumps(manifest).encode();self.write(self.src/"manifest.json",b)
        self.c=dict(manifest_sha256=sha(b),manifest_bytes=len(b),source_sha256="a"*64,schema_version=1,
                    parts=len(parts),rows=n,raw_bytes=sum(p["rawBytes"] for p in metadata),
                    compressed_bytes=sum(p["bytes"] for p in metadata),
                    tables={tab:dict(columns=self.cols,pk=self.pk,parts=len(parts),source=n,hot=0,archived=n)})

    def go(self):
        return recover(self.src,self.out,self.c,test=True)

    def deny(self):
        with self.assertRaises((Blocked,sqlite3.Error,ValueError,OSError)):
            self.go()
        self.assertFalse((self.out/"complete.json").exists())

    def test_restore_full_typed_values(self):
        r=self.go()
        self.assertEqual(r["rows"],2)
        self.assertFalse(r["current_source_verified"])
        self.assertTrue((self.out/"complete.json").exists())
        with sqlite3.connect(self.out/"archive-restored.sqlite") as d:
            self.assertEqual(d.execute("select * from ms_route_history order by rowid").fetchall(),
                             list(map(tuple,self.rows)))

    def test_mixed_all_nine_tables(self):
        # Every exact manifest column contract exercised without real records.
        actual=parse(Path(__file__).with_name("archive-contract.json").read_text())
        for p in self.src.rglob("*.gz"):p.unlink()
        tables={};parts=[];expected={}
        for name,tc in actual["tables"].items():
            columns=tc["columns"];pk=tc["pk"]
            row=[44]+["001" for _ in columns[1:]]
            for k,val in [("payload_json",'{"id":"001","hub":"001"}'),
                          ("snapshot_json",'{"lineId":"001","proofId":"001"}'),
                          ("rows_json",'[]'),("time_tables_json",'[]'),("total_count",0),
                          ("parcels",9223372036854775807)]:
                if k in columns:row[columns.index(k)]=val
            if "old_state_text" in columns:row[columns.index("old_state_text")]=None
            key=f"2026-01/{name}/0001.jsonl.gz";p=self.src/key
            p.parent.mkdir(parents=True,exist_ok=True);p.parent.chmod(0o700);p.parent.parent.chmod(0o700)
            raw=(json.dumps(list(map(enc,row)))+"\n").encode();z=gzip.compress(raw,mtime=0)
            self.write(p,z)
            parts.append(dict(key=key,bytes=len(z),rawBytes=len(raw),rows=1,sha256=sha(z),rawSha256=sha(raw)))
            tables[name]=dict(columns=columns,pk=pk,parts=1,source=1,hot=0,archived=1)
            expected[name]=tuple(row)
        m=dict(schemaVersion=1,sourceSha256="a"*64,bucket="synthetic",excludedTables=[],
               tables={k:{i:v[i] for i in ("columns","source","hot","archived")} for k,v in tables.items()},parts=parts)
        b=json.dumps(m).encode();self.write(self.src/"manifest.json",b)
        self.c=dict(manifest_sha256=sha(b),manifest_bytes=len(b),source_sha256="a"*64,schema_version=1,
                    parts=len(parts),rows=len(parts),raw_bytes=sum(p["rawBytes"] for p in parts),
                    compressed_bytes=sum(p["bytes"] for p in parts),tables=tables)
        result=self.go();self.assertEqual(result["tables"],9)
        with sqlite3.connect(self.out/"archive-restored.sqlite") as d:
            for t,row in expected.items():
                self.assertEqual(d.execute('SELECT * FROM "'+t+'"').fetchone(),row)

    def test_duplicate_rowid_across_months(self):
        row=copy.copy(self.rows[1]);row[0]=self.rows[0][0]
        self.build([[self.rows[0]],[row]]);self.deny()

    def test_duplicate_pk_across_months(self):
        row=copy.copy(self.rows[1]);row[1]=self.rows[0][1]
        self.build([[self.rows[0]],[row]]);self.deny()

    def test_embedded_scope_mismatch(self):
        row=copy.copy(self.rows[1]);row[6]='{"id":"WRONG"}'
        self.build([[self.rows[0]],[row]]);self.deny()

    def test_tampered_manifest(self):
        p=self.src/"manifest.json";self.write(p,p.read_bytes()+b" ");self.deny()

    def test_tampered_compressed_part(self):
        p=next(self.src.rglob("*.gz"));b=bytearray(p.read_bytes());b[-1]^=1;self.write(p,bytes(b));self.deny()

    def test_missing_part(self):
        next(self.src.rglob("*.gz")).unlink();self.deny()

    def test_extra_file(self):
        self.write(self.src/"extra.txt",b"extra");self.deny()

    def test_symlink_input(self):
        p=next(self.src.rglob("*.gz"));target=self.base/"private-target";self.write(target,p.read_bytes());p.unlink();p.symlink_to(target);self.deny()

    def test_hardlink_input(self):
        p=next(self.src.rglob("*.gz"));os.link(p,self.base/"alias");self.deny()

    def test_wrong_input_permissions(self):
        next(self.src.rglob("*.gz")).chmod(0o644);self.deny()

    def test_nonempty_output(self):
        self.write(self.out/"do-not-touch",b"keep");self.deny();self.assertEqual((self.out/"do-not-touch").read_bytes(),b"keep")

    def test_noncanonical_integer(self):
        self.build([[self.rows[0]],[self.rows[1]]],transform=lambda b,i:b.replace(b'9223372036854775807',b'09223372036854775807') if i else b)
        self.deny()

    def test_truncated_line(self):
        self.build([[self.rows[0]],[self.rows[1]]],transform=lambda b,i:b[:-1] if i else b)
        self.deny()

    def test_duplicate_manifest_part(self):
        self.build([[self.rows[0]],[self.rows[1]]],mutation=lambda m:m["parts"][1].update(key=m["parts"][0]["key"]));self.deny()

    def test_manifest_traversal(self):
        self.build([[self.rows[0]],[self.rows[1]]],mutation=lambda m:m["parts"][1].update(key="../x"));self.deny()

    def test_duplicate_manifest_json_key(self):
        with self.assertRaises(Blocked):parse('{"a":1,"a":2}')

if __name__=="__main__":
    unittest.main()
