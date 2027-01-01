#!/usr/bin/env python3
"""Recompose final sealed-guarded WTR010 stage in isolated temp repository.
Propose a single hunk in a derived review contract; never change publisher
identity/scope, authorization, production, DEV or live schema. No npm ci.
"""
from pathlib import Path
import os,subprocess,tempfile,shutil,hashlib,json,re,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
TREE="c220d8492ed12168a99546bacb13cfc9a85bd617"
CONTRACT_SHA="d611ce217bdd81745e4e62ef9c877a06e3a7a5a3ddbf7b08b3293cd648467f93"
BEFORE_BASE="3aba6bdb995e67a9789ab4745ad16dd8d688e50d9d2477fbc39850760028a7b0"
BEFORE_FINAL="af4540ef2c8edad3e52eaff23e07558c8abdbd1933d124b96c5c6645a39de161"
AFTER_FINAL="b0f9164b5a482df92018c9b3e12830f7206ccc97483e1f3054bc2e52b2bebac1"
ENV={k:os.environ[k] for k in ("PATH","HOME","LANG","LC_ALL","TMPDIR") if k in os.environ}
ENV.update({"TZ":"UTC","WTR_DEV_IDENTITY_KIND":"candidate","NO_UPDATE_NOTIFIER":"1","npm_config_offline":"true","npm_config_audit":"false","npm_config_fund":"false"})
ASSETS="""waiting.html admin.html admin.js admin.css supervisor.html supervisor.js supervisor-context.js supervisor-i18n.js supervisor-modules.js supervisor-view.js supervisor.css ms-report.html ms-report.js ms.html ms.js proof.html proof.js style.css ms-v4.css sw.js favicon.svg proof-v2-core.js proof-v2-ui.js proof-v2-actions.js index.html scan.html warehouse.html""".split()
def sha(b):return hashlib.sha256(b).hexdigest()
def run(args,cwd,env=ENV,capture=False):
    result=subprocess.run(list(map(str,args)),cwd=cwd,env=env,check=False,text=True,stdout=subprocess.PIPE if capture else None,stderr=subprocess.STDOUT if capture else None,timeout=240)
    if result.returncode:
        if capture:print(result.stdout[-16000:],file=sys.stderr)
        raise RuntimeError("LOCAL_STAGE_COMMAND_FAILED:"+str(result.returncode))
    return result.stdout or ""
def inventory(w):
    return {str(p.relative_to(w)):sha(p.read_bytes()) for folder in [w/".dev-assets",w/".dev-runtime/src"] for p in folder.iterdir() if p.is_file()}
def stage(base):
    w=base/"worker";assets=w/".dev-assets";assets.mkdir()
    shutil.copytree(w/"src",w/".dev-runtime/src")
    for name in ASSETS:shutil.copy2(base/name,assets/name)
    shutil.copy2(base/".github/dev-tools/safe-parity.html",assets/"safe-parity.html")
    run(["node",base/".github/dev-tools/stage-dev-runtime.mjs",assets/"ms.js",w/".dev-runtime/src/index.js"],base)
    run(["node",base/".github/dev-tools/patch-dev-origin-manifest-session-v2.mjs",assets/"ms.js",w/".dev-runtime/src/origin-manifest-v1.js"],base)
def derive_contract(raw,base_bytes):
    assert sha(raw)==CONTRACT_SHA and sha(base_bytes)==BEFORE_BASE
    contract=json.loads(raw);hunks=contract["patches"]["src/index.js"]["hunks"]
    before=b"old?.schedule_tbr_arrival_at";after=b"old?.scheduleTbrArrivalAt"
    assert base_bytes.count(before)==1
    offset=base_bytes.index(before)
    assert all(offset+len(before)<=h["start"] or h["start"]+len(h["before"].encode())<=offset for h in hunks)
    hunks.append({"start":offset,"before":before.decode(),"after":after.decode()});hunks.sort(key=lambda h:h["start"])
    contract["candidate"]["src"]["index.js"]={"sha256":AFTER_FINAL,"size":contract["candidate"]["src"]["index.js"]["size"]+len(after)-len(before)}
    # Keep every other hash, hunk, guard, and scope untouched. This derived
    # contract is NOT authorized for deployment. Only temp file written.
    result=json.dumps(contract,ensure_ascii=False,indent=2).encode()+b"\n"
    return result,offset,contract["candidate"]["src"]["index.js"]["size"]
