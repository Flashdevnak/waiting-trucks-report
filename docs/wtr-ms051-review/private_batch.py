#!/usr/bin/env python3
"""One bounded private normalized-copy work batch. No provider calls or activation.
Run only after independently authenticated source export + MS044 normalization.
No receipt generation, file deletion, index creation on source or upload.
"""
from pathlib import Path
import argparse,hashlib,json,os,re,shutil,stat,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
PINS={
 "p3":("docs/wtr-ms045-review/qualify_private_p3.py","9c20a8874444de3828131920b150c9df02ea06c2eb7ca343555ce0b3976521d7"),
 "seed":("docs/wtr-ms047-review/seed_capacity.py","f08bd40267332df78e1c32be6fc2533aa23e7c1e1aa54663afddf6504a4eb168")
}
STAGES=[("p3-audit","p3","PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS"),
        ("initial-seed","seed","LOCAL_SEED_CAPACITY_MODEL_PASS"),
        ("rolling-model","seed","LOCAL_SEED_CAPACITY_MODEL_PASS")]
RESERVE=576*1024**2
class Blocked(ValueError):pass
def need(ok,code):
    if not ok:raise Blocked(code)
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def strict_object(pairs):
    data={}
    for k,v in pairs:
        need(k not in data,"DUPLICATE_METADATA_KEY")
        data[k]=v
    return data
def load_json(raw):return json.loads(raw,object_pairs_hook=strict_object)
def pin(value):return isinstance(value,str) and bool(re.fullmatch('[0-9a-f]{64}',value))
def private_dir(p):
    need(p.is_dir() and not p.is_symlink(),"PRIVATE_DIRECTORY_REQUIRED")
    need(p.stat().st_uid==os.getuid() and stat.S_IMODE(p.stat().st_mode)==0o700,"PRIVATE_0700_REQUIRED")
    need(not p.resolve().is_relative_to(ROOT) and not any(os.path.lexists(q/'.git') for q in (p.resolve(),*p.resolve().parents)),"OUTSIDE_GIT_REQUIRED")
def private_file(p):
    private_dir(p.parent)
    need(p.is_file() and not p.is_symlink() and p.stat().st_uid==os.getuid() and p.stat().st_nlink==1 and stat.S_IMODE(p.stat().st_mode)&0o077==0,"PRIVATE_REGULAR_SINGLE_LINK_REQUIRED")
def unchanged(snapshot,receipt,authority,expected):
    for p in (snapshot,receipt,authority):private_file(p)
    need(not any(os.path.lexists(str(snapshot)+s) for s in ('-wal','-shm','-journal','-log')),"UNRESOLVED_SIDECAR")
    need(digest(receipt)==expected['receipt'] and digest(authority)==expected['authority'] and digest(snapshot)==expected['image'],"FROZEN_INPUT_CHANGED")
def validate_child(result,status):
    need(isinstance(result,dict) and result.get("status")==status,"CHILD_STATUS_NOT_ACCEPTED")
    need(result.get("activation_authorized") is False and result.get("input_unchanged") is True
         and type(result.get("provider_calls")) is int and result["provider_calls"]==0
         and type(result.get("source_writes")) is int and result["source_writes"]==0,"CHILD_SAFETY_ATTESTATION_MISSING")
    if status=="PRIVATE_LOCAL_P3_AUDIT_QUALIFICATION_PASS":
        need(result.get("provider_provenance_verified") is False and result.get("actual_provider_cost_or_latency_verified") is False,"P3_OVERCLAIM")
    else:
        need(result.get("d1_provider_import_verified") is False and result.get("historical_coverage_authorized") is False,"SEED_OVERCLAIM")
