#!/usr/bin/env python3
"""Reproducible *local review* of the 3-file TBR correction; no deploy/import.
The derived descriptors are NOT owner pins. Run from the review Git object store.
"""
import hashlib,json,os,subprocess,tempfile,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE.parent/"wtr-ms051-review"))
from qualify_stage import sha, stage, derive_contract, run, aggregate, ENV, inventory, BEFORE_FINAL, AFTER_FINAL
TREE="ecd8d4232f90bef005626bfef2095d0040e48994"
MP=".github/dev-tools/wtr010-ms009-dev-identity.json"
SP=".github/dev-tools/wtr010-ms009-dev-scope.json"
CP=".github/dev-tools/wtr010-ms008/stage-contract.json"
def dump(j):return json.dumps(j,ensure_ascii=False,indent=2).encode()+b"\n"
def entry(b):return {"sha256":sha(b),"size":len(b)}
def tree_hash(entries):return sha("".join(n+"\0"+entries[n]["sha256"]+"\n" for n in sorted(entries)).encode())
def verify(root):
    js="""import fs from 'node:fs';import {sha,loadWtr010Identity,verifyWtr010PublisherScope,verifyArtifacts,verifyServedProjection} from './.github/dev-tools/verify-wtr009-dev-identity.mjs';
    const ip=sha(fs.readFileSync('"""+MP+"""')),sp=sha(fs.readFileSync('"""+SP+"""'));
    const id=loadWtr010Identity(process.cwd(),{WTR_DEV_IDENTITY_KIND:'wtr010',WTR_APPROVED_IDENTITY_SHA256:ip});
    verifyWtr010PublisherScope(process.cwd(),id,sp);
    verifyArtifacts('worker/.dev-assets','worker/.dev-runtime/src',id);
    await verifyServedProjection('worker/.dev-assets','worker/.dev-runtime/src',id);
    console.log('EXACT_SOURCE_STAGE_SCOPE_SERVED_PROJECTION_PASS; LOCAL_REVIEW_ONLY');"""
    run(["node","--input-type=module","-e",js],root)
