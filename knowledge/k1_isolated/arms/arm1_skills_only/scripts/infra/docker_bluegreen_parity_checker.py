#!/usr/bin/env python3
"""5-Layer Blue/Green stateful proxy container migration parity & SQLite WAL safety checker.

Verifies before cutover:
  Layer 1: Complete file inventory (no missing configs/certs/assets).
  Layer 2: Content SHA-256 parity & zero-byte truncation guard.
  Layer 3: TLS certificate symlink target validity inside the Green mount namespace.
  Layer 4: All referenced Nginx 'include' files/globs and 'rewrite ... .html' static maintenance pages exist.
  Layer 5: SQLite WAL (-wal / -shm) hot-copy hazard detection (must use online '.backup').

Compatibility: Python 3.10+ (standard library only, 100% read-only).
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _remap_container_path(raw_path: str, green_root: Path) -> Path:
    """Map container paths like '/data/...' or '/etc/letsencrypt/...' onto green_root staging tree."""
    cleaned = raw_path.strip().strip("\"'")
    for prefix in ("/data/", "/etc/letsencrypt/"):
        if cleaned.startswith(prefix):
            rel = cleaned.lstrip("/")
            candidate = green_root / rel
            if candidate.exists() or (green_root / prefix.strip("/")).exists():
                return candidate
    return green_root / cleaned.lstrip("/")


def verify_container_migration_parity(
    blue_root: str | Path,
    green_root: str | Path,
    *,
    used_online_sqlite_backup: bool = False,
) -> dict[str, Any]:
    """Run all 5 read-only migration parity gates between Blue and Green data roots."""
    blue = Path(blue_root).resolve()
    green = Path(green_root).resolve()

    missing_files: list[str] = []
    zero_byte_files: list[str] = []
    sha256_mismatches: list[str] = []
    broken_symlinks: list[str] = []
    missing_nginx_references: list[str] = []
    sqlite_wal_hazards: list[str] = []

    for src in sorted(blue.rglob("*")):
        rel = src.relative_to(blue)
        rel_str = rel.as_posix()
        if rel.name.endswith(("-wal", "-shm")):
            if not used_online_sqlite_backup:
                sqlite_wal_hazards.append(rel_str)
            continue

        dst = green / rel
        if src.is_symlink():
            if not (dst.exists() or dst.is_symlink()):
                missing_files.append(rel_str)
                continue
            target_raw = os.readlink(dst) if dst.is_symlink() else ""
            resolved = (dst.parent / target_raw).resolve() if target_raw else dst.resolve()
            if not resolved.exists():
                broken_symlinks.append(f"{rel_str} -> {target_raw}")
            continue

        if src.is_dir():
            continue

        if not dst.is_file():
            missing_files.append(rel_str)
            continue

        if dst.stat().st_size == 0 and src.stat().st_size > 0:
            zero_byte_files.append(rel_str)
            continue

        if not rel.name.endswith(".sqlite") and _sha256_file(src) != _sha256_file(dst):
            sha256_mismatches.append(rel_str)

    include_pat = re.compile(r"^\s*include\s+([^;]+);", re.MULTILINE)
    root_pat = re.compile(r"^\s*root\s+([^;]+);", re.MULTILINE)
    rewrite_html_pat = re.compile(r"^\s*rewrite\s+\S+\s+(/\S+\.html)\s+break;", re.MULTILINE)

    for conf in sorted(green.rglob("*.conf")):
        if not conf.is_file():
            continue
        txt = conf.read_text(encoding="utf-8", errors="replace")
        for inc in include_pat.findall(txt):
            mapped = _remap_container_path(inc, green)
            if "*" in mapped.name:
                if not mapped.parent.is_dir():
                    missing_nginx_references.append(f"{conf.relative_to(green).as_posix()}: missing include dir {inc}")
                else:
                    _ = glob.glob(str(mapped))
            elif not mapped.is_file():
                missing_nginx_references.append(f"{conf.relative_to(green).as_posix()}: missing include {inc}")

        roots = root_pat.findall(txt)
        html_targets = rewrite_html_pat.findall(txt)
        if roots and html_targets:
            base_root = _remap_container_path(roots[-1], green)
            for h_rel in html_targets:
                html_file = base_root / h_rel.lstrip("/")
                if not html_file.is_file():
                    missing_nginx_references.append(
                        f"{conf.relative_to(green).as_posix()}: missing static HTML {h_rel} under {roots[-1]}"
                    )

    passed = not any(
        (
            missing_files,
            zero_byte_files,
            sha256_mismatches,
            broken_symlinks,
            missing_nginx_references,
            sqlite_wal_hazards,
        )
    )
    return {
        "passed": passed,
        "missing_files": missing_files,
        "zero_byte_files": zero_byte_files,
        "sha256_mismatches": sha256_mismatches,
        "broken_symlinks": broken_symlinks,
        "missing_nginx_references": missing_nginx_references,
        "sqlite_wal_hazards": sqlite_wal_hazards,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only 5-layer Blue/Green proxy container migration auditor.")
    parser.add_argument("--blue-dir", help="Path to active Blue volume root")
    parser.add_argument("--green-dir", help="Path to staged Green volume root")
    parser.add_argument(
        "--sqlite-online-backup-used",
        action="store_true",
        help="Confirm SQLite '.backup' API was used instead of raw hot file copy.",
    )
    args = parser.parse_args()
    if not args.blue_dir or not args.green_dir:
        parser.print_help()
        return 0
    res = verify_container_migration_parity(
        args.blue_dir, args.green_dir, used_online_sqlite_backup=args.sqlite_online_backup_used
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
