#!/usr/bin/env python3
"""Private, offline size-aware intake of an independently authorized DEV export.
No download, new provider resources, credentials, SQL against source, or activation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import types

ROOT = Path(__file__).resolve().parent.parent
PINNED = {
    "normalizer": ("wtr-ms034-review/normalize_export.py",
                   "b99f8d05cb85001e1c198b8666258c9b35c5d69a71160f7d8ac142c9da974290"),
    "preflight": ("wtr-ms033-review/preflight_normalized_copy.py",
                  "3c9d2ea52e452d3649ef9c12762927562c8a850ec44940c14719f6dd9e142fdd"),
}
MIB = 1024**2
MAX_IMAGE_OR_LOG = 4 * 1024**3
RESERVE = 512 * MIB

class Blocked(ValueError):
    pass

def need(ok, reason):
    if not ok:
        raise Blocked(reason)

def load_pinned(name):
    relative, expected = PINNED[name]
    data = (ROOT / relative).read_bytes()
    need(hashlib.sha256(data).hexdigest() == expected, "PINNED_TOOL_MISMATCH")
    # Compile exactly the hashed bytes. Private module per invocation, not in
    # sys.modules; the original normalizer source and default cap stay unchanged.
    module = types.ModuleType("wtr_ms044_" + name)
    module.__file__ = str(ROOT / relative)
    exec(compile(data, module.__file__, "exec"), module.__dict__)
    return module

def capacity(base_bytes, wal_bytes, page_bytes, free_bytes):
    """Worst-case growth bound, not a measurement of the DEV export."""
    need(all(type(n) is int for n in (base_bytes, wal_bytes, page_bytes, free_bytes)),
         "NON_INTEGER_CAPACITY")
    need(512 <= page_bytes <= 65536 and page_bytes & (page_bytes - 1) == 0
         and base_bytes >= page_bytes and base_bytes % page_bytes == 0,
         "INVALID_BASE_GEOMETRY")
    need(wal_bytes == 0 or (wal_bytes >= 32 + page_bytes + 24
         and (wal_bytes - 32) % (page_bytes + 24) == 0), "INVALID_WAL_GEOMETRY")
    frames = (wal_bytes - 32) // (page_bytes + 24) if wal_bytes else 0
    # Every frame can at most extend the image by one page, as constrained by
    # MS034's separate physical replay. Repeated pages still count conservatively.
    upper = base_bytes + frames * page_bytes
    selected_cap = max(base_bytes, wal_bytes, upper)
    need(selected_cap <= MAX_IMAGE_OR_LOG, "LOCAL_REVIEW_CAPACITY_BOUND")
    # Original normalization lower bound plus reserve. After publishing the
    # image, MS033 independently requires 4*image + 64 MiB free: reserve it too.
    required = max(4 * (base_bytes + wal_bytes), 5 * upper) + 64 * MIB + RESERVE
    return {
        "base_bytes": base_bytes, "wal_bytes": wal_bytes, "page_bytes": page_bytes,
        "max_image_bytes": upper, "selected_cap_bytes": selected_cap,
        "required_free_bytes_after_input": required,
        "available_free_bytes": free_bytes, "capacity_admitted": free_bytes >= required,
    }

def prepare(n, base, receipt, authority, out):
    for p in (base, receipt, authority):
        n.regular(p)
        n.private_dir(p.parent)
        need(p.stat().st_uid == os.getuid() and p.stat().st_nlink == 1,
             "PRIVATE_OWNED_NONALIASED_INPUT_REQUIRED")
    n.private_dir(out)
    need(not any(out.iterdir()), "EMPTY_EXCLUSIVE_OUTPUT_DIR_REQUIRED")
    need(receipt.stat().st_size <= 65536 and 0 < authority.stat().st_size <= 8*MIB,
         "METADATA_SIZE_BOUND")
    r = json.loads(receipt.read_text())
    need(isinstance(r, dict), "INVALID_RECEIPT_JSON")
    need(r.get("format") == "WTR_MS034_SQLITE_EXPORT_RECEIPT_V1"
         and r.get("scope") == n.CURRENT
         and r.get("engine") == "sqlite"
         and (r.get("source_organization"),r.get("source_database")) == n.DEV_IDENTITY,
         "NOT_CURRENT_DEV_SQLITE_SCOPE")
    wal = Path(str(base) + "-wal")
    need(not any(n.exists(Path(str(base)+s)) for s in n.SIDES[1:]),
         "UNRESOLVED_SIDECAR")
    with_wal = r.get("log_state") == "WAL_EXPORTED"
    need(with_wal or r.get("log_state") == "NO_WAL_REQUIRED_VERIFIED",
         "UNVERIFIED_LOG_STATE")
    if with_wal:
        n.regular(wal)
        need(wal.stat().st_uid == os.getuid() and wal.stat().st_nlink == 1,
             "PRIVATE_OWNED_NONALIASED_INPUT_REQUIRED")
    else:
        need(not n.exists(wal), "UNEXPECTED_WAL")
    need(len({p.resolve() for p in (base, receipt, authority, wal)}) == 4,
         "INPUT_ALIAS")
    plan = capacity(base.stat().st_size, wal.stat().st_size if with_wal else 0,
                    n.page_size(base), shutil.disk_usage(out).free)
    return plan

def run(base, receipt, authority, out, *, execute=False,
        expected_authority=None, expected_receipt=None):
    n = load_pinned("normalizer")
    p = load_pinned("preflight")
    try:
        plan = prepare(n, base, receipt, authority, out)
        need(plan["capacity_admitted"], "INSUFFICIENT_PRIVATE_SPACE")
        if not execute:
            return {"status": "CAPACITY_ONLY_NOT_ADMISSION", **plan,
                    "provider_provenance_verified": False,
                    "activation_authorized": False, "provider_calls": 0, "source_writes": 0}
        need(isinstance(expected_authority, str) and n.HEX.fullmatch(expected_authority)
             and isinstance(expected_receipt, str) and n.HEX.fullmatch(expected_receipt),
             "INDEPENDENT_AUTHORITY_AND_RECEIPT_PINS_REQUIRED")
        need(n.digest(authority) == expected_authority
             and n.digest(receipt) == expected_receipt, "INDEPENDENT_PIN_MISMATCH")
        n.MAX_BYTES = plan["selected_cap_bytes"] # isolated exact original module
        # Prefer private temp filesystem for SQLite sorts in both stages.
        # CLI is single process; restore environment even on failure.
        previous = os.environ.get("SQLITE_TMPDIR")
        os.environ["SQLITE_TMPDIR"] = str(out.resolve())
        try:
            # No relaxed receipt, WAL, checksum, integrity or input-unchanged gates.
            normalized = n.normalize(base, receipt, authority, out)
            need(normalized["size_bytes"] <= plan["max_image_bytes"], "IMAGE_BOUND_BREACH")
            need(normalized["source_receipt_sha256"] == expected_receipt
                 and normalized["authority_manifest_sha256"] == expected_authority
                 and n.digest(receipt) == expected_receipt
                 and n.digest(authority) == expected_authority, "INDEPENDENT_PIN_CHANGED")
            check = p.normalized(out / "normalized.sqlite",
                                 out / "normalized-receipt.json", authority)
        finally:
            if previous is None:
                os.environ.pop("SQLITE_TMPDIR", None)
            else:
                os.environ["SQLITE_TMPDIR"] = previous
        need(check["exact_latest_pointer_parity"] and check["input_unchanged"]
             and check["sha256"] == normalized["normalized_sha256"],
             "PREFLIGHT_CONTRACT_MISMATCH")
        need(n.digest(authority) == expected_authority
             and n.digest(receipt) == expected_receipt, "INDEPENDENT_PIN_CHANGED")
        # Also re-bind the frozen original bytes after the potentially long
        # pointer scan, not just at the end of normalization.
        n.load_receipt(receipt, authority, base, False)
        need(n.digest(receipt) == expected_receipt
             and n.digest(authority) == expected_authority, "INDEPENDENT_PIN_CHANGED")
        return {"status": "LOCAL_NORMALIZATION_AND_POINTER_PREFLIGHT_PASS",
                **plan, "normalized_size_bytes": normalized["size_bytes"],
                "history_rows": check["history_rows"], "latest_rows": check["latest_rows"],
                "exact_latest_pointer_parity": True,
                "integrity_check": "ok", "input_unchanged": True,
                "provider_provenance_verified": False,
                "full_migration_completeness_verified": False,
                "activation_authorized": False, "provider_calls": 0, "source_writes": 0}
    except (n.Blocked, p.IntakeBlocked) as exc:
        # Pinned implementations return fixed gate codes only.
        raise Blocked(str(exc)) from None

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "receipt", "authority-manifest", "out-dir"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--expected-authority-sha256")
    ap.add_argument("--expected-receipt-sha256")
    a = ap.parse_args()
    try:
        result = run(a.base, a.receipt, a.authority_manifest, a.out_dir,
                     execute=a.execute, expected_authority=a.expected_authority_sha256,
                     expected_receipt=a.expected_receipt_sha256)
    except (Blocked, OSError, ValueError, sqlite3.Error) as exc:
        result = {"status": "BLOCKED", "reason": str(exc) if isinstance(exc, Blocked)
                  else "LOCAL_IO_OR_SQLITE_FAILURE",
                  "activation_authorized": False, "provider_calls": 0, "source_writes": 0}
        print(json.dumps(result, sort_keys=True))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
