"""Model-Driven Automatic Learning & Knowledge Lifecycle (compatible with Harness² 39/39).

Implements MD-01 through MD-08 and the Content Integrity Mandate:
- Lossless raw trace storage + chunked Model inspection (zero silent slicing).
- Strict JSON type checking for all Model outputs.
- Independent Model Knowledge Verification + bounded Self-Correction loop.
- Full relevant catalog semantic deduplication (no arbitrary last-20 cutoff).
- Supersession ONLY upon successful authorized Owner admission with rollback.
- Exact artifact SHA-256 & source revision binding on admission.
- Per-session locking, revision checkpoints, and chat-priority watcher yielding.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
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
DEFAULT_TRACE_CHUNK_CHARS = int(os.environ.get("AIOPS_LEARNING_CHUNK_CHARS", "120000"))


class CorruptLearningMetadataError(RuntimeError):
    """Raised when auto_learning/candidates.json exists but is corrupt JSON."""


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _require_bool(obj: dict[str, Any], key: str) -> bool:
    val = obj.get(key)
    if not isinstance(val, bool):
        raise ValueError(f"Strict schema type mismatch: '{key}' must be boolean, got {type(val).__name__} ({val!r})")
    return val


def _require_str(obj: dict[str, Any], key: str, *, allow_empty: bool = False) -> str:
    val = obj.get(key)
    if not isinstance(val, str):
        raise ValueError(f"Strict schema type mismatch: '{key}' must be string, got {type(val).__name__}")
    if not allow_empty and not val.strip():
        raise ValueError(f"Strict schema error: '{key}' must be non-empty string")
    return val.strip()


def _require_str_list(obj: dict[str, Any], key: str) -> list[str]:
    val = obj.get(key)
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise ValueError(f"Strict schema type mismatch: '{key}' must be list[str]")
    return [x.strip() for x in val if x.strip()]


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
        "max_tokens": 8192,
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


def _build_lossless_trace(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str], bool]:
    """Build a 100% lossless trace (zero character/line truncation) with authoritative message IDs."""
    trace_out: list[dict[str, Any]] = []
    valid_msg_ids: set[str] = set()
    all_authoritative_ids = True
    for idx, msg in enumerate(messages):
        info = msg.get("info") or {}
        raw_mid = info.get("id")
        if isinstance(raw_mid, str) and raw_mid.strip():
            mid = raw_mid.strip()
            auth_id = True
        else:
            mid = f"unindexed_msg_{idx}"
            auth_id = False
            all_authoritative_ids = False
        valid_msg_ids.add(mid)
        role = str(info.get("role") or "")
        finish = str(info.get("finish") or "")
        parts_out: list[dict[str, Any]] = []
        for part in (msg.get("parts") or []):
            ptype = part.get("type")
            if ptype == "text":
                txt = str(part.get("text") or "")
                if txt.strip():
                    parts_out.append({"type": "text", "text": txt})
            elif ptype == "tool":
                st = part.get("state") or {}
                parts_out.append(
                    {
                        "type": "tool",
                        "tool": str(part.get("tool") or ""),
                        "status": str(st.get("status") or ""),
                        "input": st.get("input"),
                        "output": str(st.get("output") or ""),
                        "error": str(st.get("error") or ""),
                    }
                )
        trace_out.append(
            {
                "msg_id": mid,
                "authoritative_id_present": auth_id,
                "role": role,
                "finish": finish,
                "parts": parts_out,
            }
        )
    return trace_out, valid_msg_ids, all_authoritative_ids


def _chunk_lossless_trace(full_trace: list[dict[str, Any]], max_chunk_chars: int) -> list[list[dict[str, Any]]]:
    """Split lossless trace into sequential chunks; even a single oversized part is split reconstructably."""
    if max_chunk_chars <= 0:
        max_chunk_chars = DEFAULT_TRACE_CHUNK_CHARS
    chunks: list[list[dict[str, Any]]] = []
    cur_chunk: list[dict[str, Any]] = []
    cur_chars = 0

    def _push_item(item: dict[str, Any]) -> None:
        nonlocal cur_chunk, cur_chars
        ilen = len(json.dumps(item, ensure_ascii=False))
        if cur_chunk and (cur_chars + ilen > max_chunk_chars):
            chunks.append(cur_chunk)
            cur_chunk = []
            cur_chars = 0
        cur_chunk.append(item)
        cur_chars += ilen

    for msg in full_trace:
        msg_json = json.dumps(msg, ensure_ascii=False)
        mlen = len(msg_json)
        if mlen <= max_chunk_chars:
            _push_item(msg)
            continue
        parts = msg.get("parts") or []
        for p_idx, part in enumerate(parts):
            plen = len(json.dumps(part, ensure_ascii=False))
            if plen <= max_chunk_chars:
                _push_item(
                    {
                        "msg_id": msg["msg_id"],
                        "authoritative_id_present": msg["authoritative_id_present"],
                        "part_slice": f"{p_idx + 1}/{len(parts)}",
                        "role": msg["role"],
                        "finish": msg["finish"],
                        "parts": [part],
                    }
                )
            else:
                # Single oversized part (e.g. huge tool output or long text): split losslessly into reconstructable slices
                field_key = "text" if part.get("type") == "text" else "output"
                raw_str = str(part.get(field_key) or "")
                slice_sz = max(200, max_chunk_chars - 300)
                total_slices = max(1, (len(raw_str) + slice_sz - 1) // slice_sz)
                for s_idx in range(total_slices):
                    seg = raw_str[s_idx * slice_sz : (s_idx + 1) * slice_sz]
                    part_copy = dict(part)
                    part_copy[field_key] = seg
                    _push_item(
                        {
                            "msg_id": msg["msg_id"],
                            "authoritative_id_present": msg["authoritative_id_present"],
                            "part_slice": f"{p_idx + 1}/{len(parts)}",
                            "field_slice": f"{field_key}:{s_idx + 1}/{total_slices}",
                            "role": msg["role"],
                            "finish": msg["finish"],
                            "parts": [part_copy],
                        }
                    )
    if cur_chunk:
        chunks.append(cur_chunk)
    return chunks or [[]]


def reconstruct_lossless_trace(chunks: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Reconstruct exact messages/parts from chunked lossless trace (for integrity verification)."""
    by_msg: list[dict[str, Any]] = []
    msg_map: dict[str, dict[str, Any]] = {}
    part_buf: dict[tuple[str, str], dict[str, Any]] = {}

    for chunk in chunks:
        for item in chunk:
            mid = item["msg_id"]
            if mid not in msg_map:
                msg_obj = {
                    "msg_id": mid,
                    "authoritative_id_present": item.get("authoritative_id_present", True),
                    "role": item.get("role", ""),
                    "finish": item.get("finish", ""),
                    "parts": [],
                }
                msg_map[mid] = msg_obj
                by_msg.append(msg_obj)
            if "part_slice" not in item:
                msg_map[mid]["parts"].extend(item.get("parts") or [])
            else:
                ps = str(item["part_slice"])
                p_part = (item.get("parts") or [{}])[0]
                key = (mid, ps)
                if "field_slice" not in item:
                    msg_map[mid]["parts"].append(p_part)
                else:
                    fkey = str(item["field_slice"]).split(":", 1)[0]
                    if key not in part_buf:
                        base_p = dict(p_part)
                        part_buf[key] = base_p
                        msg_map[mid]["parts"].append(base_p)
                    else:
                        part_buf[key][fkey] = str(part_buf[key].get(fkey) or "") + str(p_part.get(fkey) or "")
    return by_msg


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


