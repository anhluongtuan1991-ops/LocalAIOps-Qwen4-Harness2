"""Model-Driven Automatic Learning & Knowledge Lifecycle (compatible with Harness² 39/39).

Zero rule-based/regex/keyword semantic classification, zero line-slicing, zero
lexical-only dedup. All semantic analysis, category identification, knowledge
generalization, semantic deduplication, and independent-evidence verification
are performed by the LLM (`qwen4-35b-a3b-compact`) against authoritative
OpenCode session traces, while Python enforces schemas, SHA-256 integrity,
revision checkpoints, quarantine, and controlled Owner admission.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

LEARNING_CATEGORIES = (
    "first_try_success",
    "error_self_corrected",
    "script_debug_success",
    "verified_research",
    "incident_rca",
    "sql_optimization",
    "operational_experience",
)

DEFAULT_STRATA_CHAT_URL = os.environ.get("AIOPS_STRATA_CHAT_URL", "http://127.0.0.1:8080/v1/chat/completions")
DEFAULT_MODEL_ID = os.environ.get("AIOPS_LEARNING_MODEL", "qwen4-35b-a3b-compact")


class CorruptLearningMetadataError(RuntimeError):
    """Raised when auto_learning/candidates.json exists but is corrupt JSON."""


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output (handles optional ```json fences)."""
    txt = (raw_text or "").strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    try:
        obj = json.loads(txt)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    start = txt.find("{")
    end = txt.rfind("}")
    if start != -1 and end > start:
        obj = json.loads(txt[start : end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("Model output did not contain a valid JSON object")


def default_strata_model_caller(
    messages: list[dict[str, str]],
    *,
    model: str = DEFAULT_MODEL_ID,
    timeout_s: int = 300,
) -> dict[str, Any]:
    """Invoke Strata /v1/chat/completions and return content + invocation metadata."""
    t0 = time.monotonic()
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": 4096,
    }
    req = urllib.request.Request(
        DEFAULT_STRATA_CHAT_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    choices = raw.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "")
    usage = raw.get("usage") or {}
    return {
        "request_id": str(raw.get("id") or f"strata_{int(time.time() * 1000)}"),
        "model": str(raw.get("model") or model),
        "content": content,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "elapsed_s": round(time.monotonic() - t0, 3),
    }


def _compact_authoritative_trace(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str]]:
    """Build deterministic compact representation of authoritative OpenCode messages with real IDs."""
    compact: list[dict[str, Any]] = []
    valid_msg_ids: set[str] = set()
    for idx, msg in enumerate(messages):
        info = msg.get("info") or {}
        mid = str(info.get("id") or f"msg_{idx}")
        valid_msg_ids.add(mid)
        role = str(info.get("role") or "")
        finish = str(info.get("finish") or "")
        parts_out: list[dict[str, Any]] = []
        for part in (msg.get("parts") or []):
            ptype = part.get("type")
            if ptype == "text":
                txt = str(part.get("text") or "").strip()
                if txt:
                    parts_out.append({"type": "text", "text": txt[:4000]})
            elif ptype == "tool":
                st = part.get("state") or {}
                parts_out.append(
                    {
                        "type": "tool",
                        "tool": str(part.get("tool") or ""),
                        "status": str(st.get("status") or ""),
                        "input": st.get("input"),
                        "output": str(st.get("output") or st.get("error") or "")[:2000],
                    }
                )
        compact.append({"msg_id": mid, "role": role, "finish": finish, "parts": parts_out})
    return compact, valid_msg_ids


def is_session_complete(messages: list[dict[str, Any]]) -> tuple[bool, str]:
    """Check whether the authoritative OpenCode session finished cleanly (not busy/incomplete)."""
    if not isinstance(messages, list) or not messages:
        return False, "empty_session"
    asst = [m for m in messages if (m.get("info") or {}).get("role") == "assistant"]
    if not asst:
        return False, "no_assistant_reply"
    last_finish = str((asst[-1].get("info") or {}).get("finish") or "")
    if last_finish != "stop":
        return False, f"incomplete_finish:{last_finish or 'none'}"
    return True, "complete"


