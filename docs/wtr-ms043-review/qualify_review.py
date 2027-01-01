#!/usr/bin/env python3
"""Recompose exact MS039 parent, apply MS043 in temp only and run new tests."""
import hashlib
import json
import pathlib as P
import shutil
import subprocess
import sys
import tempfile
HERE=P.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/"wtr-ms039-review"))
import qualify_review as prev # exact prior staged recipe, not its tests
from apply_review import apply

def hashes(root):
    return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}

def main():
    with tempfile.TemporaryDirectory(prefix="wtr-ms039-candidate.") as bp, tempfile.TemporaryDirectory(prefix="wtr-ms039-candidate.") as cp:
        base=P.Path(bp)
        with subprocess.Popen(["git","archive",prev.TREE],cwd=ROOT,env=prev.ENV,stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar","-xf","-","-C",bp],stdin=archive.stdout,env=prev.ENV,check=True)
            assert archive.wait()==0
        stage=base/"worker/.ms039-stage"
        assets=stage/"assets";assets.mkdir(parents=True)
        shutil.copytree(base/"worker/src",stage/"src")
        for name in prev.ASSETS:shutil.copy2(base/name,assets/name)
        shutil.copy2(base/".github/dev-tools/safe-parity.html",assets/"safe-parity.html")
        prev.run("node",base/".github/dev-tools/stage-dev-runtime.mjs",assets/"ms.js",stage/"src/index.js",cwd=base)
        prev.run("node",base/".github/dev-tools/patch-dev-origin-manifest-session-v2.mjs",assets/"ms.js",stage/"src/origin-manifest-v1.js",cwd=base)
        candidate=P.Path(cp)/"worker/.ms039-stage"
        shutil.copytree(stage,candidate)
        prev.run("node",prev.HERE/"patch_candidate.mjs","--apply-review",candidate)
        baseline=hashes(candidate)
        observed=apply(candidate)
        after=hashes(candidate)
        changed={p for p in after if after[p]!=baseline.get(p)}
        assert changed==set(observed["outputs"])
        assert not set(baseline)-set(after)
        if "--describe" in sys.argv:
            print("MS043_CONTRACT="+json.dumps(observed),flush=True)
            return
        assert observed==json.loads((HERE/"candidate-contract.json").read_text()),"MS043_OUTPUT_PIN"
        for name in observed["outputs"]:prev.run("node","--check",candidate/name)
        print("MS043_STAGE_SCOPE_PASS 4 edited / 3 new; 7 syntax checks",flush=True)
        prev.run("node","--test",HERE/"test_snapshot.mjs",env={**prev.ENV,"MS043_STAGE":str(candidate),"MS043_BASE":str(base)})
        print("MS043_REVIEW_TESTS_PASS",flush=True)
if __name__=="__main__":main()
