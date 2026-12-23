"""Idempotent, dry-run-capable Native Knowledge Materializer (K3.2)."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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


def list_skills_in_dir(skills_root: Path) -> list[dict[str, Any]]:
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
                "sha256": _sha256_file(sm),
                "bytes": sm.stat().st_size,
            })
    return out


def reconcile_memory_text(existing_ltm: str, compact_addendum: str) -> str:
    """Preserve all existing verified live facts and idempotently append K1 compact invariants."""
    base = existing_ltm.rstrip()
    marker = "## K1/K3 Compact Knowledge Invariants"
    if marker in base:
        return base + "\n"
    add_lines = [
        ln.strip()
        for ln in compact_addendum.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if not add_lines:
        return (base + "\n") if base else ""
    block = "\n".join([marker, *add_lines])
    return (base + "\n\n" + block + "\n") if base else (block + "\n")


def materialize_knowledge(
    *,
    repo_root: Path,
    target_data_dir: Path,
    target_workspace: Path | None = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Selectively materialize 22 Native Skills, Compact+On-Demand Memory, and 34 Teacher Experiences."""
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

    existing_ltm = dst_ltm.read_text(encoding="utf-8", errors="replace") if dst_ltm.is_file() else ""
    compact_add = (src_mem_dir / "always_on_compact_LTM.md").read_text(encoding="utf-8", errors="replace")
    merged_ltm = reconcile_memory_text(existing_ltm, compact_add)

    exp_files = sorted(src_exp_dir.rglob("*.md")) if src_exp_dir.is_dir() else []
    mem_modules = sorted(p.name for p in src_mem_dir.glob("*.md") if p.name != "always_on_compact_LTM.md")

    plan = {
        "dry_run": dry_run,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skills_count": len(skills_found),
        "skills_target": str(dst_skills),
        "memory_ltm_target": str(dst_ltm),
        "memory_ltm_bytes_before": len(existing_ltm.encode("utf-8")),
        "memory_ltm_bytes_after": len(merged_ltm.encode("utf-8")),
        "on_demand_memory_modules": mem_modules,
        "teacher_experiences_count": len([p for p in exp_files if p.name.startswith("EXP-")]),
        "teacher_experiences_target": str(dst_teacher_exp),
        "workspace_target": str(target_workspace) if target_workspace else None,
    }

    if dry_run:
        return plan

    # Backup existing harness_active/LongTermMEMORY.md before atomic update
    backup_dir = target_data_dir / "backups" / f"k3_sync_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    if harness_active.is_dir():
        backup_dir.mkdir(parents=True, exist_ok=True)
        if dst_ltm.is_file():
            shutil.copy2(dst_ltm, backup_dir / "LongTermMEMORY.md")

    dst_skills.mkdir(parents=True, exist_ok=True)
    for sk in skills_found:
        s_src = src_skills / sk["id"]
        s_dst = dst_skills / sk["id"]
        shutil.copytree(s_src, s_dst, dirs_exist_ok=True)

    if src_refs.is_dir():
        shutil.copytree(src_refs, harness_active / "references", dirs_exist_ok=True)
    if src_scripts.is_dir():
        shutil.copytree(src_scripts, harness_active / "scripts", dirs_exist_ok=True)

    dst_mem.mkdir(parents=True, exist_ok=True)
    for mod in mem_modules:
        shutil.copy2(src_mem_dir / mod, dst_mem / mod)

    tmp_ltm = dst_ltm.with_suffix(".md.tmp")
    tmp_ltm.write_text(merged_ltm, encoding="utf-8")
    tmp_ltm.replace(dst_ltm)

    if src_exp_dir.is_dir():
        shutil.copytree(src_exp_dir, dst_teacher_exp, dirs_exist_ok=True)

    if target_workspace is not None:
        ws_oc_skills = target_workspace / ".opencode" / "skills"
        ws_oc_skills.mkdir(parents=True, exist_ok=True)
        for sk in skills_found:
            shutil.copytree(dst_skills / sk["id"], ws_oc_skills / sk["id"], dirs_exist_ok=True)
        shutil.copy2(dst_ltm, target_workspace / "LongTermMEMORY.md")
        if dst_mem.is_dir():
            shutil.copytree(dst_mem, target_workspace / "memory", dirs_exist_ok=True)
        if (harness_active / "references").is_dir():
            shutil.copytree(harness_active / "references", target_workspace / "references", dirs_exist_ok=True)
        if (harness_active / "scripts").is_dir():
            shutil.copytree(harness_active / "scripts", target_workspace / "scripts", dirs_exist_ok=True)

    plan["backup_dir"] = str(backup_dir) if backup_dir.exists() else None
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