def model_reflect_session(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    session_title: str = "",
    existing_catalog: list[dict[str, Any]] | None = None,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> dict[str, Any]:
    """Ask the LLM to analyze an authoritative completed session, generalize knowledge, and check semantic dedup."""
    complete, comp_reason = is_session_complete(messages)
    if not complete:
        return {"eligible": False, "retry_pending": True, "reason": comp_reason}

    compact_trace, valid_msg_ids = _compact_authoritative_trace(messages)
    raw_trace_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
    last_msg_id = compact_trace[-1]["msg_id"]
    catalog_view = [
        {
            "candidate_id": c.get("candidate_id"),
            "category": c.get("category"),
            "title": c.get("session_title"),
            "cue": c.get("cue"),
            "generalized_lesson": str(c.get("generalized_lesson") or "")[:400],
            "admission_status": c.get("admission_status"),
        }
        for c in (existing_catalog or [])[-20:]
        if c.get("admission_status") not in ("REJECTED", "VALIDATION_FAILED")
    ]

    sys_msg = (
        "You are an AIOps Knowledge Reflection & Semantic Deduplication analyst. "
        "Analyze the authoritative conversation trace and return ONLY a single valid JSON object (no markdown outside JSON). "
        "Rules: "
        "1) Decide `should_learn` (false for trivial greetings, simple math, or unresolved/unverified attempts). "
        "2) Classify `category` semantically into one of: "
        f"{', '.join(LEARNING_CATEGORIES)}. "
        "3) Separate reusable generalized methodology (`generalized_lesson`, `applicability_conditions`, `cue`) from volatile/ephemeral runtime observations (`ephemeral_observations` like PIDs, timestamps, current disk counts). "
        "4) Distinguish hypotheses and rejected operations from verified facts. "
        "5) Cite exact `msg_id` values from the trace in `evidence_citations`: [{\"msg_id\": \"...\", \"tool\": \"...\", \"claim\": \"...\", \"verified_by_output\": true/false}]. "
        "6) Compare semantically against `existing_catalog` (`semantic_relation`: \"unique\"|\"duplicate\"|\"supersedes\"|\"contradicts\", `target_id`: string|null, `relation_reason`: string)."
    )
    user_payload = json.dumps(
        {
            "session_id": session_id,
            "session_title": session_title,
            "trace": compact_trace,
            "existing_catalog": catalog_view,
        },
        ensure_ascii=False,
    )
    inv_res = model_caller(
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_payload}]
    )
    parsed = _extract_json_object(inv_res.get("content") or "")
    reflection_invocation = {
        "request_id": inv_res.get("request_id"),
        "model": inv_res.get("model"),
        "input_trace_sha256": raw_trace_sha,
        "prompt_tokens": inv_res.get("prompt_tokens", 0),
        "completion_tokens": inv_res.get("completion_tokens", 0),
        "elapsed_s": inv_res.get("elapsed_s", 0.0),
    }

    if not parsed.get("should_learn"):
        return {
            "eligible": False,
            "retry_pending": False,
            "reason": str(parsed.get("skip_reason") or "model_determined_not_reusable"),
            "model_invocation": reflection_invocation,
            "checkpoint": {
                "message_count": len(messages),
                "last_message_id": last_msg_id,
                "raw_trace_sha256": raw_trace_sha,
            },
        }

    return {
        "eligible": True,
        "session_id": session_id,
        "session_title": str(parsed.get("title") or session_title or "Learned Experience").strip()[:200],
        "category": str(parsed.get("category") or "").strip(),
        "cue": str(parsed.get("cue") or "").strip()[:240],
        "applicability_conditions": [str(x).strip() for x in (parsed.get("applicability_conditions") or []) if str(x).strip()],
        "generalized_lesson": str(parsed.get("generalized_lesson") or "").strip(),
        "ephemeral_observations": [str(x).strip() for x in (parsed.get("ephemeral_observations") or []) if str(x).strip()],
        "evidence_citations": parsed.get("evidence_citations") if isinstance(parsed.get("evidence_citations"), list) else [],
        "semantic_relation": {
            "relation": str(parsed.get("semantic_relation") or "unique").strip().lower(),
            "target_id": parsed.get("target_id"),
            "reason": str(parsed.get("relation_reason") or "").strip(),
        },
        "provenance": {
            "source_type": "model_driven_session_reflection",
            "session_id": session_id,
            "raw_trace_sha256": raw_trace_sha,
            "message_count": len(messages),
            "last_message_id": last_msg_id,
            "extracted_at": _now_iso(),
            "auto_promoted": False,
            "model_invocation": reflection_invocation,
        },
        "valid_msg_ids": sorted(valid_msg_ids),
    }