def aggregate(log):
    counts={key:sum(int(n) for n in re.findall(r"^ℹ "+key+r" (\d+)\s*$",log,re.M)) for key in ("tests","pass","fail","cancelled","skipped","todo")}
    if counts["tests"]==0 or counts["tests"]!=counts["pass"] or any(counts[k] for k in ("fail","cancelled","skipped","todo")):raise ValueError("REGRESSION_NOT_ALL_PASS")
    return counts
def main():
    with tempfile.TemporaryDirectory(prefix="wtr-ms051-stage.") as bp:
        base=Path(bp)/"repo";base.mkdir()
        with subprocess.Popen(["git","archive",TREE],cwd=ROOT,env=ENV,stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar","-xf","-","-C",str(base)],stdin=archive.stdout,env=ENV,check=True)
            assert archive.wait()==0
        stage(base);w=base/"worker"
        baseline=Path(bp)/"baseline/worker";baseline.mkdir(parents=True)
        for n in [".dev-assets",".dev-runtime"]:shutil.copytree(w/n,baseline/n)
        assert len(inventory(baseline))==55
        base_bytes=(w/".dev-runtime/src/index.js").read_bytes();assert sha(base_bytes)==BEFORE_BASE
        stage_script=base/".github/dev-tools/patch-wtr010-ms008-stage.mjs"
        contract_path=base/".github/dev-tools/wtr010-ms008/stage-contract.json"
        raw=contract_path.read_bytes()
        identity=base/".github/dev-tools/wtr010-ms009-dev-identity.json";scope=base/".github/dev-tools/wtr010-ms009-dev-scope.json"
        owner_pins=[sha(p.read_bytes()) for p in (identity,scope)]
        assert sha(raw)==CONTRACT_SHA
        run(["node",stage_script,w/".dev-assets",w/".dev-runtime/src"],base)
        old=inventory(w);assert len(old)==58 and old[".dev-runtime/src/index.js"]==BEFORE_FINAL
        # Restore only disposable stage copies, never the original workspace/DB.
        for n in [".dev-assets",".dev-runtime"]:
            shutil.rmtree(w/n);shutil.copytree(baseline/n,w/n)
        derived,offset,size=derive_contract(raw,base_bytes);contract_path.write_bytes(derived)
        run(["node",stage_script,w/".dev-assets",w/".dev-runtime/src"],base)
        new=inventory(w);assert old.keys()==new.keys()
        changed=[p for p in old if old[p]!=new[p]]
        assert changed==[".dev-runtime/src/index.js"],changed
        assert new[".dev-runtime/src/index.js"]==AFTER_FINAL
        assert [sha(p.read_bytes()) for p in (identity,scope)]==owner_pins
        for file in new:
            if file.endswith(".js"):run(["node","--check",w/file],base)
        print("EXACT_WTR010_STAGE_PASS",len(new),changed,flush=True,file=sys.stderr)
        testenv={**ENV,"WTR010_BASELINE_WORKER":str(baseline),"WTR010_CANDIDATE_WORKER":str(w)}
        log=run(["node","--test",".github/dev-tools/wtr010-ms008-stage.test.mjs"],base,testenv,capture=True)
        local=aggregate(log)
        assert "MS023B_CHROMIUM_LOCAL_NOT_RUN" in log
        print("LOCAL_WTR010_STAGE_REGRESSION_PASS",local,flush=True,file=sys.stderr)
        print(json.dumps({"classification":"LOCAL_REVIEW_FINAL_STAGE_NOT_HOSTED_OR_AUTHORIZED","tree":TREE,
           "original_contract_sha256":CONTRACT_SHA,"derived_review_contract_sha256":sha(derived),
           "single_review_hunk":{"byte_offset":offset,"before":"old?.schedule_tbr_arrival_at","after":"old?.scheduleTbrArrivalAt"},
           "baseline_stage_sha256":BEFORE_BASE,"active_final_stage_sha256":BEFORE_FINAL,"review_final_stage_sha256":AFTER_FINAL,
           "review_final_size":size,"final_file_count":len(new),"changed_final_files":changed,
           "owner_identity_and_scope_unchanged":True,"candidate_owner_identity":"NOT_ISSUED",
           "stage_regressions":local,"browser":"NOT_RUN","hosted":"NOT_RUN","deployed":False},indent=2))
if __name__=="__main__":main()