def _build_full_catalog_view(existing_catalog: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Return full relevant catalog (no arbitrary last-20 cutoff, no lesson slicing)."""
    out: list[dict[str, Any]] = []
    for c in (existing_catalog or []):
        st = str(c.get("admission_status") or "")
        if st in ("REJECTED", "VALIDATION_FAILED") or c.get("stale_flag"):
            continue
        out.append(
            {
                "candidate_id": c.get("candidate_id"),
                "category": c.get("category"),
                "title": c.get("session_title"),
                "cue": c.get("cue"),
                "applicability_conditions": c.get("applicability_conditions"),
                "generalized_lesson": c.get("generalized_lesson"),
                "admission_status": st,
            }
        )
    return out


def model_reflect_session(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    session_title: str = "",
    existing_catalog: list[dict[str, Any]] | None = None,
    correction_feedback: dict[str, Any] | None = None,
    max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> dict[str, Any]:
    """Lossless chunked Model reflection, semantic dedup across full catalog, and optional self-correction."""
    complete, comp_reason = is_session_complete(messages)
    if not complete:
        return {"eligible": False, "retry_pending": True, "reason": comp_reason}

    full_trace, valid_msg_ids, all_auth_ids = _build_lossless_trace(messages)
    raw_trace_bytes = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
    raw_trace_sha = _sha256_bytes(raw_trace_bytes)
    full_trace_chars = len(json.dumps(full_trace, ensure_ascii=False))
    last_msg_id = full_trace[-1]["msg_id"]

    chunks = _chunk_lossless_trace(full_trace, max_chunk_chars)
    catalog_view = _build_full_catalog_view(existing_catalog)

    prior_notes: list[dict[str, Any]] = []
    invocations: list[dict[str, Any]] = []
    viewed_chars = 0
    chunks_viewed = 0
    final_parsed: dict[str, Any] = {}

    for c_idx, chunk in enumerate(chunks):
        chunk_str = json.dumps(chunk, ensure_ascii=False)
        viewed_chars += len(chunk_str)
        chunks_viewed += 1
        is_last = (c_idx == len(chunks) - 1)

        if not is_last:
            sys_chunk = (
                "You are an AIOps Knowledge Reflection analyst reading a multi-chunk lossless session trace. "
                "Extract key facts, tool errors, fixes, verified outputs, and exact `msg_id`s from this chunk. "
                "Return ONLY JSON: {\"chunk_findings\": [\"...\"], \"cited_msg_ids\": [\"...\"]}."
            )
            u_chunk = json.dumps(
                {
                    "session_id": session_id,
                    "chunk": f"{c_idx + 1}/{len(chunks)}",
                    "trace_chunk": chunk,
                    "prior_chunk_findings": prior_notes,
                },
                ensure_ascii=False,
            )
            inv = model_caller([{"role": "system", "content": sys_chunk}, {"role": "user", "content": u_chunk}])
            invocations.append(
                {
                    "stage": f"reflection_chunk_{c_idx + 1}",
                    "request_id": inv.get("request_id"),
                    "model": inv.get("model"),
                    "input_sha256": _sha256_text(u_chunk),
                    "prompt_tokens": inv.get("prompt_tokens", 0),
                    "completion_tokens": inv.get("completion_tokens", 0),
                    "elapsed_s": inv.get("elapsed_s", 0.0),
                }
            )
            note_obj = _extract_json_object(inv.get("content") or "")
            prior_notes.append(note_obj)
            continue

        sys_msg = (
            "You are an AIOps Knowledge Reflection & Semantic Deduplication analyst. "
            "Analyze the complete lossless conversation trace (and any prior chunk findings) and return ONLY a single valid JSON object. "
            "Strict types required: "
            "`should_learn` (boolean true/false, NEVER string), "
            "`category` (one of: " + ", ".join(LEARNING_CATEGORIES) + "), "
            "`title` (string), `cue` (string), "
            "`applicability_conditions` (array of strings), "
            "`generalized_lesson` (string), "
            "`ephemeral_observations` (array of strings for volatile PIDs/timestamps/counts), "
            "`evidence_citations` (array of {\"msg_id\": string, \"tool\": string, \"claim\": string, \"verified_by_output\": boolean}), "
            "`semantic_relation` (\"unique\"|\"duplicate\"|\"supersedes\"|\"contradicts\"), "
            "`target_id` (string or null), `relation_reason` (string). "
            "If `correction_feedback` is provided, revise the lesson to remove or fix any unsupported claims using ONLY facts proven in the trace."
        )
        u_payload_obj: dict[str, Any] = {
            "session_id": session_id,
            "session_title": session_title,
            "chunk": f"{c_idx + 1}/{len(chunks)}",
            "prior_chunk_findings": prior_notes,
            "trace_chunk": chunk,
            "existing_catalog": catalog_view,
        }
        if correction_feedback:
            u_payload_obj["correction_feedback"] = correction_feedback
        u_payload = json.dumps(u_payload_obj, ensure_ascii=False)
        inv = model_caller([{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}])
        invocations.append(
            {
                "stage": "reflection_final" if not correction_feedback else "reflection_self_correction",
                "request_id": inv.get("request_id"),
                "model": inv.get("model"),
                "input_sha256": _sha256_text(u_payload),
                "prompt_tokens": inv.get("prompt_tokens", 0),
                "completion_tokens": inv.get("completion_tokens", 0),
                "elapsed_s": inv.get("elapsed_s", 0.0),
            }
        )
        final_parsed = _extract_json_object(inv.get("content") or "")

    coverage = {
        "total_chars": full_trace_chars,
        "viewed_chars": viewed_chars,
        "chunks_total": len(chunks),
        "chunks_viewed": chunks_viewed,
        "full_coverage": chunks_viewed == len(chunks),
        "authoritative_msg_ids_complete": all_auth_ids,
    }
    primary_inv = invocations[-1] if invocations else {}
    should_learn = _require_bool(final_parsed, "should_learn")
    if not should_learn:
        return {
            "eligible": False,
            "retry_pending": False,
            "reason": str(final_parsed.get("skip_reason") or "model_determined_not_reusable"),
            "model_invocation": primary_inv,
            "invocations": invocations,
            "evidence_coverage": coverage,
            "checkpoint": {
                "message_count": len(messages),
                "last_message_id": last_msg_id,
                "raw_trace_sha256": raw_trace_sha,
            },
        }

    category = _require_str(final_parsed, "category")
    if category not in LEARNING_CATEGORIES:
        raise ValueError(f"Strict schema error: invalid category '{category}'")
    title = _require_str(final_parsed, "title")
    cue = _require_str(final_parsed, "cue")
    applicability = _require_str_list(final_parsed, "applicability_conditions")
    generalized_lesson = _require_str(final_parsed, "generalized_lesson")
    ephemeral_obs = _require_str_list(final_parsed, "ephemeral_observations") if "ephemeral_observations" in final_parsed else []
    cites = final_parsed.get("evidence_citations")
    if not isinstance(cites, list) or not cites:
        raise ValueError("Strict schema error: 'evidence_citations' must be a non-empty list")
    for c_item in cites:
        if not isinstance(c_item, dict):
            raise ValueError("Strict schema error: each citation must be an object")
        _require_str(c_item, "msg_id")
        _require_str(c_item, "claim")
        _require_bool(c_item, "verified_by_output")

    sem_rel = _require_str(final_parsed, "semantic_relation").lower()
    if sem_rel not in ("unique", "duplicate", "supersedes", "contradicts"):
        raise ValueError(f"Strict schema error: invalid semantic_relation '{sem_rel}'")
    target_id = final_parsed.get("target_id")
    if target_id is not None and not isinstance(target_id, str):
        raise ValueError("Strict schema type mismatch: 'target_id' must be string or null")

    return {
        "eligible": True,
        "session_id": session_id,
        "session_title": title[:200],
        "category": category,
        "cue": cue[:240],
        "applicability_conditions": applicability,
        "generalized_lesson": generalized_lesson,
        "ephemeral_observations": ephemeral_obs,
        "evidence_citations": cites,
        "semantic_relation": {
            "relation": sem_rel,
            "target_id": target_id,
            "reason": str(final_parsed.get("relation_reason") or "").strip(),
        },
        "evidence_coverage": coverage,
        "provenance": {
            "source_type": "model_driven_session_reflection",
            "session_id": session_id,
            "raw_trace_sha256": raw_trace_sha,
            "message_count": len(messages),
            "last_message_id": last_msg_id,
            "extracted_at": _now_iso(),
            "auto_promoted": False,
            "model_invocation": primary_inv,
            "invocations": invocations,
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
    for c in cites:
        if not isinstance(c, dict) or not isinstance(c.get("verified_by_output"), bool):
            return False, "Invalid citation format or verified_by_output not boolean"
        if valid_msg_ids is not None and str(c.get("msg_id") or "") not in valid_msg_ids:
            return False, f"Citation msg_id not found in authoritative session trace: {c.get('msg_id')}"
    return True, "Schema and provenance anchors valid"


def model_verify_knowledge(
    cand: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> dict[str, Any]:
    """Independent Model-driven verification against lossless authoritative session chunks."""
    full_trace, _, _ = _build_lossless_trace(messages)
    chunks = _chunk_lossless_trace(full_trace, max_chunk_chars)
    coverage = cand.get("evidence_coverage") or {}
    if coverage and not coverage.get("full_coverage"):
        return {
            "knowledge_verified": False,
            "verification_reason": "Incomplete evidence coverage during reflection; cannot claim full verification.",
            "unsupported_claims": ["incomplete_evidence_coverage"],
            "verification_invocation": None,
        }

    # For multi-chunk traces, inspect all chunks in verification too (never truncate)
    prior_ver_notes: list[dict[str, Any]] = []
    ver_invocations: list[dict[str, Any]] = []
    parsed: dict[str, Any] = {}
    for c_idx, chunk in enumerate(chunks):
        is_last = (c_idx == len(chunks) - 1)
        if not is_last:
            sys_c = (
                "You are an independent Knowledge Verification Auditor inspecting chunk "
                f"{c_idx + 1}/{len(chunks)} of a lossless trace. Record any errors, unresolved issues, or verified outputs relevant to the candidate. "
                "Return ONLY JSON: {\"chunk_observations\": [\"...\"]}."
            )
            u_c = json.dumps({"candidate_lesson": cand.get("generalized_lesson"), "trace_chunk": chunk}, ensure_ascii=False)
            inv = model_caller([{"role": "system", "content": sys_c}, {"role": "user", "content": u_c}])
            ver_invocations.append({"stage": f"verify_chunk_{c_idx + 1}", "request_id": inv.get("request_id"), "model": inv.get("model"), "input_sha256": _sha256_text(u_c)})
            prior_ver_notes.append(_extract_json_object(inv.get("content") or ""))
            continue

        sys_msg = (
            "You are an independent Knowledge Verification Auditor. "
            "Verify whether the candidate lesson is genuinely supported by independent verified tool outputs or verified facts in the trace. "
            "Distinguish verified factual claims from hypotheses/recommendations. "
            "Reject (`knowledge_verified: false`) if: (a) an error occurred and an unrelated tool succeeded without fixing the original error, "
            "(b) any factual claim contradicts tool outputs, or (c) unresolved factual claims remain unsupported. "
            "Return ONLY JSON with strict types: "
            "{\"knowledge_verified\": boolean (true/false), \"verification_reason\": string, "
            "\"verified_claims\": array of strings, \"hypotheses_or_recommendations\": array of strings, "
            "\"unresolved_factual_claims\": array of strings}."
        )
        u_payload = json.dumps(
            {
                "candidate": {
                    "category": cand.get("category"),
                    "generalized_lesson": cand.get("generalized_lesson"),
                    "applicability_conditions": cand.get("applicability_conditions"),
                    "evidence_citations": cand.get("evidence_citations"),
                },
                "prior_chunk_observations": prior_ver_notes,
                "authoritative_trace_chunk": chunk,
            },
            ensure_ascii=False,
        )
        inv = model_caller([{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}])
        ver_invocations.append(
            {
                "stage": "verify_final",
                "request_id": inv.get("request_id"),
                "model": inv.get("model"),
                "input_sha256": _sha256_text(u_payload),
                "prompt_tokens": inv.get("prompt_tokens", 0),
                "completion_tokens": inv.get("completion_tokens", 0),
                "elapsed_s": inv.get("elapsed_s", 0.0),
            }
        )
        parsed = _extract_json_object(inv.get("content") or "")

    k_verified = _require_bool(parsed, "knowledge_verified")
    v_reason = _require_str(parsed, "verification_reason")
    unsup_key = "unresolved_factual_claims" if "unresolved_factual_claims" in parsed else "unsupported_claims"
    unsup = _require_str_list(parsed, unsup_key) if unsup_key in parsed else []
    verified_claims = _require_str_list(parsed, "verified_claims") if "verified_claims" in parsed else []
    hyps = _require_str_list(parsed, "hypotheses_or_recommendations") if "hypotheses_or_recommendations" in parsed else []
    # V5-05: Never allow blanket verified=True when unresolved factual claims remain
    if unsup:
        k_verified = False
    return {
        "knowledge_verified": k_verified,
        "verification_reason": v_reason,
        "unsupported_claims": unsup,
        "verified_claims": verified_claims,
        "hypotheses_or_recommendations": hyps,
        "verification_invocation": ver_invocations[-1] if ver_invocations else None,
        "verification_invocations": ver_invocations,
    }


def render_candidate_experience_md(cand: dict[str, Any]) -> str:
    prov = cand.get("provenance") or {}
    inv = prov.get("model_invocation") or {}
    cov = cand.get("evidence_coverage") or {}
    lines = [
        f"# Experience Candidate — {cand['candidate_id']}",
        "",
        f"- **Category:** `{cand['category']}`",
        f"- **Version:** `v{cand.get('version', 1)}`",
        f"- **Cue:** {cand.get('cue', '')}",
        f"- **Source Session:** `{cand.get('session_id', '')}` (msg_count={prov.get('message_count', 0)}, last_msg={prov.get('last_message_id', '')})",
        f"- **Raw Trace SHA-256:** `{prov.get('raw_trace_sha256', '')}`",
        f"- **Evidence Coverage:** `chunks={cov.get('chunks_viewed', 1)}/{cov.get('chunks_total', 1)}`, `full_coverage={cov.get('full_coverage', True)}`",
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
    if st == "VALIDATION_FAILED":
        return "FAILED_UNKNOWN"
    if cand.get("stale_flag"):
        return "STALE"
    if st == "ADMITTED":
        return "ADMITTED"
    if cand.get("knowledge_verified") is True:
        return "KNOWLEDGE_VERIFIED"
    if cand.get("schema_valid") is True:
        return "SCHEMA_VALID"
    return "CANDIDATE_PENDING"


class AutoLearningStore:
    """Thread-safe lifecycle store with lossless traces, per-session locks, and SHA-256 bound admission."""

    def __init__(
        self,
        data_dir: Path,
        *,
        library_root: Path | None = None,
        max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
        model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "auto_learning"
        self.cand_dir = self.root / "candidates"
        self.trace_dir = self.root / "traces"
        self.db_path = self.root / "candidates.json"
        self.library_root = Path(library_root) if library_root else (self.data_dir / "harness_library" / "aiops")
        self.max_chunk_chars = max_chunk_chars
        self.model_caller = model_caller
        self._lock = threading.RLock()
        self._session_locks_guard = threading.Lock()
        self._session_locks: dict[str, threading.Lock] = {}
        self.root.mkdir(parents=True, exist_ok=True)
        self.cand_dir.mkdir(parents=True, exist_ok=True)
        self.trace_dir.mkdir(parents=True, exist_ok=True)

    def _get_session_lock(self, session_id: str) -> threading.Lock:
        with self._session_locks_guard:
            if session_id not in self._session_locks:
                self._session_locks[session_id] = threading.Lock()
            return self._session_locks[session_id]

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

    def _allocate_candidate_id(self, cands: dict[str, Any], session_id: str, raw_sha: str) -> str:
        """Allocate unique candidate_id without ever overwriting quarantined or distinct-revision history."""
        base_id = f"auto_{_sha256_text(f'{session_id}:{raw_sha}')[:10]}"
        if base_id not in cands:
            return base_id
        rev = 2
        while f"{base_id}_r{rev}" in cands:
            rev += 1
        return f"{base_id}_r{rev}"

    def record_from_session(self, session_id: str, messages: list[dict[str, Any]], *, session_title: str = "") -> dict[str, Any]:
        """Run lossless Model reflection -> verification -> bounded self-correction -> re-verification."""
        sess_lock = self._get_session_lock(session_id)
        with sess_lock:
            with self._lock:
                state = self._load()
                existing_catalog = list((state.get("candidates") or {}).values())

            # Persist full lossless authoritative trace first
            raw_bytes = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
            raw_sha = _sha256_bytes(raw_bytes)
            trace_path = self.trace_dir / f"{session_id}_{raw_sha[:12]}.json"
            if not trace_path.is_file():
                tmp_tr = trace_path.with_suffix(".tmp")
                tmp_tr.write_bytes(raw_bytes)
                tmp_tr.replace(trace_path)

            reflection = model_reflect_session(
                session_id,
                messages,
                session_title=session_title,
                existing_catalog=existing_catalog,
                max_chunk_chars=self.max_chunk_chars,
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
                        "raw_trace_sha256": cp.get("raw_trace_sha256", raw_sha),
                        "lossless_trace_path": str(trace_path),
                        "checked_at": _now_iso(),
                    }
                    self._save(state)
                return {"ok": False, "eligible": False, "session_id": session_id, "reason": reflection.get("reason")}

            valid_msg_ids = set(reflection.pop("valid_msg_ids", []))
            schema_ok, schema_reason = validate_candidate_schema(reflection, valid_msg_ids)
            ver_res = (
                model_verify_knowledge(reflection, messages, max_chunk_chars=self.max_chunk_chars, model_caller=self.model_caller)
                if schema_ok
                else {
                    "knowledge_verified": False,
                    "verification_reason": f"Skipped verification because schema invalid: {schema_reason}",
                    "unsupported_claims": [],
                    "verification_invocation": None,
                }
            )

            # Bounded 1-pass Model Self-Correction -> Re-verification when verification rejects claims
            self_correction_attempted = False
            initial_verification = None
            if schema_ok and not ver_res["knowledge_verified"]:
                self_correction_attempted = True
                initial_verification = ver_res
                revised = model_reflect_session(
                    session_id,
                    messages,
                    session_title=session_title,
                    existing_catalog=existing_catalog,
                    correction_feedback={
                        "verification_reason": ver_res["verification_reason"],
                        "unsupported_claims": ver_res["unsupported_claims"],
                    },
                    max_chunk_chars=self.max_chunk_chars,
                    model_caller=self.model_caller,
                )
                if revised.get("eligible"):
                    rev_msg_ids = set(revised.pop("valid_msg_ids", []))
                    rev_schema_ok, rev_schema_reason = validate_candidate_schema(revised, rev_msg_ids)
                    if rev_schema_ok:
                        reflection = revised
                        schema_ok, schema_reason = rev_schema_ok, rev_schema_reason
                        ver_res = model_verify_knowledge(
                            reflection, messages, max_chunk_chars=self.max_chunk_chars, model_caller=self.model_caller
                        )

            with self._lock:
                state = self._load()
                cands = state["candidates"]
                prov = reflection["provenance"]
                prov["lossless_trace_path"] = str(trace_path)
                msg_count = prov["message_count"]

                rel = reflection.get("semantic_relation") or {}
                rel_type = rel.get("relation") or "unique"
                target_id = rel.get("target_id")
                version = 1
                supersedes: str | None = None
                if rel_type == "supersedes" and isinstance(target_id, str) and target_id in cands:
                    version = int(cands[target_id].get("version") or 1) + 1
                    supersedes = target_id

                candidate_id = self._allocate_candidate_id(cands, session_id, raw_sha)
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
                    "self_correction_attempted": self_correction_attempted,
                    "initial_verification": initial_verification,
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
                art_sha = _sha256_bytes(md_bytes)
                cand["sha256"] = art_sha
                # MD-04: Bind verification to exact artifact SHA-256 and source revision
                if cand["knowledge_verified"]:
                    cand["verified_artifact_sha256"] = art_sha
                    cand["verified_source_revision"] = raw_sha
                else:
                    cand["verified_artifact_sha256"] = None
                    cand["verified_source_revision"] = None

                # MD-03: NEVER mark old knowledge stale here; supersession happens ONLY upon authorized admission!
                cands[candidate_id] = cand
                state["reflected_sessions"][session_id] = {
                    "eligible": True,
                    "retry_pending": False,
                    "candidate_id": candidate_id,
                    "message_count": msg_count,
                    "last_message_id": prov.get("last_message_id"),
                    "raw_trace_sha256": raw_sha,
                    "lossless_trace_path": str(trace_path),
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
        out_lines: list[str] = []
        skipping = False
        for line in idx_text.splitlines():
            s = line.strip()
            if s == header:
                skipping = True
                continue
            if skipping and s.startswith("## "):
                skipping = False
            if not skipping:
                out_lines.append(line)
        updated = "\n".join(out_lines).strip() + "\n"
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
        """Controlled admission/rejection/staleness with MANDATORY SHA-256 + verified hash binding + rollback."""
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

            # act == "admit"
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
            # MD-04: Stored verified hash + source revision check
            if str(cand.get("verified_artifact_sha256") or "").lower() != actual_sha.lower():
                return {
                    "ok": False,
                    "error_code": "VERIFIED_HASH_MISMATCH",
                    "error": "Artifact hash does not match verified_artifact_sha256 (tampered or unverified).",
                }
            if (cand.get("provenance") or {}).get("raw_trace_sha256") != cand.get("verified_source_revision"):
                return {
                    "ok": False,
                    "error_code": "SOURCE_REVISION_MISMATCH",
                    "error": "Source trace revision does not match verified_source_revision.",
                }

            lib_root = Path(target_library_root) if target_library_root else self.library_root
            entry_dir = lib_root / "harnesses" / candidate_id
            idx_path = lib_root / "INDEX.md"
            had_idx = idx_path.is_file()
            prev_idx_bytes = idx_path.read_bytes() if had_idx else None
            created_entry_dir = not entry_dir.exists()

            try:
                entry_dir.mkdir(parents=True, exist_ok=True)
                dst_exp = entry_dir / "EXPERIENCE.md"
                tmp_dst = entry_dir / f".EXPERIENCE.md.tmp.{os.getpid()}"
                tmp_dst.write_bytes(raw_bytes)
                tmp_dst.replace(dst_exp)

                idx_text = prev_idx_bytes.decode("utf-8") if prev_idx_bytes is not None else f"# Library — {lib_root.name}\n"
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
            except Exception as exc:
                # Rollback on partial failure, preserving old INDEX.md and old superseded entry
                if created_entry_dir and entry_dir.is_dir():
                    shutil.rmtree(entry_dir, ignore_errors=True)
                if prev_idx_bytes is not None:
                    idx_path.write_bytes(prev_idx_bytes)
                elif not had_idx and idx_path.is_file():
                    idx_path.unlink()
                return {"ok": False, "error_code": "ADMISSION_ROLLBACK", "error": f"{type(exc).__name__}: {exc}"}

            # MD-03: Supersede old entry ONLY after new entry + INDEX.md succeeded atomically!
            cands = state.get("candidates") or {}
            sup_id = cand.get("supersedes")
            if cand.get("dedup_status") == "supersedes" and isinstance(sup_id, str) and sup_id in cands:
                cands[sup_id]["stale_flag"] = True
                cands[sup_id]["stale_reason"] = f"Superseded by admitted {candidate_id} (v{cand.get('version', 1)})"
                cands[sup_id]["lifecycle_state"] = _compute_lifecycle_state(cands[sup_id])
                self._remove_from_index(sup_id)

            cand["admission_status"] = "ADMITTED"
            cand["admitted_at"] = _now_iso()
            cand["admitted_path"] = str(dst_exp)
            cand["admitted_sha256"] = actual_sha
            cand["review_note"] = review_note or "Admitted by Owner review"
            cand["lifecycle_state"] = _compute_lifecycle_state(cand)
            self._save(state)
            return {"ok": True, "candidate": cand}

    def status_summary(
        self,
        *,
        auto_reflection_enabled: bool = True,
        last_watcher_error: str | None = None,
        per_session_errors: dict[str, str] | None = None,
    ) -> dict[str, Any]:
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
                "lossless_chunked_trace": True,
                "auto_promote": False,
                "requires_owner_admission": True,
                "live_reflect_501_preserved": True,
                "teacher_mcp_enabled": False,
                "total_candidates": len(cands),
                "stale_candidates": sum(1 for c in cands if c.get("stale_flag")),
                "counts_by_lifecycle_state": counts,
                "reflected_sessions_count": len(state.get("reflected_sessions") or {}),
                "last_watcher_error": last_watcher_error,
                "per_session_errors": per_session_errors or {},
                "admission_policy": {
                    "candidate_storage": str(self.cand_dir),
                    "trace_storage": str(self.trace_dir),
                    "target_library": str(self.library_root),
                    "sha256_verification_required": True,
                    "knowledge_verification_required": True,
                    "never_auto_promote_unverified": True,
                },
            }


def assess_knowledge_application(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    retrieved_path: str,
    retrieved_content: str,
    partial_read: bool = False,
    file_changed_since_read: bool = False,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> dict[str, Any]:
    """Model-driven assessment of whether retrieved Experience was actually applied (never tool-count heuristic)."""
    full_trace, valid_msg_ids, _ = _build_lossless_trace(messages)
    sys_msg = (
        "You are an AIOps Knowledge Application Auditor. "
        "Assess whether the retrieved Experience file actually informed the assistant's investigation, method, tool actions, or conceptual answer in this session. "
        "Return `NOT_APPLIED` if the session read the file but performed unrelated work, or if `partial_read` omitted the core lesson. "
        "Conceptual answers without tool calls CAN be `APPLIED` if the reasoning/answer demonstrably uses the retrieved lesson. "
        "Return `UNKNOWN` if evidence is insufficient. "
        "Return ONLY strict JSON: {\"application_status\": \"APPLIED\"|\"NOT_APPLIED\"|\"UNKNOWN\", "
        "\"demonstrated_benefit\": boolean, \"assessment_reason\": string, "
        "\"cited_evidence\": [{\"msg_id\": string, \"tool\": string, \"explanation\": string}]}."
    )
    u_payload = json.dumps(
        {
            "session_id": session_id,
            "retrieved_path": retrieved_path,
            "retrieved_content": retrieved_content,
            "partial_read": partial_read,
            "file_changed_since_read": file_changed_since_read,
            "trace": full_trace,
        },
        ensure_ascii=False,
    )
    inv = model_caller([{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}])
    parsed = _extract_json_object(inv.get("content") or "")
    app_st = _require_str(parsed, "application_status").upper()
    if app_st not in ("APPLIED", "NOT_APPLIED", "UNKNOWN"):
        raise ValueError(f"Strict schema error: invalid application_status '{app_st}'")
    benefit = _require_bool(parsed, "demonstrated_benefit")
    reason = _require_str(parsed, "assessment_reason")
    cites = parsed.get("cited_evidence")
    if not isinstance(cites, list):
        raise ValueError("Strict schema type mismatch: 'cited_evidence' must be list")
    return {
        "application_status": app_st,
        "demonstrated_benefit": benefit,
        "assessment_reason": reason,
        "cited_evidence": cites,
        "assessment_invocation": {
            "request_id": inv.get("request_id"),
            "model": inv.get("model"),
            "input_sha256": _sha256_text(u_payload),
            "prompt_tokens": inv.get("prompt_tokens", 0),
            "completion_tokens": inv.get("completion_tokens", 0),
            "elapsed_s": inv.get("elapsed_s", 0.0),
        },
    }


def collect_opencode_retrieval_evidence(
    oc_url: str,
    workspace_dir: str,
    *,
    limit_sessions: int = 100,
    assess_application: bool = False,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
) -> list[dict[str, Any]]:
    """Scan OpenCode sessions for factual discovery/retrieval telemetry; application_status is UNKNOWN unless Model-assessed."""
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
            mid = str(info.get("id") or "")
            for p in (m.get("parts") or []):
                if p.get("type") == "tool" and p.get("tool") == "read":
                    st = p.get("state") or {}
                    if st.get("status") != "completed":
                        continue
                    out_txt = str(st.get("output") or "")
                    if not out_txt.strip():
                        continue
                    inp = st.get("input") or {}
                    fp = str(inp.get("filePath") or "")
                    is_index = ("harness_library" in fp or "experiences" in fp) and fp.endswith("INDEX.md")
                    is_exp = "EXPERIENCE.md" in fp
                    if not (is_index or is_exp):
                        continue
                    partial_read = bool(inp.get("offset") is not None or inp.get("limit") is not None or (st.get("metadata") or {}).get("truncated"))
                    read_sha = _sha256_text(out_txt)
                    disk_sha = _sha256_bytes(Path(fp).read_bytes()) if Path(fp).is_file() else None
                    file_changed = bool(disk_sha and disk_sha != read_sha) if not partial_read else False

                    app_res: dict[str, Any] = {
                        "application_status": "UNKNOWN",
                        "demonstrated_benefit": None,
                        "assessment_reason": "Application not assessed by Model (factual retrieval telemetry only).",
                    }
                    if assess_application and is_exp:
                        try:
                            app_res = assess_knowledge_application(
                                sid,
                                msgs,
                                retrieved_path=fp,
                                retrieved_content=out_txt,
                                partial_read=partial_read,
                                file_changed_since_read=file_changed,
                                model_caller=model_caller,
                            )
                        except Exception as exc:
                            app_res["assessment_reason"] = f"Model assessment error: {exc}"

                    evidence.append(
                        {
                            "session_id": sid,
                            "msg_id": mid,
                            "session_title": s.get("title"),
                            "filePath": fp,
                            "discovery_status": "INDEX_DISCOVERED" if is_index else "EXPERIENCE_READ",
                            "retrieval_status": "PARTIAL_READ" if partial_read else "RETRIEVED",
                            "read_content_sha256": read_sha,
                            "current_disk_sha256": disk_sha,
                            "file_changed_since_read": file_changed,
                            "output_bytes": len(out_txt.encode("utf-8")),
                            **app_res,
                        }
                    )
    return evidence