def validate_candidate_schema(cand: dict[str, Any], valid_msg_ids: set[str] | None = None) -> tuple[bool, str]:
    """Deterministic schema, provenance, and citation-anchor check (NOT knowledge truth)."""
    if not cand.get("session_id"):
        return False, "Missing session_id"
    if cand.get("category") not in LEARNING_CATEGORIES:
        return False, f"Invalid category: {cand.get('category')}"
    prov = cand.get("provenance") or {}
    if not prov.get("raw_trace_sha256"):
        return False, "Missing raw_trace_sha256"
    if not (prov.get("model_invocation") or {}).get("request_id"):
        return False, "Missing model_invocation.request_id"
    if not cand.get("applicability_conditions"):
        return False, "Missing applicability_conditions"
    if not str(cand.get("generalized_lesson") or "").strip():
        return False, "Empty generalized_lesson"
    cites = cand.get("evidence_citations")
    if not isinstance(cites, list) or not cites:
        return False, "Missing evidence_citations"
    if valid_msg_ids is not None:
        for c in cites:
            if not isinstance(c, dict) or str(c.get("msg_id") or "") not in valid_msg_ids:
                return False, f"Citation msg_id not found in authoritative session trace: {c}"
    return True, "Schema and provenance anchors valid"


def model_verify_knowledge(
    cand: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> dict[str, Any]:
    """Independent Model-driven verification against actual authoritative session outputs."""
    compact_trace, _ = _compact_authoritative_trace(messages)
    sys_msg = (
        "You are an independent Knowledge Verification Auditor. "
        "Verify whether the candidate lesson is genuinely supported by independent verified tool outputs or verified facts in the trace. "
        "Reject if: (a) an error occurred and an unrelated tool succeeded without fixing the original error, "
        "(b) claims contradict tool outputs, or (c) claims are unverified assertions without supporting evidence. "
        "Return ONLY JSON: {\"knowledge_verified\": true/false, \"verification_reason\": \"...\", \"unsupported_claims\": [...]}."
    )
    user_payload = json.dumps(
        {
            "candidate": {
                "category": cand.get("category"),
                "generalized_lesson": cand.get("generalized_lesson"),
                "applicability_conditions": cand.get("applicability_conditions"),
                "evidence_citations": cand.get("evidence_citations"),
            },
            "authoritative_trace": compact_trace,
        },
        ensure_ascii=False,
    )
    inv_res = model_caller(
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_payload}]
    )
    parsed = _extract_json_object(inv_res.get("content") or "")
    return {
        "knowledge_verified": bool(parsed.get("knowledge_verified")),
        "verification_reason": str(parsed.get("verification_reason") or "").strip(),
        "unsupported_claims": parsed.get("unsupported_claims") if isinstance(parsed.get("unsupported_claims"), list) else [],
        "verification_invocation": {
            "request_id": inv_res.get("request_id"),
            "model": inv_res.get("model"),
            "prompt_tokens": inv_res.get("prompt_tokens", 0),
            "completion_tokens": inv_res.get("completion_tokens", 0),
            "elapsed_s": inv_res.get("elapsed_s", 0.0),
        },
    }


