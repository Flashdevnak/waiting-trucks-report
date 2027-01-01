#!/usr/bin/env python3
"""Rebuild pinned staged runtime and qualify MS039 offline. No deploy/provider calls."""
import os
import pathlib
import shutil
import subprocess
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PARENT = "026603570f7f642a1764de92bdeb41da023a150c"
TREE = "b7917fede8b6a1c87e300df5a64322543e354b95"
ASSETS = """waiting.html admin.html admin.js admin.css supervisor.html supervisor.js
supervisor-context.js supervisor-i18n.js supervisor-modules.js supervisor-view.js
supervisor.css ms-report.html ms-report.js ms.html ms.js proof.html proof.js style.css
ms-v4.css sw.js favicon.svg proof-v2-core.js proof-v2-ui.js proof-v2-actions.js
index.html scan.html warehouse.html""".split()
REGRESSIONS = [
    "worker/tests/" + n + ".test.mjs" for n in [
        "ms-history-pointer-v1", "ms-fast-first-paint", "ms-transient-empty-guard",
        "ms-session-resilience", "proof-service-date-dev", "dev-mobile-export-layout",
        "sync-policy", "turso-d1",
    ]
] + [
    ".github/dev-tools/" + n + ".test.mjs" for n in [
        "ms-completion-burst-truth", "ms-unloading-start-truth-v2", "ms-drop-lifecycle",
        "ms-source-realtime-v1", "realtime-quota-hardening",
    ]
]
# Do not inherit provider credentials or arbitrary deployment environment.
ENV = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR") if k in os.environ}
ENV.update({"WTR_DEV_IDENTITY_KIND": "candidate", "TZ": "UTC"})

def run(*args, cwd=ROOT, env=ENV):
    subprocess.run(list(map(str, args)), cwd=cwd, env=env, check=True)

def main():
    # The exact tree is sufficient; parent commit identity remains recorded in the contract.
    assert subprocess.check_output(["git", "cat-file", "-t", TREE], cwd=ROOT, env=ENV).strip() == b"tree"
    with tempfile.TemporaryDirectory(prefix="wtr-ms039-candidate.") as bp, tempfile.TemporaryDirectory(prefix="wtr-ms039-candidate.") as cp:
        base = pathlib.Path(bp)
        with subprocess.Popen(["git", "archive", TREE], cwd=ROOT, env=ENV, stdout=subprocess.PIPE) as archive:
            subprocess.run(["tar", "-xf", "-", "-C", bp], stdin=archive.stdout, env=ENV, check=True)
            assert archive.wait() == 0
        stage = base / "worker/.ms039-stage"
        assets = stage / "assets"
        assets.mkdir(parents=True)
        shutil.copytree(base / "worker/src", stage / "src")
        for name in ASSETS:
            shutil.copy2(base / name, assets / name)
        shutil.copy2(base / ".github/dev-tools/safe-parity.html", assets / "safe-parity.html")
        run("node", base / ".github/dev-tools/stage-dev-runtime.mjs", assets / "ms.js", stage / "src/index.js", cwd=base)
        run("node", base / ".github/dev-tools/patch-dev-origin-manifest-session-v2.mjs", assets / "ms.js", stage / "src/origin-manifest-v1.js", cwd=base)
        candidate = pathlib.Path(cp) / "worker/.ms039-stage"
        shutil.copytree(stage, candidate)
        run("node", HERE / "patch_candidate.mjs", "--apply-review", candidate)
        for path in ("assets/ms.js", "src/index.js", "src/ms-history-pointer-v1.js"):
            run("node", "--check", candidate / path)
        run("node", "--test", HERE / "test_candidate.mjs",
            env={**ENV, "MS039_BASE_STAGE": str(stage), "MS039_REVIEW_STAGE": str(candidate)})
        print("MS039_CANDIDATE_TESTS_PASS", flush=True)
        # These are separately identified *parent* regressions, not candidate/Hosted qualification.
        run("node", "--test", *REGRESSIONS, cwd=base)
        print("MS039_PARENT_REGRESSIONS_PASS", flush=True)

if __name__ == "__main__":
    main()
