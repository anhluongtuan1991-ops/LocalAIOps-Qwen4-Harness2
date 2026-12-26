"""Offline SHA-256, byte-size, redaction, and manifest completeness verifier for docs/audit/prompt_skills_snapshot."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

AUDIT_DIR = Path(__file__).resolve().parent


def main() -> int:
    manifest = json.loads((AUDIT_DIR / "SNAPSHOT_MANIFEST.json").read_text(encoding="utf-8"))
    excluded = set(manifest.get("excluded_self_and_summary_docs") or [])
    items = manifest.get("items") or []
    by_rel = {i["snapshot_rel_path"]: i for i in items}

    errors: list[str] = []
    # 1. Verify every manifest entry matches exact stored bytes and sha256
    for rel, rec in sorted(by_rel.items()):
        p = AUDIT_DIR / rel
        if not p.is_file():
            errors.append(f"MISSING_FILE: {rel}")
            continue
        b = p.read_bytes()
        sha = hashlib.sha256(b).hexdigest()
        if len(b) != rec["stored_bytes"]:
            errors.append(f"BYTES_MISMATCH: {rel} expected={rec['stored_bytes']} actual={len(b)}")
        if sha != rec["stored_sha256"]:
            errors.append(f"SHA256_MISMATCH: {rel} expected={rec['stored_sha256']} actual={sha}")

    # 2. Verify all non-excluded files on disk are covered by manifest
    for f in sorted(AUDIT_DIR.rglob("*")):
        if not f.is_file():
            continue
        rel = str(f.relative_to(AUDIT_DIR)).replace("\\", "/")
        if rel in excluded or f.name in excluded:
            continue
        if rel not in by_rel:
            errors.append(f"UNMANIFESTED_FILE: {rel}")

    # 3. Verify no unredacted Bearer tokens remain
    bearer_pat = re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{16,}")
    for rel in sorted(by_rel):
        p = AUDIT_DIR / rel
        if p.is_file() and p.suffix.lower() not in (".png", ".jpg", ".pyc"):
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in bearer_pat.finditer(txt):
                if "[REDACTED_TOKEN]" not in m.group(0):
                    errors.append(f"UNREDACTED_BEARER: {rel}")

    print(f"Verified {len(by_rel)} manifest items; excluded={len(excluded)}; errors={len(errors)}")
    for e in errors[:20]:
        print("ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