def render_candidate_experience_md(cand: dict[str, Any]) -> str:
    prov = cand.get("provenance") or {}
    inv = prov.get("model_invocation") or {}
    lines = [
        f"# Experience Candidate — {cand['candidate_id']}",
        "",
        f"- **Category:** `{cand['category']}`",
        f"- **Version:** `v{cand.get('version', 1)}`",
        f"- **Cue:** {cand.get('cue', '')}",
        f"- **Source Session:** `{cand.get('session_id', '')}` (msg_count={prov.get('message_count', 0)}, last_msg={prov.get('last_message_id', '')})",
        f"- **Raw Trace SHA-256:** `{prov.get('raw_trace_sha256', '')}`",
        f"- **Reflection Request ID:** `{inv.get('request_id', '')}` (`{inv.get('model', '')}`)",
        f"- **Schema Valid:** `{cand.get('schema_valid', False)}` | **Knowledge Verified:** `{cand.get('knowledge_verified', False)}`",
        f"- **Applicability:** {', '.join(cand.get('applicability_conditions') or [])}",
        "",
        "## Lesson & Procedure",
        cand.get("generalized_lesson") or "",
        "",
    ]
    if cand.get("ephemeral_observations"):
        lines.extend(
            [
                "## Ephemeral Observations (Do Not Reuse As Static Facts)",
                *[f"- `{m}`" for m in cand["ephemeral_observations"][:10]],
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def _compute_lifecycle_state(cand: dict[str, Any]) -> str:
    st = str(cand.get("admission_status") or "")
    if st == "REJECTED":
        return "REJECTED"
    if cand.get("stale_flag"):
        return "STALE"
    if st == "ADMITTED":
        return "ADMITTED"
    if cand.get("knowledge_verified"):
        return "KNOWLEDGE_VERIFIED"
    if cand.get("schema_valid"):
        return "SCHEMA_VALID"
    if st == "VALIDATION_FAILED":
        return "FAILED_UNKNOWN"
    return "CANDIDATE_PENDING"


class AutoLearningStore:
    """Thread-safe lifecycle store with revision checkpoints, corrupt-metadata safety, and controlled admission."""

    def __init__(
        self,
        data_dir: Path,
        *,
        library_root: Path | None = None,
        model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "auto_learning"
        self.cand_dir = self.root / "candidates"
        self.db_path = self.root / "candidates.json"
        self.library_root = Path(library_root) if library_root else (self.data_dir / "harness_library" / "aiops")
        self.model_caller = model_caller
        self._lock = threading.RLock()
        self.root.mkdir(parents=True, exist_ok=True)
        self.cand_dir.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, Any]:
        if not self.db_path.is_file():
            return {"candidates": {}, "reflected_sessions": {}}
        raw = self.db_path.read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            bak = self.db_path.with_suffix(f".json.corrupt.{int(time.time())}.bak")
            bak.write_text(raw, encoding="utf-8")
            raise CorruptLearningMetadataError(f"Corrupt candidates.json backed up to {bak.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise CorruptLearningMetadataError("candidates.json root must be a JSON object")
        data.setdefault("candidates", {})
        data.setdefault("reflected_sessions", {})
        return data

    def _save(self, state: dict[str, Any]) -> None:
        tmp = self.db_path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.db_path)

    def needs_reflection(self, session_id: str, messages: list[dict[str, Any]]) -> bool:
        """Revision/checkpoint check: True if never reflected, previously incomplete, or session has new messages."""
        if not messages:
            return False
        raw_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
        with self._lock:
            state = self._load()
            prev = (state.get("reflected_sessions") or {}).get(session_id)
            if not isinstance(prev, dict):
                return True
            if prev.get("retry_pending"):
                return True
            if prev.get("raw_trace_sha256") != raw_sha or int(prev.get("message_count") or 0) != len(messages):
                return True
            return False

    def list_candidates(self, *, status: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            state = self._load()
            items = list((state.get("candidates") or {}).values())
            for item in items:
                item["lifecycle_state"] = _compute_lifecycle_state(item)
            if status:
                items = [c for c in items if c.get("admission_status") == status or c.get("lifecycle_state") == status]
            items.sort(key=lambda x: str(x.get("created_at") or ""), reverse=True)
            return items

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with self._lock:
            c = (self._load().get("candidates") or {}).get(candidate_id)
            if c:
                c["lifecycle_state"] = _compute_lifecycle_state(c)
            return c

    def record_from_session(self, session_id: str, messages: list[dict[str, Any]], *, session_title: str = "") -> dict[str, Any]:
        """Run Model-driven reflection + semantic dedup + independent-evidence verification."""
        with self._lock:
            state = self._load()
            existing_catalog = list((state.get("candidates") or {}).values())

        reflection = model_reflect_session(
            session_id,
            messages,
            session_title=session_title,
            existing_catalog=existing_catalog,
            model_caller=self.model_caller,
        )
        if not reflection.get("eligible"):
            with self._lock:
                state = self._load()
                cp = reflection.get("checkpoint") or {}
                state["reflected_sessions"][session_id] = {
                    "eligible": False,
                    "retry_pending": bool(reflection.get("retry_pending")),
                    "reason": reflection.get("reason"),
                    "message_count": cp.get("message_count", len(messages)),
                    "last_message_id": cp.get("last_message_id"),
                    "raw_trace_sha256": cp.get("raw_trace_sha256"),
                    "checked_at": _now_iso(),
                }
                self._save(state)
            return {"ok": False, "eligible": False, "session_id": session_id, "reason": reflection.get("reason")}

        valid_msg_ids = set(reflection.pop("valid_msg_ids", []))
        schema_ok, schema_reason = validate_candidate_schema(reflection, valid_msg_ids)
        ver_res = model_verify_knowledge(reflection, messages, model_caller=self.model_caller) if schema_ok else {
            "knowledge_verified": False,
            "verification_reason": f"Skipped verification because schema invalid: {schema_reason}",
            "unsupported_claims": [],
            "verification_invocation": None,
        }

        with self._lock:
            state = self._load()
            cands = state["candidates"]
            prov = reflection["provenance"]
            raw_sha = prov["raw_trace_sha256"]
            msg_count = prov["message_count"]

            rel = reflection.get("semantic_relation") or {}
            rel_type = rel.get("relation") or "unique"
            target_id = rel.get("target_id")
            version = 1
            supersedes: str | None = None
            if rel_type in ("supersedes", "duplicate") and isinstance(target_id, str) and target_id in cands:
                version = int(cands[target_id].get("version") or 1) + 1
                supersedes = target_id

            short_hash = _sha256_text(f"{session_id}:{raw_sha}")[:10]
            candidate_id = f"auto_{short_hash}"
            cand_entry_dir = self.cand_dir / candidate_id
            cand_entry_dir.mkdir(parents=True, exist_ok=True)
            exp_path = cand_entry_dir / "EXPERIENCE.md"

            cand: dict[str, Any] = {
                "candidate_id": candidate_id,
                **reflection,
                "version": version,
                "supersedes": supersedes,
                "dedup_status": rel_type,
                "schema_valid": schema_ok,
                "schema_reason": schema_reason,
                "knowledge_verified": bool(ver_res["knowledge_verified"]),
                "verification_reason": ver_res["verification_reason"],
                "unsupported_claims": ver_res["unsupported_claims"],
                "verification_invocation": ver_res["verification_invocation"],
                "stale_flag": False,
                "stale_reason": None,
                "admission_status": "CANDIDATE_PENDING_REVIEW" if (schema_ok and ver_res["knowledge_verified"]) else "VALIDATION_FAILED",
                "created_at": _now_iso(),
                "artifact_path": str(exp_path),
            }
            cand["lifecycle_state"] = _compute_lifecycle_state(cand)

            md_bytes = render_candidate_experience_md(cand).encode("utf-8")
            tmp_md = exp_path.with_suffix(".md.tmp")
            tmp_md.write_bytes(md_bytes)
            tmp_md.replace(exp_path)
            cand["sha256"] = _sha256_bytes(md_bytes)

            # Unverified candidate MUST NEVER supersede/stale verified or admitted knowledge
            if supersedes and supersedes in cands and cand["knowledge_verified"] and rel_type == "supersedes":
                cands[supersedes]["stale_flag"] = True
                cands[supersedes]["stale_reason"] = f"Superseded by verified {candidate_id} (v{version})"
                self._remove_from_index(supersedes)

            cands[candidate_id] = cand
            state["reflected_sessions"][session_id] = {
                "eligible": True,
                "retry_pending": False,
                "candidate_id": candidate_id,
                "message_count": msg_count,
                "last_message_id": prov.get("last_message_id"),
                "raw_trace_sha256": raw_sha,
                "checked_at": _now_iso(),
            }
            self._save(state)
            return {"ok": True, "eligible": True, "candidate": cand}

    def _remove_from_index(self, entry_id: str) -> None:
        idx_path = self.library_root / "INDEX.md"
        if not idx_path.is_file():
            return
        idx_text = idx_path.read_text(encoding="utf-8")
        header = f"## `harnesses/{entry_id}/`"
        if header not in idx_text:
            return
        pattern = re.compile(rf"\n?{re.escape(header)}\n(?:- .*\n)*")
        updated = pattern.sub("\n", idx_text).strip() + "\n"
        tmp_idx = idx_path.with_suffix(".md.tmp")
        tmp_idx.write_text(updated, encoding="utf-8")
        tmp_idx.replace(idx_path)

    def review_candidate(
        self,
        candidate_id: str,
        *,
        action: str,
        expected_sha256: str,
        review_note: str = "",
        target_library_root: Path | None = None,
    ) -> dict[str, Any]:
        """Controlled admission/rejection/staleness marking with MANDATORY expected_sha256."""
        act = (action or "").strip().lower()
        if act not in ("admit", "reject", "mark_stale"):
            return {"ok": False, "error_code": "INVALID_ACTION", "error": f"Unsupported action: {action}"}
        if not str(expected_sha256 or "").strip():
            return {"ok": False, "error_code": "SHA256_REQUIRED", "error": "expected_sha256 is mandatory for review"}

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
            if expected_sha256.strip().lower() != actual_sha.lower():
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
                cand["lifecycle_state"] = _compute_lifecycle_state(cand)
                self._remove_from_index(candidate_id)
                self._save(state)
                return {"ok": True, "candidate": cand}

            if act == "mark_stale":
                cand["stale_flag"] = True
                cand["stale_reason"] = review_note or "Marked stale by Owner/QA"
                cand["reviewed_at"] = _now_iso()
                cand["lifecycle_state"] = _compute_lifecycle_state(cand)
                self._remove_from_index(candidate_id)
                self._save(state)
                return {"ok": True, "candidate": cand}

            # act == "admit": strict checks
            if cand.get("stale_flag"):
                return {"ok": False, "error_code": "STALE_CANDIDATE_BLOCKED", "error": "Cannot admit a stale candidate"}
            if cand.get("admission_status") == "REJECTED":
                return {"ok": False, "error_code": "REJECTED_CANDIDATE_BLOCKED", "error": "Cannot admit a rejected candidate"}
            if not cand.get("schema_valid") or not cand.get("knowledge_verified"):
                return {
                    "ok": False,
                    "error_code": "UNVERIFIED_CANDIDATE_BLOCKED",
                    "error": cand.get("verification_reason") or cand.get("schema_reason") or "Candidate failed verification",
                }

            lib_root = Path(target_library_root) if target_library_root else self.library_root
            entry_dir = lib_root / "harnesses" / candidate_id
            entry_dir.mkdir(parents=True, exist_ok=True)
            dst_exp = entry_dir / "EXPERIENCE.md"
            tmp_dst = entry_dir / f".EXPERIENCE.md.tmp.{os.getpid()}"
            tmp_dst.write_bytes(raw_bytes)
            tmp_dst.replace(dst_exp)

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
            cand["lifecycle_state"] = _compute_lifecycle_state(cand)
            self._save(state)
            return {"ok": True, "candidate": cand}

    def status_summary(self, *, auto_reflection_enabled: bool = True, last_watcher_error: str | None = None) -> dict[str, Any]:
        with self._lock:
            state = self._load()
            cands = list((state.get("candidates") or {}).values())
            counts: dict[str, int] = {}
            for c in cands:
                st = _compute_lifecycle_state(c)
                counts[st] = counts.get(st, 0) + 1
            return {
                "auto_reflection_enabled": auto_reflection_enabled,
                "model_driven": True,
                "auto_promote": False,
                "requires_owner_admission": True,
                "live_reflect_501_preserved": True,
                "teacher_mcp_enabled": False,
                "total_candidates": len(cands),
                "stale_candidates": sum(1 for c in cands if c.get("stale_flag")),
                "counts_by_lifecycle_state": counts,
                "reflected_sessions_count": len(state.get("reflected_sessions") or {}),
                "last_watcher_error": last_watcher_error,
                "admission_policy": {
                    "candidate_storage": str(self.cand_dir),
                    "target_library": str(self.library_root),
                    "sha256_verification_required": True,
                    "knowledge_verification_required": True,
                    "never_auto_promote_unverified": True,
                },
            }


def collect_opencode_retrieval_evidence(
    oc_url: str,
    workspace_dir: str,
    *,
    limit_sessions: int = 50,
) -> list[dict[str, Any]]:
    """Scan OpenCode sessions for verified COMPLETED read calls to Experience INDEX.md / EXPERIENCE.md."""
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
            info = m.get("info") or {}
            mid = info.get("id")
            for p in (m.get("parts") or []):
                if p.get("type") == "tool" and p.get("tool") == "read":
                    st = p.get("state") or {}
                    if st.get("status") != "completed":
                        continue
                    out_txt = str(st.get("output") or "")
                    if not out_txt.strip():
                        continue
                    fp = str((st.get("input") or {}).get("filePath") or "")
                    if ("EXPERIENCE.md" in fp) or (("harness_library" in fp or "experiences" in fp) and fp.endswith("INDEX.md")):
                        evidence.append(
                            {
                                "session_id": sid,
                                "msg_id": mid,
                                "session_title": s.get("title"),
                                "filePath": fp,
                                "retrieval_status": "RETRIEVED",
                                "output_bytes": len(out_txt.encode("utf-8")),
                            }
                        )
    return evidence
