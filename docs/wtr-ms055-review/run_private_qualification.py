#!/usr/bin/env python3
"""MS055 one-run local sequence: restore/cold index, P3/audit + write replay, seed and rolling.
No source acquisition or authority generation. All actual data stays private.
Stops at first failed/admission-blocked child, retaining evidence without retry.
"""
import argparse,hashlib,json,os,shutil,subprocess,sys
from pathlib import Path
import types

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BATCH="docs/wtr-ms051-review/private_batch.py"
BATCH_PIN="d79cb78aad573fe518bea6e38b21bdc1d8c79da5a1f02b209323d9621f61f0e9"
COLD="docs/wtr-ms055-review/qualify_cold_restore.py"
COLD_PIN="21e3bc49133b9bae7076e1b5221be69036951570193548d254b7e7e2283351c5"
COLD_STATUS="PRIVATE_LOCAL_COLD_RESTORE_QUALIFICATION_PASS"
REPLAY="docs/wtr-ms055-review/qualify_p3_replay.py"
REPLAY_PIN="8b6c903aded6f7e2bc765293165ee6c1c7801297e17c85db83ce7c62800fc422"
REPLAY_STATUS="PRIVATE_LOCAL_P3_WRITE_REPLAY_PASS"
class Blocked(ValueError):pass
def need(ok,reason):
    if not ok:raise Blocked(reason)
def verified(rel,pin):
    p=ROOT/rel;raw=p.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==pin,"PINNED_RUNNER_DRIFT")
    return p,raw
def prior():
    p,raw=verified(BATCH,BATCH_PIN);m=types.ModuleType("wtr_ms055_prior_batch");m.__file__=str(p)
    exec(compile(raw,str(p),"exec"),m.__dict__)
    return m
def validate(b,result,status):
    if status==REPLAY_STATUS:
        need(isinstance(result,dict) and result.get("status")==status,"P3_REPLAY_STATUS")
        for k in ("activation_authorized","provider_provenance_verified","actual_provider_cost_or_latency_verified","actual_provider_write_savings_verified"):
            need(result.get(k) is False,"P3_REPLAY_OVERCLAIM")
        need(result.get("input_unchanged") is True and type(result.get("provider_calls")) is int and result["provider_calls"]==0
             and type(result.get("source_writes")) is int and result["source_writes"]==0
             and result.get("same_original_changes_in_transaction") is True and result.get("projection_parity_during_and_after") is True
             and isinstance(result.get("rollback_parity"),dict) and result["rollback_parity"].get("exact_original_schema_and_typed_row_parity") is True,
             "P3_REPLAY_PARITY_OR_SAFETY")
        return
    if status!=COLD_STATUS:
        b.validate_child(result,status);return
    need(isinstance(result,dict) and result.get("status")==status,"COLD_STATUS_REJECTED")
    for k in ("activation_authorized","provider_provenance_verified","actual_provider_cost_or_latency_verified",
              "full_report_and_link_closure_verified","actual_provider_restore_verified","actual_provider_write_savings_verified"):
        need(result.get(k) is False,"COLD_OVERCLAIM")
    need(result.get("input_unchanged") is True and type(result.get("source_writes")) is int and result["source_writes"]==0
         and type(result.get("provider_calls")) is int and result["provider_calls"]==0,"COLD_SAFETY_ATTESTATION")
    for k in ("backup_parity","restored_parity","rollback_parity"):
        need(isinstance(result.get(k),dict) and result[k].get("exact_original_schema_and_typed_row_parity") is True,
             "COLD_RESTORE_PARITY_MISSING")
    need(isinstance(result.get("queries"),dict) and all(k in result["queries"] for k in
         ("seven_first","seven_repeat","31_day",*("day_"+str(i) for i in range(1,8)))),"COLD_QUERY_EVIDENCE_MISSING")
def stages(b):
    return [("cold-restore","cold",COLD_STATUS),b.STAGES[0],("p3-write-replay","replay",REPLAY_STATUS),*b.STAGES[1:]]
def sequence(b,execute,checkpoint):
    state={"status":"RUNNING_LOCAL_ONLY","stages":[],"provider_cost_verified":False,
           "source_provenance_independently_verified_by_tool":False,"full_history_and_links_verified":False,
           "migration_authorized":False,"production_release":"HOLD"}
    checkpoint(state)
    for name,kind,success in stages(b):
        try:
            result=execute(name,kind);validate(b,result,success)
            state["stages"].append({"name":name,"status":"PASS_LOCAL_ONLY"})
        except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError):
            state["stages"].append({"name":name,"status":"BLOCKED_OR_FAILED"})
            state["status"]="BLOCKED_PRIVATE_QUALIFICATION";checkpoint(state);return state
        checkpoint(state)
    state["status"]="PRIVATE_QUALIFICATION_LOCAL_ONLY_PASS";checkpoint(state)
    return state
