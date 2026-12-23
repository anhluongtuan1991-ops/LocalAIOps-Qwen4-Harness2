"""Idempotent, dry-run-capable Native Knowledge Materializer with 2-way Memory reconciliation & scoped rollback (C-F2)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANAGED_AGENTS_BEGIN = "<!-- BEGIN K3_KNOWLEDGE_POINTERS -->"
MANAGED_AGENTS_END = "<!-- END K3_KNOWLEDGE_POINTERS -->"
COMPACT_LTM_MARKER = "## K1/K3 Compact Knowledge Invariants"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_text(txt: str) -> str:
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


def _parse_skill_frontmatter(skill_md: Path) -> dict[str, str]:
    txt = skill_md.read_text(encoding="utf-8", errors="replace")
    name = ""
    desc = ""
    if txt.startswith("---"):
        parts = txt.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                if line.startswith("name:"):
                    name = line.split(":", 1)[1].strip().strip('"').strip("'")
                elif line.startswith("description:"):
                    desc = line.split(":", 1)[1].strip().strip('"').strip("'")
    return {"name": name or skill_md.parent.name, "description": desc}


def list_skills_in_dir(skills_root: Path, rel_prefix: str = "skills") -> list[dict[str, Any]]:
    if not skills_root.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(skills_root.iterdir()):
        sm = p / "SKILL.md"
        if p.is_dir() and sm.is_file():
            meta = _parse_skill_frontmatter(sm)
            out.append({
                "id": p.name,
                "name": meta["name"],
                "description": meta["description"],
                "rel_path": f"{rel_prefix.rstrip('/')}/{p.name}/SKILL.md",
                "sha256": _sha256_file(sm),
                "bytes": sm.stat().st_size,
            })
    return out


def _fact_key(line: str) -> str | None:
    """Extract a normalized key for detecting contradictory values on `- Key: Value` bullets."""
    s = line.strip()
    if not s.startswith("- "):
        return None
    body = s[2:]
    if ":" not in body:
        return None
    k = body.split(":", 1)[0].strip().lower()
    if len(k) < 3 or len(k) > 80:
        return None
    return k


def reconcile_two_memories(
    active_ltm: str,
    live_ltm: str,
    compact_addendum: str,
) -> dict[str, Any]:
    """Reconcile harness_active and portal_live LongTermMEMORY.md without losing LIVE_ONLY, ACTIVE_ONLY, or conflicting facts."""
    active_lines = [ln.rstrip() for ln in active_ltm.splitlines() if ln.strip()]
    live_lines = [ln.rstrip() for ln in live_ltm.splitlines() if ln.strip()]

    active_set = set(active_lines)
    live_set = set(live_lines)

    active_by_key: dict[str, list[str]] = {}
    for ln in active_lines:
        k = _fact_key(ln)
        if k:
            active_by_key.setdefault(k, []).append(ln)

    live_by_key: dict[str, list[str]] = {}
    for ln in live_lines:
        k = _fact_key(ln)
        if k:
            live_by_key.setdefault(k, []).append(ln)

    merged: list[str] = []
    seen: set[str] = set()
    conflicts: list[dict[str, str]] = []
    active_only: list[str] = []
    live_only: list[str] = []

    def _add(ln: str) -> None:
        if ln not in seen:
            seen.add(ln)
            merged.append(ln)

    for ln in active_lines:
        k = _fact_key(ln)
        if ln in live_set:
            _add(ln)
            continue
        if k and k in live_by_key and any(lv != ln for lv in live_by_key[k]):
            _add(f"{ln} <!-- provenance:active_needs_verification -->")
            for lv in live_by_key[k]:
                if lv not in active_set:
                    _add(f"{lv} <!-- provenance:live_needs_verification -->")
                    conflicts.append({"key": k, "active": ln, "live": lv})
        else:
            active_only.append(ln)
            _add(ln)

    for ln in live_lines:
        if ln in active_set:
            continue
        k = _fact_key(ln)
        if k and k in active_by_key and any(av != ln for av in active_by_key[k]):
            # Already emitted with conflict provenance above
            continue
        live_only.append(ln)
        _add(ln)

    if COMPACT_LTM_MARKER not in "\n".join(merged):
        add_lines = [
            ln.strip()
            for ln in compact_addendum.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        if add_lines:
            _add("")
            _add(COMPACT_LTM_MARKER)
            for al in add_lines:
                _add(al)

    merged_text = "\n".join(ln for ln in merged if ln is not None).strip() + "\n"
    return {
        "merged_text": merged_text,
        "active_only_preserved": active_only,
        "live_only_preserved": live_only,
        "conflicts_preserved": conflicts,
    }


def reconcile_memory_text(existing_ltm: str, compact_addendum: str) -> str:
    """Backward-compatible single-source helper."""
    return reconcile_two_memories(existing_ltm, "", compact_addendum)["merged_text"]


def merge_managed_agents_md(existing_agents: str, data_dir: Path) -> str:
    """Preserve all unmanaged Owner/operational AGENTS.md content and idempotently update only the managed Knowledge pointer block."""
    pointers = [
        MANAGED_AGENTS_BEGIN,
        "## KNOWLEDGE SOURCES (ON-DEMAND, DO NOT PRELOAD)",
        f"- **Native Skills (`.opencode/skills/`):** OpenCode nạp danh sách skill tự động; chỉ đọc chi tiết bằng `skill` tool khi tác vụ cần.",
        f"- **On-Demand Memory (`memory/`):** Các module quy tắc chi tiết (`universal_*.md`, `scoped_enterprise_ha_patterns.md`) chỉ đọc khi cần.",
        f"- **Teacher Candidate Experiences (`knowledge_teacher/candidate_experiences/INDEX.md`):** 34 hồ sơ thực chiến (`provenance=teacher_candidate`) tại `{data_dir / 'knowledge_teacher' / 'candidate_experiences' / 'INDEX.md'}`.",
        f"- **Native Local Library (`harness_library/aiops/INDEX.md`):** Kinh nghiệm AI Local tự học tại `{data_dir / 'harness_library' / 'aiops' / 'INDEX.md'}`.",
        MANAGED_AGENTS_END,
    ]
    block = "\n".join(pointers)

    pattern = re.compile(
        re.escape(MANAGED_AGENTS_BEGIN) + r".*?" + re.escape(MANAGED_AGENTS_END),
        flags=re.DOTALL,
    )
    if pattern.search(existing_agents):
        updated = pattern.sub(lambda _: block, existing_agents)
        return updated.rstrip() + "\n"
    base = existing_agents.rstrip()
    return (base + "\n\n" + block + "\n") if base else (block + "\n")


def rollback_knowledge_apply(backup_dir: Path) -> dict[str, Any]:
    """Restore all overwritten artifacts from backup_dir and delete only newly created files from this apply."""
    manifest_path = backup_dir / "rollback_manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing rollback manifest: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    restored: list[str] = []
    removed: list[str] = []

    for rel_created in reversed(manifest.get("created_files", [])):
        p = Path(rel_created)
        if p.is_file():
            p.unlink()
            removed.append(str(p))

    for d_created in reversed(manifest.get("created_dirs", [])):
        dp = Path(d_created)
        if dp.is_dir():
            try:
                dp.rmdir()
            except OSError:
                pass

    for item in manifest.get("overwritten_backups", []):
        orig = Path(item["original_path"])
        bak = backup_dir / item["backup_rel"]
        if bak.is_file():
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bak, orig)
            restored.append(str(orig))

    return {"ok": True, "restored": restored, "removed_new_files": removed}


def materialize_knowledge(
    *,
    repo_root: Path,
    target_data_dir: Path,
    target_workspace: Path | None = None,
    dry_run: bool = True,
    expected_hashes: dict[str, str | None] | None = None,
    _inject_failure_after_ltm: bool = False,
) -> dict[str, Any]:
    """Selectively materialize 22 Native Skills, 2-way reconciled Memory, AGENTS pointers, and 34 Teacher Experiences."""
    k1_root = repo_root / "knowledge" / "k1_isolated" / "arms"
    src_skills = k1_root / "arm1_skills_only" / ".opencode" / "skills"
    src_refs = k1_root / "arm1_skills_only" / "references"
    src_scripts = k1_root / "arm1_skills_only" / "scripts"
    src_mem_dir = k1_root / "arm2_memory_only" / "memory"
    src_exp_dir = k1_root / "arm3_experience_only" / "candidate_experiences"

    harness_active = target_data_dir / "harness_active"
    dst_skills = harness_active / "skills"
    dst_mem = harness_active / "memory"
    dst_ltm = harness_active / "LongTermMEMORY.md"
    dst_teacher_exp = target_data_dir / "knowledge_teacher" / "candidate_experiences"

    skills_found = list_skills_in_dir(src_skills)
    if len(skills_found) != 22:
        raise RuntimeError(f"Expected 22 validated skills in {src_skills}, found {len(skills_found)}")

    live_ltm_path = (target_workspace / "LongTermMEMORY.md") if target_workspace else None
    live_agents_path = (target_workspace / "AGENTS.md") if target_workspace else None

    cur_active_sha = _sha256_file(dst_ltm) if dst_ltm.is_file() else None
    cur_live_sha = _sha256_file(live_ltm_path) if (live_ltm_path and live_ltm_path.is_file()) else None
    cur_agents_sha = _sha256_file(live_agents_path) if (live_agents_path and live_agents_path.is_file()) else None

    if expected_hashes is not None:
        if (
            expected_hashes.get("active_ltm_sha256") != cur_active_sha
            or expected_hashes.get("live_ltm_sha256") != cur_live_sha
            or expected_hashes.get("live_agents_sha256") != cur_agents_sha
        ):
            return {
                "ok": False,
                "applied": False,
                "error_code": "STALE_DRY_RUN_ABORT",
                "error": "Target Memory or AGENTS.md changed since dry-run; aborting apply without overwriting.",
            }

    active_ltm_txt = dst_ltm.read_text(encoding="utf-8", errors="replace") if dst_ltm.is_file() else ""
    live_ltm_txt = live_ltm_path.read_text(encoding="utf-8", errors="replace") if (live_ltm_path and live_ltm_path.is_file()) else ""
    compact_add = (src_mem_dir / "always_on_compact_LTM.md").read_text(encoding="utf-8", errors="replace")

    rec = reconcile_two_memories(active_ltm_txt, live_ltm_txt, compact_add)
    merged_ltm = rec["merged_text"]

    existing_agents = live_agents_path.read_text(encoding="utf-8", errors="replace") if (live_agents_path and live_agents_path.is_file()) else ""
    merged_agents = merge_managed_agents_md(existing_agents, target_data_dir) if target_workspace else None

    exp_files = sorted(src_exp_dir.rglob("*.md")) if src_exp_dir.is_dir() else []
    mem_modules = sorted(p.name for p in src_mem_dir.glob("*.md") if p.name != "always_on_compact_LTM.md")

    plan: dict[str, Any] = {
        "ok": True,
        "dry_run": dry_run,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expected_hashes": {
            "active_ltm_sha256": cur_active_sha,
            "live_ltm_sha256": cur_live_sha,
            "live_agents_sha256": cur_agents_sha,
        },
        "skills_count": len(skills_found),
        "skills_target": str(dst_skills),
        "memory_ltm_target": str(dst_ltm),
        "memory_ltm_bytes_before": len(active_ltm_txt.encode("utf-8")),
        "memory_ltm_bytes_after": len(merged_ltm.encode("utf-8")),
        "memory_ltm_sha256_after": _sha256_text(merged_ltm),
        "active_only_preserved": rec["active_only_preserved"],
        "live_only_preserved": rec["live_only_preserved"],
        "conflicts_preserved": rec["conflicts_preserved"],
        "on_demand_memory_modules": mem_modules,
        "teacher_experiences_count": len([p for p in exp_files if p.name.startswith("EXP-")]),
        "teacher_experiences_target": str(dst_teacher_exp),
        "workspace_target": str(target_workspace) if target_workspace else None,
        "agents_updated": bool(merged_agents is not None),
    }

    if dry_run:
        return plan

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = target_data_dir / "backups" / f"k3_sync_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    overwritten_backups: list[dict[str, str]] = []
    created_files: list[str] = []
    created_dirs: list[str] = []
    skill_conflicts: list[str] = []

    def _stage_write(dst: Path, content_bytes: bytes) -> None:
        if dst.is_file():
            rel_bak = f"files/{len(overwritten_backups)}_{dst.name}"
            bak_path = backup_dir / rel_bak
            bak_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak_path)
            overwritten_backups.append({"original_path": str(dst), "backup_rel": rel_bak})
        else:
            if not dst.parent.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                created_dirs.append(str(dst.parent))
            created_files.append(str(dst))
        tmp = dst.with_name(f".{dst.name}.tmp.{ts}")
        tmp.write_bytes(content_bytes)
        tmp.replace(dst)

    def _copy_tree_tracked(src_dir: Path, dst_dir: Path, *, check_skill_conflict: bool = False) -> None:
        for src_item in sorted(src_dir.rglob("*")):
            if not src_item.is_file():
                continue
            rel = src_item.relative_to(src_dir)
            dst_item = dst_dir / rel
            if check_skill_conflict and src_item.name == "SKILL.md" and dst_item.is_file():
                if dst_item.read_bytes() != src_item.read_bytes():
                    conflict_bak = dst_item.with_name(f"SKILL.md.conflict.{ts}")
                    shutil.copy2(dst_item, conflict_bak)
                    created_files.append(str(conflict_bak))
                    skill_conflicts.append(str(dst_item))
            _stage_write(dst_item, src_item.read_bytes())

    try:
        _stage_write(dst_ltm, merged_ltm.encode("utf-8"))
        if _inject_failure_after_ltm:
            raise RuntimeError("Injected mid-apply failure for rollback verification")

        _copy_tree_tracked(src_skills, dst_skills, check_skill_conflict=True)
        if src_refs.is_dir():
            _copy_tree_tracked(src_refs, harness_active / "references")
        if src_scripts.is_dir():
            _copy_tree_tracked(src_scripts, harness_active / "scripts")
        for mod in mem_modules:
            _stage_write(dst_mem / mod, (src_mem_dir / mod).read_bytes())
        if src_exp_dir.is_dir():
            _copy_tree_tracked(src_exp_dir, dst_teacher_exp)

        if target_workspace is not None:
            ws_oc_skills = target_workspace / ".opencode" / "skills"
            _copy_tree_tracked(dst_skills, ws_oc_skills, check_skill_conflict=True)
            _stage_write(target_workspace / "LongTermMEMORY.md", merged_ltm.encode("utf-8"))
            if merged_agents is not None:
                _stage_write(target_workspace / "AGENTS.md", merged_agents.encode("utf-8"))
            if dst_mem.is_dir():
                _copy_tree_tracked(dst_mem, target_workspace / "memory")
            if (harness_active / "references").is_dir():
                _copy_tree_tracked(harness_active / "references", target_workspace / "references")
            if (harness_active / "scripts").is_dir():
                _copy_tree_tracked(harness_active / "scripts", target_workspace / "scripts")

        (backup_dir / "rollback_manifest.json").write_text(
            json.dumps(
                {
                    "overwritten_backups": overwritten_backups,
                    "created_files": created_files,
                    "created_dirs": created_dirs,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except Exception as exc:
        (backup_dir / "rollback_manifest.json").write_text(
            json.dumps(
                {
                    "overwritten_backups": overwritten_backups,
                    "created_files": created_files,
                    "created_dirs": created_dirs,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        rb = rollback_knowledge_apply(backup_dir)
        return {
            "ok": False,
            "applied": False,
            "rolled_back": True,
            "rollback_detail": rb,
            "error": f"{type(exc).__name__}: {exc}",
        }

    plan["backup_dir"] = str(backup_dir)
    plan["skill_conflicts_preserved"] = skill_conflicts
    plan["applied"] = True
    return plan


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Materialize K3 Native Knowledge (dry-run by default).")
    ap.add_argument("--repo-root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--workspace", default="")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    res = materialize_knowledge(
        repo_root=Path(args.repo_root),
        target_data_dir=Path(args.data_dir),
        target_workspace=Path(args.workspace) if args.workspace else None,
        dry_run=not args.apply,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
