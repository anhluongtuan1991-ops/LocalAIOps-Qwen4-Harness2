"""Automatic Learning & Experience Candidate Lifecycle (compatible with Harness² 39/39).

Preserves upstream harness2/ and HTTP 501 on /api/sessions/{id}/reflect while
providing automatic post-session reflection into isolated CANDIDATE_PENDING_REVIEW
artifacts, validation, deduplication, versioning, staleness detection, controlled
Owner admission, and OpenCode retrieval-trace auditing.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

LEARNING_CATEGORIES = (
    "first_try_success",
    "error_self_corrected",
    "script_debug_success",
    "verified_research",
    "incident_rca",
    "sql_optimization",
    "operational_experience",
)

_EPHEMERAL_LINE_RE = re.compile(
    r"\b(?:pid|spid|elapsed_s|uptime|load average|bytes_sent|timestamp)\b|\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]{3,}", (text or "").lower())}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _is_tool_error(part: dict[str, Any]) -> bool:
    state = part.get("state") or {}
    if state.get("status") == "error":
        return True
    out = str(state.get("output") or "")
    if '"ok": false' in out.lower() or '"status": "blocked"' in out.lower():
        return True
    return False


def analyze_completed_session(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    session_title: str = "",
) -> dict[str, Any]:
    """Analyze a completed OpenCode session and extract a structured candidate experience."""
    if not session_id or not isinstance(messages, list) or not messages:
        return {"eligible": False, "reason": "Empty session or missing messages"}

    user_prompts: list[str] = []
    assistant_texts: list[str] = []
    tool_events: list[dict[str, Any]] = []
    finishes: list[str] = []

    for msg in messages:
        info = msg.get("info") or {}
        role = info.get("role")
        if role == "assistant" and info.get("finish"):
            finishes.append(str(info.get("finish")))
        for part in (msg.get("parts") or []):
            ptype = part.get("type")
            if ptype == "text":
                txt = str(part.get("text") or "").strip()
                if txt:
                    if role == "user":
                        user_prompts.append(txt)
                    elif role == "assistant":
                        assistant_texts.append(txt)
            elif ptype == "tool":
                state = part.get("state") or {}
                tool_events.append(
                    {
                        "tool": str(part.get("tool") or ""),
                        "status": str(state.get("status") or ""),
                        "is_error": _is_tool_error(part),
                        "input": state.get("input") if isinstance(state.get("input"), dict) else {},
                        "output_preview": str(state.get("output") or state.get("error") or "")[:300],
                    }
                )

    if not finishes or finishes[-1] != "stop":
        return {"eligible": False, "reason": f"Session did not finish cleanly with 'stop' (finishes={finishes})"}
    if not tool_events:
        return {"eligible": False, "reason": "No tool calls executed; conversational/advisory turn excluded from learning"}

    completed_tools = [t for t in tool_events if not t["is_error"] and t["status"] == "completed"]
    errored_tools = [t for t in tool_events if t["is_error"]]
    if not completed_tools:
        return {"eligible": False, "reason": "No successful verified tool execution in session"}

    tool_names = [t["tool"] for t in tool_events]
    combined_text = "\n".join(user_prompts + assistant_texts)
    lower_all = combined_text.lower()

    # Classify into the 7 required learning categories
    has_script = any(t["tool"] in ("write", "edit", "apply_patch") for t in tool_events) or ".py" in lower_all or ".sh" in lower_all
    has_research = any(t["tool"] in ("webfetch", "websearch") for t in completed_tools)
    has_sql_opt = any(t["tool"] == "db_read" for t in completed_tools) and any(
        kw in lower_all for kw in ("execution plan", "showplan", "statistics io", "index", "tối ưu", "stored procedure", "query")
    )
    has_rca = len(completed_tools) >= 2 and any(
        kw in lower_all for kw in ("rca", "nguyên nhân", "root cause", "dữ kiện", "giả thuyết", "haproxy", "nginx", "blocking", "deadlock")
    )

    if errored_tools and completed_tools:
        category = "script_debug_success" if has_script else "error_self_corrected"
    elif has_research:
        category = "verified_research"
    elif has_sql_opt:
        category = "sql_optimization"
    elif has_rca:
        category = "incident_rca"
    elif len(completed_tools) >= 2:
        category = "operational_experience"
    else:
        category = "first_try_success"

    # Separate reusable generalized knowledge from ephemeral metrics
    ephemeral_notes: list[str] = []
    reusable_lines: list[str] = []
    for line in "\n".join(assistant_texts[-2:]).splitlines():
        s = line.strip()
        if not s:
            continue
        if _EPHEMERAL_LINE_RE.search(s):
            ephemeral_notes.append(s[:220])
        else:
            reusable_lines.append(s)

    goal_summary = (session_title or (user_prompts[0] if user_prompts else "Operational task")).strip().splitlines()[0][:180]
    lesson_body = "\n".join(reusable_lines[:24]).strip()
    if len(lesson_body) < 40:
        lesson_body = "\n".join(assistant_texts[-1:]).strip()[:1200]

    # Build applicability conditions from tools & endpoints/skills observed
    endpoints_seen = sorted({str(t["input"].get("endpoint_id")) for t in tool_events if t["input"].get("endpoint_id")})
    tools_used = sorted(set(tool_names))
    applicability = [
        f"tools={','.join(tools_used)}",
        f"category={category}",
    ]
    if endpoints_seen:
        applicability.append(f"endpoints={','.join(endpoints_seen)}")

    # Generalized cue (stripping volatile numbers/timestamps)
    cue_raw = re.sub(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}[^\s]*", "<TS>", goal_summary)
    cue = f"[{category}] {cue_raw}"[:220]

    raw_trace_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
    pattern_sig = f"{category}|{'|'.join(tools_used)}|{' '.join(sorted(_tokenize(goal_summary))[:12])}"
    pattern_key = _sha256_text(pattern_sig)[:16]

    return {
        "eligible": True,
        "session_id": session_id,
        "session_title": goal_summary,
        "category": category,
        "cue": cue,
        "applicability_conditions": applicability,
        "generalized_lesson": lesson_body[:2500],
        "ephemeral_metrics": ephemeral_notes[:10],
        "tools_used": tools_used,
        "tool_total": len(tool_events),
        "tool_errors_recovered": len(errored_tools),
        "evidence_refs": [
            {
                "tool": t["tool"],
                "status": t["status"],
                "is_error": t["is_error"],
                "input_keys": sorted(t["input"].keys()),
            }
            for t in tool_events[:20]
        ],
        "provenance": {
            "source_type": "live_session_auto_reflection",
            "session_id": session_id,
            "raw_trace_sha256": raw_trace_sha,
            "extracted_at": _now_iso(),
            "auto_promoted": False,
        },
        "pattern_key": pattern_key,
    }


def render_candidate_experience_md(cand: dict[str, Any]) -> str:
    """Render an Experience Candidate in Harness²-compatible EXPERIENCE.md format."""
    prov = cand.get("provenance") or {}
    lines = [
        f"# Experience Candidate — {cand['candidate_id']}",
        "",
        f"- **Category:** `{cand['category']}`",
        f"- **Version:** `v{cand.get('version', 1)}`",
        f"- **Cue:** {cand.get('cue', '')}",
        f"- **Source Session:** `{cand.get('session_id', '')}`",
        f"- **Raw Trace SHA-256:** `{prov.get('raw_trace_sha256', '')}`",
        f"- **Applicability:** {', '.join(cand.get('applicability_conditions') or [])}",
        f"- **Tools Verified:** {', '.join(cand.get('tools_used') or [])} (errors recovered: {cand.get('tool_errors_recovered', 0)})",
        f"- **Knowledge Scope:** Generalized operational pattern (ephemeral runtime values excluded from rules)",
        "",
        "## Lesson & Procedure",
        cand.get("generalized_lesson") or "",
        "",
    ]
    if cand.get("ephemeral_metrics"):
        lines.extend(
            [
                "## Ephemeral Observations (Do Not Reuse As Static Facts)",
                *[f"- `{m}`" for m in cand["ephemeral_metrics"][:5]],
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def validate_learning_candidate(cand: dict[str, Any]) -> tuple[bool, str]:
    """Validate provenance, evidence, applicability, and non-trivial lesson content."""
    if not cand.get("session_id"):
        return False, "Missing source session_id"
    if cand.get("category") not in LEARNING_CATEGORIES:
        return False, f"Invalid learning category: {cand.get('category')}"
    prov = cand.get("provenance") or {}
    if not prov.get("raw_trace_sha256"):
        return False, "Missing raw_trace_sha256 provenance"
    if not cand.get("evidence_refs"):
        return False, "Missing verified tool evidence_refs"
    if not cand.get("applicability_conditions"):
        return False, "Missing applicability_conditions"
    lesson = str(cand.get("generalized_lesson") or "").strip()
    if len(lesson) < 30:
        return False, "Generalized lesson too short or empty"
    return True, "Validated"


class AutoLearningStore:
    """Thread-safe lifecycle store for automatic learning candidates & controlled admission."""

    def __init__(self, data_dir: Path, *, library_root: Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "auto_learning"
        self.cand_dir = self.root / "candidates"
        self.db_path = self.root / "candidates.json"
        self.library_root = Path(library_root) if library_root else (self.data_dir / "harness_library" / "aiops")
        self._lock = threading.RLock()
        self.root.mkdir(parents=True, exist_ok=True)
        self.cand_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        if not self.db_path.is_file():
            return {"candidates": {}, "reflected_sessions": {}}
        try:
            data = json.loads(self.db_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("candidates", {})
                data.setdefault("reflected_sessions", {})
                return data
        except Exception:
            pass
        return {"candidates": {}, "reflected_sessions": {}}

    def _save(self, state: dict[str, Any]) -> None:
        tmp = self.db_path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.db_path)

    def list_candidates(self, *, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            state = self._load()
            items = list((state.get("candidates") or {}).values())
            if status:
                items = [c for c in items if c.get("admission_status") == status]
            items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            return items

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with self._lock:
            return (self._load().get("candidates") or {}).get(candidate_id)

    def has_reflected_session(self, session_id: str) -> bool:
        with self._lock:
            return session_id in (self._load().get("reflected_sessions") or {})

    def record_from_session(self, session_id: str, messages: list[dict[str, Any]], *, session_title: str = "") -> dict[str, Any]:
        """Analyze completed session, validate, deduplicate/version, and save as CANDIDATE_PENDING_REVIEW."""
        analysis = analyze_completed_session(session_id, messages, session_title=session_title)
        if not analysis.get("eligible"):
            with self._lock:
                state = self._load()
                state["reflected_sessions"][session_id] = {
                    "eligible": False,
                    "reason": analysis.get("reason"),
                    "checked_at": _now_iso(),
                }
                self._save(state)
            return {"ok": False, "eligible": False, "session_id": session_id, "reason": analysis.get("reason")}

        with self._lock:
            state = self._load()
            cands = state["candidates"]

            # Deduplication & Versioning check
            new_tokens = _tokenize(analysis["generalized_lesson"] + " " + analysis["session_title"])
            version = 1
            supersedes: str | None = None
            dedup_status = "unique"
            for cid, existing in cands.items():
                if existing.get("session_id") == session_id:
                    return {"ok": True, "eligible": True, "dedup_status": "already_extracted", "candidate": existing}
                ex_tokens = _tokenize(str(existing.get("generalized_lesson") or "") + " " + str(existing.get("session_title") or ""))
                sim = _jaccard(new_tokens, ex_tokens)
                if existing.get("pattern_key") == analysis["pattern_key"] or sim >= 0.72:
                    version = max(version, int(existing.get("version") or 1) + 1)
                    supersedes = cid
                    dedup_status = f"superseded_v{version}"

            short_hash = _sha256_text(f"{session_id}:{analysis['provenance']['raw_trace_sha256']}")[:10]
            candidate_id = f"auto_{short_hash}"
            cand_entry_dir = self.cand_dir / candidate_id
            cand_entry_dir.mkdir(parents=True, exist_ok=True)
            exp_path = cand_entry_dir / "EXPERIENCE.md"

            cand: dict[str, Any] = {
                "candidate_id": candidate_id,
                **analysis,
                "version": version,
                "supersedes": supersedes,
                "dedup_status": dedup_status,
                "stale_flag": False,
                "stale_reason": None,
                "admission_status": "CANDIDATE_PENDING_REVIEW",
                "created_at": _now_iso(),
                "artifact_path": str(exp_path),
            }
            valid, val_reason = validate_learning_candidate(cand)
            cand["validation_status"] = "VALID" if valid else "INVALID"
            cand["validation_reason"] = val_reason
            if not valid:
                cand["admission_status"] = "VALIDATION_FAILED"

            md_text = render_candidate_experience_md(cand)
            md_bytes = md_text.encode("utf-8")
            tmp_md = exp_path.with_suffix(".md.tmp")
            tmp_md.write_bytes(md_bytes)
            tmp_md.replace(exp_path)
            cand["sha256"] = _sha256_bytes(md_bytes)

            if supersedes and supersedes in cands:
                cands[supersedes]["stale_flag"] = True
                cands[supersedes]["stale_reason"] = f"Superseded by {candidate_id} (v{version})"

            cands[candidate_id] = cand
            state["reflected_sessions"][session_id] = {
                "eligible": True,
                "candidate_id": candidate_id,
                "checked_at": _now_iso(),
            }
            self._save(state)
            return {"ok": True, "eligible": True, "candidate": cand}

    def review_candidate(
        self,
        candidate_id: str,
        *,
        action: str,
        expected_sha256: str = "",
        review_note: str = "",
        target_library_root: Path | None = None,
    ) -> dict[str, Any]:
        """Controlled admission/rejection/staleness marking with SHA-256 verification and atomic write."""
        act = (action or "").strip().lower()
        if act not in ("admit", "reject", "mark_stale"):
            return {"ok": False, "error_code": "INVALID_ACTION", "error": f"Unsupported action: {action}"}

        with self._lock:
            state = self._load()
            cand = (state.get("candidates") or {}).get(candidate_id)
            if not cand:
                return {"ok": False, "error_code": "CANDIDATE_NOT_FOUND", "error": f"Candidate '{candidate_id}' not found"}

            exp_path = Path(cand["artifact_path"])
            if not exp_path.is_file():
                return {"ok": False, "error_code": "ARTIFACT_MISSING", "error": f"Missing candidate file: {exp_path}"}

            raw_bytes = exp_path.read_bytes()
            actual_sha = _sha256_bytes(raw_bytes)
            if expected_sha256 and expected_sha256.strip().lower() != actual_sha.lower():
                return {
                    "ok": False,
                    "error_code": "SHA256_MISMATCH",
                    "expected_sha256": expected_sha256,
                    "actual_sha256": actual_sha,
                    "error": "Candidate artifact changed since Owner viewed it.",
                }

            if act == "reject":
                cand["admission_status"] = "REJECTED"
                cand["reviewed_at"] = _now_iso()
                cand["review_note"] = review_note or "Rejected by Owner review"
                self._save(state)
                return {"ok": True, "candidate": cand}

            if act == "mark_stale":
                cand["stale_flag"] = True
                cand["stale_reason"] = review_note or "Marked stale by Owner/QA"
                cand["reviewed_at"] = _now_iso()
                self._save(state)
                return {"ok": True, "candidate": cand}

            # act == "admit"
            if cand.get("validation_status") != "VALID":
                return {"ok": False, "error_code": "VALIDATION_FAILED", "error": cand.get("validation_reason")}

            lib_root = Path(target_library_root) if target_library_root else self.library_root
            entry_dir = lib_root / "harnesses" / candidate_id
            entry_dir.mkdir(parents=True, exist_ok=True)
            dst_exp = entry_dir / "EXPERIENCE.md"
            tmp_dst = entry_dir / f".EXPERIENCE.md.tmp.{os.getpid()}"
            tmp_dst.write_bytes(raw_bytes)
            tmp_dst.replace(dst_exp)

            # Update INDEX.md cleanly (append or update entry cue for autonomous read discovery)
            idx_path = lib_root / "INDEX.md"
            idx_text = idx_path.read_text(encoding="utf-8") if idx_path.is_file() else f"# Library — {lib_root.name}\n"
            header = f"## `harnesses/{candidate_id}/`"
            entry_block = (
                f"{header}\n"
                f"- harness: `harnesses/{candidate_id}/EXPERIENCE.md` — {cand['category']} v{cand.get('version', 1)}\n"
                f"- why:     `harnesses/{candidate_id}/EXPERIENCE.md`\n"
                f"- cue:     {cand.get('cue', '')}\n"
            )
            if header in idx_text:
                pattern = re.compile(rf"{re.escape(header)}\n(?:- .*\n)*")
                idx_text = pattern.sub(entry_block, idx_text, count=1)
            else:
                idx_text = idx_text.rstrip() + "\n\n" + entry_block
            tmp_idx = idx_path.with_suffix(".md.tmp")
            tmp_idx.write_text(idx_text, encoding="utf-8")
            tmp_idx.replace(idx_path)

            cand["admission_status"] = "ADMITTED"
            cand["admitted_at"] = _now_iso()
            cand["admitted_path"] = str(dst_exp)
            cand["admitted_sha256"] = actual_sha
            cand["review_note"] = review_note or "Admitted by Owner review"
            self._save(state)
            return {"ok": True, "candidate": cand}

    def status_summary(self, *, auto_reflection_enabled: bool = True) -> dict[str, Any]:
        with self._lock:
            state = self._load()
            cands = list((state.get("candidates") or {}).values())
            counts: dict[str, int] = {}
            for c in cands:
                st = str(c.get("admission_status") or "UNKNOWN")
                counts[st] = counts.get(st, 0) + 1
            return {
                "auto_reflection_enabled": auto_reflection_enabled,
                "auto_promote": False,
                "requires_owner_admission": True,
                "live_reflect_501_preserved": True,
                "teacher_mcp_enabled": False,
                "total_candidates": len(cands),
                "stale_candidates": sum(1 for c in cands if c.get("stale_flag")),
                "counts_by_status": counts,
                "reflected_sessions_count": len(state.get("reflected_sessions") or {}),
                "admission_policy": {
                    "candidate_storage": str(self.cand_dir),
                    "target_library": str(self.library_root),
                    "sha256_verification_required": True,
                    "never_auto_promote_unverified": True,
                },
            }


def collect_opencode_retrieval_evidence(
    oc_url: str,
    workspace_dir: str,
    *,
    limit_sessions: int = 30,
) -> list[dict[str, Any]]:
    """Scan OpenCode sessions for verified read tool calls to Experience INDEX.md / EXPERIENCE.md."""
    qdir = urllib.parse.quote(workspace_dir, safe="")
    try:
        with urllib.request.urlopen(f"{oc_url.rstrip('/')}/session?directory={qdir}", timeout=3) as r:
            sessions = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return []
    if not isinstance(sessions, list):
        return []
    evidence: list[dict[str, Any]] = []
    for s in sessions[:limit_sessions]:
        sid = s.get("id")
        if not sid:
            continue
        try:
            with urllib.request.urlopen(f"{oc_url.rstrip('/')}/session/{sid}/message?directory={qdir}", timeout=3) as r:
                msgs = json.loads(r.read().decode("utf-8", errors="replace"))
        except Exception:
            continue
        for m in (msgs or []):
            for p in (m.get("parts") or []):
                if p.get("type") == "tool" and p.get("tool") == "read":
                    st = p.get("state") or {}
                    fp = str((st.get("input") or {}).get("filePath") or "")
                    if "EXPERIENCE.md" in fp or ("harness_library" in fp and "INDEX.md" in fp) or ("experiences" in fp and "INDEX.md" in fp):
                        evidence.append(
                            {
                                "session_id": sid,
                                "session_title": s.get("title"),
                                "filePath": fp,
                                "status": st.get("status"),
                            }
                        )
    return evidence