def run(a):
    b=prior()
    for p in (a.snapshot,a.receipt,a.authority):b.private_file(p)
    b.private_dir(a.out);need(not any(a.out.iterdir()),"EMPTY_OUTPUT_REQUIRED")
    need(len({p.resolve() for p in (a.snapshot,a.receipt,a.authority)})==3,"INPUT_ALIAS")
    need(all(b.pin(x) for x in (a.expected_authority,a.expected_receipt,a.expected_source_receipt)),"INDEPENDENT_PINS_REQUIRED")
    need(0<a.receipt.stat().st_size<=65536 and 0<a.authority.stat().st_size<=8*1024**2,"METADATA_SIZE_BOUND")
    r=b.load_json(a.receipt.read_text())
    need(isinstance(r,dict) and r.get("format")=="WTR_MS033_NORMALIZED_COPY_V1" and
         r.get("integrity_check")=="ok" and r.get("input_unchanged") is True and
         r.get("authority_manifest_sha256")==a.expected_authority and
         r.get("source_receipt_sha256")==a.expected_source_receipt and b.pin(r.get("normalized_sha256")),"RECEIPT_BINDING")
    size=a.snapshot.stat().st_size;need(0<size<=4*1024**3 and type(r.get("size_bytes")) is int and r["size_bytes"]==size,"IMAGE_SIZE_BOUND")
    expected={"image":r["normalized_sha256"],"receipt":a.expected_receipt,"authority":a.expected_authority}
    b.unchanged(a.snapshot,a.receipt,a.authority,expected)
    def checkpoint(state):
        p=a.out/"state.tmp"
        with p.open("x") as f:
            json.dump(state,f,sort_keys=True);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(p,a.out/"state.json")
    def execute(name,kind):
        b.unchanged(a.snapshot,a.receipt,a.authority,expected)
        need(shutil.disk_usage(a.out).free>=(3 if kind=="replay" else 4 if kind=="p3" else 5)*size+b.RESERVE,"STAGE_SPACE_BOUND")
        if kind=="cold":rel,pin=COLD,COLD_PIN
        elif kind=="replay":rel,pin=REPLAY,REPLAY_PIN
        else:rel,pin=b.PINS[kind]
        tool,_=verified(rel,pin)
        out=a.out/name;out.mkdir(mode=0o700)
        if kind=="p3":
            args=["--snapshot",a.snapshot,"--normalized-receipt",a.receipt,"--authority-manifest",a.authority,"--out-dir",out,
                  "--expected-authority-sha256",a.expected_authority,"--expected-normalized-receipt-sha256",a.expected_receipt]
        else:
            args=["--snapshot",a.snapshot,"--receipt",a.receipt,"--authority",a.authority,"--out",out,
                  "--expected-authority",a.expected_authority,"--expected-receipt",a.expected_receipt,"--expected-source-receipt",a.expected_source_receipt]
            if name=="rolling-model":args+=["--rolling-model"]
            if kind=="replay":args+=["--baseline",a.out/"cold-restore"/"restored.sqlite","--projected",a.out/"p3-audit"/"qualification.sqlite"]
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL") if k in os.environ}
        env.update({"TZ":"UTC","TMPDIR":str(out.resolve()),"PYTHONNOUSERSITE":"1"})
        log=a.out/(name+".stdout.json");err=a.out/(name+".stderr.log")
        with log.open("xb") as stdout,err.open("xb") as stderr:
            p=subprocess.run([sys.executable,"-I",str(tool),*map(str,args)],cwd=ROOT,env=env,
                             stdout=stdout,stderr=stderr,timeout=10800,check=False)
        need(p.returncode==0 and 0<log.stat().st_size<=8*1024**2,"CHILD_PROCESS_FAILED")
        b.unchanged(a.snapshot,a.receipt,a.authority,expected)
        return b.load_json(log.read_text())
    return sequence(b,execute,checkpoint)
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("snapshot","receipt","authority","out"):p.add_argument("--"+k,type=Path,required=True)
    for k in ("expected-authority","expected-receipt","expected-source-receipt"):p.add_argument("--"+k,required=True)
    try:r=run(p.parse_args())
    except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
        r={"status":"BLOCKED_PRIVATE_QUALIFICATION_PREFLIGHT","migration_authorized":False,"production_release":"HOLD"}
    print(json.dumps(r,sort_keys=True))
    return 0 if r["status"]=="PRIVATE_QUALIFICATION_LOCAL_ONLY_PASS" else 2
if __name__=="__main__":raise SystemExit(main())