def main():
    raw=subprocess.check_output(["git","show",TREE+":"+MP],cwd=ROOT,env=ENV)
    old=json.loads(raw); names=sorted(set(old["source"])|{MP})
    all_names=set(subprocess.check_output(["git","ls-tree","-r","--name-only",TREE],cwd=ROOT,env=ENV,text=True).splitlines())
    assert len(names)==517 and set(names)<=all_names and all(n.startswith("docs/wtr-ms") for n in all_names-set(names))
    with tempfile.TemporaryDirectory(prefix="wtr-ms052-candidate.") as td:
        base=Path(td)/"source";base.mkdir()
        with subprocess.Popen(["git","archive",TREE,*names],cwd=ROOT,env=ENV,stdout=subprocess.PIPE) as arc:
            subprocess.run(["tar","-xf","-","-C",str(base)],stdin=arc.stdout,env=ENV,check=True)
            assert arc.wait()==0
        assert all(entry((base/n).read_bytes())==e for n,e in old["source"].items())
        old_bytes={n:(base/n).read_bytes() for n in (MP,SP,CP)}
        stage(base);w=base/"worker"; cp=base/CP
        baseline=(w/".dev-runtime/src/index.js").read_bytes()
        derived,offset,size=derive_contract(old_bytes[CP],baseline)
        run(["node",base/".github/dev-tools/patch-wtr010-ms008-stage.mjs",w/".dev-assets",w/".dev-runtime/src"],base)
        verify(base);old_stage=inventory(w)
        # All destructive operations are limited to derived temp stage.
        import shutil
        shutil.rmtree(w/".dev-assets");shutil.rmtree(w/".dev-runtime")
        stage(base);cp.write_bytes(derived)
        run(["node",base/".github/dev-tools/patch-wtr010-ms008-stage.mjs",w/".dev-assets",w/".dev-runtime/src"],base)
        new_stage=inventory(w)
        assert old_stage.keys()==new_stage.keys() and len(new_stage)==58
        assert [n for n in old_stage if old_stage[n]!=new_stage[n]]==[".dev-runtime/src/index.js"]
        assert old_stage[".dev-runtime/src/index.js"]==BEFORE_FINAL and new_stage[".dev-runtime/src/index.js"]==AFTER_FINAL
        candidate=json.loads(raw);scope=json.loads(old_bytes[SP])
        candidate["runtime"]["index.js"]=entry((w/".dev-runtime/src/index.js").read_bytes())
        candidate["runtimeTree"]=tree_hash(candidate["runtime"])
        scope["expected"]["runtimeTree"]=candidate["runtimeTree"]
        (base/SP).write_bytes(dump(scope))
        candidate["source"][CP]=entry(derived);candidate["source"][SP]=entry((base/SP).read_bytes())
        (base/MP).write_bytes(dump(candidate))
        assert all(entry((base/n).read_bytes())==e for n,e in candidate["source"].items())
        changed=[n for n in names if (entry((base/n).read_bytes()) != (entry(raw) if n==MP else old["source"][n]))]
        assert set(changed)=={MP,SP,CP}
        verify(base)
        evidence={"classification":"LOCAL_REVIEW_ONLY_NOT_OWNER_APPROVAL","review_parent_tree":TREE,"source_count":len(names),"review_files_excluded":len(all_names-set(names)),"changed_source":{n:{"before":entry(old_bytes[n]),"after":entry((base/n).read_bytes())} for n in changed},"changed_final_stage":[".dev-runtime/src/index.js"],"stage_file_count":len(new_stage),"old_runtime_tree":old["runtimeTree"],"new_runtime_tree":candidate["runtimeTree"],"asset_tree_unchanged":candidate["assetTree"]==old["assetTree"],"served_ms_unchanged":candidate["servedMs"]==old["servedMs"],"source_index_correction_offset":offset,"new_final_index":candidate["runtime"]["index.js"],"node":subprocess.check_output(["node","-v"],env=ENV,text=True).strip(),"qualification":"NOT_RUN","hosted":"NOT_RUN","browser":"NOT_RUN","dev_deployed":False,"live_db_mutated":False}
        # Write result before full run so an explicit failure still has a trail.
        target=HERE/"candidate-evidence.json"
        if len(sys.argv)>1:
            assert len(sys.argv)==3 and sys.argv[1]=="--emit-qualified-delta"
            prior=json.loads(target.read_bytes())
            assert prior["qualification"]=="PASS_LOCAL_ONLY"
            assert all(prior[k]==evidence[k] for k in ("changed_source","new_runtime_tree","new_final_index","review_parent_tree"))
            dest=Path(sys.argv[2]).resolve();dest.mkdir(parents=True,exist_ok=False)
            for n in changed:
                out=dest/n;out.parent.mkdir(parents=True,exist_ok=True)
                out.write_bytes((base/n).read_bytes())
            print("EXACT_QUALIFIED_THREE_FILE_DELTA_EMITTED")
            return
        target.write_bytes(dump(evidence))
        print("DERIVED_PINNED_CANDIDATE_PASS",flush=True)
        logpath=HERE/"local-qualification.log"
        env={**ENV,"WTR_DEV_IDENTITY_KIND":"wtr010"}
        with logpath.open("w") as log:
            proc=subprocess.run(["node",".github/dev-tools/wtr010-ms009-qualification.mjs"],cwd=base,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=600)
        log=logpath.read_text(errors="replace")
        evidence["qualification_exit_code"]=proc.returncode
        try:
            counts=aggregate(log);evidence["regressions"]=counts
            assert proc.returncode==0 and "OFFLINE_FULL_WORKFLOW_QUALIFICATION=PASS" in log
            evidence["qualification"]="PASS_LOCAL_ONLY"
        except (AssertionError,ValueError):
            evidence["qualification"]="FAILED_OR_INCOMPLETE"
            import re
            evidence["observed_test_totals"]={key:sum(int(n) for n in re.findall(r"^ℹ "+key+r" (\d+)\s*$",log,re.M)) for key in ("tests","pass","fail","cancelled","skipped","todo")}
        target.write_bytes(dump(evidence))
        print(json.dumps(evidence,indent=2),flush=True)
        if evidence["qualification"]!="PASS_LOCAL_ONLY":sys.exit(1)
if __name__=="__main__":main()
