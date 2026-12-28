"""Idempotent, dry-run-capable Native Knowledge Materializer with 2-way Memory reconciliation & scoped rollback (C-F2)."""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_REGISTRY_LOCK = threading.RLock()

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

    add_lines = [
        ln.rstrip()
        for ln in compact_addendum.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if add_lines:
        if COMPACT_LTM_MARKER not in seen:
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


_EVAL_SCOPE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_evaluation_scope(evaluation_scope: str | None) -> str | None:
    """Return validated evaluation_scope token or None if missing/unsafe (prevents traversal/wildcards)."""
    raw = str(evaluation_scope or "").strip()
    if not raw or ".." in raw or "/" in raw or "\\" in raw:
        return None
    if not _EVAL_SCOPE_RE.match(raw):
        return None
    return raw


def _is_operational_provenance(entry: dict[str, Any]) -> bool:
    ps = str(entry.get("provenance_scope") or "").strip().lower()
    return ps in ("operational", "operational_verified")


def _matches_provenance_scope(
    entry: dict[str, Any],
    *,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> bool:
    sc = str(scope or "operational").strip().lower()
    if sc == "all":
        return True
    if _is_operational_provenance(entry):
        return True
    if sc in ("evaluation", "evaluation/test", "test"):
        valid_eval = validate_evaluation_scope(evaluation_scope)
        if not valid_eval:
            return False
        ps = str(entry.get("provenance_scope") or "").strip().lower()
        if ps in ("evaluation", "evaluation/test", "test"):
            return validate_evaluation_scope(entry.get("evaluation_scope")) == valid_eval
    return False


def _collect_verified_experience_catalog(
    data_dir: Path,
    *,
    auto_learning_store: Any | None = None,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Collect verified ADMITTED experience entries from INDEX.md + AutoLearningStore without truncating cues or silently dropping entries."""
    eff_scope = str(scope or "operational").strip().lower()
    eff_eval: str | None = None
    if eff_scope in ("evaluation", "evaluation/test", "test"):
        eff_eval = validate_evaluation_scope(evaluation_scope)
        if not eff_eval:
            return [], ["invalid_or_missing_evaluation_scope"]
    elif eff_scope not in ("operational", "operational_verified", "all"):
        return [], [f"invalid_scope:{eff_scope}"]

    lib_root = data_dir / "harness_library" / "aiops"
    idx_path = lib_root / "INDEX.md"
    if not idx_path.is_file() and eff_scope not in ("evaluation", "evaluation/test", "test"):
        return [], []

    cand_map: dict[str, dict[str, Any]] = {}
    if auto_learning_store is not None and hasattr(auto_learning_store, "_load"):
        try:
            cand_map = (auto_learning_store._load().get("candidates") or {})
        except Exception:
            cand_map = {}
    else:
        cjson = data_dir / "auto_learning" / "candidates.json"
        if cjson.is_file():
            try:
                cand_map = (json.loads(cjson.read_text(encoding="utf-8")).get("candidates") or {})
            except Exception:
                cand_map = {}

    txt = idx_path.read_text(encoding="utf-8", errors="replace") if idx_path.is_file() else ""
    parsed: list[dict[str, str]] = []
    cur: dict[str, str] | None = None
    for raw_line in txt.splitlines():
        s = raw_line.strip()
        m_head = re.match(r"^##\s+`harnesses/([^/`]+)/?`", s)
        if m_head:
            if cur and cur.get("id"):
                parsed.append(cur)
            cur = {"id": m_head.group(1), "category": "general", "cue": ""}
            continue
        if cur is not None:
            m_cat = re.match(r"^-\s+harness:\s+`[^`]+`\s+—\s+([^\s]+)", s)
            if m_cat:
                cur["category"] = m_cat.group(1).strip()
                continue
            m_cue = re.match(r"^-\s+cue:\s*(.+)$", s)
            if m_cue:
                cur["cue"] = m_cue.group(1).strip()
                continue
        m_bullet = re.match(r"^-\s+`([^`]+)`\s*:\s*(.+)$", s)
        if m_bullet and not s.startswith("- cue:"):
            parsed.append({"id": m_bullet.group(1).strip(), "category": "general", "cue": m_bullet.group(2).strip()})
    if cur and cur.get("id"):
        parsed.append(cur)

    verified: list[dict[str, Any]] = []
    skipped_unverified: list[str] = []
    seen: set[str] = set()
    for item in parsed:
        eid = item["id"]
        if eid in seen:
            continue
        seen.add(eid)
        exp_path = lib_root / "harnesses" / eid / "EXPERIENCE.md"
        if not exp_path.is_file():
            skipped_unverified.append(f"missing_artifact:{eid}")
            continue
        art_sha = _sha256_file(exp_path)
        c = cand_map.get(eid)
        if c is not None:
            adm_st = str(c.get("admission_status") or c.get("status") or "").upper()
            lc_st = str(c.get("lifecycle_state") or "").upper()
            if c.get("stale_flag") or lc_st == "STALE" or adm_st == "REJECTED":
                skipped_unverified.append(f"stale_or_rejected:{eid}")
                continue
            if adm_st != "ADMITTED" and lc_st != "ADMITTED":
                skipped_unverified.append(f"not_admitted:{eid}")
                continue
            exp_sha = c.get("verified_artifact_sha256") or c.get("admitted_sha256")
            if exp_sha and exp_sha != art_sha:
                skipped_unverified.append(f"hash_mismatch:{eid}")
                continue
            if not _matches_provenance_scope(c, scope=scope, evaluation_scope=evaluation_scope):
                skipped_unverified.append(f"non_operational_scope:{eid}")
                continue
            cue_full = str(c.get("cue") or item["cue"]).strip()
            title_val = str(c.get("title") or c.get("session_title") or "").strip()
            cat = str(c.get("category") or item["category"]).strip() or "general"
            app_conds = [str(x).strip() for x in (c.get("applicability_conditions") or []) if str(x).strip()]
        else:
            skipped_unverified.append(f"unlinked_index_entry:{eid}")
            continue
        verified.append(
            {
                "id": eid,
                "category": cat,
                "title": title_val,
                "cue": cue_full,
                "applicability": "; ".join(app_conds[:3]),
                "applicability_full": "; ".join(app_conds),
                "path": exp_path.as_posix(),
                "sha256": art_sha,
            }
        )
    if eff_scope in ("evaluation", "evaluation/test", "test") and eff_eval:
        for eid, c in cand_map.items():
            if eid in seen or not isinstance(c, dict):
                continue
            if str(c.get("provenance_scope") or "").strip().lower() not in ("evaluation", "evaluation/test", "test"):
                continue
            if validate_evaluation_scope(c.get("evaluation_scope")) != eff_eval:
                continue
            if str(c.get("admission_status") or "").upper() != "ADMITTED" or c.get("stale_flag"):
                continue
            ap = Path(str(c.get("admitted_path") or ""))
            if not ap.is_file():
                continue
            art_sha = _sha256_file(ap)
            exp_sha = c.get("verified_artifact_sha256") or c.get("admitted_sha256")
            if exp_sha and exp_sha != art_sha:
                continue
            seen.add(eid)
            app_conds = [str(x).strip() for x in (c.get("applicability_conditions") or []) if str(x).strip()]
            verified.append(
                {
                    "id": eid,
                    "category": str(c.get("category") or "general").strip() or "general",
                    "title": str(c.get("title") or c.get("session_title") or "").strip(),
                    "cue": str(c.get("cue") or "").strip(),
                    "applicability": "; ".join(app_conds[:3]),
                    "applicability_full": "; ".join(app_conds),
                    "path": ap.as_posix(),
                    "sha256": art_sha,
                    "provenance_scope": c.get("provenance_scope"),
                    "evaluation_scope": c.get("evaluation_scope"),
                }
            )
    return verified, skipped_unverified


_MANAGED_SHARD_MARKER = "<!-- K3_MANAGED_SHARD -->"
_MANAGED_SHARDS_MANIFEST = ".managed_shards.json"


def _load_tracked_shard_names(shards_dir: Path) -> set[str]:
    manifest = shards_dir / _MANAGED_SHARDS_MANIFEST
    if not manifest.is_file():
        return set()
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("managed_shards"), list):
            return {str(x) for x in data["managed_shards"] if str(x).strip()}
    except Exception:
        pass
    return set()


def _is_premarker_generated_shard(path: Path) -> bool:
    """Return True only when a pre-marker file matches exact K3-generated shard headers and line syntax."""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return False
    lines = [ln.rstrip("\r") for ln in raw.splitlines()]
    while lines and not lines[0].strip():
        lines.pop(0)
    if not lines:
        return False
    hdr = lines[0]
    body = [ln for ln in lines[1:] if ln.strip()]
    if hdr.startswith("# Experience Catalog Shard — "):
        return all(re.match(r"^- `[^`]+` \(`[^`]+`, sha256=[0-9a-f]{12}\): ", ln) for ln in body)
    if hdr == "# Validated Scripts Full Catalog":
        return all(re.match(r"^- `[^`]+` \[v", ln) for ln in body)
    if hdr == "# Unverified Scratch Scripts (Inspect & Test Before Reuse)":
        return all(ln.startswith("- `scratch/") for ln in body)
    if hdr == "# Research Notes Full Catalog":
        return all(re.match(r"^- `[^`]+` \[v", ln) for ln in body)
    return False


def _is_owned_manifest(manifest_path: Path) -> bool:
    if not manifest_path.exists():
        return True
    if not manifest_path.is_file():
        return False
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return (
            isinstance(data, dict)
            and isinstance(data.get("managed_shards"), list)
            and all(isinstance(x, str) for x in data["managed_shards"])
            and set(data.keys()).issubset({"managed_shards", "k3_manifest"})
        )
    except Exception:
        return False


def _is_owned_shard(path: Path, tracked_names: set[str]) -> bool:
    if not path.exists() or not path.is_file():
        return False
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:128]
        if head.lstrip().startswith(_MANAGED_SHARD_MARKER):
            return True
    except Exception:
        return False
    # Pre-marker shards may be migrated/cleaned only if exact generated format is demonstrated.
    return _is_premarker_generated_shard(path)


def _resolve_owned_shard_path(
    target_dir: Path,
    preferred_name: str,
    tracked_names: set[str],
    reserved_names: set[str],
) -> Path:
    """Resolve a deterministic shard path that never overwrites an unowned file or collides within a plan."""
    if preferred_name not in reserved_names:
        cand = target_dir / preferred_name
        if not cand.exists() or _is_owned_shard(cand, tracked_names):
            reserved_names.add(preferred_name)
            return cand
    stem = preferred_name[:-3] if preferred_name.endswith(".md") else preferred_name
    for idx in range(1, 1000):
        cand_name = f"k3_managed_{stem}.md" if idx == 1 else f"k3_managed_{stem}_{idx}.md"
        if cand_name in reserved_names:
            continue
        cand = target_dir / cand_name
        if not cand.exists() or _is_owned_shard(cand, tracked_names):
            reserved_names.add(cand_name)
            return cand
    raise RuntimeError(f"SHARD_NAME_COLLISION: unable to allocate non-colliding shard for {preferred_name}")


def _plan_catalog_shards(
    data_dir: Path,
    entries: list[dict[str, Any]],
    *,
    shards_dir: Path | None = None,
    extra_shards: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Purely compute shard writes/deletes without mutating the filesystem."""
    target_dir = shards_dir or (data_dir / "harness_library" / "aiops" / "catalog_shards")
    manifest_path = target_dir / _MANAGED_SHARDS_MANIFEST
    tracked_names = _load_tracked_shard_names(target_dir)
    reserved_names: set[str] = set()
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for e in entries:
        by_cat.setdefault(e["category"], []).append(e)
    shard_meta: list[dict[str, Any]] = []
    writes: dict[Path, str] = {}
    planned_names: set[str] = set()
    extra_resolved_paths: dict[str, Path] = {}
    for cat in sorted(by_cat):
        safe_cat = re.sub(r"[^a-zA-Z0-9_-]+", "_", cat) or "general"
        sp = _resolve_owned_shard_path(target_dir, f"{safe_cat}.md", tracked_names, reserved_names)
        planned_names.add(sp.name)
        lines = [_MANAGED_SHARD_MARKER, f"# Experience Catalog Shard — {cat}", ""]
        for e in by_cat[cat]:
            app_val = e.get("applicability_full") or e.get("applicability")
            app_sfx = f" | Áp dụng: {app_val}" if app_val else ""
            lines.append(f"- `{e['id']}` (`{e['path']}`, sha256={e['sha256'][:12]}): {e['cue']}{app_sfx}")
        writes[sp] = "\n".join(lines) + "\n"
        shard_meta.append({"category": cat, "path": sp.as_posix(), "count": len(by_cat[cat])})
    for fname, raw_body in (extra_shards or {}).items():
        sp = _resolve_owned_shard_path(target_dir, fname, tracked_names, reserved_names)
        planned_names.add(sp.name)
        extra_resolved_paths[fname] = sp
        body = raw_body if raw_body.lstrip().startswith(_MANAGED_SHARD_MARKER) else f"{_MANAGED_SHARD_MARKER}\n{raw_body}"
        writes[sp] = body if body.endswith("\n") else (body + "\n")
    deletes: list[Path] = []
    if target_dir.is_dir():
        for old_sp in sorted(target_dir.glob("*.md")):
            if old_sp.name not in planned_names and _is_owned_shard(old_sp, tracked_names):
                deletes.append(old_sp)
    manifest_content = json.dumps({"k3_manifest": True, "managed_shards": sorted(planned_names)}, indent=2) + "\n"
    expected_hashes: dict[Path, str | None] = {}
    for p in [*writes.keys(), *deletes]:
        expected_hashes[p] = _sha256_file(p) if p.is_file() else None
    if writes or deletes or manifest_path.exists():
        expected_hashes[manifest_path] = _sha256_file(manifest_path) if manifest_path.is_file() else None
    return shard_meta, {
        "shards_dir": target_dir,
        "writes": writes,
        "deletes": deletes,
        "manifest_path": manifest_path,
        "manifest_content": manifest_content,
        "extra_resolved_paths": extra_resolved_paths,
        "tracked_names": sorted(tracked_names),
        "expected_hashes": expected_hashes,
    }


def _verify_shard_plan_preconditions(shard_plan: dict[str, Any]) -> None:
    """Fail-closed recheck of hash & ownership immediately before mutating any shard or manifest."""
    expected_hashes: dict[Path, str | None] = shard_plan.get("expected_hashes") or {}
    manifest_path: Path | None = shard_plan.get("manifest_path")
    tracked_names = set(shard_plan.get("tracked_names") or [])
    for p, exp_sha in expected_hashes.items():
        if p.exists() and not p.is_file():
            raise RuntimeError(f"SHARD_CONFLICT: non-regular path at {p}")
        cur_sha = _sha256_file(p) if p.is_file() else None
        if cur_sha != exp_sha:
            raise RuntimeError(f"SHARD_CONFLICT: {p} changed since plan (expected {exp_sha}, got {cur_sha})")
        if manifest_path is not None and p == manifest_path:
            if not _is_owned_manifest(p):
                raise RuntimeError(f"UNOWNED_MANIFEST_CONFLICT: {p} is not a valid K3 shard manifest")
        elif p.exists() and not _is_owned_shard(p, tracked_names):
            raise RuntimeError(f"UNOWNED_SHARD_CONFLICT: {p} is not owned by K3")


def _apply_shard_plan(shard_plan: dict[str, Any]) -> None:
    writes: dict[Path, str] = shard_plan.get("writes") or {}
    deletes: list[Path] = shard_plan.get("deletes") or []
    manifest_path: Path | None = shard_plan.get("manifest_path")
    manifest_content: str | None = shard_plan.get("manifest_content")
    target_dir: Path | None = shard_plan.get("shards_dir")
    if not writes and not deletes and (manifest_path is None or not manifest_path.exists()):
        return
    _verify_shard_plan_preconditions(shard_plan)
    if (writes or deletes) and target_dir is not None:
        target_dir.mkdir(parents=True, exist_ok=True)
    for sp, content in writes.items():
        sp.parent.mkdir(parents=True, exist_ok=True)
        tmp = sp.with_name(f".{sp.name}.tmp.{os.getpid()}")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(sp)
    for old_sp in deletes:
        old_sp.unlink(missing_ok=True)
    if manifest_path is not None and manifest_content is not None and (writes or deletes or manifest_path.exists()):
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_m = manifest_path.with_name(f".{manifest_path.name}.tmp.{os.getpid()}")
        tmp_m.write_text(manifest_content, encoding="utf-8")
        tmp_m.replace(manifest_path)


def _write_catalog_shards(
    data_dir: Path,
    entries: list[dict[str, Any]],
    *,
    shards_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """Write per-category shard files with full original cues when catalog exceeds inline budget."""
    shard_meta, shard_plan = _plan_catalog_shards(data_dir, entries, shards_dir=shards_dir)
    _apply_shard_plan(shard_plan)
    return shard_meta


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _scripts_registry_path(data_dir: Path) -> Path:
    return data_dir / "harness_library" / "aiops" / "scripts_registry.json"


def _research_registry_path(data_dir: Path) -> Path:
    return data_dir / "harness_library" / "aiops" / "research_registry.json"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _is_sha256_hex(val: Any) -> bool:
    return isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdefABCDEF" for c in val)


def _has_authoritative_script_evidence(entry: dict[str, Any], disk_sha: str | None) -> tuple[bool, str]:
    """Verify F10.1 authoritative execution & test proof; never substitute registry/disk hash or trust caller flags."""
    if disk_sha is None:
        return False, "MISSING"
    ev = entry.get("test_evidence") or {}
    exec_sha = ev.get("executed_artifact_sha256")
    if not _is_sha256_hex(exec_sha):
        return False, "UNVERIFIED"
    if disk_sha != exec_sha or (entry.get("sha256") and disk_sha != str(entry.get("sha256"))):
        return False, "STALE_HASH_MISMATCH"
    exit_code = ev.get("exit_code")
    if isinstance(exit_code, bool) or not isinstance(exit_code, int) or exit_code != 0:
        return False, "UNVERIFIED"
    if not str(ev.get("test_command") or "").strip():
        return False, "UNVERIFIED"
    if ev.get("raw_stdout") is None and ev.get("raw_stderr") is None:
        return False, "UNVERIFIED"
    expected_out_sha = _sha256_text((ev.get("raw_stdout") or "") + "\n" + (ev.get("raw_stderr") or ""))
    out_sha = str(ev.get("output_sha256") or "").strip()
    if not _is_sha256_hex(out_sha) or out_sha != expected_out_sha:
        return False, "UNVERIFIED"
    tb = ev.get("trace_binding") or {}
    if not isinstance(tb, dict):
        return False, "UNVERIFIED"
    if any(not str(tb.get(k) or "").strip() for k in ("session_id", "msg_id", "part_id", "call_id")):
        return False, "UNVERIFIED"
    # Verify authoritative exec_snapshot & CAS blob on disk whenever referenced (or required when present)
    es_path_str = str(tb.get("exec_snapshot_path") or "").strip()
    cas_path_str = str(tb.get("cas_blob_path") or "").strip()
    if not es_path_str or not Path(es_path_str).is_file():
        return False, "UNVERIFIED"
    if not cas_path_str or not Path(cas_path_str).is_file():
        return False, "UNVERIFIED"
    try:
        es_data = json.loads(Path(es_path_str).read_text(encoding="utf-8"))
        if (
            not isinstance(es_data, dict)
            or es_data.get("session_id") != tb.get("session_id")
            or es_data.get("call_id") != tb.get("call_id")
            or es_data.get("command") != ev.get("test_command")
            or es_data.get("exit_code") != 0
            or str(es_data.get("tool_output_sha256") or "") != _sha256_text(str(ev.get("raw_stdout") or ""))
        ):
            return False, "UNVERIFIED"
        if _sha256_file(Path(cas_path_str)) != exec_sha:
            return False, "UNVERIFIED"
    except Exception:
        return False, "UNVERIFIED"
    tr = ev.get("test_results") or {}
    if not isinstance(tr, dict):
        return False, "UNVERIFIED"
    if not bool(tr.get("model_verified")) or not bool(tr.get("assertions_passed")):
        return False, "UNVERIFIED"
    if int(tr.get("failed_count") or 0) > 0 or int(tr.get("error_count") or 0) > 0:
        return False, "UNVERIFIED"
    return True, "VALIDATED"


def register_validated_script(
    data_dir: Path,
    script_path: Path,
    *,
    cue: str,
    version: str = "1.0.0",
    compatibility: list[str] | None = None,
    source_session_id: str = "",
    test_command: str = "",
    test_passed: bool = False,
    test_output_sha256: str = "",
    exit_code: int | None = None,
    executed_artifact_sha256: str | None = None,
    raw_stdout: str | None = None,
    raw_stderr: str | None = None,
    test_results: dict[str, Any] | None = None,
    trace_binding: dict[str, Any] | None = None,
    provenance_scope: str = "operational",
    evaluation_scope: str | None = None,
) -> dict[str, Any]:
    """F03/F10: Register a script with authoritative execution & test evidence (auto_execute=False)."""
    sp = Path(script_path)
    if not sp.is_file():
        return {"ok": False, "error": f"Script not found: {sp}"}
    disk_sha = _sha256_file(sp)
    exec_sha = (executed_artifact_sha256 or "").strip() or None
    out_sha = ""
    if raw_stdout is not None or raw_stderr is not None:
        out_sha = _sha256_text((raw_stdout or "") + "\n" + (raw_stderr or ""))
    if test_output_sha256.strip():
        out_sha = test_output_sha256.strip()
    norm_path = sp.resolve().as_posix() if sp.exists() else sp.as_posix()
    sid = f"scr_{hashlib.sha256(norm_path.encode('utf-8')).hexdigest()[:10]}"
    tb = dict(trace_binding or {})
    if source_session_id and not tb.get("session_id"):
        tb["session_id"] = source_session_id
    entry: dict[str, Any] = {
        "script_id": sid,
        "name": sp.name,
        "path": sp.as_posix(),
        "sha256": exec_sha,
        "disk_sha256_at_register": disk_sha,
        "version": version,
        "cue": cue.strip(),
        "compatibility": compatibility or ["python>=3.10"],
        "provenance_scope": str(provenance_scope or "operational").strip().lower(),
        "evaluation_scope": evaluation_scope,
        "provenance": {"source_session_id": source_session_id, "registered_at": _now_iso()},
        "test_evidence": {
            "passed": False,
            "exit_code": exit_code,
            "test_command": test_command.strip(),
            "executed_artifact_sha256": exec_sha,
            "output_sha256": out_sha,
            "raw_stdout": raw_stdout,
            "raw_stderr": raw_stderr,
            "test_results": test_results or {},
            "trace_binding": tb,
            "verified_at": None,
        },
        "status": "UNVERIFIED",
        "auto_execute": False,
        "audit_history": [],
    }
    ok_auth, auth_status = _has_authoritative_script_evidence(entry, disk_sha)
    if test_passed and ok_auth:
        entry["status"] = "VALIDATED"
        entry["test_evidence"]["passed"] = True
        entry["test_evidence"]["verified_at"] = _now_iso()
    else:
        entry["status"] = "STALE_HASH_MISMATCH" if auth_status == "STALE_HASH_MISMATCH" else "UNVERIFIED"
        entry["audit_history"].append(
            {
                "at": _now_iso(),
                "action": "registered_unverified",
                "reason": auth_status if test_passed else "test_passed_false_or_missing_assertions",
            }
        )
    with _REGISTRY_LOCK:
        reg_p = _scripts_registry_path(data_dir)
        reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.is_file() else {"scripts": {}}
        scripts = reg.setdefault("scripts", {})
        if sid in scripts and isinstance(scripts[sid].get("audit_history"), list):
            entry["audit_history"] = scripts[sid]["audit_history"] + entry["audit_history"]
        scripts[sid] = entry
        _atomic_write_json(reg_p, reg)
    return {"ok": True, "script": entry}


def discover_validated_scripts(
    data_dir: Path,
    *,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> list[dict[str, Any]]:
    """F03/F10: Return registered scripts with live hash freshness AND authoritative proof check."""
    reg_p = _scripts_registry_path(data_dir)
    if not reg_p.is_file():
        return []
    with _REGISTRY_LOCK:
        try:
            reg = json.loads(reg_p.read_text(encoding="utf-8")) or {}
        except Exception:
            return []
    out: list[dict[str, Any]] = []
    for entry in (reg.get("scripts") or {}).values():
        if not isinstance(entry, dict):
            continue
        if not _matches_provenance_scope(entry, scope=scope, evaluation_scope=evaluation_scope):
            continue
        p = Path(str(entry.get("path") or ""))
        cur_sha = _sha256_file(p) if p.is_file() else None
        ok_auth, auth_status = _has_authoritative_script_evidence(entry, cur_sha)
        persisted_st = str(entry.get("status") or "UNVERIFIED")
        if persisted_st != "VALIDATED":
            eff_status = auth_status if auth_status in ("MISSING", "STALE_HASH_MISMATCH") else persisted_st
        else:
            eff_status = "VALIDATED" if ok_auth else auth_status
        out.append({**entry, "effective_status": eff_status, "disk_sha256": cur_sha})
    out.sort(key=lambda x: (0 if x["effective_status"] == "VALIDATED" else 1, str(x.get("name") or "")))
    return out


def audit_and_downgrade_registries(data_dir: Path) -> dict[str, Any]:
    """Non-destructively audit scripts & research registries; downgrade unsupported VALIDATED/VERIFIED entries with audit_history."""
    downgraded_scripts: list[str] = []
    downgraded_research: list[str] = []
    with _REGISTRY_LOCK:
        sp = _scripts_registry_path(data_dir)
        if sp.is_file():
            reg = json.loads(sp.read_text(encoding="utf-8")) or {}
            changed = False
            for sid, entry in (reg.get("scripts") or {}).items():
                if not isinstance(entry, dict):
                    continue
                p = Path(str(entry.get("path") or ""))
                cur_sha = _sha256_file(p) if p.is_file() else None
                ok_auth, auth_status = _has_authoritative_script_evidence(entry, cur_sha)
                if entry.get("status") == "VALIDATED" and not ok_auth:
                    entry["status"] = "STALE_HASH_MISMATCH" if auth_status == "STALE_HASH_MISMATCH" else "UNVERIFIED"
                    entry.setdefault("test_evidence", {})["passed"] = False
                    entry.setdefault("audit_history", []).append(
                        {"at": _now_iso(), "action": "downgraded", "reason": f"missing_authoritative_proof:{auth_status}"}
                    )
                    downgraded_scripts.append(sid)
                    changed = True
            if changed:
                _atomic_write_json(sp, reg)

        rp = _research_registry_path(data_dir)
        if rp.is_file():
            reg_r = json.loads(rp.read_text(encoding="utf-8")) or {}
            changed_r = False
            for rid, entry in (reg_r.get("notes") or {}).items():
                if not isinstance(entry, dict):
                    continue
                if entry.get("verification_status", "VERIFIED") == "VERIFIED" and not _verify_research_proof_on_disk(entry):
                    entry["verification_status"] = "UNVERIFIED"
                    entry.setdefault("audit_history", []).append(
                        {"at": _now_iso(), "action": "downgraded", "reason": "missing_source_or_claim_binding"}
                    )
                    downgraded_research.append(rid)
                    changed_r = True
            if changed_r:
                _atomic_write_json(rp, reg_r)
    return {"ok": True, "downgraded_scripts": downgraded_scripts, "downgraded_research": downgraded_research}


def register_research_note(
    data_dir: Path,
    *,
    topic: str,
    cue: str,
    sources: list[str],
    verified_claims: list[str],
    applicability_conditions: list[str],
    uncertainty: list[str] | None = None,
    freshness_ttl_days: int = 30,
    version: str = "1.0.0",
    verified_at: str | None = None,
    claim_bindings: list[dict[str, Any]] | None = None,
    verified_by_model: bool = False,
    trace_binding: dict[str, Any] | None = None,
    provenance_scope: str = "operational",
    evaluation_scope: str | None = None,
) -> dict[str, Any]:
    """F05: Persist structured research artifact with real source/claim bindings and freshness TTL."""
    clean_sources = [str(s).strip() for s in (sources or []) if str(s).strip() and not str(s).strip().startswith("session:")]
    clean_claims = [str(c).strip() for c in (verified_claims or []) if str(c).strip()]
    bindings = [b for b in (claim_bindings or []) if isinstance(b, dict) and b.get("claim") and b.get("source")]
    is_verified = bool(verified_by_model and clean_sources and clean_claims and bindings)
    ver_status = "VERIFIED" if is_verified else "UNVERIFIED"

    rid = f"res_{hashlib.sha256(topic.strip().encode('utf-8')).hexdigest()[:10]}"
    notes_dir = data_dir / "harness_library" / "aiops" / "research"
    notes_dir.mkdir(parents=True, exist_ok=True)
    note_path = notes_dir / f"{rid}.md"
    v_at = verified_at or _now_iso()
    md_lines = [
        f"# Research Note — {topic.strip()} (`{rid}` v{version})",
        "",
        f"- **Cue:** {cue.strip()}",
        f"- **Verification Status:** `{ver_status}`",
        f"- **Verified At:** `{v_at}` (TTL: {freshness_ttl_days}d)",
        f"- **Applicability:** {'; '.join(applicability_conditions)}",
        "",
        "## Sources",
        *([f"- {s}" for s in clean_sources] if clean_sources else ["- None"]),
        "",
        "## Claims",
        *([f"- {c}" for c in clean_claims] if clean_claims else ["- None"]),
        "",
        "## Uncertainty / Caveats",
        *([f"- {u}" for u in uncertainty] if uncertainty else ["- None recorded"]),
        "",
    ]
    md_bytes = "\n".join(md_lines).encode("utf-8")
    tmp = note_path.with_name(f".{note_path.name}.tmp.{os.getpid()}")
    tmp.write_bytes(md_bytes)
    tmp.replace(note_path)
    sha = hashlib.sha256(md_bytes).hexdigest()

    entry = {
        "research_id": rid,
        "topic": topic.strip(),
        "cue": cue.strip(),
        "sources": clean_sources,
        "verified_claims": clean_claims,
        "claim_bindings": bindings,
        "verified_by_model": bool(verified_by_model),
        "verification_status": ver_status,
        "provenance_scope": str(provenance_scope or "operational").strip().lower(),
        "evaluation_scope": evaluation_scope,
        "trace_binding": trace_binding or {},
        "applicability_conditions": applicability_conditions,
        "uncertainty": uncertainty or [],
        "freshness_ttl_days": int(freshness_ttl_days),
        "verified_at": v_at,
        "version": version,
        "artifact_path": note_path.as_posix(),
        "sha256": sha,
        "audit_history": [],
    }
    with _REGISTRY_LOCK:
        reg_p = _research_registry_path(data_dir)
        reg = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.is_file() else {"notes": {}}
        notes = reg.setdefault("notes", {})
        if rid in notes and isinstance(notes[rid].get("audit_history"), list):
            entry["audit_history"] = notes[rid]["audit_history"]
        notes[rid] = entry
        _atomic_write_json(reg_p, reg)
    return {"ok": True, "research": entry}


def _verify_research_proof_on_disk(entry: dict[str, Any]) -> bool:
    """Revalidate research note source bindings, evidence_hash format, and artifact SHA-256."""
    sources = entry.get("sources") or []
    if not sources or all(str(s).startswith("session:") for s in sources):
        return False
    claims = [str(c).strip() for c in (entry.get("verified_claims") or []) if str(c).strip()]
    bindings = [b for b in (entry.get("claim_bindings") or []) if isinstance(b, dict)]
    bound_claims = {
        str(b.get("claim") or "").strip()
        for b in bindings
        if b.get("source") in sources
        and str(b.get("msg_id") or "").strip()
        and str(b.get("part_id") or "").strip()
        and _is_sha256_hex(b.get("evidence_hash"))
    }
    art_p = Path(str(entry.get("artifact_path") or ""))
    art_ok = art_p.is_file() and _sha256_file(art_p) == str(entry.get("sha256") or "")
    return bool(claims and all(c in bound_claims for c in claims) and entry.get("verified_by_model") and art_ok)


def discover_research_notes(
    data_dir: Path,
    *,
    now_ts: float | None = None,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> list[dict[str, Any]]:
    """F05: Return research notes with live freshness and revalidated verification status."""
    reg_p = _research_registry_path(data_dir)
    if not reg_p.is_file():
        return []
    with _REGISTRY_LOCK:
        try:
            reg = json.loads(reg_p.read_text(encoding="utf-8")) or {}
        except Exception:
            return []
    cur_ts = now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp()
    out: list[dict[str, Any]] = []
    for entry in (reg.get("notes") or {}).values():
        if not isinstance(entry, dict):
            continue
        if not _matches_provenance_scope(entry, scope=scope, evaluation_scope=evaluation_scope):
            continue
        ttl_s = max(1, int(entry.get("freshness_ttl_days") or 30)) * 86400
        freshness = "NEEDS_REVALIDATION"
        try:
            dt = datetime.fromisoformat(str(entry.get("verified_at") or "").replace("Z", "+00:00"))
            if (cur_ts - dt.timestamp()) <= ttl_s:
                freshness = "FRESH"
        except Exception:
            freshness = "NEEDS_REVALIDATION"
        ver_st = "VERIFIED" if (entry.get("verification_status") == "VERIFIED" and _verify_research_proof_on_disk(entry)) else "UNVERIFIED"
        eff_st = freshness if ver_st == "VERIFIED" else "UNVERIFIED"
        out.append({**entry, "verification_status": ver_st, "freshness_status": freshness, "effective_status": eff_st})
    out.sort(key=lambda x: (0 if x["effective_status"] == "FRESH" else 1, str(x.get("research_id") or "")))
    return out


_GENERATED_CLI_HINT_LINES = {
    "Truy cập danh mục và kết nối qua tài khoản mã hóa (không lộ mật khẩu):",
    "- Đọc SQL an toàn (SELECT/CTE/DMV, không popup): dùng native tool `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> \"<SQL>\"` (LƯU Ý: `db_read` KHÔNG phải subcommand của `runtime.inventory`)",
    "- Ghi/DDL SQL (cần Owner duyệt): `python3 -m runtime.inventory exec-rw <endpoint_id> \"<SQL>\"`",
    "- Danh mục / kiểm tra / SSH / HTTP: `python3 -m runtime.inventory list|get|test|exec`",
}


def _strip_exact_generated_pointer_lines(sec: str) -> str | None:
    """Remove only exact generated pointer header + boilerplate lines, preserving any Owner/custom lines or suffixes in the section."""
    exact_headers = {
        "# EXPERIENCE LIBRARY (ON-DEMAND)",
        "# ON-DEMAND MEMORY MODULES",
        "# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND)",
        "# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND, NON-AUTHORITATIVE)",
        "# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND, PROVENANCE=teacher_candidate)",
    }
    exact_boilerplate = {
        "Khi gặp tác vụ mới hoặc sự cố phức tạp, có thể chủ động đọc `harness_library/aiops/INDEX.md` để tra cứu kinh nghiệm thực chiến đã kiểm chứng theo nhóm tác vụ.",
        "Khi gặp tác vụ mới hoặc sự cố phức tạp, có thể chủ động đọc `/data/aiops-qwen4/harness_library/aiops/INDEX.md` (và các file `EXPERIENCE.md` liên quan) bằng công cụ `read` trước khi thực thi.",
        "Tham khảo thêm hồ sơ thực chiến ứng viên tại `knowledge_teacher/candidate_experiences/INDEX.md` (chỉ đọc theo nhu cầu, không mặc định là sự thật hệ thống).",
        "Tham khảo thêm hồ sơ thực chiến ứng viên tại `/data/aiops-qwen4/knowledge_teacher/candidate_experiences/INDEX.md` bằng công cụ `read` khi cần đối chiếu sự cố phức tạp.",
        "Các module quy tắc chi tiết nằm trong thư mục `memory/` (`memory/*.md`), chỉ đọc theo nhu cầu.",
        "Các module quy tắc chi tiết nằm trong thư mục `memory/` (`universal_*.md`, `scoped_enterprise_ha_patterns.md`) — chỉ đọc bằng `read` khi tác vụ liên quan.",
    }
    kept: list[str] = []
    for raw_ln in sec.splitlines():
        st = raw_ln.strip()
        if not st:
            continue
        if st in exact_headers or st in exact_boilerplate:
            continue
        kept.append(raw_ln)
    return "\n".join(kept).strip() or None


def _refresh_agents_prompt_and_memory(
    existing_agents: str,
    *,
    sys_prompt_txt: str = "",
    tool_guidance_txt: str = "",
    merged_ltm_txt: str = "",
    generated_inventory_lines: set[str] | None = None,
) -> str:
    """Replace embedded legacy systemprompt/LTM/tool_guidance and exact proven generated lines while preserving all Owner/custom content."""
    if not existing_agents.strip():
        return existing_agents
    sections = existing_agents.split("\n\n---\n\n")
    clean_sys = sys_prompt_txt.replace("{env_summary}", "").strip()
    clean_tg = tool_guidance_txt.strip()
    clean_ltm = merged_ltm_txt.strip()
    gen_inv = {ln.strip() for ln in (generated_inventory_lines or set()) if ln and ln.strip()}

    out_sections: list[str] = []
    for sec in sections:
        s = sec.strip()
        if clean_sys and (
            s.startswith("Bạn là AI AIOps/SRE/DBA nội bộ")
            or s.startswith("Bạn là chuyên gia AI AIOps/SRE/DBA nội bộ")
        ):
            out_sections.append(clean_sys)
        elif clean_ltm and (
            "# Facts đã kiểm chứng của workspace này" in s
            or "## K1/K3 Compact Knowledge Invariants" in s
            or "# K1/K3 Compact Knowledge Invariants" in s
            or COMPACT_LTM_MARKER in s
        ):
            out_sections.append(clean_ltm)
        elif clean_tg and (
            s.startswith("Đọc SQL an toàn dùng native tool")
            or s.startswith("Phân biệt biên thực thi:")
        ):
            out_sections.append(clean_tg)
        elif (
            s.startswith("# EXPERIENCE LIBRARY (ON-DEMAND)")
            or s.startswith("# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND")
            or s.startswith("# ON-DEMAND MEMORY MODULES")
        ):
            remainder = _strip_exact_generated_pointer_lines(sec)
            if remainder:
                out_sections.append(remainder)
        elif s.startswith("# CONFIGURED INVENTORY\n") or s == "# CONFIGURED INVENTORY":
            preserved_lines: list[str] = []
            for raw_ln in sec.splitlines()[1:]:
                st = raw_ln.strip()
                if not st:
                    continue
                if st in _GENERATED_CLI_HINT_LINES or st in gen_inv:
                    continue
                preserved_lines.append(raw_ln)
            compact_block = (
                "# CONFIGURED INVENTORY (ON-DEMAND)\n"
                "Danh mục hệ thống nội bộ được tra cứu theo nhu cầu (on-demand):\n"
                "- Liệt kê / chi tiết endpoint: `python3 -m runtime.inventory list|get|test|exec`\n"
                "- Đọc SQL an toàn (SELECT/CTE/DMV, không popup): `db_read(endpoint_id, sql)` hoặc `python3 -m runtime.inventory exec-ro <endpoint_id> \"<SQL>\"`\n"
                "- Ghi/DDL SQL (cần Owner duyệt): `python3 -m runtime.inventory exec-rw <endpoint_id> \"<SQL>\"`"
            )
            if preserved_lines:
                compact_block += "\n" + "\n".join(preserved_lines)
            out_sections.append(compact_block)
        else:
            out_sections.append(sec)
    return "\n\n---\n\n".join(out_sections)


def _extract_snapshot_fact_entries(obs_text: str) -> set[str]:
    """Extract exact normalized historical observation entries from snapshot observations, excluding Owner notes."""
    entries: set[str] = set()
    in_facts = False
    for raw in obs_text.splitlines():
        s = re.sub(r"\s+", " ", raw).strip()
        if not s:
            continue
        if s.startswith("# Facts đã kiểm chứng"):
            in_facts = True
            continue
        if s.startswith("## ") or (s.startswith("# ") and not s.startswith("# Facts đã kiểm chứng")):
            in_facts = False
            continue
        if not in_facts:
            continue
        if "(Ghi nhớ" in s or "người dùng yêu cầu" in s:
            continue
        entries.add(s)
    return entries


def _offload_historical_snapshot_ltm(ltm_text: str, *, obs_text: str = "") -> tuple[str, list[str]]:
    """Separate exact-unit historical snapshot observations from always-on LTM while preserving all Owner and new facts."""
    snapshot_entries = _extract_snapshot_fact_entries(obs_text) if obs_text else set()
    lines = ltm_text.splitlines()
    kept: list[str] = []
    offloaded: list[str] = []
    in_hist = False
    in_old_v1_compact = False
    for ln in lines:
        s = ln.strip()
        norm_s = re.sub(r"\s+", " ", ln).strip()
        if s.startswith("# Facts đã kiểm chứng"):
            in_hist = True
            in_old_v1_compact = False
            offloaded.append(ln)
            continue
        if s == "## K1/K3 Compact Knowledge Invariants":
            in_hist = False
            in_old_v1_compact = True
            kept.append(ln)
            continue
        if s.startswith("# ") or s == COMPACT_LTM_MARKER:
            in_hist = False
            in_old_v1_compact = False
        if in_old_v1_compact:
            if (
                "HISTORICAL_NON_CURRENT_STATE" in s
                or "Đọc SQL an toàn dùng native tool" in s
                or "Tài liệu chi tiết nằm ở `memory/universal_*.md`" in s
                or "Tài liệu chi tiết nằm ở memory/universal_*.md" in s
            ):
                continue
            in_old_v1_compact = False
        if in_hist:
            if not s:
                continue
            is_owner_note = "(Ghi nhớ" in norm_s or "người dùng yêu cầu" in norm_s
            if (not is_owner_note) and (norm_s in snapshot_entries):
                offloaded.append(ln)
            else:
                kept.append(ln)
            continue
        kept.append(ln)
    return "\n".join(kept).strip() + ("\n" if kept else ""), offloaded


def plan_managed_agents_and_shards(
    existing_agents: str,
    data_dir: Path,
    *,
    auto_learning_store: Any | None = None,
    inline_limit: int | None = None,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Purely compute the updated AGENTS.md text and shard writes/deletes without mutating disk."""
    if inline_limit is None:
        inline_limit = int(os.environ.get("AIOPS_AGENTS_INLINE_EXP_LIMIT", "10"))
    eff_scope = str(scope or "operational").strip().lower()
    is_eval_req = eff_scope in ("evaluation", "evaluation/test", "test")
    eff_eval_scope = validate_evaluation_scope(evaluation_scope) if is_eval_req else None
    allow_shard_ops = eff_scope in ("operational", "operational_verified") or (is_eval_req and bool(eff_eval_scope))
    verified_entries, _ = _collect_verified_experience_catalog(
        data_dir,
        auto_learning_store=auto_learning_store,
        scope=eff_scope,
        evaluation_scope=eff_eval_scope,
    )
    inline_entries = verified_entries if len(verified_entries) <= inline_limit else verified_entries[-inline_limit:]
    shards_base = (
        (data_dir / "harness_library" / "aiops" / "eval_harnesses" / eff_eval_scope / "catalog_shards")
        if eff_eval_scope
        else (data_dir / "harness_library" / "aiops" / "catalog_shards")
    )
    extra_shards: dict[str, str] = {}

    def _compact_routing_summary(entry: dict[str, Any]) -> str:
        t = str(entry.get("title") or "").strip()
        if len(t) >= 8 and t.lower() != str(entry.get("id") or "").strip().lower():
            return t
        return str(entry.get("cue") or "").strip()

    exp_lines = [
        f"  - `{e['id']}` [{e['category']}] (`{e['path']}`, sha256={e['sha256'][:12]}): {_compact_routing_summary(e)}"
        + (f" | Áp dụng: {e['applicability']}" if e.get("applicability") else "")
        for e in inline_entries
    ]
    reg_scripts = discover_validated_scripts(data_dir, scope=eff_scope, evaluation_scope=eff_eval_scope)
    all_reg_scripts = discover_validated_scripts(data_dir, scope="all")
    all_reg_names = {s.get("name") for s in all_reg_scripts}
    scratch_lines: list[str] = []
    for s in reg_scripts[:12]:
        compat = ", ".join(s.get("compatibility") or [])
        scratch_lines.append(
            f"  - `{s['path']}` [v{s.get('version')} | {s['effective_status']} | sha256={str(s.get('sha256') or '')[:12]} | compat={compat} | auto_exec=False]: {s.get('cue')}"
        )
    has_scripts_shard = len(reg_scripts) > 12 and allow_shard_ops
    if has_scripts_shard:
        sc_lines = ["# Validated Scripts Full Catalog", ""] + [
            f"- `{s['path']}` [v{s.get('version')} | {s['effective_status']} | sha256={str(s.get('sha256') or '')[:12]} | auto_exec=False]: {s.get('cue')}"
            for s in reg_scripts
        ]
        extra_shards["scripts.md"] = "\n".join(sc_lines) + "\n"
    scratch_dir = (
        (data_dir / "workspace" / "eval_scopes" / eff_eval_scope / "scratch")
        if eff_eval_scope
        else ((data_dir / "workspace" / "portal_live" / "scratch") if eff_scope in ("operational", "operational_verified") else None)
    )
    has_unv_shard = False
    if scratch_dir is not None and scratch_dir.is_dir():
        unv_lines = ["# Unverified Scratch Scripts (Inspect & Test Before Reuse)", ""]
        for sp in sorted(scratch_dir.glob("*.py"), key=lambda p: p.name):
            if sp.name in all_reg_names:
                continue
            try:
                first_doc = ""
                for ln in sp.read_text(encoding="utf-8", errors="replace").splitlines()[:8]:
                    s_ln = ln.strip().strip('"\'# ')
                    if s_ln and not s_ln.startswith("!/") and not s_ln.startswith("import "):
                        first_doc = s_ln[:140]
                        break
                unv_lines.append(f"- `scratch/{sp.name}` [UNVERIFIED - inspect & test before reuse]" + (f": {first_doc}" if first_doc else ""))
            except Exception:
                continue
        if len(unv_lines) > 2 and allow_shard_ops:
            extra_shards["scratch_unverified.md"] = "\n".join(unv_lines) + "\n"
            has_unv_shard = True
    research_notes = discover_research_notes(data_dir, scope=eff_scope, evaluation_scope=eff_eval_scope)
    research_lines = [
        f"  - `{r['research_id']}` [v{r.get('version')} | {r.get('verification_status', 'UNVERIFIED')} | {r['freshness_status']} | `{r['artifact_path']}`]: {r['cue']}"
        + (" [UNVERIFIED - revalidate before relying]" if r.get("verification_status") != "VERIFIED" else "")
        for r in research_notes[:12]
    ]
    has_research_shard = len(research_notes) > 12 and allow_shard_ops
    if has_research_shard:
        rs_lines = ["# Research Notes Full Catalog", ""] + [
            f"- `{r['research_id']}` [v{r.get('version')} | {r.get('verification_status', 'UNVERIFIED')} | {r['freshness_status']} | `{r['artifact_path']}`]: {r['cue']}"
            for r in research_notes
        ]
        extra_shards["research.md"] = "\n".join(rs_lines) + "\n"
    shard_meta: list[dict[str, Any]] = []
    shard_plan: dict[str, Any] = {
        "shards_dir": None,
        "writes": {},
        "deletes": [],
        "manifest_path": None,
        "manifest_content": None,
        "extra_resolved_paths": {},
        "tracked_names": [],
        "expected_hashes": {},
    }
    if allow_shard_ops:
        shard_meta, shard_plan = _plan_catalog_shards(
            data_dir,
            verified_entries,
            shards_dir=shards_base,
            extra_shards=extra_shards,
        )
    resolved_extra = shard_plan.get("extra_resolved_paths") or {}
    if has_scripts_shard:
        sc_shard = resolved_extra.get("scripts.md", shards_base / "scripts.md")
        scratch_lines.append(f"  - Full Script Catalog Shard ({len(reg_scripts)} scripts): `{sc_shard.as_posix()}`")
    if has_unv_shard:
        unv_shard = resolved_extra.get("scratch_unverified.md", shards_base / "scratch_unverified.md")
        scratch_lines.append(f"  - Unverified Scratch Inventory: `{unv_shard.as_posix()}` [UNVERIFIED - inspect & test before reuse]")
    if has_research_shard:
        rs_shard = resolved_extra.get("research.md", shards_base / "research.md")
        research_lines.append(f"  - Full Research Catalog Shard ({len(research_notes)} notes): `{rs_shard.as_posix()}`")
    shard_lines = [
        f"  - Shard `{s['category']}` ({s['count']} mục): `{s['path']}`"
        for s in shard_meta
    ]
    lib_index_path = (
        (data_dir / "harness_library" / "aiops" / "eval_harnesses" / eff_eval_scope / "INDEX.md")
        if eff_eval_scope
        else (data_dir / "harness_library" / "aiops" / "INDEX.md")
    )
    pointers = [
        MANAGED_AGENTS_BEGIN,
        "## KNOWLEDGE SOURCES & ADMITTED EXPERIENCES (ON-DEMAND)",
        "- **Tra cứu kinh nghiệm:** Khi gặp sự cố phức tạp, lệnh hệ thống hoặc SQL đa bước, rà danh mục dưới đây / `INDEX.md` / Catalog Shards và gọi `read` đọc `EXPERIENCE.md` liên quan trước khi thực thi.",
        "- **Phạm vi tác vụ & Read-only:** Phân biệt bài toán tự đủ dữ liệu (tabletop/kiến trúc) với điều tra hệ thống thật — chỉ gọi tool khi thiếu bằng chứng live hoặc được yêu cầu kiểm tra hệ thống thật; KHÔNG tự dựng staging cục bộ, khởi chạy tiến trình nền, hoặc gửi HTTP `POST`/`PUT`/`DELETE`/`PATCH` ngoài phạm vi yêu cầu.",
        "- **Ngôn ngữ trả lời:** Trả lời tiếng Việt súc tích, đúng thuật ngữ kỹ thuật/lệnh/trích dẫn gốc; tránh pha trộn ngôn ngữ không cần thiết trong văn xuôi.",
        f"- **Local Library (`{lib_index_path.as_posix()}`):** {len(verified_entries)} bài học `ADMITTED` (hiển thị {len(inline_entries)}/{len(verified_entries)}):",
        *exp_lines,
        *(["- **Catalog Shards:**", *shard_lines] if shard_lines else []),
        *(["- **Scripts (đọc & kiểm tra trước khi chạy):**", *scratch_lines] if scratch_lines else []),
        *(["- **Research Notes (kiểm tra freshness_status):**", *research_lines] if research_lines else []),
        "- **Skills (`.opencode/skills/`):** Nạp danh sách tự động; gọi `skill` tool khi tác vụ cần.",
        "- **Memory (`memory/`):** Quy tắc chi tiết (`universal_*.md`, `scoped_enterprise_ha_patterns.md`) — chỉ đọc khi cần.",
        f"- **Teacher Experiences (`{(data_dir / 'knowledge_teacher' / 'candidate_experiences' / 'INDEX.md').as_posix()}`):** Hồ sơ tham khảo (`provenance=teacher_candidate`).",
        MANAGED_AGENTS_END,
    ]
    block = "\n".join(pointers)

    pattern = re.compile(
        re.escape(MANAGED_AGENTS_BEGIN) + r".*?" + re.escape(MANAGED_AGENTS_END),
        flags=re.DOTALL,
    )
    if pattern.search(existing_agents):
        updated = pattern.sub(lambda _: block, existing_agents)
        return updated.rstrip() + "\n", shard_plan
    base = existing_agents.rstrip()
    merged = (base + "\n\n" + block + "\n") if base else (block + "\n")
    return merged, shard_plan


def merge_managed_agents_md(
    existing_agents: str,
    data_dir: Path,
    *,
    auto_learning_store: Any | None = None,
    inline_limit: int | None = None,
    scope: str = "operational",
    evaluation_scope: str | None = None,
    write_shards: bool = True,
) -> str:
    merged, shard_plan = plan_managed_agents_and_shards(
        existing_agents,
        data_dir,
        auto_learning_store=auto_learning_store,
        inline_limit=inline_limit,
        scope=scope,
        evaluation_scope=evaluation_scope,
    )
    if write_shards:
        _apply_shard_plan(shard_plan)
    return merged


def refresh_portal_agents_pointers(
    data_dir: Path,
    workspace_dir: Path | None = None,
    *,
    auto_learning_store: Any | None = None,
    inline_limit: int | None = None,
    scope: str = "operational",
    evaluation_scope: str | None = None,
) -> dict[str, Any]:
    """Atomically refresh the managed K3_KNOWLEDGE_POINTERS block in portal_live/AGENTS.md with observable status & retry."""
    ws = workspace_dir if workspace_dir is not None else (data_dir / "workspace" / "portal_live")
    agents_path = ws / "AGENTS.md"
    if not agents_path.is_file():
        return {"ok": False, "updated": False, "entry_count": 0, "agents_sha256": None, "error": f"AGENTS.md missing: {agents_path}"}
    last_err: str | None = None
    for attempt in range(2):
        try:
            existing = agents_path.read_text(encoding="utf-8", errors="replace")
            verified_entries, skipped = _collect_verified_experience_catalog(
                data_dir,
                auto_learning_store=auto_learning_store,
                scope=scope,
                evaluation_scope=evaluation_scope,
            )
            updated = merge_managed_agents_md(
                existing,
                data_dir,
                auto_learning_store=auto_learning_store,
                inline_limit=inline_limit,
                scope=scope,
                evaluation_scope=evaluation_scope,
            )
            changed = updated != existing
            if changed:
                tmp = agents_path.with_name(f".AGENTS.md.tmp.{os.getpid()}_{attempt}")
                tmp.write_text(updated, encoding="utf-8")
                tmp.replace(agents_path)
            return {
                "ok": True,
                "updated": changed,
                "entry_count": len(verified_entries),
                "skipped_unverified": skipped,
                "agents_sha256": _sha256_text(updated),
                "error": None,
            }
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
    return {"ok": False, "updated": False, "entry_count": 0, "agents_sha256": None, "error": last_err}


def ensure_portal_opencode_config(workspace_dir: Path, *, oc_url: str | None = None) -> dict[str, Any]:
    """Ensure portal_live/opencode.json and live opencode serve enable experimental.continue_loop_on_deny, verified via GET /config."""
    import urllib.parse
    import urllib.request

    cfg_path = workspace_dir / "opencode.json"
    if not cfg_path.is_file():
        return {
            "ok": False,
            "persisted": False,
            "live_applied": False,
            "updated": False,
            "live_patch_error": None,
            "error": f"Missing opencode.json: {cfg_path}",
        }
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        exp = cfg.setdefault("experimental", {})
        updated = False
        if exp.get("continue_loop_on_deny") is not True:
            exp["continue_loop_on_deny"] = True
            tmp = cfg_path.with_name(f".opencode.json.tmp.{os.getpid()}")
            tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            tmp.replace(cfg_path)
            updated = True
        persisted = (
            json.loads(cfg_path.read_text(encoding="utf-8"))
            .get("experimental", {})
            .get("continue_loop_on_deny")
            is True
        )

        live_applied = False
        live_patch_error: str | None = None
        base_url = (oc_url or os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096")).rstrip("/")
        qdir = urllib.parse.quote(str(workspace_dir), safe="")
        try:
            req = urllib.request.Request(
                f"{base_url}/config?directory={qdir}",
                data=json.dumps({"experimental": {"continue_loop_on_deny": True}}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="PATCH",
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                if r.status != 200:
                    live_patch_error = f"PATCH /config returned HTTP {r.status}"
            with urllib.request.urlopen(f"{base_url}/config?directory={qdir}", timeout=3) as rg:
                if rg.status == 200:
                    live_cfg = json.loads(rg.read().decode("utf-8", errors="replace"))
                    live_applied = bool((live_cfg.get("experimental") or {}).get("continue_loop_on_deny") is True)
                    if not live_applied and not live_patch_error:
                        live_patch_error = "GET /config verification showed continue_loop_on_deny != True"
                else:
                    live_patch_error = f"GET /config returned HTTP {rg.status}"
        except Exception as exc:
            live_patch_error = f"{type(exc).__name__}: {exc}"

        return {
            "ok": bool(persisted and (live_applied or live_patch_error is None)),
            "persisted": persisted,
            "live_applied": live_applied,
            "updated": updated,
            "persisted_config_path": str(cfg_path),
            "live_patch_error": live_patch_error,
            "error": live_patch_error,
        }
    except Exception as exc:
        return {
            "ok": False,
            "persisted": False,
            "live_applied": False,
            "updated": False,
            "live_patch_error": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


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
    generated_inventory_lines: set[str] | None = None,
) -> dict[str, Any]:
    """Selectively materialize 22 Native Skills, 2-way reconciled Memory, AGENTS pointers, and 34 Teacher Experiences."""
    k1_root = repo_root / "knowledge" / "k1_isolated" / "arms"
    src_skills = k1_root / "arm1_skills_only" / ".opencode" / "skills"
    src_refs = k1_root / "arm1_skills_only" / "references"
    src_scripts = k1_root / "arm1_skills_only" / "scripts"
    src_mem_dir = k1_root / "arm2_memory_only" / "memory"
    src_exp_dir = k1_root / "arm3_experience_only" / "candidate_experiences"
    src_shared_dir = repo_root / "knowledge" / "k1_isolated" / "shared"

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

    offloaded_hist: list[str] = []
    obs_src = src_mem_dir / "workspace_observations_20261226.md"
    if obs_src.is_file():
        obs_txt = obs_src.read_text(encoding="utf-8", errors="replace")
        active_ltm_txt, off_a = _offload_historical_snapshot_ltm(active_ltm_txt, obs_text=obs_txt)
        live_ltm_txt, off_l = _offload_historical_snapshot_ltm(live_ltm_txt, obs_text=obs_txt)
        for ol in off_a + off_l:
            if ol not in offloaded_hist:
                offloaded_hist.append(ol)

    rec = reconcile_two_memories(active_ltm_txt, live_ltm_txt, compact_add)
    merged_ltm = rec["merged_text"]

    sys_prompt_txt = (
        (src_shared_dir / "systemprompt.md").read_text(encoding="utf-8", errors="replace")
        if (src_shared_dir / "systemprompt.md").is_file()
        else ""
    )
    tool_guidance_txt = (
        (src_shared_dir / "tool_descriptions" / "tool_guidance.md").read_text(encoding="utf-8", errors="replace")
        if (src_shared_dir / "tool_descriptions" / "tool_guidance.md").is_file()
        else ""
    )
    if generated_inventory_lines is None and (target_data_dir / "inventory.db").is_file():
        try:
            from .inventory import InventoryStore
            inv_sum = InventoryStore(target_data_dir / "inventory.db").prompt_metadata_summary()
            generated_inventory_lines = {ln.strip() for ln in inv_sum.splitlines() if ln.strip()}
        except Exception:
            generated_inventory_lines = None

    existing_agents = live_agents_path.read_text(encoding="utf-8", errors="replace") if (live_agents_path and live_agents_path.is_file()) else ""
    if existing_agents:
        existing_agents = _refresh_agents_prompt_and_memory(
            existing_agents,
            sys_prompt_txt=sys_prompt_txt,
            tool_guidance_txt=tool_guidance_txt,
            merged_ltm_txt=merged_ltm,
            generated_inventory_lines=generated_inventory_lines,
        )
    merged_agents: str | None = None
    shard_plan: dict[str, Any] | None = None
    if target_workspace:
        merged_agents, shard_plan = plan_managed_agents_and_shards(existing_agents, target_data_dir)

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
        "shard_plan": {
            "writes": [p.as_posix() for p in (shard_plan or {}).get("writes", {})],
            "deletes": [p.as_posix() for p in (shard_plan or {}).get("deletes", [])],
        },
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

    def _stage_delete(dst: Path) -> None:
        if dst.is_file():
            rel_bak = f"files/{len(overwritten_backups)}_{dst.name}"
            bak_path = backup_dir / rel_bak
            bak_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak_path)
            overwritten_backups.append({"original_path": str(dst), "backup_rel": rel_bak})
            dst.unlink()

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
            mod_bytes = (src_mem_dir / mod).read_bytes()
            if mod == "workspace_observations_20261226.md":
                base_obs = mod_bytes.decode("utf-8", errors="replace").rstrip()
                existing_archived: list[str] = []
                for existing_obs_path in (
                    dst_mem / mod,
                    (target_workspace / "memory" / mod) if target_workspace is not None else None,
                ):
                    if existing_obs_path is not None and existing_obs_path.is_file():
                        for eln in existing_obs_path.read_text(encoding="utf-8", errors="replace").splitlines():
                            es = eln.strip()
                            if es and es != "## Archived Workspace Snapshot Facts (Migrated from LTM)" and es not in base_obs and eln not in existing_archived:
                                existing_archived.append(eln)
                for ln in offloaded_hist:
                    ls = ln.strip()
                    if ls and ls not in base_obs and ln not in existing_archived:
                        existing_archived.append(ln)
                if existing_archived:
                    mod_bytes = (
                        base_obs
                        + "\n\n## Archived Workspace Snapshot Facts (Migrated from LTM)\n"
                        + "\n".join(existing_archived)
                        + "\n"
                    ).encode("utf-8")
            _stage_write(dst_mem / mod, mod_bytes)
        if src_exp_dir.is_dir():
            _copy_tree_tracked(src_exp_dir, dst_teacher_exp)
        if (src_shared_dir / "systemprompt.md").is_file():
            _stage_write(harness_active / "systemprompt.md", (src_shared_dir / "systemprompt.md").read_bytes())
        if (src_shared_dir / "tool_descriptions" / "tool_guidance.md").is_file():
            _stage_write(
                harness_active / "tool_descriptions" / "tool_guidance.md",
                (src_shared_dir / "tool_descriptions" / "tool_guidance.md").read_bytes(),
            )

        if target_workspace is not None:
            ws_oc_skills = target_workspace / ".opencode" / "skills"
            _copy_tree_tracked(dst_skills, ws_oc_skills, check_skill_conflict=True)
            _stage_write(target_workspace / "LongTermMEMORY.md", merged_ltm.encode("utf-8"))
            if merged_agents is not None:
                _stage_write(target_workspace / "AGENTS.md", merged_agents.encode("utf-8"))
            if shard_plan is not None:
                _verify_shard_plan_preconditions(shard_plan)
                for sp, s_content in (shard_plan.get("writes") or {}).items():
                    _stage_write(sp, s_content.encode("utf-8"))
                m_path = shard_plan.get("manifest_path")
                m_content = shard_plan.get("manifest_content")
                if m_path is not None and m_content is not None and (
                    shard_plan.get("writes") or shard_plan.get("deletes") or m_path.exists()
                ):
                    _stage_write(m_path, m_content.encode("utf-8"))
                for del_sp in shard_plan.get("deletes") or []:
                    _stage_delete(del_sp)
            if (src_shared_dir / "build.prompt.md").is_file() and (target_workspace / "opencode.json").is_file():
                oc_path = target_workspace / "opencode.json"
                try:
                    oc_cfg = json.loads(oc_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    raise ValueError(f"INVALID_OPENCODE_CONFIG: {type(exc).__name__}: {exc}") from exc
                if not isinstance(oc_cfg, dict):
                    raise ValueError("INVALID_OPENCODE_CONFIG: opencode.json root is not a JSON object")
                oc_cfg.setdefault("agent", {}).setdefault("build", {})["prompt"] = (
                    src_shared_dir / "build.prompt.md"
                ).read_text(encoding="utf-8")
                _stage_write(oc_path, (json.dumps(oc_cfg, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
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


_STATUS_PRIORITY = {"ERROR": 4, "MISMATCH": 3, "MISSING": 2, "UNKNOWN": 1, "MATCH": 0}


def _worst_status(statuses: list[str]) -> str:
    if not statuses:
        return "UNKNOWN"
    return max(statuses, key=lambda s: _STATUS_PRIORITY.get(s, 1))


def _verify_upstream_harness2(repo_root: Path) -> dict[str, Any]:
    manifest_path = repo_root / "runtime" / "harness2_upstream_manifest.json"
    harness2_dir = repo_root / "harness2"
    if not harness2_dir.is_dir():
        return {
            "status": "MISSING",
            "source_path": str(harness2_dir),
            "manifest_source": str(manifest_path) if manifest_path.is_file() else None,
            "expected_count": 0,
            "actual_count": 0,
            "verified_count": 0,
            "missing_files": ["harness2/"],
            "mismatched_files": [],
            "error": None,
            "unknown_reason": None,
        }
    if not manifest_path.is_file():
        actual_files = sorted(str(p.relative_to(repo_root)).replace("\\", "/") for p in harness2_dir.rglob("*") if p.is_file())
        return {
            "status": "UNKNOWN",
            "source_path": str(harness2_dir),
            "manifest_source": None,
            "expected_count": 0,
            "actual_count": len(actual_files),
            "verified_count": 0,
            "missing_files": [],
            "mismatched_files": [],
            "error": None,
            "unknown_reason": "missing_upstream_manifest",
        }
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_map: dict[str, str] = manifest.get("files") or {}
    except Exception as exc:
        return {
            "status": "ERROR",
            "source_path": str(harness2_dir),
            "manifest_source": str(manifest_path),
            "expected_count": 0,
            "actual_count": 0,
            "verified_count": 0,
            "missing_files": [],
            "mismatched_files": [],
            "error": f"manifest_read_error: {type(exc).__name__}: {exc}",
            "unknown_reason": None,
        }

    missing_files: list[str] = []
    mismatched_files: list[dict[str, str]] = []
    verified_count = 0
    actual_count = 0
    for rel_path in sorted(expected_map):
        expected_sha = expected_map[rel_path]
        fp = repo_root / rel_path
        if not fp.is_file():
            missing_files.append(rel_path)
            continue
        actual_count += 1
        raw_bytes = fp.read_bytes()
        actual_sha = hashlib.sha256(raw_bytes).hexdigest()
        lf_match = (os.name == "nt") and (hashlib.sha256(raw_bytes.replace(b"\r\n", b"\n")).hexdigest() == expected_sha)
        if actual_sha != expected_sha and not lf_match:
            mismatched_files.append(
                {
                    "path": rel_path,
                    "expected_sha256": expected_sha,
                    "actual_sha256": actual_sha,
                }
            )
        else:
            verified_count += 1

    if mismatched_files:
        status = "MISMATCH"
    elif missing_files:
        status = "MISSING"
    elif expected_map and verified_count == len(expected_map):
        status = "MATCH"
    else:
        status = "UNKNOWN"

    return {
        "status": status,
        "source_path": str(harness2_dir),
        "manifest_source": "harness2_upstream_manifest.json",
        "expected_count": len(expected_map),
        "actual_count": actual_count,
        "verified_count": verified_count,
        "missing_files": missing_files,
        "mismatched_files": mismatched_files,
        "error": None,
        "unknown_reason": "empty_manifest" if not expected_map else None,
    }


def _verify_skills_sync(
    data_dir: Path,
    workspace_dir: Path | None,
    *,
    runtime_discovered_skills: int | None = None,
    runtime_skills_accessible: bool | None = None,
) -> dict[str, Any]:
    src_dir = data_dir / "harness_active" / "skills"
    ws = workspace_dir if workspace_dir is not None else (data_dir / "workspace" / "portal_live")
    dst_dir = ws / ".opencode" / "skills"

    if not src_dir.is_dir():
        return {
            "status": "MISSING",
            "source_dir": str(src_dir),
            "target_dir": str(dst_dir),
            "expected_count": 0,
            "actual_count": 0,
            "verified_count": 0,
            "runtime_discovered_count": runtime_discovered_skills,
            "runtime_accessible": runtime_skills_accessible,
            "missing_files": [str(src_dir)],
            "mismatched_files": [],
            "extra_target_files": [],
            "files": [],
            "error": None,
            "unknown_reason": None,
        }

    src_map = {p.parent.name: p for p in sorted(src_dir.glob("*/SKILL.md"))}
    dst_map = {p.parent.name: p for p in sorted(dst_dir.glob("*/SKILL.md"))} if dst_dir.is_dir() else {}

    missing_files: list[str] = []
    mismatched_files: list[dict[str, str]] = []
    files: list[dict[str, Any]] = []
    verified_count = 0

    for name in sorted(src_map):
        rel_path = f"{name}/SKILL.md"
        src_sha = _sha256_file(src_map[name])
        if name not in dst_map:
            missing_files.append(rel_path)
            files.append(
                {
                    "name": name,
                    "path": rel_path,
                    "source_sha256": src_sha,
                    "target_sha256": None,
                    "status": "MISSING",
                }
            )
            continue
        dst_sha = _sha256_file(dst_map[name])
        if src_sha != dst_sha:
            mismatched_files.append(
                {
                    "name": name,
                    "path": rel_path,
                    "source_sha256": src_sha,
                    "target_sha256": dst_sha,
                }
            )
            files.append(
                {
                    "name": name,
                    "path": rel_path,
                    "source_sha256": src_sha,
                    "target_sha256": dst_sha,
                    "status": "MISMATCH",
                }
            )
        else:
            verified_count += 1
            files.append(
                {
                    "name": name,
                    "path": rel_path,
                    "source_sha256": src_sha,
                    "target_sha256": dst_sha,
                    "status": "MATCH",
                }
            )

    extra_target_files = [f"{name}/SKILL.md" for name in sorted(dst_map) if name not in src_map]
    if not dst_dir.is_dir() or missing_files:
        status = "MISMATCH" if mismatched_files else "MISSING"
    elif mismatched_files:
        status = "MISMATCH"
    elif src_map and verified_count == len(src_map):
        status = "MATCH"
    else:
        status = "UNKNOWN"

    return {
        "status": status,
        "source_dir": str(src_dir),
        "target_dir": str(dst_dir),
        "expected_count": len(src_map),
        "actual_count": len(dst_map),
        "verified_count": verified_count,
        "runtime_discovered_count": runtime_discovered_skills,
        "runtime_accessible": runtime_skills_accessible,
        "missing_files": missing_files,
        "mismatched_files": mismatched_files,
        "extra_target_files": extra_target_files,
        "files": files,
        "error": None,
        "unknown_reason": "empty_skills_source" if not src_map else None,
    }


def _verify_memory_sync(data_dir: Path, workspace_dir: Path | None) -> dict[str, Any]:
    src_ltm = data_dir / "harness_active" / "LongTermMEMORY.md"
    ws = workspace_dir if workspace_dir is not None else (data_dir / "workspace" / "portal_live")
    dst_ltm = ws / "LongTermMEMORY.md"

    missing_files: list[str] = []
    mismatched_files: list[dict[str, str | None]] = []

    src_sha = _sha256_file(src_ltm) if src_ltm.is_file() else None
    dst_sha = _sha256_file(dst_ltm) if dst_ltm.is_file() else None
    src_bytes = src_ltm.stat().st_size if src_ltm.is_file() else None
    dst_bytes = dst_ltm.stat().st_size if dst_ltm.is_file() else None

    if src_sha is None:
        missing_files.append("harness_active/LongTermMEMORY.md")
    if dst_sha is None:
        missing_files.append("portal_live/LongTermMEMORY.md")
    if src_sha and dst_sha and src_sha != dst_sha:
        mismatched_files.append(
            {
                "path": "LongTermMEMORY.md",
                "source_sha256": src_sha,
                "target_sha256": dst_sha,
            }
        )

    src_mod_dir = data_dir / "harness_active" / "memory"
    dst_mod_dir = ws / "memory"
    src_mods = {p.name: p for p in sorted(src_mod_dir.glob("*.md"))} if src_mod_dir.is_dir() else {}
    dst_mods = {p.name: p for p in sorted(dst_mod_dir.glob("*.md"))} if dst_mod_dir.is_dir() else {}
    mod_missing: list[str] = []
    mod_mismatched: list[dict[str, str]] = []
    mod_verified = 0
    for name, sp in src_mods.items():
        s_sha = _sha256_file(sp)
        if name not in dst_mods:
            mod_missing.append(f"memory/{name}")
            continue
        d_sha = _sha256_file(dst_mods[name])
        if s_sha != d_sha:
            mod_mismatched.append({"path": f"memory/{name}", "source_sha256": s_sha, "target_sha256": d_sha})
        else:
            mod_verified += 1

    if mod_mismatched:
        mod_status = "MISMATCH"
    elif mod_missing:
        mod_status = "MISSING"
    elif src_mods and mod_verified == len(src_mods):
        mod_status = "MATCH"
    elif not src_mods and not dst_mods:
        mod_status = "MATCH"
    else:
        mod_status = "UNKNOWN"

    ltm_status = "MISMATCH" if mismatched_files else ("MISSING" if missing_files else "MATCH")
    status = _worst_status([ltm_status, mod_status])

    return {
        "status": status,
        "source_path": str(src_ltm),
        "target_path": str(dst_ltm),
        "source_sha256": src_sha,
        "target_sha256": dst_sha,
        "source_bytes": src_bytes,
        "target_bytes": dst_bytes,
        "runtime_accessible": bool(dst_ltm.is_file()),
        "missing_files": missing_files,
        "mismatched_files": mismatched_files,
        "on_demand_modules": {
            "status": mod_status,
            "source_count": len(src_mods),
            "target_count": len(dst_mods),
            "verified_count": mod_verified,
            "missing_files": mod_missing,
            "mismatched_files": mod_mismatched,
        },
        "error": None,
        "unknown_reason": None,
    }


def _verify_experience_library(
    data_dir: Path,
    workspace_dir: Path | None,
    *,
    auto_learning_store: Any | None = None,
) -> dict[str, Any]:
    ws = workspace_dir if workspace_dir is not None else (data_dir / "workspace" / "portal_live")
    lock = getattr(auto_learning_store, "_lock", None) if auto_learning_store is not None else None
    ctx = lock if lock is not None else contextlib.nullcontext()

    with ctx:
        lib_root = getattr(auto_learning_store, "library_root", None) if auto_learning_store is not None else None
        lib_root = Path(lib_root) if lib_root is not None else (data_dir / "harness_library" / "aiops")
        idx_path = lib_root / "INDEX.md"
        harnesses_dir = lib_root / "harnesses"

        if not lib_root.is_dir() or not idx_path.is_file():
            return {
                "status": "MISSING",
                "library_root": str(lib_root),
                "index_path": str(idx_path),
                "index_sha256": None,
                "index_entry_count": 0,
                "artifact_count": 0,
                "admitted_count": 0,
                "verified_count": 0,
                "missing_files": [str(idx_path)],
                "mismatched_files": [],
                "index_inconsistencies": [],
                "portal_live_accessible": False,
                "agents_pointer_present": None,
                "entries": [],
                "error": None,
                "unknown_reason": None,
            }

        idx_txt = idx_path.read_text(encoding="utf-8", errors="replace")
        idx_sha = _sha256_text(idx_txt)
        heading_ids = re.findall(r"##\s+`harnesses/([^/`]+)/?`", idx_txt)
        bullet_ids = re.findall(r"-\s+`([^`]+)`\s*:", idx_txt)
        index_ids = sorted(set(heading_ids) | set(bullet_ids))

        disk_artifacts: dict[str, Path] = {}
        if harnesses_dir.is_dir():
            for exp_file in sorted(harnesses_dir.glob("*/EXPERIENCE.md")):
                disk_artifacts[exp_file.parent.name] = exp_file

        missing_files: list[str] = []
        mismatched_files: list[dict[str, Any]] = []
        index_inconsistencies: list[str] = []
        entries: list[dict[str, Any]] = []
        verified_count = 0

        admitted_ids: set[str] = set()
        stale_or_rejected_ids: set[str] = set()
        archived_by_provenance_ids: set[str] = set()
        admitted_count = 0
        candidates_map: dict[str, Any] = {}
        if auto_learning_store is not None and hasattr(auto_learning_store, "_load"):
            try:
                state = auto_learning_store._load()
                candidates_map = state.get("candidates") or {}
            except Exception as exc:
                index_inconsistencies.append(f"store_read_error:{type(exc).__name__}")

        for cid_key, c in candidates_map.items():
            adm_status = str(c.get("admission_status") or c.get("status") or "").upper()
            lc_state = str(c.get("lifecycle_state") or "").upper()
            is_stale = bool(c.get("stale_flag")) or lc_state == "STALE"
            is_rejected = adm_status == "REJECTED" or lc_state == "REJECTED"
            cand_eid = c.get("admitted_exp_id") or c.get("candidate_id") or c.get("id") or cid_key
            if is_stale or is_rejected:
                if cand_eid:
                    stale_or_rejected_ids.add(cand_eid)
                continue
            if adm_status == "ADMITTED" or lc_state == "ADMITTED":
                admitted_count += 1
                is_op_prov = _is_operational_provenance(c)
                if not is_op_prov:
                    if cand_eid:
                        archived_by_provenance_ids.add(cand_eid)
                        ev_scope = validate_evaluation_scope(c.get("evaluation_scope"))
                        cand_paths: list[Path] = []
                        if ev_scope:
                            cand_paths.append(lib_root / "eval_harnesses" / ev_scope / cand_eid / "EXPERIENCE.md")
                        if c.get("admitted_path"):
                            cand_paths.append(Path(str(c["admitted_path"])))
                        if cand_eid in disk_artifacts:
                            cand_paths.append(disk_artifacts[cand_eid])
                        found_art = next((p for p in cand_paths if p.is_file()), None)
                        if found_art is None:
                            rel_missing = (
                                f"eval_harnesses/{ev_scope}/{cand_eid}/EXPERIENCE.md"
                                if ev_scope
                                else f"harnesses/{cand_eid}/EXPERIENCE.md"
                            )
                            missing_files.append(rel_missing)
                            index_inconsistencies.append(f"admitted_missing_artifact:{cand_eid}")
                        else:
                            exp_sha = c.get("verified_artifact_sha256") or c.get("admitted_sha256")
                            if exp_sha:
                                actual_art_sha = _sha256_file(found_art)
                                if actual_art_sha != exp_sha:
                                    mismatched_files.append(
                                        {
                                            "path": found_art.as_posix(),
                                            "expected_sha256": exp_sha,
                                            "actual_sha256": actual_art_sha,
                                        }
                                    )
                    continue
                if cand_eid:
                    admitted_ids.add(cand_eid)
                    if cand_eid not in disk_artifacts:
                        index_inconsistencies.append(f"admitted_missing_artifact:{cand_eid}")
                    if cand_eid not in index_ids:
                        index_inconsistencies.append(f"admitted_missing_from_index:{cand_eid}")
                    exp_sha = c.get("verified_artifact_sha256") or c.get("admitted_sha256")
                    if exp_sha and cand_eid in disk_artifacts:
                        actual_art_sha = _sha256_file(disk_artifacts[cand_eid])
                        if actual_art_sha != exp_sha:
                            mismatched_files.append(
                                {
                                    "path": f"harnesses/{cand_eid}/EXPERIENCE.md",
                                    "expected_sha256": exp_sha,
                                    "actual_sha256": actual_art_sha,
                                }
                            )

        all_ids = sorted(set(index_ids) | set(disk_artifacts))
        for eid in all_ids:
            in_index = eid in index_ids
            art_p = disk_artifacts.get(eid)
            if in_index and art_p is None:
                missing_files.append(f"harnesses/{eid}/EXPERIENCE.md")
                index_inconsistencies.append(f"index_missing_artifact:{eid}")
                entries.append(
                    {
                        "id": eid,
                        "path": f"harnesses/{eid}/EXPERIENCE.md",
                        "sha256": None,
                        "bytes": None,
                        "in_index": True,
                        "status": "MISSING",
                    }
                )
                continue
            assert art_p is not None
            art_sha = _sha256_file(art_p)
            art_bytes = art_p.stat().st_size
            if not in_index:
                if eid in stale_or_rejected_ids:
                    entries.append(
                        {
                            "id": eid,
                            "path": f"harnesses/{eid}/EXPERIENCE.md",
                            "sha256": art_sha,
                            "bytes": art_bytes,
                            "in_index": False,
                            "status": "STALE_ARCHIVED",
                        }
                    )
                    continue
                if eid in archived_by_provenance_ids:
                    entries.append(
                        {
                            "id": eid,
                            "path": f"harnesses/{eid}/EXPERIENCE.md",
                            "sha256": art_sha,
                            "bytes": art_bytes,
                            "in_index": False,
                            "status": "ARCHIVED_BY_PROVENANCE",
                        }
                    )
                    continue
                index_inconsistencies.append(f"artifact_missing_from_index:{eid}")
                entries.append(
                    {
                        "id": eid,
                        "path": f"harnesses/{eid}/EXPERIENCE.md",
                        "sha256": art_sha,
                        "bytes": art_bytes,
                        "in_index": False,
                        "status": "MISMATCH",
                    }
                )
                continue
            if eid in archived_by_provenance_ids or eid in stale_or_rejected_ids:
                index_inconsistencies.append(f"non_operational_in_operational_index:{eid}")
                entries.append(
                    {
                        "id": eid,
                        "path": f"harnesses/{eid}/EXPERIENCE.md",
                        "sha256": art_sha,
                        "bytes": art_bytes,
                        "in_index": True,
                        "status": "MISMATCH",
                    }
                )
                continue
            verified_count += 1
            entries.append(
                {
                    "id": eid,
                    "path": f"harnesses/{eid}/EXPERIENCE.md",
                    "sha256": art_sha,
                    "bytes": art_bytes,
                    "in_index": True,
                    "status": "MATCH",
                }
            )

        agents_p = ws / "AGENTS.md"
        agents_pointer_present: bool | None = None
        if agents_p.is_file():
            agents_pointer_present = "harness_library/aiops/INDEX.md" in agents_p.read_text(encoding="utf-8", errors="replace").replace("\\", "/")
        else:
            agents_pointer_present = False

        portal_live_accessible = bool(idx_path.is_file() and agents_pointer_present)
        if mismatched_files or index_inconsistencies:
            status = "MISMATCH" if (mismatched_files or not missing_files) else "MISSING"
        elif missing_files:
            status = "MISSING"
        else:
            status = "MATCH"

        stale_archived_ids = sorted(e["id"] for e in entries if e.get("status") == "STALE_ARCHIVED")
        return {
            "status": status,
            "library_root": str(lib_root),
            "index_path": str(idx_path),
            "index_sha256": idx_sha,
            "index_entry_count": len(index_ids),
            "active_artifact_count": len(disk_artifacts) - len(stale_archived_ids),
            "artifact_count": len(disk_artifacts),
            "stale_archived_count": len(stale_archived_ids),
            "stale_archived_ids": stale_archived_ids,
            "admitted_count": admitted_count,
            "verified_count": verified_count,
            "missing_files": missing_files,
            "mismatched_files": mismatched_files,
            "index_inconsistencies": index_inconsistencies,
            "portal_live_accessible": portal_live_accessible,
            "agents_pointer_present": agents_pointer_present,
            "entries": entries,
            "error": None,
            "unknown_reason": None,
        }


def _verify_teacher_library(data_dir: Path, workspace_dir: Path | None) -> dict[str, Any]:
    ws = workspace_dir if workspace_dir is not None else (data_dir / "workspace" / "portal_live")
    teacher_root = data_dir / "knowledge_teacher" / "candidate_experiences"
    idx_path = teacher_root / "INDEX.md"
    if not teacher_root.is_dir() or not idx_path.is_file():
        return {
            "status": "MISSING",
            "root_dir": str(teacher_root),
            "index_path": None,
            "index_sha256": None,
            "entry_count": 0,
            "teacher_mcp_enabled": False,
            "portal_live_accessible": False,
            "error": None,
            "unknown_reason": None,
        }
    exp_files = sorted(teacher_root.rglob("EXP-*.md"))
    agents_p = ws / "AGENTS.md"
    agents_ok = (
        "knowledge_teacher/candidate_experiences/INDEX.md" in agents_p.read_text(encoding="utf-8", errors="replace").replace("\\", "/")
        if agents_p.is_file()
        else False
    )
    return {
        "status": "MATCH" if exp_files else "MISSING",
        "root_dir": str(teacher_root),
        "index_path": str(idx_path),
        "index_sha256": _sha256_file(idx_path),
        "entry_count": len(exp_files),
        "teacher_mcp_enabled": False,
        "portal_live_accessible": bool(idx_path.is_file() and agents_ok),
        "error": None,
        "unknown_reason": None,
    }


def compute_harness_integrity(
    *,
    repo_root: Path,
    data_dir: Path,
    workspace_dir: Path | None = None,
    auto_learning_store: Any | None = None,
    runtime_discovered_skills: int | None = None,
    runtime_skills_accessible: bool | None = None,
    auto_reflection_enabled: bool | None = None,
) -> dict[str, Any]:
    """Compute SHA-256-backed integrity & synchronization telemetry across harness2, harness_active, portal_live, and libraries."""
    if auto_reflection_enabled is None:
        auto_reflection_enabled = os.environ.get("AIOPS_AUTO_LEARNING_REFLECTION", "1") != "0"
    auto_admit_enabled = bool(
        getattr(auto_learning_store, "auto_admit", os.environ.get("AIOPS_AUTO_LEARNING_AUTO_ADMIT", "0") == "1")
    )

    def _safe_component(name: str, fn: Any) -> dict[str, Any]:
        try:
            return fn()
        except Exception as exc:
            return {
                "status": "ERROR",
                "component": name,
                "error": f"{type(exc).__name__}: {exc}",
                "unknown_reason": None,
            }

    upstream = _safe_component("upstream_harness2", lambda: _verify_upstream_harness2(repo_root))
    skills = _safe_component(
        "skills",
        lambda: _verify_skills_sync(
            data_dir,
            workspace_dir,
            runtime_discovered_skills=runtime_discovered_skills,
            runtime_skills_accessible=runtime_skills_accessible,
        ),
    )
    memory = _safe_component("memory", lambda: _verify_memory_sync(data_dir, workspace_dir))
    exp_lib = _safe_component(
        "experience_library",
        lambda: _verify_experience_library(data_dir, workspace_dir, auto_learning_store=auto_learning_store),
    )
    teacher_lib = _safe_component("teacher_library", lambda: _verify_teacher_library(data_dir, workspace_dir))

    overall_status = _worst_status(
        [
            upstream["status"],
            skills["status"],
            memory["status"],
            exp_lib["status"],
            teacher_lib["status"],
        ]
    )

    return {
        "schema_version": "harness_integrity_v1",
        "verified_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "scope": "harness_active_vs_portal_live",
        "overall_status": overall_status,
        "upstream_harness2": upstream,
        "skills": skills,
        "memory": memory,
        "experience_library": exp_lib,
        "teacher_library": teacher_lib,
        "reflection_capability": {
            "live_session_reflect_mode": "native_task_scoped_only",
            "live_session_reflect_http_status": 501,
            "task_scoped_ppc_available": True,
            "ppc_endpoint": "/api/harness/improve",
            "automatic_reflection_enabled": bool(auto_reflection_enabled),
            "automatic_admission_enabled": auto_admit_enabled,
            "teacher_mcp_enabled": False,
            "note": (
                "HTTP 501 applies only to legacy POST /api/sessions/<id>/reflect (live_session_reflect); "
                "Automatic Reflection & Automatic Admission run live via AutoLearningStore."
            ),
        },
    }


def provision_evaluation_workspace(
    data_dir: Path,
    evaluation_scope: str,
    *,
    eval_ws: Path | None = None,
    repo_root: Path | None = None,
    auto_learning_store: Any = None,
    fallback_agents_text: str = "",
) -> dict[str, Any]:
    """Provision an isolated evaluation workspace with 22 Skills+REFERENCE, memory/references, approved tools/plugin, and scoped AGENTS.md."""
    eff_eval = validate_evaluation_scope(evaluation_scope)
    if not eff_eval:
        raise ValueError(f"INVALID_EVALUATION_SCOPE: {evaluation_scope!r}")

    ws = eval_ws or (data_dir / "workspace" / "eval_scopes" / eff_eval)
    ws.mkdir(parents=True, exist_ok=True)
    h_dir = data_dir / "harness_active"
    r_root = repo_root or Path(__file__).resolve().parent.parent

    # 1. Sync approved knowledge folders from harness_active (never copying operational Experience/candidates)
    if h_dir.is_dir():
        for folder in ("skills", "memory", "references", "scripts"):
            src_f = h_dir / folder
            if src_f.is_dir():
                shutil.copytree(src_f, ws / folder, dirs_exist_ok=True)
        src_skills = h_dir / "skills"
        if src_skills.is_dir():
            oc_skills = ws / ".opencode" / "skills"
            oc_skills.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src_skills, oc_skills, dirs_exist_ok=True)

    # 2. Provision ONLY approved canonical OpenCode tools & provenance plugin from repo runtime
    approved_assets = (
        (r_root / "runtime" / "opencode_tools" / "db.ts", ws / ".opencode" / "tools" / "db.ts"),
        (r_root / "runtime" / "opencode_tools" / "ssh.ts", ws / ".opencode" / "tools" / "ssh.ts"),
        (r_root / "runtime" / "opencode_plugins" / "artifact-provenance.ts", ws / ".opencode" / "plugins" / "artifact-provenance-v3.ts"),
    )
    provisioned_hashes: dict[str, str] = {}
    for src_p, dst_p in approved_assets:
        if not src_p.is_file():
            raise RuntimeError(f"MISSING_APPROVED_EVAL_ASSET: {src_p}")
        src_bytes = src_p.read_bytes()
        src_sha = hashlib.sha256(src_bytes).hexdigest()
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst_p.with_name(f".{dst_p.name}.tmp.{os.getpid()}")
        tmp.write_bytes(src_bytes)
        tmp.replace(dst_p)
        dst_sha = hashlib.sha256(dst_p.read_bytes()).hexdigest()
        if dst_sha != src_sha:
            raise RuntimeError(f"EVAL_ASSET_HASH_MISMATCH: {dst_p}")
        provisioned_hashes[str(dst_p.relative_to(ws)).replace("\\", "/")] = dst_sha

    # 3. Reuse approved @opencode-ai/plugin dependency from portal_live/.opencode without cloning node_modules
    portal_oc = data_dir / "workspace" / "portal_live" / ".opencode"
    if (portal_oc / "package.json").is_file():
        (ws / ".opencode").mkdir(parents=True, exist_ok=True)
        shutil.copy2(portal_oc / "package.json", ws / ".opencode" / "package.json")
    portal_nm = portal_oc / "node_modules"
    eval_nm = ws / ".opencode" / "node_modules"
    if portal_nm.is_dir() and not eval_nm.exists() and not eval_nm.is_symlink():
        try:
            os.symlink(portal_nm, eval_nm, target_is_directory=True)
        except OSError:
            pass

    # 4. Ensure AGENTS.md exists and refresh evaluation-scoped pointers (no operational Experience)
    agents_p = ws / "AGENTS.md"
    if not agents_p.is_file():
        if fallback_agents_text:
            agents_p.write_text(fallback_agents_text, encoding="utf-8")
        else:
            portal_agents = data_dir / "workspace" / "portal_live" / "AGENTS.md"
            agents_p.write_text(
                portal_agents.read_text(encoding="utf-8", errors="replace") if portal_agents.is_file() else "# Eval Workspace\n",
                encoding="utf-8",
            )
    ref_res = refresh_portal_agents_pointers(
        data_dir,
        workspace_dir=ws,
        auto_learning_store=auto_learning_store,
        scope="evaluation",
        evaluation_scope=eff_eval,
    )
    if not ref_res.get("ok"):
        raise RuntimeError(ref_res.get("error") or "EVAL_CONTEXT_REFRESH_FAILED")

    skills_cnt = len(list_skills_in_dir(ws / ".opencode" / "skills", rel_prefix=".opencode/skills"))
    return {
        "ok": True,
        "evaluation_scope": eff_eval,
        "workspace": str(ws),
        "skills_count": skills_cnt,
        "provisioned_hashes": provisioned_hashes,
        "agents_refresh": ref_res,
    }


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