def batch(execute,checkpoint):
    """Receives only fixed named stages, stops at first blocked/failed stage.
    Test seam used to exercise orchestration without fabricating receipts."""
    state={"status":"RUNNING_PRIVATE_LOCAL_ONLY","stages":[],
        "historical_coverage_verified":False,"provider_cost_verified":False,"migration_authorized":False,"production_release":"HOLD"}
    checkpoint(state)
    for name,kind,success in STAGES:
        try:
            result=execute(name,kind);validate_child(result,success)
            state["stages"].append({"name":name,"status":"PASS_LOCAL_ONLY"})
        except (Blocked,ValueError,OSError,subprocess.SubprocessError):
            state["stages"].append({"name":name,"status":"BLOCKED_OR_FAILED"})
            state["status"]="BLOCKED_PRIVATE_BATCH";checkpoint(state);return state
        checkpoint(state)
    state["status"]="PRIVATE_BATCH_LOCAL_ONLY_PASS";checkpoint(state);return state
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("snapshot","normalized-receipt","authority","out"):ap.add_argument("--"+key,type=Path,required=True)
    for key in ("expected-authority","expected-receipt","expected-source-receipt"):ap.add_argument("--"+key,required=True)
    a=ap.parse_args()
    try:
        os.umask(0o077)
        for p in (a.snapshot,a.normalized_receipt,a.authority):private_file(p)
        private_dir(a.out);need(not any(a.out.iterdir()),"EMPTY_OUTPUT_REQUIRED")
        need(len({p.resolve() for p in (a.snapshot,a.normalized_receipt,a.authority)})==3,"INPUT_ALIAS")
        need(all(pin(x) for x in (a.expected_authority,a.expected_receipt,a.expected_source_receipt)),"INDEPENDENT_PINS_REQUIRED")
        need(0<a.normalized_receipt.stat().st_size<=65536 and 0<a.authority.stat().st_size<=8*1024**2,"METADATA_SIZE_BOUND")
        meta=load_json(a.normalized_receipt.read_text())
        need(isinstance(meta,dict) and meta.get("format")=="WTR_MS033_NORMALIZED_COPY_V1" and meta.get("integrity_check")=="ok" and meta.get("input_unchanged") is True and meta.get("authority_manifest_sha256")==a.expected_authority and meta.get("source_receipt_sha256")==a.expected_source_receipt and pin(meta.get("normalized_sha256")),"NORMALIZED_RECEIPT_BINDING_REQUIRED")
        size=a.snapshot.stat().st_size
        need(0<size<=4*1024**3 and type(meta.get("size_bytes")) is int and meta["size_bytes"]==size,"IMAGE_SIZE_BOUND")
        expected={"image":meta["normalized_sha256"],"receipt":a.expected_receipt,"authority":a.expected_authority}
        unchanged(a.snapshot,a.normalized_receipt,a.authority,expected)
        def checkpoint(state):
            # Root is private/exclusive. Atomic status update within that directory;
            # no source file modifications or raw content in stdout.
            tmp=a.out/"batch-state.tmp"
            with tmp.open("x") as f:json.dump(state,f,sort_keys=True);f.write("\n");f.flush();os.fsync(f.fileno())
            os.replace(tmp,a.out/"batch-state.json")
        def execute(name,kind):
            unchanged(a.snapshot,a.normalized_receipt,a.authority,expected)
            need(shutil.disk_usage(a.out).free>=(4 if kind=="p3" else 5)*size+RESERVE,"STAGE_SPACE_BOUND")
            rel,h=PINS[kind];tool=ROOT/rel;need(digest(tool)==h,"RUNNER_PIN_MISMATCH")
            out=a.out/name;out.mkdir(mode=0o700)
            if kind=="p3":
                args=["--snapshot",a.snapshot,"--normalized-receipt",a.normalized_receipt,"--authority-manifest",a.authority,"--out-dir",out,
                    "--expected-authority-sha256",a.expected_authority,"--expected-normalized-receipt-sha256",a.expected_receipt]
            else:
                args=["--snapshot",a.snapshot,"--receipt",a.normalized_receipt,"--authority",a.authority,"--out",out,
                      "--expected-authority",a.expected_authority,"--expected-receipt",a.expected_receipt,"--expected-source-receipt",a.expected_source_receipt]
                if name=="rolling-model":args+=["--rolling-model"]
            env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL") if k in os.environ}
            env.update({"TZ":"UTC","TMPDIR":str(out.resolve()),"PYTHONNOUSERSITE":"1"})
            # Do not inherit credentials or arbitrary provider endpoints. Runner
            # output stays private even if it includes details useful to operator.
            log=a.out/(name+".stdout.json");err=a.out/(name+".stderr.log")
            with log.open("xb") as stdout,err.open("xb") as stderr:
                p=subprocess.run([sys.executable,"-I",str(tool),*map(str,args)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr,timeout=7200,check=False)
            need(p.returncode==0 and 0<log.stat().st_size<=8*1024**2,"CHILD_PROCESS_FAILED")
            unchanged(a.snapshot,a.normalized_receipt,a.authority,expected)
            return load_json(log.read_text())
        state=batch(execute,checkpoint)
    except (Blocked,ValueError,OSError,subprocess.SubprocessError,TypeError,KeyError):
        state={"status":"BLOCKED_PRIVATE_BATCH_PREFLIGHT","migration_authorized":False,"production_release":"HOLD"}
    print(json.dumps(state,sort_keys=True))
    return 0 if state["status"]=="PRIVATE_BATCH_LOCAL_ONLY_PASS" else 2
if __name__=="__main__":raise SystemExit(main())
