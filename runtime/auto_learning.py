"""Model-Driven Automatic Learning & Knowledge Lifecycle (V6 Target Closure).

Implements V6-01 through V6-07:
- V6-01: Persistent revision-based Application Assessment (never inferred on GET).
- V6-02: Write-ahead transaction journal (tx_journal.json) + atomic rollback + crash recovery.
- V6-03: Re-compute actual lossless raw trace SHA-256 on disk before admission.
- V6-04: 100% lossless trace preservation (all info fields, all parts, reasoning, attachments, metadata)
         + reconstructable chunking for oversized input/output/error/metadata/text.
- V6-05: Artifact revision provenance distinguishing tool_output_sha256 vs artifact_content_sha256 vs disk.
- V6-06: Backend validation of Model-cited msg_id/part_id/tool/chronology in Application Assessment.
- V6-07: Full-request context budget calculation (system + catalog + evidence + output reserve).
"""
from __future__ import annotations

import base64
import copy
from collections import deque
import hashlib
import inspect
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings
from pathlib import Path
from typing import Any, Callable

from runtime.artifact_provenance import (
    _normalize_lf_no_trailing,
    compare_artifact_read_to_disk,
    load_read_snapshot,
    parse_opencode_read_output,
)
from runtime.qwen4_tokenizer import count_chat_tokens, get_runtime_context_capability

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
DEFAULT_TRACE_CHUNK_CHARS = int(os.environ.get("AIOPS_LEARNING_CHUNK_CHARS", "48000"))
DEFAULT_STRATA_CALL_TIMEOUT_S = int(os.environ.get("AIOPS_STRATA_CALL_TIMEOUT_S", "900"))
DEFAULT_CONTEXT_BUDGET_CHARS = int(os.environ.get("AIOPS_LEARNING_CONTEXT_CHARS", "400000"))
DEFAULT_OUTPUT_RESERVE_CHARS = 32768


class StrataCallTimeoutError(TimeoutError):
    """Raised when a Strata model invocation times out and may be retried via smaller lossless chunks."""


class CorruptLearningMetadataError(RuntimeError):
    """Raised when auto_learning/candidates.json or tx_journal.json is corrupt."""


class InvalidModelOutputError(ValueError):
    """Raised when model output is empty, non-JSON, or fails strict schema validation (distinct from transport/cancel/length)."""

    def __init__(self, message: str, *, error_kind: str = "invalid_json") -> None:
        self.error_kind = error_kind
        super().__init__(message)


class ContextBudgetExceededError(RuntimeError):
    """Raised at the unified Model invocation boundary when full request exceeds context budget."""

    def __init__(self, budget: dict[str, Any], stage: str) -> None:
        self.budget = budget
        self.stage = stage
        super().__init__(
            f"context_budget_exceeded at {stage}: {budget.get('tokens')} > {budget.get('available_input_tokens')} "
            f"(limit={budget.get('context_limit')}, reserve={budget.get('output_reserve')}, mode={budget.get('mode')})"
        )


def _adaptive_max_tokens_for_stage(stage: str) -> int:
    st = str(stage or "").lower()
    if "_chunk_" in st:
        return 4096
    if st in ("reflection_final", "reflection_self_correction", "verify_final", "json_repair"):
        return 8192
    return 16384


def _invoke_model_with_budget(
    model_caller: Callable[..., dict[str, Any]],
    messages: list[dict[str, str]],
    *,
    stage: str,
    max_tokens: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Shared Model invocation wrapper: enforces full-request token budget + output reserve and catches real HTTP 400 overflow."""
    eff_max = max_tokens if max_tokens is not None else _adaptive_max_tokens_for_stage(stage)
    try:
        cap = get_runtime_context_capability()
    except Exception:
        cap = {"context_limit": 262144, "output_reserve": 16384}
    context_limit = int(cap.get("context_limit") or 262144)
    output_reserve = max(int(cap.get("output_reserve") or 0), int(eff_max))
    available_input = max(512, context_limit - output_reserve)
    try:
        budget = dict(count_chat_tokens(messages))
    except Exception:
        budget = {"mode": "UNKNOWN", "tokens": 0}
    budget.setdefault("mode", "UNKNOWN")
    budget["context_limit"] = context_limit
    budget["output_reserve"] = output_reserve
    budget["available_input_tokens"] = available_input
    if budget.get("mode") == "EXACT" and int(budget.get("tokens") or 0) > available_input:
        raise ContextBudgetExceededError(budget, stage)
    call_kwargs: dict[str, Any] = {}
    try:
        sig = inspect.signature(model_caller)
        if "max_tokens" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
            call_kwargs["max_tokens"] = eff_max
    except Exception:
        pass
    try:
        inv = model_caller(messages, **call_kwargs)
        return inv, budget
    except (ContextBudgetExceededError, StrataCallTimeoutError):
        raise
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if exc.code == 400 and ("context" in body.lower() or "exceeds" in body.lower()):
            b = dict(budget)
            b["runtime_overflow_error"] = body
            b["runtime_overflow_error_sha256"] = _sha256_text(body)
            raise ContextBudgetExceededError(b, stage) from exc
        raise
    except TimeoutError as exc:
        raise StrataCallTimeoutError(str(exc) or "model_call_timed_out") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError) or "timed out" in str(exc.reason).lower():
            raise StrataCallTimeoutError(str(exc.reason)) from exc
        raise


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


def _strip_trailing_commas_outside_strings(txt: str) -> str:
    """Remove trailing commas before '}' or ']' ONLY outside JSON string literals."""
    out: list[str] = []
    in_str = False
    esc = False
    n = len(txt)
    i = 0
    while i < n:
        ch = txt[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and txt[j] in " \t\r\n":
                j += 1
            if j < n and txt[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_think_outside_json(txt: str) -> str:
    """Strip <think>...</think> reasoning blocks ONLY outside JSON string literals."""
    out: list[str] = []
    in_str = False
    esc = False
    n = len(txt)
    i = 0
    while i < n:
        if not in_str and txt.startswith("<think>", i):
            end_idx = txt.find("</think>", i + 7)
            if end_idx != -1:
                i = end_idx + 8
                continue
        ch = txt[i]
        out.append(ch)
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        i += 1
    return "".join(out)


def _extract_json_object(raw_text: str, *, expected_keys: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Parse an outer JSON object from model output without mutating string contents."""
    txt = _strip_think_outside_json((raw_text or "").strip()).strip()
    if txt.startswith("```"):
        lines = txt.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    cleaned_full = _strip_trailing_commas_outside_strings(txt)
    for candidate in (txt, cleaned_full):
        try:
            obj = json.loads(candidate)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    decoder = json.JSONDecoder()
    candidates: list[tuple[int, dict[str, Any]]] = []
    for source in (txt, cleaned_full):
        idx = 0
        while idx < len(source):
            pos = source.find("{", idx)
            if pos == -1:
                break
            try:
                obj, end_pos = decoder.raw_decode(source, pos)
                if isinstance(obj, dict):
                    candidates.append((end_pos - pos, obj))
                    idx = max(pos + 1, end_pos)
                    continue
            except Exception:
                pass
            idx = pos + 1
        if candidates:
            break
    if candidates:
        if expected_keys:
            matching = [c for c in candidates if any(k in c[1] for k in expected_keys)]
            if matching:
                matching.sort(key=lambda c: c[0], reverse=True)
                return matching[0][1]
        candidates.sort(key=lambda c: c[0], reverse=True)
        return candidates[0][1]
    raise ValueError("Model output did not contain a valid JSON object")


class OutputLengthExceededError(ValueError):
    """Raised when model output is truncated at finish_reason=length; triggers chunk splitting when recoverable."""


class WatcherYieldRequested(RuntimeError):
    """Raised when background learning yields cooperatively to foreground chat between chunks/stages."""


def _validate_model_invocation_output(
    inv: dict[str, Any],
    *,
    required_list_key: str | None = None,
    expected_keys: tuple[str, ...] | None = None,
    schema_validator: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Validate model invocation did not truncate/cancel, has valid finish_reason, and returned a schema-valid JSON object."""
    raw_fr = inv.get("finish_reason") if "finish_reason" in inv else inv.get("finish")
    if ("finish_reason" in inv or "raw_response" in inv) and (raw_fr is None or not str(raw_fr).strip()):
        raise InvalidModelOutputError("Missing finish_reason in model response", error_kind="invalid_json")
    finish = str(raw_fr or "").strip().lower()
    if finish == "length":
        raise OutputLengthExceededError("Model output truncated or incomplete (finish_reason=length)")
    if finish in ("cancel", "cancelled", "aborted", "error"):
        raise ValueError(f"Model output truncated or incomplete (finish_reason={finish})")
    if finish and finish not in ("stop", "tool_calls", "end_turn"):
        raise InvalidModelOutputError(f"Unexpected model finish_reason={finish}", error_kind="invalid_json")
    raw_content = str(inv.get("content") or "")
    if not raw_content.strip():
        raise InvalidModelOutputError("Invalid or empty chunk model output", error_kind="empty_output")
    try:
        obj = _extract_json_object(raw_content, expected_keys=expected_keys)
    except ValueError as ej_exc:
        raise InvalidModelOutputError(str(ej_exc), error_kind="invalid_json") from ej_exc
    if not obj:
        raise InvalidModelOutputError("Model output did not contain a valid JSON object", error_kind="invalid_json")
    if expected_keys:
        for ek in expected_keys:
            if ek not in obj:
                raise InvalidModelOutputError(f"Strict schema error: missing expected key '{ek}'", error_kind="schema_invalid")
    if required_list_key is not None:
        if required_list_key not in obj or not isinstance(obj[required_list_key], list):
            raise InvalidModelOutputError(
                f"Invalid chunk model output: '{required_list_key}' must be a present list",
                error_kind="schema_invalid",
            )
    if schema_validator is not None:
        try:
            schema_validator(obj)
        except InvalidModelOutputError:
            raise
        except ValueError as sv_exc:
            raise InvalidModelOutputError(str(sv_exc), error_kind="schema_invalid") from sv_exc
    return obj


def default_strata_model_caller(
    messages: list[dict[str, str]],
    *,
    model: str = DEFAULT_MODEL_ID,
    timeout_s: int = DEFAULT_STRATA_CALL_TIMEOUT_S,
    max_tokens: int = 16384,
) -> dict[str, Any]:
    """Invoke Strata /v1/chat/completions and return content + invocation metadata."""
    t0 = time.monotonic()
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": int(max_tokens or 16384),
    }
    req = urllib.request.Request(
        DEFAULT_STRATA_CHAT_URL,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if exc.code == 400 and ("context" in body.lower() or "exceeds" in body.lower()):
            try:
                b = count_chat_tokens(messages)
            except Exception:
                b = {"mode": "UNKNOWN", "tokens": 0}
            b["runtime_overflow_error"] = body
            b["runtime_overflow_error_sha256"] = _sha256_text(body)
            raise ContextBudgetExceededError(b, "strata_http_400") from exc
        raise
    choices = raw.get("choices") or []
    content = ""
    finish_reason: str | None = None
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "")
        raw_fr = choices[0].get("finish_reason")
        if raw_fr is not None and str(raw_fr).strip():
            finish_reason = str(raw_fr).strip()
    usage = raw.get("usage") or {}
    comp_det = usage.get("completion_tokens_details") or {}
    prompt_det = usage.get("prompt_tokens_details") or {}
    return {
        "request_id": str(raw.get("id") or f"strata_{int(time.time() * 1000)}"),
        "model": str(raw.get("model") or model),
        "content": content,
        "finish_reason": finish_reason,
        "finish": finish_reason,
        "raw_response": raw,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "reasoning_tokens": int(comp_det.get("reasoning_tokens") or usage.get("reasoning_tokens") or 0),
        "cached_tokens": int(prompt_det.get("cached_tokens") or usage.get("cached_tokens") or 0),
        "elapsed_s": round(time.monotonic() - t0, 3),
    }


def _invoke_and_validate_with_repair(
    model_caller: Callable[..., dict[str, Any]],
    messages: list[dict[str, str]],
    *,
    stage: str,
    input_sha: str,
    required_list_key: str | None = None,
    expected_keys: tuple[str, ...] | None = None,
    schema_validator: Callable[[dict[str, Any]], None] | None = None,
    repair_schema_hint: str = "a SINGLE valid JSON object",
    should_yield: Callable[[], bool] | None = None,
    checkpoint_state: dict[str, Any] | None = None,
    save_ckpt_fn: Callable[[], None] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Invoke model with adaptive max_tokens, escalate once on length, and run 1-shot lossless JSON repair on parse/schema failure."""
    invs_out: list[dict[str, Any]] = []
    cur_max = _adaptive_max_tokens_for_stage(stage)
    pend_inv = (checkpoint_state or {}).get("pending_invocation") if isinstance(checkpoint_state, dict) else None
    resumed = isinstance(pend_inv, dict) and pend_inv.get("input_sha") == input_sha and pend_inv.get("stage") == stage

    def _persist_pending(phase: str, *, raw_output: str = "", parse_error: str = "") -> None:
        if isinstance(checkpoint_state, dict):
            checkpoint_state["pending_invocation"] = {
                "input_sha": input_sha,
                "stage": stage,
                "phase": phase,
                "cur_max": cur_max,
                "raw_output": raw_output,
                "raw_output_sha256": _sha256_text(raw_output) if raw_output else "",
                "parse_error": parse_error,
                "invs_out": invs_out,
            }
            if save_ckpt_fn is not None:
                save_ckpt_fn()

    def _clear_pending() -> None:
        if isinstance(checkpoint_state, dict) and "pending_invocation" in checkpoint_state:
            checkpoint_state.pop("pending_invocation", None)
            if save_ckpt_fn is not None:
                save_ckpt_fn()

    def _run_json_repair(raw_bad_full: str, parse_err_str: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if should_yield is not None and should_yield():
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        rep_sys = (
            f"Repair the malformed JSON output below into {repair_schema_hint}. "
            "Do NOT change meaning, invent facts, or add prose/markdown fences. Output ONLY the valid JSON object."
        )
        rep_usr = json.dumps(
            {
                "original_error": parse_err_str,
                "raw_output": raw_bad_full,
                "raw_output_sha256": _sha256_text(raw_bad_full),
            },
            ensure_ascii=False,
        )
        try:
            cap_r = get_runtime_context_capability()
            avail_r = max(512, int(cap_r.get("context_limit") or 262144) - max(int(cap_r.get("output_reserve") or 16384), cur_max))
            tok_r = count_chat_tokens([{"role": "system", "content": rep_sys}, {"role": "user", "content": rep_usr}])
            if tok_r.get("mode") in ("EXACT", "ESTIMATED") and int(tok_r.get("tokens") or 0) > avail_r:
                # Never truncate raw_output to a prefix for repair (Q1); force regeneration from full evidence.
                raise OutputLengthExceededError("JSON repair input exceeds context budget; regenerate from full evidence")
        except OutputLengthExceededError:
            raise
        except Exception:
            pass
        rep_inv, rep_b = _invoke_model_with_budget(
            model_caller,
            [{"role": "system", "content": rep_sys}, {"role": "user", "content": rep_usr}],
            stage=f"{stage}_json_repair",
            max_tokens=cur_max,
        )
        invs_out.append(
            {
                "stage": f"{stage}_json_repair",
                "request_id": rep_inv.get("request_id"),
                "model": rep_inv.get("model"),
                "input_sha256": _sha256_text(rep_usr),
                "preflight_tokens": rep_b.get("tokens"),
                "token_count_mode": rep_b.get("mode"),
                "prompt_tokens": rep_inv.get("prompt_tokens", 0),
                "completion_tokens": rep_inv.get("completion_tokens", 0),
                "reasoning_tokens": rep_inv.get("reasoning_tokens", 0),
                "cached_tokens": rep_inv.get("cached_tokens", 0),
                "elapsed_s": rep_inv.get("elapsed_s", 0.0),
                "finish_reason": rep_inv.get("finish_reason"),
                "max_tokens": cur_max,
            }
        )
        parsed_rep = _validate_model_invocation_output(
            rep_inv,
            required_list_key=required_list_key,
            expected_keys=expected_keys,
            schema_validator=schema_validator,
        )
        _clear_pending()
        return parsed_rep, invs_out

    if resumed:
        invs_out = list(pend_inv.get("invs_out") or [])
        cur_max = int(pend_inv.get("cur_max") or cur_max)
        phase = str(pend_inv.get("phase") or "")
        if phase == "escalate_length":
            if should_yield is not None and should_yield():
                raise WatcherYieldRequested("yielded_to_foreground_chat")
            inv, b_info = _invoke_model_with_budget(model_caller, messages, stage=stage, max_tokens=16384)
            invs_out.append(
                {
                    "stage": f"{stage}_escalated",
                    "request_id": inv.get("request_id"),
                    "model": inv.get("model"),
                    "input_sha256": input_sha,
                    "preflight_tokens": b_info.get("tokens"),
                    "token_count_mode": b_info.get("mode"),
                    "prompt_tokens": inv.get("prompt_tokens", 0),
                    "completion_tokens": inv.get("completion_tokens", 0),
                    "reasoning_tokens": inv.get("reasoning_tokens", 0),
                    "cached_tokens": inv.get("cached_tokens", 0),
                    "elapsed_s": inv.get("elapsed_s", 0.0),
                    "finish_reason": inv.get("finish_reason"),
                    "max_tokens": 16384,
                }
            )
            try:
                parsed = _validate_model_invocation_output(
                    inv,
                    required_list_key=required_list_key,
                    expected_keys=expected_keys,
                    schema_validator=schema_validator,
                )
                _clear_pending()
                return parsed, invs_out
            except ValueError as esc_err:
                if isinstance(esc_err, OutputLengthExceededError):
                    _clear_pending()
                    raise
                invs_out[-1]["parse_error"] = str(esc_err)
                _persist_pending("json_repair", raw_output=str(inv.get("content") or ""), parse_error=str(esc_err))
                phase = "json_repair"
                pend_inv = checkpoint_state["pending_invocation"]  # type: ignore[index]
        if phase == "json_repair":
            return _run_json_repair(str(pend_inv.get("raw_output") or ""), str(pend_inv.get("parse_error") or "Invalid JSON"))

    try:
        inv, b_info = _invoke_model_with_budget(model_caller, messages, stage=stage, max_tokens=cur_max)
        invs_out.append(
            {
                "stage": stage,
                "request_id": inv.get("request_id"),
                "model": inv.get("model"),
                "input_sha256": input_sha,
                "preflight_tokens": b_info.get("tokens"),
                "token_count_mode": b_info.get("mode"),
                "prompt_tokens": inv.get("prompt_tokens", 0),
                "completion_tokens": inv.get("completion_tokens", 0),
                "reasoning_tokens": inv.get("reasoning_tokens", 0),
                "cached_tokens": inv.get("cached_tokens", 0),
                "elapsed_s": inv.get("elapsed_s", 0.0),
                "finish_reason": inv.get("finish_reason"),
                "max_tokens": cur_max,
            }
        )
        parsed = _validate_model_invocation_output(
            inv,
            required_list_key=required_list_key,
            expected_keys=expected_keys,
            schema_validator=schema_validator,
        )
        _clear_pending()
        return parsed, invs_out
    except OutputLengthExceededError:
        if cur_max < 16384:
            _persist_pending("escalate_length")
            if should_yield is not None and should_yield():
                raise WatcherYieldRequested("yielded_to_foreground_chat")
            inv, b_info = _invoke_model_with_budget(model_caller, messages, stage=stage, max_tokens=16384)
            invs_out.append(
                {
                    "stage": f"{stage}_escalated",
                    "request_id": inv.get("request_id"),
                    "model": inv.get("model"),
                    "input_sha256": input_sha,
                    "preflight_tokens": b_info.get("tokens"),
                    "token_count_mode": b_info.get("mode"),
                    "prompt_tokens": inv.get("prompt_tokens", 0),
                    "completion_tokens": inv.get("completion_tokens", 0),
                    "reasoning_tokens": inv.get("reasoning_tokens", 0),
                    "cached_tokens": inv.get("cached_tokens", 0),
                    "elapsed_s": inv.get("elapsed_s", 0.0),
                    "finish_reason": inv.get("finish_reason"),
                    "max_tokens": 16384,
                }
            )
            try:
                parsed = _validate_model_invocation_output(
                    inv,
                    required_list_key=required_list_key,
                    expected_keys=expected_keys,
                    schema_validator=schema_validator,
                )
                _clear_pending()
                return parsed, invs_out
            except ValueError as esc_err:
                if isinstance(esc_err, OutputLengthExceededError):
                    _clear_pending()
                    raise
                invs_out[-1]["parse_error"] = str(esc_err)
                _persist_pending("json_repair", raw_output=str(inv.get("content") or ""), parse_error=str(esc_err))
                return _run_json_repair(str(inv.get("content") or ""), str(esc_err))
        raise
    except ValueError as parse_err:
        if isinstance(parse_err, OutputLengthExceededError):
            raise
        if not invs_out:
            raise
        if isinstance(parse_err, InvalidModelOutputError) is False and "finish_reason=" in str(parse_err):
            raise
        invs_out[-1]["parse_error"] = str(parse_err)
        _persist_pending("json_repair", raw_output=str(inv.get("content") or ""), parse_error=str(parse_err))
        return _run_json_repair(str(inv.get("content") or ""), str(parse_err))


def _build_lossless_trace(messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], set[str], set[str], bool]:
    """C04: Preserve 100% of raw message top-level fields, info, all parts, IDs & metadata."""
    trace_out: list[dict[str, Any]] = []
    valid_msg_ids: set[str] = set()
    valid_part_ids: set[str] = set()
    all_authoritative_ids = True
    for idx, msg in enumerate(messages):
        info = copy.deepcopy(msg.get("info") or {})
        extra_fields = {k: copy.deepcopy(v) for k, v in msg.items() if k not in ("info", "parts")}
        raw_mid = info.get("id")
        if isinstance(raw_mid, str) and raw_mid.strip():
            mid = raw_mid.strip()
            auth_id = True
        else:
            mid = f"unindexed_msg_{idx}"
            auth_id = False
            all_authoritative_ids = False
        valid_msg_ids.add(mid)
        parts_out: list[dict[str, Any]] = []
        for p_idx, part in enumerate(msg.get("parts") or []):
            p_copy = copy.deepcopy(part)
            pid = p_copy.get("id")
            if isinstance(pid, str) and pid.strip():
                valid_part_ids.add(pid.strip())
            else:
                p_copy.setdefault("part_index", p_idx)
            parts_out.append(p_copy)
        trace_out.append(
            {
                "msg_id": mid,
                "authoritative_id_present": auth_id,
                "info": info,
                "extra_fields": extra_fields,
                "role": str(info.get("role") or ""),
                "finish": str(info.get("finish") or ""),
                "parts": parts_out,
            }
        )
    return trace_out, valid_msg_ids, valid_part_ids, all_authoritative_ids


def _split_oversized_part(msg: dict[str, Any], p_idx: int, part: dict[str, Any], max_chunk_chars: int) -> list[dict[str, Any]]:
    """Split any oversized part (huge text, tool.state.output/error/input/metadata, attachment) losslessly."""
    part_json_str = json.dumps(part, ensure_ascii=False)
    if max_chunk_chars - 350 >= 200:
        slice_sz = max_chunk_chars - 350
    else:
        slice_sz = max(1, min(len(part_json_str) - 1, max(1, len(part_json_str) // 2))) if len(part_json_str) > 1 else 1
    total_slices = max(1, (len(part_json_str) + slice_sz - 1) // slice_sz)
    out: list[dict[str, Any]] = []
    for s_idx in range(total_slices):
        seg = part_json_str[s_idx * slice_sz : (s_idx + 1) * slice_sz]
        out.append(
            {
                "msg_id": msg["msg_id"],
                "authoritative_id_present": msg["authoritative_id_present"],
                "info": msg["info"] if s_idx == 0 else None,
                "extra_fields": msg.get("extra_fields") if s_idx == 0 else None,
                "part_slice": f"{p_idx + 1}/{len(msg['parts'])}",
                "raw_part_json_slice": f"{s_idx + 1}/{total_slices}",
                "role": msg["role"],
                "finish": msg["finish"],
                "raw_part_chunk": seg,
            }
        )
    return out


def _compute_effective_catalog_sha(existing_catalog: list[dict[str, Any]] | None) -> str:
    """Compute a deterministic SHA-256 over the effective catalog (candidate_id, stale_flag, artifact SHA, lesson)."""
    records: list[dict[str, Any]] = []
    for c in (existing_catalog or []):
        if not isinstance(c, dict):
            continue
        records.append(
            {
                "candidate_id": c.get("candidate_id") or c.get("id"),
                "category": c.get("category"),
                "title": c.get("session_title") or c.get("title"),
                "cue": c.get("cue"),
                "applicability_conditions": c.get("applicability_conditions"),
                "generalized_lesson": c.get("generalized_lesson"),
                "admission_status": c.get("admission_status"),
                "stale_flag": bool(c.get("stale_flag")),
                "verified_artifact_sha256": c.get("verified_artifact_sha256") or c.get("sha256"),
                "provenance_scope": c.get("provenance_scope"),
                "evaluation_scope": c.get("evaluation_scope"),
            }
        )
    records.sort(key=lambda r: str(r.get("candidate_id") or ""))
    return _sha256_bytes(json.dumps({"effective": _build_full_catalog_view(existing_catalog), "records": records}, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def _chunk_lossless_trace(full_trace: list[dict[str, Any]], max_chunk_chars: int) -> list[list[dict[str, Any]]]:
    """Split lossless trace into sequential chunks without dropping any message, part, or field."""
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
        if len(msg_json) <= max_chunk_chars:
            _push_item(msg)
            continue
        # Handle oversized info/extra_fields even when parts == []
        header_obj = {"info": msg.get("info") or {}, "extra_fields": msg.get("extra_fields") or {}}
        header_json = json.dumps(header_obj, ensure_ascii=False)
        parts = msg.get("parts") or []
        if len(header_json) > max_chunk_chars or not parts:
            if max_chunk_chars - 350 >= 200:
                slice_sz = max_chunk_chars - 350
            else:
                slice_sz = max(1, min(len(header_json) - 1, max(1, len(header_json) // 2))) if len(header_json) > 1 else 1
            tot_h = max(1, (len(header_json) + slice_sz - 1) // slice_sz)
            for h_idx in range(tot_h):
                _push_item(
                    {
                        "msg_id": msg["msg_id"],
                        "authoritative_id_present": msg["authoritative_id_present"],
                        "raw_header_json_slice": f"{h_idx + 1}/{tot_h}",
                        "raw_header_chunk": header_json[h_idx * slice_sz : (h_idx + 1) * slice_sz],
                        "role": msg["role"],
                        "finish": msg["finish"],
                        "parts": [],
                    }
                )
            if not parts:
                continue
        for p_idx, part in enumerate(parts):
            part_wrap = {
                "msg_id": msg["msg_id"],
                "authoritative_id_present": msg["authoritative_id_present"],
                "info": msg["info"] if (p_idx == 0 and len(header_json) <= max_chunk_chars) else None,
                "extra_fields": msg.get("extra_fields") if (p_idx == 0 and len(header_json) <= max_chunk_chars) else None,
                "part_slice": f"{p_idx + 1}/{len(parts)}",
                "role": msg["role"],
                "finish": msg["finish"],
                "parts": [part],
            }
            if len(json.dumps(part_wrap, ensure_ascii=False)) <= max_chunk_chars:
                _push_item(part_wrap)
            else:
                for sub_item in _split_oversized_part(msg, p_idx, part, max_chunk_chars):
                    _push_item(sub_item)
    if cur_chunk:
        chunks.append(cur_chunk)
    return chunks or [[]]


def reconstruct_lossless_trace(chunks: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Reconstruct exact messages/info/extra_fields/parts byte-for-byte from chunked lossless trace."""
    by_msg: list[dict[str, Any]] = []
    msg_map: dict[str, dict[str, Any]] = {}
    raw_part_buf: dict[tuple[str, str], list[str]] = {}
    raw_hdr_buf: dict[str, list[str]] = {}

    for chunk in chunks:
        for item in chunk:
            mid = item["msg_id"]
            if mid not in msg_map:
                msg_obj = {
                    "msg_id": mid,
                    "authoritative_id_present": item.get("authoritative_id_present", True),
                    "info": item.get("info") if item.get("info") is not None else {},
                    "extra_fields": item.get("extra_fields") if item.get("extra_fields") is not None else {},
                    "role": item.get("role", ""),
                    "finish": item.get("finish", ""),
                    "parts": [],
                }
                msg_map[mid] = msg_obj
                by_msg.append(msg_obj)
            else:
                if not msg_map[mid].get("info") and item.get("info"):
                    msg_map[mid]["info"] = item["info"]
                if not msg_map[mid].get("extra_fields") and item.get("extra_fields"):
                    msg_map[mid]["extra_fields"] = item["extra_fields"]

            if "raw_header_json_slice" in item:
                raw_hdr_buf.setdefault(mid, []).append(str(item.get("raw_header_chunk") or ""))
                h_cur, h_tot = str(item["raw_header_json_slice"]).split("/", 1)
                if h_cur == h_tot:
                    hdr = json.loads("".join(raw_hdr_buf[mid]))
                    msg_map[mid]["info"] = hdr.get("info") or {}
                    msg_map[mid]["extra_fields"] = hdr.get("extra_fields") or {}
                continue

            if "part_slice" not in item:
                msg_map[mid]["parts"].extend(item.get("parts") or [])
            elif "raw_part_json_slice" not in item:
                msg_map[mid]["parts"].extend(item.get("parts") or [])
            else:
                ps = str(item["part_slice"])
                key = (mid, ps)
                raw_part_buf.setdefault(key, []).append(str(item.get("raw_part_chunk") or ""))
                s_cur, s_tot = str(item["raw_part_json_slice"]).split("/", 1)
                if s_cur == s_tot:
                    full_part = json.loads("".join(raw_part_buf[key]))
                    msg_map[mid]["parts"].append(full_part)
    return by_msg


def _compute_effective_chunk_chars(
    *,
    requested_max_chars: int,
    sys_prompt: str,
    catalog_view: list[dict[str, Any]],
    total_budget_chars: int | None = None,
    output_reserve_chars: int | None = None,
) -> int:
    """C05-A: Compute safe evidence chunk budget using runtime token capability + overhead."""
    try:
        cap = get_runtime_context_capability()
        avail_tokens = max(512, int(cap["context_limit"]) - int(cap["output_reserve"]))
        eff_total = total_budget_chars if total_budget_chars is not None else min(DEFAULT_CONTEXT_BUDGET_CHARS, avail_tokens * 2)
        eff_res = output_reserve_chars if output_reserve_chars is not None else 0
        overhead_msgs = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": json.dumps(catalog_view, ensure_ascii=False)},
        ]
        overhead_tok = count_chat_tokens(overhead_msgs)["tokens"]
        rem_tokens = max(256, avail_tokens - overhead_tok - 1024)
        available = max(600, min(eff_total - eff_res - len(sys_prompt) - len(json.dumps(catalog_view, ensure_ascii=False)) - 2048, rem_tokens * 2))
        return min(requested_max_chars, available) if requested_max_chars > 0 else available
    except Exception:
        return requested_max_chars if requested_max_chars > 0 else DEFAULT_TRACE_CHUNK_CHARS


def _split_overflowing_chunk(chunk: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
    """Split ONLY an overflowing chunk into two strictly smaller non-empty chunks."""
    if not chunk:
        return None
    if len(chunk) > 1:
        mid = len(chunk) // 2
        return chunk[:mid], chunk[mid:]
    item = chunk[0]
    if "raw_part_chunk" in item:
        raw = str(item["raw_part_chunk"])
        if len(raw) <= 1:
            return None
        mid = len(raw) // 2
        orig_slice = str(item.get("raw_part_json_slice") or "1/1")
        cur_s, tot_s = orig_slice.split("/", 1) if "/" in orig_slice else ("1", "1")
        left = {**item, "raw_part_chunk": raw[:mid], "raw_part_json_slice": f"{cur_s}.1/{tot_s}"}
        right = {**item, "raw_part_chunk": raw[mid:], "raw_part_json_slice": orig_slice if cur_s == tot_s else f"{cur_s}.2/{tot_s}"}
        return [left], [right]
    if "raw_header_chunk" in item:
        raw = str(item["raw_header_chunk"])
        if len(raw) <= 1:
            return None
        mid = len(raw) // 2
        orig_slice = str(item.get("raw_header_json_slice") or "1/1")
        cur_s, tot_s = orig_slice.split("/", 1) if "/" in orig_slice else ("1", "1")
        left = {**item, "raw_header_chunk": raw[:mid], "raw_header_json_slice": f"{cur_s}.1/{tot_s}"}
        right = {**item, "raw_header_chunk": raw[mid:], "raw_header_json_slice": orig_slice if cur_s == tot_s else f"{cur_s}.2/{tot_s}"}
        return [left], [right]
    item_len = len(json.dumps(item, ensure_ascii=False))
    if item_len <= 1:
        return None
    sub = _chunk_lossless_trace([item], max(1, item_len // 2))
    if len(sub) >= 2:
        orig_ps = item.get("part_slice")
        if orig_ps is not None:
            for sc in sub:
                for sub_it in sc:
                    if "part_slice" in sub_it:
                        sub_it["part_slice"] = orig_ps
        return sub[0], [x for sc in sub[1:] for x in sc]
    return None


def _build_coverage_manifest(
    *,
    full_trace: list[dict[str, Any]],
    initial_chunks: list[list[dict[str, Any]]],
    dispatched_chunks: int,
    succeeded_chunks: list[list[dict[str, Any]]],
    pending_count: int,
    overflow_splits: int,
    synthesized: bool,
    eff_chunk_chars: int,
    all_auth_ids: bool,
) -> dict[str, Any]:
    """Build immutable source-vs-analyzed manifest verifying lossless delivery without tautology."""
    source_msg_ids = [m["msg_id"] for m in full_trace]
    source_trace_sha = _sha256_text(json.dumps(full_trace, sort_keys=True, ensure_ascii=False))
    total_chars = len(json.dumps(full_trace, ensure_ascii=False))
    viewed_chars = sum(len(json.dumps(ch, ensure_ascii=False)) for ch in succeeded_chunks)

    analyzed_trace = reconstruct_lossless_trace(succeeded_chunks) if succeeded_chunks else []
    analyzed_msg_ids = [m["msg_id"] for m in analyzed_trace]
    analyzed_trace_sha = _sha256_text(json.dumps(analyzed_trace, sort_keys=True, ensure_ascii=False)) if analyzed_trace else ""

    seen: set[str] = set()
    dup_ids: list[str] = []
    for mid in analyzed_msg_ids:
        if mid in seen and mid not in dup_ids:
            dup_ids.append(mid)
        seen.add(mid)
    missing_ids = [mid for mid in source_msg_ids if mid not in seen]
    order_preserved = analyzed_msg_ids == source_msg_ids
    exact_source_match = bool(analyzed_trace_sha == source_trace_sha and order_preserved and not missing_ids and not dup_ids)
    full_cov = bool(exact_source_match and pending_count == 0)

    return {
        "total_chars": total_chars,
        "viewed_chars": viewed_chars,
        "chunks_total": len(succeeded_chunks) + pending_count,
        "chunks_viewed": len(succeeded_chunks),
        "full_coverage": full_cov,
        "coverage_status": "COMPLETE" if full_cov else "INCOMPLETE",
        "overflow_recovered": bool(overflow_splits > 0 and full_cov),
        "overflow_retries": overflow_splits,
        "authoritative_msg_ids_complete": all_auth_ids,
        "effective_chunk_chars": eff_chunk_chars,
        "semantic_summary_lossless": False,
        "source_manifest": {
            "message_count": len(full_trace),
            "msg_ids": source_msg_ids,
            "source_trace_sha256": source_trace_sha,
            "initial_chunks": len(initial_chunks),
            "total_chars": total_chars,
        },
        "analyzed_manifest": {
            "reconstructed_message_count": len(analyzed_trace),
            "reconstructed_msg_ids": analyzed_msg_ids,
            "reconstructed_trace_sha256": analyzed_trace_sha,
            "missing_msg_ids": missing_ids,
            "duplicate_msg_ids": dup_ids,
            "order_preserved": order_preserved,
            "exact_source_match": exact_source_match,
        },
        "pipeline_stages": {
            "source_stored": True,
            "dispatched_chunks": dispatched_chunks,
            "model_invocations_succeeded": len(succeeded_chunks),
            "analyzed_chunks": len(succeeded_chunks),
            "synthesized": synthesized,
        },
    }


def _summarize_text_slices(
    model_caller: Callable[..., dict[str, Any]],
    *,
    label: str,
    text: str,
    stage_prefix: str,
    should_yield: Callable[[], bool] | None = None,
    checkpoint_state: dict[str, Any] | None = None,
    save_ckpt_fn: Callable[[], None] | None = None,
) -> str | None:
    """Condense oversized text (e.g. retrieved_content) via multi-turn model summarization."""
    if len(text) <= 1:
        return None
    cons_key = f"{stage_prefix}_{_sha256_text(text)}"
    cons_map = checkpoint_state.setdefault("consolidation", {}) if isinstance(checkpoint_state, dict) else None
    saved = cons_map.get(cons_key) if isinstance(cons_map, dict) else None
    if isinstance(saved, dict) and isinstance(saved.get("pending"), list) and saved["pending"]:
        pending: deque[str] = deque(saved["pending"])
        summaries: list[str] = list(saved.get("summaries") or [])
        idx = int(saved.get("idx") or 0)
    else:
        pending = deque([text[: len(text) // 2], text[len(text) // 2 :]])
        summaries = []
        idx = 0

    def _save_cons() -> None:
        if isinstance(cons_map, dict):
            cons_map[cons_key] = {"pending": list(pending), "summaries": summaries, "idx": idx}
            if save_ckpt_fn is not None:
                save_ckpt_fn()

    while pending:
        if should_yield is not None and should_yield():
            _save_cons()
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        sl = pending.popleft()
        idx += 1
        sys_s = (
            f"Consolidate/summarize this {label} slice into concise bullet points preserving all IDs, "
            "paths, commands, and factual details. Return ONLY JSON: {\"summary_items\": [\"...\"]}."
        )
        u_s = json.dumps({"label": label, "slice": sl}, ensure_ascii=False)
        try:
            parsed, _ = _invoke_and_validate_with_repair(
                model_caller,
                [{"role": "system", "content": sys_s}, {"role": "user", "content": u_s}],
                stage=f"{stage_prefix}_slice_{idx}",
                input_sha=_sha256_text(u_s),
                repair_schema_hint='JSON {"summary_items": ["..."]}',
                should_yield=should_yield,
                checkpoint_state=checkpoint_state,
                save_ckpt_fn=save_ckpt_fn,
            )
            items = parsed.get("summary_items") or []
            if isinstance(items, list) and items:
                summaries.extend(str(x) for x in items)
            else:
                summaries.append(json.dumps(parsed, ensure_ascii=False))
            _save_cons()
        except (ContextBudgetExceededError, StrataCallTimeoutError, OutputLengthExceededError):
            if len(sl) <= 1:
                return None
            mid = len(sl) // 2
            pending.appendleft(sl[mid:])
            pending.appendleft(sl[:mid])
            _save_cons()
    if isinstance(cons_map, dict):
        cons_map.pop(cons_key, None)
        if save_ckpt_fn is not None:
            save_ckpt_fn()
    joined = "\n".join(summaries).strip()
    return joined if joined and len(joined) < len(text) else None


def _consolidate_list_via_model(
    model_caller: Callable[..., dict[str, Any]],
    *,
    label: str,
    items: list[Any],
    stage_prefix: str,
    should_yield: Callable[[], bool] | None = None,
    checkpoint_state: dict[str, Any] | None = None,
    save_ckpt_fn: Callable[[], None] | None = None,
) -> list[Any] | None:
    """Condense oversized list payloads (prior_notes or catalog_view) via model without dropping facts."""
    orig_len = len(json.dumps(items, ensure_ascii=False))
    if not items or orig_len <= 1:
        return None
    if len(items) == 1:
        condensed = _summarize_text_slices(
            model_caller,
            label=label,
            text=json.dumps(items[0], ensure_ascii=False),
            stage_prefix=stage_prefix,
            should_yield=should_yield,
            checkpoint_state=checkpoint_state,
            save_ckpt_fn=save_ckpt_fn,
        )
        if condensed is None:
            return None
        res = [{"condensed_summary": condensed}]
        return res if len(json.dumps(res, ensure_ascii=False)) < orig_len else None
    cons_key = f"{stage_prefix}_{_sha256_text(json.dumps(items, sort_keys=True, ensure_ascii=False))}"
    cons_map = checkpoint_state.setdefault("consolidation", {}) if isinstance(checkpoint_state, dict) else None
    saved = cons_map.get(cons_key) if isinstance(cons_map, dict) else None
    if isinstance(saved, dict) and isinstance(saved.get("pending"), list) and saved["pending"]:
        pending: deque[list[Any]] = deque(saved["pending"])
        out: list[Any] = list(saved.get("out") or [])
        idx = int(saved.get("idx") or 0)
        phase: str | None = str(saved.get("phase") or "") or None
        nested_sl_sha: str | None = str(saved.get("nested_sl_sha") or "") or None
        nested_stage_prefix: str | None = str(saved.get("nested_stage_prefix") or "") or None
    else:
        mid = len(items) // 2
        pending = deque([items[:mid], items[mid:]])
        out = []
        idx = 0
        phase = None
        nested_sl_sha = None
        nested_stage_prefix = None

    def _save_cons_list() -> None:
        if isinstance(cons_map, dict):
            cons_map[cons_key] = {
                "pending": list(pending),
                "out": out,
                "idx": idx,
                "phase": phase,
                "nested_sl_sha": nested_sl_sha,
                "nested_stage_prefix": nested_stage_prefix,
            }
            if save_ckpt_fn is not None:
                save_ckpt_fn()

    while pending:
        if should_yield is not None and should_yield():
            _save_cons_list()
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        if phase == "resume_nested_slice" and len(pending[0]) == 1 and nested_sl_sha and nested_stage_prefix:
            sl_head_text = json.dumps(pending[0][0], ensure_ascii=False)
            if _sha256_text(sl_head_text)[:12] == nested_sl_sha:
                condensed = _summarize_text_slices(
                    model_caller,
                    label=label,
                    text=sl_head_text,
                    stage_prefix=nested_stage_prefix,
                    should_yield=should_yield,
                    checkpoint_state=checkpoint_state,
                    save_ckpt_fn=save_ckpt_fn,
                )
                pending.popleft()
                phase = None
                nested_sl_sha = None
                nested_stage_prefix = None
                if condensed is None:
                    _save_cons_list()
                    return None
                out.append({"condensed_summary": condensed})
                _save_cons_list()
                continue
        sl = pending.popleft()
        idx += 1
        sys_s = (
            f"Consolidate/summarize this {label} list into a compact structured summary preserving all IDs, "
            "paths, commands, applicability conditions, contradicting or negative evidence, and factual details. "
            "Return ONLY JSON: {\"summary_items\": [\"...\"]}."
        )
        u_s = json.dumps({"label": label, "items": sl}, ensure_ascii=False)
        try:
            parsed, _ = _invoke_and_validate_with_repair(
                model_caller,
                [{"role": "system", "content": sys_s}, {"role": "user", "content": u_s}],
                stage=f"{stage_prefix}_part_{idx}",
                input_sha=_sha256_text(u_s),
                repair_schema_hint='JSON {"summary_items": ["..."]}',
                should_yield=should_yield,
                checkpoint_state=checkpoint_state,
                save_ckpt_fn=save_ckpt_fn,
            )
            s_items = parsed.get("summary_items")
            if isinstance(s_items, list) and s_items:
                out.append({"summary_items": s_items})
            else:
                out.append(parsed)
            _save_cons_list()
        except (ContextBudgetExceededError, StrataCallTimeoutError, OutputLengthExceededError):
            if len(sl) > 1:
                m2 = len(sl) // 2
                pending.appendleft(sl[m2:])
                pending.appendleft(sl[:m2])
                _save_cons_list()
            else:
                sl_text = json.dumps(sl[0], ensure_ascii=False)
                sl_sha = _sha256_text(sl_text)[:12]
                phase = "resume_nested_slice"
                nested_sl_sha = sl_sha
                nested_stage_prefix = f"{stage_prefix}_item_{sl_sha}"
                pending.appendleft(sl)
                _save_cons_list()
                condensed = _summarize_text_slices(
                    model_caller,
                    label=label,
                    text=sl_text,
                    stage_prefix=nested_stage_prefix,
                    should_yield=should_yield,
                    checkpoint_state=checkpoint_state,
                    save_ckpt_fn=save_ckpt_fn,
                )
                pending.popleft()
                phase = None
                nested_sl_sha = None
                nested_stage_prefix = None
                if condensed is None:
                    _save_cons_list()
                    return None
                out.append({"condensed_summary": condensed})
                _save_cons_list()
    if isinstance(cons_map, dict):
        cons_map.pop(cons_key, None)
        if save_ckpt_fn is not None:
            save_ckpt_fn()
    new_len = len(json.dumps(out, ensure_ascii=False))
    return out if new_len < orig_len else None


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


def _check_request_budget(sys_str: str, user_str: str) -> tuple[bool, int]:
    """C05-A: Verify complete request fits runtime token budget (system + user + output reserve)."""
    b = count_chat_tokens([{"role": "system", "content": sys_str}, {"role": "user", "content": user_str}])
    return bool(b.get("fits")), int(b.get("tokens") or 0)


CURRENT_CONTRACT_VERSION = "v5.5"
SUPPORTED_CONTRACT_VERSIONS = ("v5.4", "v5.5")


def _validate_reflection_final_schema(obj: dict[str, Any]) -> None:
    """Q3: Full strict schema validation for reflection_final / reflection_self_correction before durable finish."""
    should_learn = _require_bool(obj, "should_learn")
    if not should_learn:
        return
    category = _require_str(obj, "category")
    if category not in LEARNING_CATEGORIES:
        raise ValueError(f"Strict schema error: invalid category '{category}'")
    _require_str(obj, "title")
    _require_str(obj, "cue")
    _require_str_list(obj, "applicability_conditions")
    _require_str(obj, "generalized_lesson")
    if "ephemeral_observations" in obj:
        _require_str_list(obj, "ephemeral_observations")
    claims_raw = obj.get("claims")
    if not isinstance(claims_raw, list) or not claims_raw:
        raise ValueError("Strict schema error: 'claims' must be a non-empty list when should_learn=true")
    seen_cids: set[str] = set()
    for cl in claims_raw:
        if not isinstance(cl, dict):
            raise ValueError("Strict schema error: each claim must be an object")
        cid = _require_str(cl, "claim_id")
        if cid in seen_cids:
            raise ValueError(f"Strict schema error: duplicate claim_id '{cid}'")
        seen_cids.add(cid)
        _require_str(cl, "statement")
        ctype = _require_str(cl, "claim_type")
        if ctype not in ("observed_fact", "conditional_inference"):
            raise ValueError(f"Strict schema error: invalid claim_type '{ctype}'")
        refs = cl.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            raise ValueError(f"Strict schema error: claim '{cid}' missing non-empty evidence_refs")
        for rf in refs:
            if not isinstance(rf, dict):
                raise ValueError(f"Strict schema error: claim '{cid}' evidence_ref must be an object")
            _require_str(rf, "msg_id")
            if not (str(rf.get("part_id") or "").strip() or rf.get("offset") is not None):
                raise ValueError(f"Strict schema error: claim '{cid}' evidence_ref must include part_id or offset")
            _require_str(rf, "quote")
    cites = obj.get("evidence_citations")
    if not isinstance(cites, list) or not cites:
        raise ValueError("Strict schema error: 'evidence_citations' must be a non-empty list")
    for c_item in cites:
        if not isinstance(c_item, dict):
            raise ValueError("Strict schema error: each citation must be an object")
        _require_str(c_item, "msg_id")
        _require_str(c_item, "claim")
        _require_bool(c_item, "verified_by_output")
    sem_rel = _require_str(obj, "semantic_relation").lower()
    if sem_rel not in ("unique", "duplicate", "supersedes", "contradicts"):
        raise ValueError(f"Strict schema error: invalid semantic_relation '{sem_rel}'")
    target_id = obj.get("target_id")
    if target_id is not None and not isinstance(target_id, str):
        raise ValueError("Strict schema type mismatch: 'target_id' must be string or null")


def _validate_verify_final_schema(obj: dict[str, Any]) -> None:
    """Q3/v5.5: Full strict schema validation for verify_final before durable finish."""
    _require_bool(obj, "knowledge_verified")
    _require_str(obj, "verification_reason")
    unsup_key = "unresolved_factual_claims" if "unresolved_factual_claims" in obj else "unsupported_claims"
    if unsup_key in obj:
        _require_str_list(obj, unsup_key)
    if "verified_claims" in obj:
        _require_str_list(obj, "verified_claims")
    if "hypotheses_or_recommendations" in obj:
        _require_str_list(obj, "hypotheses_or_recommendations")
    if "claim_verdicts" in obj:
        cvs = obj.get("claim_verdicts")
        if not isinstance(cvs, list):
            raise ValueError("Strict schema error: 'claim_verdicts' must be a list")
        allowed_cv_keys = {"claim_id", "statement", "status", "reason", "evidence_refs"}
        for cv in cvs:
            if not isinstance(cv, dict):
                raise ValueError("Strict schema error: each claim_verdict must be an object")
            unexpected_keys = sorted(set(cv.keys()) - allowed_cv_keys)
            if unexpected_keys:
                raise ValueError(f"Strict schema error: unexpected claim_verdict fields {unexpected_keys}")
            _require_str(cv, "claim_id")
            if "statement" in cv and cv.get("statement") is not None and not isinstance(cv.get("statement"), str):
                raise ValueError("Strict schema type mismatch: 'statement' must be string")
            st_v = _require_str(cv, "status").lower()
            if st_v not in ("supported", "unsupported", "contradicted"):
                raise ValueError(f"Strict schema error: invalid claim_verdict status '{st_v}'")
            _require_str(cv, "reason")
            if "evidence_refs" in cv:
                refs_v = cv.get("evidence_refs")
                if not isinstance(refs_v, list) or not all(isinstance(rf, dict) for rf in refs_v):
                    raise ValueError("Strict schema error: 'evidence_refs' must be a list of objects")


def _canonical_candidate_for_verification(cand: dict[str, Any]) -> dict[str, Any]:
    """Single canonical candidate payload shared between verify_input_sha, verifier prompt, and admission identity."""
    return {
        "category": cand.get("category"),
        "title": cand.get("session_title") or cand.get("title") or "",
        "cue": cand.get("cue") or "",
        "applicability_conditions": cand.get("applicability_conditions") or [],
        "generalized_lesson": cand.get("generalized_lesson") or "",
        "claims": cand.get("claims") or [],
        "hypotheses_or_recommendations": cand.get("hypotheses_or_recommendations") or [],
        "research_claims": cand.get("research_claims") or [],
        "sources": cand.get("sources") or [],
        "ephemeral_observations": cand.get("ephemeral_observations") or [],
        "evidence_citations": cand.get("evidence_citations") or [],
        "evidence_coverage": cand.get("evidence_coverage") or {},
    }


def _build_archived_findings_index(archive: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Q4/R2: Build bounded claim/msg reference index from full_findings_archive, preserving middle/conflicting refs."""
    refs: list[dict[str, Any]] = []
    for idx, entry in enumerate(archive, 1):
        note = entry.get("note") if isinstance(entry, dict) else {}
        if not isinstance(note, dict):
            continue
        findings = note.get("chunk_findings") or note.get("chunk_observations") or []
        previews: list[str] = []
        if isinstance(findings, list):
            for f_item in findings[:8]:
                previews.append(str(f_item)[:120])
        refs.append(
            {
                "claim_id": f"claim_chunk_{idx}",
                "chunk_sha": str(entry.get("chunk_sha") or "")[:12],
                "cited_msg_ids": list(note.get("cited_msg_ids") or []),
                "findings_count": len(findings) if isinstance(findings, list) else 0,
                "findings_preview": previews,
            }
        )
    return refs


def _resolve_archive_refs(
    requested_refs: list[str],
    archive: list[dict[str, Any]],
    full_trace: list[dict[str, Any]],
    *,
    max_chars: int = 48000,
) -> dict[str, Any]:
    """R2: Resolve model-requested claim_id / chunk_sha / msg_id (with #part=&offset= or #offset= cursor) strictly within serialized max_chars."""
    clean_refs = [str(r).strip() for r in requested_refs if str(r).strip()]
    items: list[dict[str, Any]] = []
    statuses: dict[str, str] = {r: "not_found" for r in clean_refs}
    continuation_refs: list[str] = []

    def _serialize_len(
        cand_items: list[dict[str, Any]],
        cand_statuses: dict[str, str],
        cand_cont: list[str],
    ) -> int:
        trial = {
            "items": cand_items,
            "statuses": cand_statuses,
            "continuation_refs": cand_cont,
            "budget_chars_used": 0,
            "max_chars": max_chars,
        }
        # Reserve up to len(str(max_chars)) digits for budget_chars_used
        s = json.dumps(trial, ensure_ascii=False)
        return len(s) + len(str(max_chars))

    def _fits_with(
        extra_item: dict[str, Any] | None,
        ref_key: str,
        ref_status: str,
        extra_cont: str | None = None,
        reserve_conts: list[str] | None = None,
    ) -> bool:
        t_items = items + ([extra_item] if extra_item is not None else [])
        t_statuses = {**statuses, ref_key: ref_status}
        t_cont = list(continuation_refs)
        for rc in ([extra_cont] if extra_cont else []) + (reserve_conts or []):
            if rc and rc not in t_cont:
                t_cont.append(rc)
        return _serialize_len(t_items, t_statuses, t_cont) <= max_chars

    def _find_max_slice(
        source_str: str,
        start_off: int,
        make_item: Callable[[str, int, bool, str | None], dict[str, Any]],
        make_cont: Callable[[int], str],
        ref_key: str,
        reserve_conts: list[str] | None = None,
        extra_reserve_conts: list[str] | None = None,
    ) -> tuple[dict[str, Any] | None, int, bool, str | None]:
        """Monotonic binary search on slice length so FULL serialized response <= max_chars."""
        rem = len(source_str) - start_off
        if rem <= 0:
            return None, start_off, False, None
        all_reserves = list(reserve_conts or []) + list(extra_reserve_conts or [])
        # Fast check if full remaining string fits as fulfilled (only if no own-ref reserve_conts; else status is partial)
        full_slice = source_str[start_off:]
        full_item = make_item(full_slice, len(source_str), False, None)
        full_st = "partial" if reserve_conts else "fulfilled"
        if _fits_with(full_item, ref_key, full_st, None, reserve_conts=all_reserves):
            return full_item, len(source_str), False, None
        # Binary search for largest hi in [1, rem - 1] that fits as partial with continuation_ref
        lo, hi = 1, max(1, rem - 1)
        best_len = 0
        while lo <= hi:
            mid = (lo + hi) // 2
            end_off = start_off + mid
            c_ref = make_cont(end_off)
            cand_item = make_item(source_str[start_off:end_off], end_off, True, c_ref)
            if _fits_with(cand_item, ref_key, "partial", c_ref, reserve_conts=all_reserves):
                best_len = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if best_len <= 0:
            return None, start_off, True, make_cont(start_off)
        end_off = start_off + best_len
        c_ref = make_cont(end_off)
        return make_item(source_str[start_off:end_off], end_off, True, c_ref), end_off, True, c_ref

    def _append_cont_if_fits(cont_ref: str | None, ref_key: str) -> None:
        if not cont_ref or cont_ref in continuation_refs:
            return
        if _serialize_len(items, {**statuses, ref_key: "partial"}, continuation_refs + [cont_ref]) <= max_chars:
            continuation_refs.append(cont_ref)

    for ref_idx, raw_ref in enumerate(clean_refs):
        later_ref_conts = [
            f"{r}#part=000&offset=0" if "#" not in r else r
            for r in clean_refs[ref_idx + 1 :]
        ]
        base_ref = raw_ref
        req_part: str | None = None
        req_offset = 0
        if "#" in raw_ref:
            base_ref, frag = raw_ref.split("#", 1)
            for kv in frag.split("&"):
                if kv.startswith("part="):
                    req_part = kv[5:]
                elif kv.startswith("offset="):
                    try:
                        req_offset = max(0, int(kv[7:]))
                    except ValueError:
                        req_offset = 0

        matched_any = False

        # 1. Check archive entries (claim_chunk_i, chunk_sha, or cited_msg_ids when no #part= cursor)
        if req_part is None:
            for idx, entry in enumerate(archive, 1):
                cid = f"claim_chunk_{idx}"
                csha = str(entry.get("chunk_sha") or "")
                note = entry.get("note") if isinstance(entry, dict) else {}
                mids = {str(m) for m in (note.get("cited_msg_ids") or [])} if isinstance(note, dict) else set()
                if base_ref == cid or base_ref == csha or (len(base_ref) >= 6 and csha.startswith(base_ref)) or base_ref in mids:
                    matched_any = True
                    note_s = json.dumps(note, ensure_ascii=False)
                    note_sha = _sha256_text(note_s)
                    if req_offset >= len(note_s):
                        statuses[raw_ref] = "fulfilled"
                        continue
                    def _mk_arch_item(sl: str, end_o: int, is_p: bool, c_ref: str | None) -> dict[str, Any]:
                        if not is_p and req_offset == 0:
                            return {"ref": raw_ref, "ref_type": "archived_finding", "claim_id": cid, "chunk_sha": csha[:12], "status": "fulfilled", "note": note}
                        return {
                            "ref": raw_ref,
                            "ref_type": "archived_finding_slice",
                            "claim_id": cid,
                            "chunk_sha": csha[:12],
                            "offset": req_offset,
                            "end_offset": end_o,
                            "total_chars": len(note_s),
                            "full_sha256": note_sha,
                            "status": "partial" if is_p else "fulfilled",
                            "note_slice": sl,
                            "continuation_ref": c_ref,
                        }
                    it_a, _, is_p_a, cont_a = _find_max_slice(
                        note_s,
                        req_offset,
                        _mk_arch_item,
                        lambda eo, _cid=cid: f"{_cid}#offset={eo}",
                        raw_ref,
                        extra_reserve_conts=later_ref_conts,
                    )
                    if it_a is not None:
                        items.append(it_a)
                    if is_p_a:
                        statuses[raw_ref] = "partial"
                        _append_cont_if_fits(cont_a, raw_ref)
                    else:
                        statuses[raw_ref] = "fulfilled"

        # 2. Check full_trace raw messages by msg_id (never silently drop unread parts!)
        for msg in full_trace:
            mid = str(msg.get("msg_id") or "")
            if not mid or mid != base_ref:
                continue
            matched_any = True
            parts = msg.get("parts") or []
            target_parts: list[tuple[str, dict[str, Any]]] = []
            for p_idx, part in enumerate(parts):
                pid = str(part.get("id") or part.get("part_index") or p_idx)
                if req_part is not None and pid != req_part:
                    continue
                target_parts.append((pid, part))

            if not target_parts:
                statuses[raw_ref] = "not_found"
                continue

            any_incomplete = False
            for tp_idx, (pid, part) in enumerate(target_parts):
                part_json = json.dumps(part, ensure_ascii=False)
                total_p = len(part_json)
                full_sha = _sha256_text(part_json)
                start_off = req_offset if (req_part == pid or (req_part is None and tp_idx == 0)) else 0
                if start_off >= total_p:
                    continue

                def _mk_part_item(sl: str, end_o: int, is_p: bool, c_ref: str | None, _pid: str = pid, _so: int = start_off, _tp: int = total_p, _sha: str = full_sha) -> dict[str, Any]:
                    return {
                        "ref": raw_ref,
                        "ref_type": "raw_trace_part_slice",
                        "msg_id": mid,
                        "part_id": _pid,
                        "offset": _so,
                        "end_offset": end_o,
                        "total_chars": _tp,
                        "full_sha256": _sha,
                        "status": "partial" if is_p else "fulfilled",
                        "content_slice": sl,
                        "continuation_ref": c_ref,
                    }

                rem_part_conts = [f"{mid}#part={rem_pid}&offset=0" for rem_pid, _ in target_parts[tp_idx + 1 :]]
                it_p, _, is_p_p, cont_p = _find_max_slice(
                    part_json,
                    start_off,
                    _mk_part_item,
                    lambda eo, _mid=mid, _pid=pid: f"{_mid}#part={_pid}&offset={eo}",
                    raw_ref,
                    reserve_conts=rem_part_conts,
                    extra_reserve_conts=later_ref_conts,
                )
                if it_p is not None:
                    items.append(it_p)
                if is_p_p:
                    any_incomplete = True
                    _append_cont_if_fits(cont_p, raw_ref)
                    for rem_c in rem_part_conts:
                        _append_cont_if_fits(rem_c, raw_ref)
                    break
                # This part was fulfilled; if there are more parts in target_parts, ensure next part is checked/continued
            if any_incomplete:
                statuses[raw_ref] = "partial"
            else:
                statuses[raw_ref] = "fulfilled"

        if not matched_any:
            statuses[raw_ref] = "not_found"

    # Compute exact serialized budget_chars_used
    out_obj: dict[str, Any] = {
        "items": items,
        "statuses": statuses,
        "continuation_refs": continuation_refs,
        "budget_chars_used": 0,
        "max_chars": max_chars,
    }
    raw_len = len(json.dumps(out_obj, ensure_ascii=False))
    out_obj["budget_chars_used"] = raw_len - 1 + len(str(raw_len))
    # Final adjustment if digit count shifted by 1
    actual_len = len(json.dumps(out_obj, ensure_ascii=False))
    if actual_len != out_obj["budget_chars_used"]:
        out_obj["budget_chars_used"] = actual_len
    return out_obj


def model_reflect_session(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    session_title: str = "",
    existing_catalog: list[dict[str, Any]] | None = None,
    correction_feedback: dict[str, Any] | None = None,
    max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
    should_yield: Callable[[], bool] | None = None,
    checkpoint_path: Path | None = None,
) -> dict[str, Any]:
    """Lossless chunked Model reflection, semantic dedup across full catalog, and optional self-correction."""
    complete, comp_reason = is_session_complete(messages)
    if not complete:
        return {"eligible": False, "retry_pending": True, "reason": comp_reason}

    full_trace, valid_msg_ids, _, all_auth_ids = _build_lossless_trace(messages)
    raw_trace_bytes = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
    raw_trace_sha = _sha256_bytes(raw_trace_bytes)
    full_trace_chars = len(json.dumps(full_trace, ensure_ascii=False))
    last_msg_id = full_trace[-1]["msg_id"]

    sys_msg = (
        "You are an AIOps Knowledge Reflection & Semantic Deduplication analyst. "
        "Analyze the complete lossless conversation trace (and any prior chunk findings) and return ONLY a single valid JSON object. "
        "EVIDENCE GROUNDING RULES: Strictly separate (1) directly observed facts from tool outputs/arguments/file reads, "
        "(2) conditional/bounded inferences (must state conditions explicitly, NEVER present as universal facts or internal tool/validator internals), and "
        "(3) unverified hypotheses/recommendations (`hypotheses_or_recommendations`). "
        "NEVER generalize a narrow projection into a full schema claim, NEVER infer internal allowlists/mechanics from a single success, "
        "NEVER cite historical errors or behaviors not present in this trace, and NEVER place unverified assertions into `cue`, `applicability_conditions`, or `generalized_lesson`. "
        "Strict types required: "
        "`should_learn` (boolean true/false, NEVER string), "
        "`category` (one of: " + ", ".join(LEARNING_CATEGORIES) + "), "
        "`title` (string), "
        "`cue` (string: write as generalized semantic problem-domain triggers, symptoms, tools, and synonyms so future paraphrased or cross-host tasks match — NEVER phrase as 'được yêu cầu...' or tie to one test prompt), "
        "`applicability_conditions` (array of strings), "
        "`generalized_lesson` (string), "
        "`claims` (REQUIRED non-empty array when should_learn=true: [{\"claim_id\": string (unique), \"statement\": string, \"claim_type\": \"observed_fact\"|\"conditional_inference\", \"evidence_refs\": [{\"msg_id\": string, \"part_id\": string, \"quote\": string}]}]), "
        "`hypotheses_or_recommendations` (optional array of strings for unverified follow-ups), "
        "`research_claims` (array of strings: when category is 'verified_research', list concise atomic technical claims directly observed in fetched files/URLs — excluding meta-commentary about token counts or assistant response phrasing; otherwise []), "
        "`sources` (array of strings: exact fetched filePaths or URLs from tool inputs when category is 'verified_research'; otherwise []), "
        "`ephemeral_observations` (array of strings for volatile PIDs/timestamps/counts), "
        "`evidence_citations` (array of {\"msg_id\": string (MUST be an exact msg_id from trace_chunk), \"tool\": string, \"claim\": string, \"verified_by_output\": boolean}), "
        "`semantic_relation` (\"unique\"|\"duplicate\"|\"supersedes\"|\"contradicts\"), "
        "`target_id` (string or null), `relation_reason` (string). "
        "When `archived_findings_index` is present and you need full details of a finding or raw trace message (or next page via `continuation_ref`), "
        "you MAY output ONLY `{\"request_archive_refs\": [\"claim_chunk_1\", \"msg_02#part=prt_02&offset=0\"]}` (NEVER mix `request_archive_refs` with final schema keys). "
        "If `correction_feedback` is provided, revise `draft_candidate` to preserve supported claims, fix/drop/demote unsupported claims to `hypotheses_or_recommendations` using ONLY exact msg_ids and facts proven in the trace (or set `should_learn: false` if no grounded reusable value remains)."
    )
    catalog_view = _build_full_catalog_view(existing_catalog)
    eff_chunk_chars = _compute_effective_chunk_chars(
        requested_max_chars=max_chunk_chars,
        sys_prompt=sys_msg,
        catalog_view=catalog_view,
    )
    reflect_input_payload = {
        "raw_trace_sha": raw_trace_sha,
        "correction_feedback": correction_feedback or None,
        "eff_chunk_chars": eff_chunk_chars,
        "catalog_view_sha": _sha256_text(json.dumps(catalog_view, sort_keys=True, ensure_ascii=False)),
        "sys_prompt_sha": _sha256_text(sys_msg),
        "prompt_schema_version": CURRENT_CONTRACT_VERSION,
    }
    reflect_input_sha = _sha256_text(json.dumps(reflect_input_payload, sort_keys=True, ensure_ascii=False))
    compatible_reflect_input_shas = {
        reflect_input_sha,
        *[
            _sha256_text(
                json.dumps(
                    {**reflect_input_payload, "prompt_schema_version": ver},
                    sort_keys=True,
                    ensure_ascii=False,
                )
            )
            for ver in SUPPORTED_CONTRACT_VERSIONS
        ],
    }
    initial_chunks = _chunk_lossless_trace(full_trace, eff_chunk_chars)
    pending_chunks: deque[list[dict[str, Any]]] = deque(initial_chunks)
    overflow_splits = 0
    dispatched_chunks = 0
    succeeded_chunks: list[list[dict[str, Any]]] = []
    prior_notes: list[dict[str, Any]] = []
    invocations: list[dict[str, Any]] = []
    viewed_chars = 0
    chunks_viewed = 0
    final_parsed: dict[str, Any] = {}
    ckpt_done_chunks: dict[str, dict[str, Any]] = {}
    reflect_ckpt_state: dict[str, Any] = {}
    unsplittable_timeouts: dict[str, int] = {}
    full_findings_archive: list[dict[str, Any]] = []
    reflect_finished = False
    if checkpoint_path is not None and checkpoint_path.is_file():
        try:
            ckpt_obj = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            if (
                isinstance(ckpt_obj, dict)
                and ckpt_obj.get("raw_trace_sha") == raw_trace_sha
                and ckpt_obj.get("reflect_input_sha") in compatible_reflect_input_shas
            ):
                ckpt_done_chunks = ckpt_obj.get("chunks") if isinstance(ckpt_obj.get("chunks"), dict) else {}
                if isinstance(ckpt_obj.get("pending_invocation"), dict):
                    reflect_ckpt_state["pending_invocation"] = ckpt_obj["pending_invocation"]
                if isinstance(ckpt_obj.get("unsplittable_timeouts"), dict):
                    unsplittable_timeouts = {str(k): int(v) for k, v in ckpt_obj["unsplittable_timeouts"].items()}
                if isinstance(ckpt_obj.get("consolidation"), dict):
                    reflect_ckpt_state["consolidation"] = ckpt_obj["consolidation"]
                if isinstance(ckpt_obj.get("full_findings_archive"), list):
                    full_findings_archive = ckpt_obj["full_findings_archive"]
                if isinstance(ckpt_obj.get("readback_ledger"), dict):
                    reflect_ckpt_state["readback_ledger"] = ckpt_obj["readback_ledger"]
                if ckpt_obj.get("readback_turns_done") is not None:
                    reflect_ckpt_state["readback_turns_done"] = int(ckpt_obj["readback_turns_done"])
                if isinstance(ckpt_obj.get("pending_chunks"), list) and (ckpt_obj["pending_chunks"] or ckpt_obj.get("reflect_finished")):
                    pending_chunks = deque(ckpt_obj["pending_chunks"])
                    succeeded_chunks = ckpt_obj.get("succeeded_chunks") if isinstance(ckpt_obj.get("succeeded_chunks"), list) else []
                    prior_notes = ckpt_obj.get("prior_notes") if isinstance(ckpt_obj.get("prior_notes"), list) else []
                    if isinstance(ckpt_obj.get("catalog_view"), list):
                        catalog_view = ckpt_obj["catalog_view"]
                    overflow_splits = int(ckpt_obj.get("overflow_splits") or 0)
                    dispatched_chunks = int(ckpt_obj.get("dispatched_chunks") or 0)
                    viewed_chars = int(ckpt_obj.get("viewed_chars") or 0)
                    chunks_viewed = int(ckpt_obj.get("chunks_viewed") or 0)
                    if isinstance(ckpt_obj.get("invocations"), list):
                        invocations = ckpt_obj["invocations"]
                    if ckpt_obj.get("reflect_finished") and isinstance(ckpt_obj.get("final_parsed"), dict) and not pending_chunks:
                        try:
                            _validate_reflection_final_schema(ckpt_obj["final_parsed"])
                            final_parsed = ckpt_obj["final_parsed"]
                            reflect_finished = True
                        except ValueError:
                            reflect_finished = False
                            final_parsed = {}
                            reflect_ckpt_state.pop("pending_invocation", None)
                    if not reflect_finished and not pending_chunks:
                        # R1: Rebuild missing/empty pending_chunks from initial_chunks & verified ckpt_done_chunks
                        rebuilt = [
                            c for c in initial_chunks[:-1]
                            if _sha256_text(json.dumps(c, ensure_ascii=False)) not in ckpt_done_chunks
                        ]
                        rebuilt.append(initial_chunks[-1])
                        pending_chunks = deque(rebuilt)
                        succeeded_chunks = [
                            c for c in initial_chunks[:-1]
                            if _sha256_text(json.dumps(c, ensure_ascii=False)) in ckpt_done_chunks
                        ]
                        if not prior_notes and ckpt_done_chunks:
                            prior_notes = [
                                ckpt_done_chunks[_sha256_text(json.dumps(c, ensure_ascii=False))]["note"]
                                for c in succeeded_chunks
                                if _sha256_text(json.dumps(c, ensure_ascii=False)) in ckpt_done_chunks
                            ]
                        chunks_viewed = len(succeeded_chunks)
        except Exception as ck_exc:
            warnings.warn(f"Failed to load reflection checkpoint {checkpoint_path}: {ck_exc}", RuntimeWarning)
            ckpt_done_chunks = {}

    def _save_reflect_ckpt() -> None:
        if checkpoint_path is None:
            return
        try:
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_ck = checkpoint_path.with_name(f".{checkpoint_path.name}.tmp.{os.getpid()}")
            tmp_ck.write_text(
                json.dumps(
                    {
                        "ckpt_version": 2,
                        "raw_trace_sha": raw_trace_sha,
                        "reflect_input_sha": reflect_input_sha,
                        "chunks": ckpt_done_chunks,
                        "pending_invocation": reflect_ckpt_state.get("pending_invocation"),
                        "unsplittable_timeouts": unsplittable_timeouts,
                        "consolidation": reflect_ckpt_state.get("consolidation"),
                        "full_findings_archive": full_findings_archive,
                        "readback_ledger": reflect_ckpt_state.get("readback_ledger"),
                        "readback_turns_done": reflect_ckpt_state.get("readback_turns_done"),
                        "pending_chunks": list(pending_chunks),
                        "succeeded_chunks": succeeded_chunks,
                        "prior_notes": prior_notes,
                        "catalog_view": catalog_view,
                        "overflow_splits": overflow_splits,
                        "dispatched_chunks": dispatched_chunks,
                        "viewed_chars": viewed_chars,
                        "chunks_viewed": chunks_viewed,
                        "invocations": invocations,
                        "reflect_finished": reflect_finished,
                        "final_parsed": final_parsed if reflect_finished else None,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            tmp_ck.replace(checkpoint_path)
            reflect_ckpt_state.pop("ckpt_write_error", None)
        except Exception as ck_w_exc:
            reflect_ckpt_state["ckpt_write_error"] = f"{type(ck_w_exc).__name__}: {ck_w_exc}"
            warnings.warn(f"Failed to persist reflection checkpoint {checkpoint_path}: {ck_w_exc}", RuntimeWarning)

    while pending_chunks and not reflect_finished:
        if should_yield is not None and should_yield():
            _save_reflect_ckpt()
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        chunk = pending_chunks[0]
        chunk_str = json.dumps(chunk, ensure_ascii=False)
        chunk_sha = _sha256_text(chunk_str)
        is_last = len(pending_chunks) == 1
        est_total = chunks_viewed + len(pending_chunks)
        dispatched_chunks += 1

        try:
            if not is_last:
                if chunk_sha in ckpt_done_chunks:
                    cached_entry = ckpt_done_chunks[chunk_sha]
                    prior_notes.append(cached_entry["note"])
                    if isinstance(cached_entry.get("invocation"), dict):
                        invocations.append(cached_entry["invocation"])
                    succeeded_chunks.append(chunk)
                    viewed_chars += len(chunk_str)
                    chunks_viewed += 1
                    pending_chunks.popleft()
                    continue
                sys_chunk = (
                    "You are an AIOps Knowledge Reflection analyst reading a multi-chunk lossless session trace. "
                    "Extract directly observed tool facts, errors, fixes, verified outputs, and exact `msg_id`/`part_id` anchors from this chunk; "
                    "do NOT extrapolate unverified rules or cite prior-session assumptions. "
                    "Return ONLY JSON: {\"chunk_findings\": [\"...\"], \"cited_msg_ids\": [\"...\"]}."
                )
                u_chunk = json.dumps(
                    {
                        "session_id": session_id,
                        "chunk": f"{chunks_viewed + 1}/{est_total}",
                        "trace_chunk": chunk,
                        "prior_chunk_findings": prior_notes,
                    },
                    ensure_ascii=False,
                )
                if prior_notes:
                    try:
                        cap_c = get_runtime_context_capability()
                        avail_c = max(512, int(cap_c.get("context_limit") or 262144) - max(int(cap_c.get("output_reserve") or 16384), _adaptive_max_tokens_for_stage(f"reflection_chunk_{chunks_viewed + 1}")))
                        tok_c = count_chat_tokens([{"role": "system", "content": sys_chunk}, {"role": "user", "content": u_chunk}])
                        if tok_c.get("mode") in ("EXACT", "ESTIMATED") and int(tok_c.get("tokens") or 0) > avail_c:
                            condensed_pro = _consolidate_list_via_model(
                                model_caller,
                                label="prior_chunk_findings",
                                items=prior_notes,
                                stage_prefix="reflection_notes_consolidate",
                                should_yield=should_yield,
                                checkpoint_state=reflect_ckpt_state,
                                save_ckpt_fn=_save_reflect_ckpt,
                            )
                            if condensed_pro is not None:
                                prior_notes = condensed_pro
                                _save_reflect_ckpt()
                                u_chunk = json.dumps(
                                    {
                                        "session_id": session_id,
                                        "chunk": f"{chunks_viewed + 1}/{est_total}",
                                        "trace_chunk": chunk,
                                        "prior_chunk_findings": prior_notes,
                                    },
                                    ensure_ascii=False,
                                )
                    except WatcherYieldRequested:
                        _save_reflect_ckpt()
                        raise
                    except Exception:
                        pass
                try:
                    note_obj, chunk_invs = _invoke_and_validate_with_repair(
                        model_caller,
                        [{"role": "system", "content": sys_chunk}, {"role": "user", "content": u_chunk}],
                        stage=f"reflection_chunk_{chunks_viewed + 1}",
                        input_sha=_sha256_text(u_chunk),
                        required_list_key="chunk_findings",
                        repair_schema_hint='JSON {"chunk_findings": ["..."], "cited_msg_ids": ["..."]}',
                        should_yield=should_yield,
                        checkpoint_state=reflect_ckpt_state,
                        save_ckpt_fn=_save_reflect_ckpt,
                    )
                except WatcherYieldRequested:
                    _save_reflect_ckpt()
                    raise
                invocations.extend(chunk_invs)
                prior_notes.append(note_obj)
                full_findings_archive.append({"chunk_sha": chunk_sha, "note": note_obj})
                ckpt_done_chunks[chunk_sha] = {"note": note_obj, "invocation": invocations[-1]}
                succeeded_chunks.append(chunk)
                viewed_chars += len(chunk_str)
                chunks_viewed += 1
                pending_chunks.popleft()
                _save_reflect_ckpt()
                continue

            u_payload_obj: dict[str, Any] = {
                "session_id": session_id,
                "session_title": session_title,
                "chunk": f"{chunks_viewed + 1}/{est_total}",
                "prior_chunk_findings": prior_notes,
                "trace_chunk": chunk,
                "existing_catalog": catalog_view,
            }
            if full_findings_archive and len(prior_notes) < len(full_findings_archive):
                u_payload_obj["archived_findings_index"] = _build_archived_findings_index(full_findings_archive)
            if correction_feedback:
                u_payload_obj["correction_feedback"] = correction_feedback
            u_payload = json.dumps(u_payload_obj, ensure_ascii=False)
            stage_name = "reflection_final" if not correction_feedback else "reflection_self_correction"
            if prior_notes:
                try:
                    cap_f = get_runtime_context_capability()
                    avail_f = max(512, int(cap_f.get("context_limit") or 262144) - max(int(cap_f.get("output_reserve") or 16384), _adaptive_max_tokens_for_stage(stage_name)))
                    tok_f = count_chat_tokens([{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}])
                    if tok_f.get("mode") in ("EXACT", "ESTIMATED") and int(tok_f.get("tokens") or 0) > avail_f:
                        condensed_pro_f = _consolidate_list_via_model(
                            model_caller,
                            label="prior_chunk_findings",
                            items=prior_notes,
                            stage_prefix="reflection_notes_consolidate",
                            should_yield=should_yield,
                            checkpoint_state=reflect_ckpt_state,
                            save_ckpt_fn=_save_reflect_ckpt,
                        )
                        if condensed_pro_f is not None:
                            prior_notes = condensed_pro_f
                            _save_reflect_ckpt()
                            u_payload_obj["prior_chunk_findings"] = prior_notes
                            if full_findings_archive:
                                u_payload_obj["archived_findings_index"] = _build_archived_findings_index(full_findings_archive)
                            u_payload = json.dumps(u_payload_obj, ensure_ascii=False)
                except WatcherYieldRequested:
                    _save_reflect_ckpt()
                    raise
                except Exception:
                    pass
            if isinstance(reflect_ckpt_state.get("readback_ledger"), dict):
                u_payload_obj["retrieved_archive_details"] = reflect_ckpt_state["readback_ledger"]
                u_payload = json.dumps(u_payload_obj, ensure_ascii=False)

            def _reflect_or_readback_validator(obj: dict[str, Any]) -> None:
                if "request_archive_refs" in obj:
                    forbidden = {"should_learn", "category", "title", "cue", "applicability_conditions", "generalized_lesson", "evidence_citations", "semantic_relation"}
                    if forbidden & set(obj.keys()):
                        raise InvalidModelOutputError(
                            "Mixed read-back request and final reflection keys; output must be mutually exclusive",
                            error_kind="schema_invalid",
                        )
                    refs = obj.get("request_archive_refs")
                    if not isinstance(refs, list) or not refs or not all(isinstance(x, str) and x.strip() for x in refs):
                        raise InvalidModelOutputError("request_archive_refs must be a non-empty list of strings", error_kind="schema_invalid")
                    return
                _validate_reflection_final_schema(obj)

            try:
                rb_start = int(reflect_ckpt_state.get("readback_turns_done") or 0)
                for _rb_turn in range(rb_start, 3):
                    if should_yield is not None and should_yield():
                        _save_reflect_ckpt()
                        raise WatcherYieldRequested("yielded_to_foreground_chat")
                    turn_stage = stage_name if _rb_turn == 0 else f"{stage_name}_readback_{_rb_turn}"
                    allow_rb = bool(full_findings_archive and _rb_turn < 2)
                    turn_parsed, final_invs = _invoke_and_validate_with_repair(
                        model_caller,
                        [{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}],
                        stage=turn_stage,
                        input_sha=_sha256_text(u_payload),
                        expected_keys=None if allow_rb else ("should_learn",),
                        schema_validator=_reflect_or_readback_validator if allow_rb else _validate_reflection_final_schema,
                        repair_schema_hint=(
                            "a SINGLE valid JSON object matching the exact schema "
                            "(keys: should_learn, title, category, cue, applicability_conditions, "
                            "generalized_lesson, evidence_citations, semantic_relation, target_id)"
                        ),
                        should_yield=should_yield,
                        checkpoint_state=reflect_ckpt_state,
                        save_ckpt_fn=_save_reflect_ckpt,
                    )
                    invocations.extend(final_invs)
                    if allow_rb and "request_archive_refs" in turn_parsed:
                        details = _resolve_archive_refs(turn_parsed["request_archive_refs"], full_findings_archive, full_trace)
                        ledger = reflect_ckpt_state.setdefault("readback_ledger", {"items": [], "statuses": {}, "continuation_refs": []})
                        seen_keys = {(it.get("ref_type"), it.get("claim_id"), it.get("msg_id"), it.get("part_id"), it.get("offset")) for it in ledger["items"]}
                        for it in details["items"]:
                            k = (it.get("ref_type"), it.get("claim_id"), it.get("msg_id"), it.get("part_id"), it.get("offset"))
                            if k not in seen_keys:
                                ledger["items"].append(it)
                                seen_keys.add(k)
                        ledger["statuses"].update(details["statuses"])
                        prev_cont = [c for c in (ledger.get("continuation_refs") or []) if details["statuses"].get(c) != "fulfilled" and c not in turn_parsed["request_archive_refs"]]
                        for nc in details["continuation_refs"]:
                            if nc not in prev_cont:
                                prev_cont.append(nc)
                        ledger["continuation_refs"] = prev_cont
                        reflect_ckpt_state["readback_turns_done"] = _rb_turn + 1
                        _save_reflect_ckpt()
                        u_payload_obj["retrieved_archive_details"] = ledger
                        u_payload = json.dumps(u_payload_obj, ensure_ascii=False)
                        continue
                    final_parsed = turn_parsed
                    reflect_ckpt_state.pop("readback_turns_done", None)
                    break
            except WatcherYieldRequested:
                _save_reflect_ckpt()
                raise
            succeeded_chunks.append(chunk)
            viewed_chars += len(chunk_str)
            chunks_viewed += 1
            pending_chunks.popleft()
            reflect_finished = True
            _save_reflect_ckpt()
            break
        except (ContextBudgetExceededError, OutputLengthExceededError, StrataCallTimeoutError, InvalidModelOutputError) as exc:
            if isinstance(exc, InvalidModelOutputError):
                inv_key = f"inv:{chunk_sha}"
                cnt_inv = unsplittable_timeouts.get(inv_key, 0) + 1
                cnt_inv_total = unsplittable_timeouts.get("__invalid_json_splits__", 0) + 1
                unsplittable_timeouts[inv_key] = cnt_inv
                unsplittable_timeouts["__invalid_json_splits__"] = cnt_inv_total
                reflect_ckpt_state.pop("pending_invocation", None)
                split_pair_inv = _split_overflowing_chunk(chunk)
                if split_pair_inv is not None and cnt_inv < 2 and cnt_inv_total <= 2:
                    left_c, right_c = split_pair_inv
                    pending_chunks.popleft()
                    pending_chunks.appendleft(right_c)
                    pending_chunks.appendleft(left_c)
                    overflow_splits += 1
                    _save_reflect_ckpt()
                    continue
                _save_reflect_ckpt()
                raise exc
            split_pair = _split_overflowing_chunk(chunk)
            if split_pair is not None:
                left_c, right_c = split_pair
                pending_chunks.popleft()
                pending_chunks.appendleft(right_c)
                pending_chunks.appendleft(left_c)
                overflow_splits += 1
                _save_reflect_ckpt()
                continue
            if isinstance(exc, StrataCallTimeoutError):
                cnt_to = unsplittable_timeouts.get(chunk_sha, 0) + 1
                unsplittable_timeouts[chunk_sha] = cnt_to
                _save_reflect_ckpt()
                if cnt_to >= 2:
                    raise exc
            if should_yield is not None and should_yield():
                _save_reflect_ckpt()
                raise WatcherYieldRequested("yielded_to_foreground_chat")
            try:
                condensed_notes = _consolidate_list_via_model(
                    model_caller,
                    label="prior_chunk_findings",
                    items=prior_notes,
                    stage_prefix="reflection_notes_consolidate",
                    should_yield=should_yield,
                    checkpoint_state=reflect_ckpt_state,
                    save_ckpt_fn=_save_reflect_ckpt,
                )
            except WatcherYieldRequested:
                _save_reflect_ckpt()
                raise
            if condensed_notes is not None:
                prior_notes = condensed_notes
                overflow_splits += 1
                _save_reflect_ckpt()
                continue
            if is_last and catalog_view:
                if should_yield is not None and should_yield():
                    _save_reflect_ckpt()
                    raise WatcherYieldRequested("yielded_to_foreground_chat")
                try:
                    condensed_cat = _consolidate_list_via_model(
                        model_caller,
                        label="existing_catalog",
                        items=catalog_view,
                        stage_prefix="reflection_catalog_consolidate",
                        should_yield=should_yield,
                        checkpoint_state=reflect_ckpt_state,
                        save_ckpt_fn=_save_reflect_ckpt,
                    )
                except WatcherYieldRequested:
                    _save_reflect_ckpt()
                    raise
                if condensed_cat is not None:
                    catalog_view = condensed_cat
                    overflow_splits += 1
                    _save_reflect_ckpt()
                    continue
            if isinstance(exc, (OutputLengthExceededError, StrataCallTimeoutError)):
                raise exc
            return {
                "eligible": False,
                "retry_pending": False,
                "context_budget_exceeded": True,
                "token_budget": exc.budget,
                "reason": str(exc),
                "evidence_coverage": _build_coverage_manifest(
                    full_trace=full_trace,
                    initial_chunks=initial_chunks,
                    dispatched_chunks=dispatched_chunks,
                    succeeded_chunks=succeeded_chunks,
                    pending_count=1 + len(pending_chunks),
                    overflow_splits=overflow_splits,
                    synthesized=False,
                    eff_chunk_chars=eff_chunk_chars,
                    all_auth_ids=all_auth_ids,
                ),
            }

    coverage = _build_coverage_manifest(
        full_trace=full_trace,
        initial_chunks=initial_chunks,
        dispatched_chunks=dispatched_chunks,
        succeeded_chunks=succeeded_chunks,
        pending_count=len(pending_chunks),
        overflow_splits=overflow_splits,
        synthesized=bool(final_parsed),
        eff_chunk_chars=eff_chunk_chars,
        all_auth_ids=all_auth_ids,
    )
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

    sources_list = _require_str_list(final_parsed, "sources") if isinstance(final_parsed.get("sources"), list) else []
    research_claims_list = _require_str_list(final_parsed, "research_claims") if isinstance(final_parsed.get("research_claims"), list) else []
    verified_claims_list = _require_str_list(final_parsed, "verified_claims") if isinstance(final_parsed.get("verified_claims"), list) else []
    claims_list = final_parsed.get("claims") if isinstance(final_parsed.get("claims"), list) else []
    hypotheses_list = _require_str_list(final_parsed, "hypotheses_or_recommendations") if isinstance(final_parsed.get("hypotheses_or_recommendations"), list) else []

    return {
        "eligible": True,
        "contract_version": CURRENT_CONTRACT_VERSION,
        "session_id": session_id,
        "session_title": title,
        "category": category,
        "cue": cue,
        "applicability_conditions": applicability,
        "generalized_lesson": generalized_lesson,
        "claims": claims_list,
        "hypotheses_or_recommendations": hypotheses_list,
        "research_claims": research_claims_list,
        "ephemeral_observations": ephemeral_obs,
        "sources": sources_list,
        "verified_claims": verified_claims_list,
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
    claims_raw = cand.get("claims")
    is_v54 = cand.get("contract_version") in SUPPORTED_CONTRACT_VERSIONS
    if is_v54 and (not isinstance(claims_raw, list) or not claims_raw):
        return False, "v5.4 candidate requires non-empty structured claims list"
    if claims_raw is not None:
        if not isinstance(claims_raw, list):
            return False, "Invalid claims format (must be list)"
        seen_cids: set[str] = set()
        for cl in claims_raw:
            if not isinstance(cl, dict) or not str(cl.get("claim_id") or "").strip() or not str(cl.get("statement") or "").strip():
                return False, "Each claim must have non-empty claim_id and statement"
            cid = str(cl.get("claim_id") or "").strip()
            if cid in seen_cids:
                return False, f"Duplicate claim_id: {cid}"
            seen_cids.add(cid)
            refs = cl.get("evidence_refs")
            if not isinstance(refs, list) or not refs:
                return False, f"Claim {cid} missing non-empty evidence_refs"
            for rf in refs:
                if not isinstance(rf, dict) or not str(rf.get("msg_id") or "").strip():
                    return False, f"Claim {cid} has invalid evidence_ref"
                if not (str(rf.get("part_id") or "").strip() or rf.get("offset") is not None):
                    return False, f"Claim {cid} evidence_ref missing part_id or offset"
                if valid_msg_ids is not None and str(rf.get("msg_id") or "") not in valid_msg_ids:
                    return False, f"Claim {cid} ref msg_id not found: {rf.get('msg_id')}"
    return True, "Schema and provenance anchors valid"


def model_verify_knowledge(
    cand: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
    should_yield: Callable[[], bool] | None = None,
    checkpoint_path: Path | None = None,
) -> dict[str, Any]:
    """Independent Model-driven verification against lossless authoritative session chunks."""
    full_trace, _, _, all_ver_auth_ids = _build_lossless_trace(messages)
    coverage = cand.get("evidence_coverage") or {}
    if coverage and not coverage.get("full_coverage"):
        return {
            "knowledge_verified": False,
            "verification_reason": "Incomplete evidence coverage during reflection; cannot claim full verification.",
            "unsupported_claims": ["incomplete_evidence_coverage"],
            "verified_claims": [],
            "hypotheses_or_recommendations": [],
            "verification_invocation": None,
        }

    sys_msg_base = (
        "You are an independent Knowledge Verification Auditor. "
        "Verify whether EACH claim in the candidate lesson is genuinely supported by independent verified tool outputs or verified facts in the trace. "
        "Distinguish: (1) directly observed tool/file facts, (2) claims from verified official documentation, "
        "(3) general inference/hypotheses, and (4) ephemeral/scope/reset-dependent state. "
        "Reject (`knowledge_verified: false`) if: (a) an error occurred and an unrelated tool succeeded without fixing the original error, "
        "(b) any factual claim contradicts tool outputs, (c) unresolved factual claims remain unsupported, or "
        "(d) a NULL/zero/empty counter or single-table/single-node observation is generalized into an absolute instance-wide negative claim "
        "without verifying stats reset, scope, or retention window via tool/source evidence. "
        "Return ONLY JSON with strict types: "
        "{\"knowledge_verified\": boolean (true/false), \"verification_reason\": string, "
        "\"verified_claims\": array of strings, \"hypotheses_or_recommendations\": array of strings, "
        "\"unresolved_factual_claims\": array of strings, "
        "\"claim_verdicts\": array of {\"claim_id\": string, \"status\": \"supported\"|\"unsupported\"|\"contradicted\", \"reason\": string, \"evidence_refs\": [{\"msg_id\": string, \"part_id\": string, \"quote\": string}]}}."
    )
    sys_msg_readback = (
        sys_msg_base[:-1]
        + " When `archived_findings_index` is present and you need full details of an observation or raw trace message (or next page via `continuation_ref`), "
        "you MAY output ONLY `{\"request_archive_refs\": [\"claim_chunk_1\", \"msg_02#part=prt_02&offset=0\"]}` (NEVER mix `request_archive_refs` with final verification keys)."
    )
    sys_msg = sys_msg_base
    eff_chunk_chars = _compute_effective_chunk_chars(
        requested_max_chars=max_chunk_chars,
        sys_prompt=sys_msg,
        catalog_view=[],
    )
    initial_ver_chunks = _chunk_lossless_trace(full_trace, eff_chunk_chars)
    pending_ver: deque[list[dict[str, Any]]] = deque(initial_ver_chunks)
    prior_ver_notes: list[dict[str, Any]] = []
    ver_invocations: list[dict[str, Any]] = []
    ver_succeeded: list[list[dict[str, Any]]] = []
    ver_dispatched = 0
    ver_overflow_splits = 0
    parsed: dict[str, Any] = {}
    ver_chunks_done = 0
    raw_trace_sha = _sha256_bytes(json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    caller_id = (
        getattr(model_caller, "__qualname__", None)
        or getattr(model_caller, "__name__", None)
        or type(model_caller).__name__
    )
    canonical_cand = _canonical_candidate_for_verification(cand)
    canonical_cand_sha = _sha256_bytes(json.dumps(canonical_cand, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    verify_input_sha = _sha256_bytes(
        json.dumps(
            {
                "raw_trace_sha": raw_trace_sha,
                "candidate": canonical_cand,
                "verifier_sys_msg": sys_msg,
                "max_chunk_chars": max_chunk_chars,
                "eff_chunk_chars": eff_chunk_chars,
                "initial_chunk_count": len(initial_ver_chunks),
                "model_caller": caller_id,
                "prompt_schema_version": CURRENT_CONTRACT_VERSION,
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    )
    ckpt_obj_full: dict[str, Any] = {}
    ver_ckpt_chunks: dict[str, dict[str, Any]] = {}
    ver_unsplittable_timeouts: dict[str, int] = {}
    full_ver_findings_archive: list[dict[str, Any]] = []
    verify_finished = False
    parsed: dict[str, Any] = {}
    if checkpoint_path is not None and checkpoint_path.is_file():
        try:
            loaded_ck = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            if isinstance(loaded_ck, dict) and loaded_ck.get("raw_trace_sha") == raw_trace_sha:
                ckpt_obj_full = loaded_ck
                if loaded_ck.get("verify_input_sha") == verify_input_sha and isinstance(loaded_ck.get("verify_chunks"), dict):
                    ver_ckpt_chunks = loaded_ck["verify_chunks"]
                if loaded_ck.get("verify_input_sha") == verify_input_sha and isinstance(loaded_ck.get("ver_unsplittable_timeouts"), dict):
                    ver_unsplittable_timeouts = {str(k): int(v) for k, v in loaded_ck["ver_unsplittable_timeouts"].items()}
                if loaded_ck.get("verify_input_sha") == verify_input_sha and isinstance(loaded_ck.get("verify_full_findings_archive"), list):
                    full_ver_findings_archive = loaded_ck["verify_full_findings_archive"]
                if (
                    loaded_ck.get("verify_input_sha") == verify_input_sha
                    and isinstance(loaded_ck.get("verify_pending_chunks"), list)
                    and (loaded_ck["verify_pending_chunks"] or loaded_ck.get("verify_finished"))
                ):
                    pending_ver = deque(loaded_ck["verify_pending_chunks"])
                    if isinstance(loaded_ck.get("verify_succeeded"), list):
                        ver_succeeded = loaded_ck["verify_succeeded"]
                    if isinstance(loaded_ck.get("verify_prior_notes"), list):
                        prior_ver_notes = loaded_ck["verify_prior_notes"]
                    ver_overflow_splits = int(loaded_ck.get("verify_overflow_splits") or 0)
                    ver_dispatched = int(loaded_ck.get("verify_dispatched") or 0)
                    ver_chunks_done = int(loaded_ck.get("verify_chunks_done") or 0)
                    if isinstance(loaded_ck.get("verify_invocations"), list):
                        ver_invocations = loaded_ck["verify_invocations"]
                    if loaded_ck.get("verify_finished") and isinstance(loaded_ck.get("verify_final_parsed"), dict) and not pending_ver:
                        try:
                            _validate_verify_final_schema(loaded_ck["verify_final_parsed"])
                            parsed = loaded_ck["verify_final_parsed"]
                            verify_finished = True
                        except ValueError:
                            verify_finished = False
                            parsed = {}
                            ckpt_obj_full.pop("pending_invocation", None)
                    if not verify_finished and not pending_ver:
                        # R1: Rebuild missing/empty pending_ver from initial_ver_chunks
                        ver_rebuilt = [
                            c for c in initial_ver_chunks[:-1]
                            if _sha256_text(json.dumps(c, ensure_ascii=False)) not in {
                                v.get("chunk_sha") for v in ver_ckpt_chunks.values() if isinstance(v, dict)
                            }
                        ]
                        ver_rebuilt.append(initial_ver_chunks[-1])
                        pending_ver = deque(ver_rebuilt)
                        if ver_succeeded and ver_succeeded[-1] == ver_rebuilt[-1]:
                            ver_succeeded = ver_succeeded[:-1]
                        ver_chunks_done = len(ver_succeeded)
        except Exception as ck_exc:
            warnings.warn(f"Failed to load verification checkpoint {checkpoint_path}: {ck_exc}", RuntimeWarning)
            ckpt_obj_full = {}
            ver_ckpt_chunks = {}

    def _save_verify_ckpt() -> None:
        if checkpoint_path is None:
            return
        try:
            ckpt_obj_full["raw_trace_sha"] = raw_trace_sha
            ckpt_obj_full["verify_input_sha"] = verify_input_sha
            ckpt_obj_full["verify_chunks"] = ver_ckpt_chunks
            ckpt_obj_full["ver_unsplittable_timeouts"] = ver_unsplittable_timeouts
            ckpt_obj_full["verify_full_findings_archive"] = full_ver_findings_archive
            ckpt_obj_full["verify_pending_chunks"] = list(pending_ver)
            ckpt_obj_full["verify_succeeded"] = ver_succeeded
            ckpt_obj_full["verify_prior_notes"] = prior_ver_notes
            ckpt_obj_full["verify_overflow_splits"] = ver_overflow_splits
            ckpt_obj_full["verify_dispatched"] = ver_dispatched
            ckpt_obj_full["verify_chunks_done"] = ver_chunks_done
            ckpt_obj_full["verify_invocations"] = ver_invocations
            ckpt_obj_full["verify_finished"] = verify_finished
            ckpt_obj_full["verify_final_parsed"] = parsed if verify_finished else None
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_ck = checkpoint_path.with_name(f".{checkpoint_path.name}.tmp.{os.getpid()}")
            tmp_ck.write_text(json.dumps(ckpt_obj_full, ensure_ascii=False), encoding="utf-8")
            tmp_ck.replace(checkpoint_path)
            ckpt_obj_full.pop("verify_ckpt_write_error", None)
        except Exception as ck_w_exc:
            ckpt_obj_full["verify_ckpt_write_error"] = f"{type(ck_w_exc).__name__}: {ck_w_exc}"
            warnings.warn(f"Failed to persist verification checkpoint {checkpoint_path}: {ck_w_exc}", RuntimeWarning)

    while pending_ver and not verify_finished:
        if should_yield is not None and should_yield():
            _save_verify_ckpt()
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        chunk = pending_ver[0]
        chunk_sha = _sha256_text(json.dumps(chunk, ensure_ascii=False))
        is_last = len(pending_ver) == 1
        est_total = ver_chunks_done + len(pending_ver)
        ver_dispatched += 1
        try:
            if not is_last:
                sys_c = (
                    "You are an independent Knowledge Verification Auditor inspecting a chunk of a lossless trace. "
                    "Record any errors, unresolved issues, or verified outputs relevant to the candidate. "
                    "Return ONLY JSON: {\"chunk_observations\": [\"...\"]}."
                )
                u_c = json.dumps(
                    {
                        "chunk_index": f"{ver_chunks_done + 1}/{est_total}",
                        "candidate": canonical_cand,
                        "trace_chunk": chunk,
                    },
                    ensure_ascii=False,
                )
                chunk_cache_key = _sha256_text(
                    json.dumps(
                        {
                            "verify_input_sha": verify_input_sha,
                            "chunk_sha": chunk_sha,
                            "stage": f"verify_chunk_{ver_chunks_done + 1}",
                            "sys_c": sys_c,
                            "u_c": u_c,
                        },
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                )
                c_entry = ver_ckpt_chunks.get(chunk_cache_key)
                if (
                    isinstance(c_entry, dict)
                    and c_entry.get("verify_input_sha") == verify_input_sha
                    and c_entry.get("chunk_sha") == chunk_sha
                    and isinstance(c_entry.get("note"), dict)
                ):
                    prior_ver_notes.append(c_entry["note"])
                    if isinstance(c_entry.get("invocation"), dict):
                        ver_invocations.append(c_entry["invocation"])
                    ver_succeeded.append(chunk)
                    ver_chunks_done += 1
                    pending_ver.popleft()
                    continue
                try:
                    note_v, v_chunk_invs = _invoke_and_validate_with_repair(
                        model_caller,
                        [{"role": "system", "content": sys_c}, {"role": "user", "content": u_c}],
                        stage=f"verify_chunk_{ver_chunks_done + 1}",
                        input_sha=_sha256_text(u_c),
                        required_list_key="chunk_observations",
                        repair_schema_hint='JSON {"chunk_observations": ["..."]}',
                        should_yield=should_yield,
                        checkpoint_state=ckpt_obj_full,
                        save_ckpt_fn=_save_verify_ckpt,
                    )
                except WatcherYieldRequested:
                    _save_verify_ckpt()
                    raise
                ver_invocations.extend(v_chunk_invs)
                prior_ver_notes.append(note_v)
                full_ver_findings_archive.append({"chunk_sha": chunk_sha, "note": note_v})
                ver_ckpt_chunks[chunk_cache_key] = {
                    "verify_input_sha": verify_input_sha,
                    "chunk_sha": chunk_sha,
                    "note": note_v,
                    "invocation": ver_invocations[-1],
                }
                ver_succeeded.append(chunk)
                ver_chunks_done += 1
                pending_ver.popleft()
                _save_verify_ckpt()
                continue

            u_payload_v_obj = {
                "candidate": canonical_cand,
                "prior_chunk_observations": prior_ver_notes,
                "authoritative_trace_chunk": chunk,
            }
            if full_ver_findings_archive and len(prior_ver_notes) < len(full_ver_findings_archive):
                u_payload_v_obj["archived_findings_index"] = _build_archived_findings_index(full_ver_findings_archive)
            u_payload = json.dumps(u_payload_v_obj, ensure_ascii=False)
            if prior_ver_notes:
                try:
                    cap_v = get_runtime_context_capability()
                    avail_v = max(512, int(cap_v.get("context_limit") or 262144) - max(int(cap_v.get("output_reserve") or 16384), _adaptive_max_tokens_for_stage("verify_final")))
                    tok_v = count_chat_tokens([{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}])
                    if tok_v.get("mode") in ("EXACT", "ESTIMATED") and int(tok_v.get("tokens") or 0) > avail_v:
                        condensed_v_pro = _consolidate_list_via_model(
                            model_caller,
                            label="prior_chunk_observations",
                            items=prior_ver_notes,
                            stage_prefix="verify_notes_consolidate",
                            should_yield=should_yield,
                            checkpoint_state=ckpt_obj_full,
                            save_ckpt_fn=_save_verify_ckpt,
                        )
                        if condensed_v_pro is not None:
                            prior_ver_notes = condensed_v_pro
                            _save_verify_ckpt()
                            u_payload_v_obj["prior_chunk_observations"] = prior_ver_notes
                            if full_ver_findings_archive:
                                u_payload_v_obj["archived_findings_index"] = _build_archived_findings_index(full_ver_findings_archive)
                            u_payload = json.dumps(u_payload_v_obj, ensure_ascii=False)
                except WatcherYieldRequested:
                    _save_verify_ckpt()
                    raise
                except Exception:
                    pass
            if isinstance(ckpt_obj_full.get("verify_readback_ledger"), dict):
                u_payload_v_obj["retrieved_archive_details"] = ckpt_obj_full["verify_readback_ledger"]
                u_payload = json.dumps(u_payload_v_obj, ensure_ascii=False)

            def _verify_or_readback_validator(obj: dict[str, Any]) -> None:
                if "request_archive_refs" in obj:
                    forbidden = {"knowledge_verified", "verification_reason", "verified_claims", "unresolved_factual_claims", "unsupported_claims"}
                    if forbidden & set(obj.keys()):
                        raise InvalidModelOutputError(
                            "Mixed read-back request and final verification keys; output must be mutually exclusive",
                            error_kind="schema_invalid",
                        )
                    refs = obj.get("request_archive_refs")
                    if not isinstance(refs, list) or not refs or not all(isinstance(x, str) and x.strip() for x in refs):
                        raise InvalidModelOutputError("request_archive_refs must be a non-empty list of strings", error_kind="schema_invalid")
                    return
                _validate_verify_final_schema(obj)

            try:
                v_rb_start = int(ckpt_obj_full.get("verify_readback_turns_done") or 0)
                for _vrb_turn in range(v_rb_start, 3):
                    if should_yield is not None and should_yield():
                        _save_verify_ckpt()
                        raise WatcherYieldRequested("yielded_to_foreground_chat")
                    v_turn_stage = "verify_final" if _vrb_turn == 0 else f"verify_final_readback_{_vrb_turn}"
                    v_allow_rb = bool(full_ver_findings_archive and _vrb_turn < 2)
                    v_turn_sys_msg = sys_msg_readback if v_allow_rb else sys_msg_base
                    v_repair_hint = (
                        'JSON {"knowledge_verified": bool, "verification_reason": str, '
                        '"verified_claims": [str], "hypotheses_or_recommendations": [str], '
                        '"unresolved_factual_claims": [str], '
                        '"claim_verdicts": [{"claim_id": str, "status": "supported"|"unsupported"|"contradicted", '
                        '"reason": str, "evidence_refs": [{"msg_id": str, "part_id": str, "quote": str}]}]}'
                    )
                    if v_allow_rb:
                        v_repair_hint += ' OR (ONLY if archive readback is needed) {"request_archive_refs": [str]}'
                    v_turn_parsed, v_final_invs = _invoke_and_validate_with_repair(
                        model_caller,
                        [{"role": "system", "content": v_turn_sys_msg}, {"role": "user", "content": u_payload}],
                        stage=v_turn_stage,
                        input_sha=_sha256_text(u_payload),
                        schema_validator=_verify_or_readback_validator if v_allow_rb else _validate_verify_final_schema,
                        repair_schema_hint=v_repair_hint,
                        should_yield=should_yield,
                        checkpoint_state=ckpt_obj_full,
                        save_ckpt_fn=_save_verify_ckpt,
                    )
                    ver_invocations.extend(v_final_invs)
                    if v_allow_rb and "request_archive_refs" in v_turn_parsed:
                        v_details = _resolve_archive_refs(v_turn_parsed["request_archive_refs"], full_ver_findings_archive, full_trace)
                        v_ledger = ckpt_obj_full.setdefault("verify_readback_ledger", {"items": [], "statuses": {}, "continuation_refs": []})
                        v_seen = {(it.get("ref_type"), it.get("claim_id"), it.get("msg_id"), it.get("part_id"), it.get("offset")) for it in v_ledger["items"]}
                        for it in v_details["items"]:
                            k = (it.get("ref_type"), it.get("claim_id"), it.get("msg_id"), it.get("part_id"), it.get("offset"))
                            if k not in v_seen:
                                v_ledger["items"].append(it)
                                v_seen.add(k)
                        v_ledger["statuses"].update(v_details["statuses"])
                        v_prev_cont = [c for c in (v_ledger.get("continuation_refs") or []) if v_details["statuses"].get(c) != "fulfilled" and c not in v_turn_parsed["request_archive_refs"]]
                        for nc in v_details["continuation_refs"]:
                            if nc not in v_prev_cont:
                                v_prev_cont.append(nc)
                        v_ledger["continuation_refs"] = v_prev_cont
                        ckpt_obj_full["verify_readback_turns_done"] = _vrb_turn + 1
                        _save_verify_ckpt()
                        u_payload_v_obj["retrieved_archive_details"] = v_ledger
                        u_payload = json.dumps(u_payload_v_obj, ensure_ascii=False)
                        continue
                    parsed = v_turn_parsed
                    ckpt_obj_full.pop("verify_readback_turns_done", None)
                    break
            except WatcherYieldRequested:
                _save_verify_ckpt()
                raise
            ver_succeeded.append(chunk)
            ver_chunks_done += 1
            pending_ver.popleft()
            verify_finished = True
            _save_verify_ckpt()
            break
        except (ContextBudgetExceededError, OutputLengthExceededError, StrataCallTimeoutError, InvalidModelOutputError) as exc:
            if isinstance(exc, InvalidModelOutputError):
                inv_key = f"inv:{chunk_sha}"
                cnt_inv = ver_unsplittable_timeouts.get(inv_key, 0) + 1
                cnt_inv_total = ver_unsplittable_timeouts.get("__invalid_json_splits__", 0) + 1
                ver_unsplittable_timeouts[inv_key] = cnt_inv
                ver_unsplittable_timeouts["__invalid_json_splits__"] = cnt_inv_total
                ckpt_obj_full.pop("pending_invocation", None)
                split_pair_inv = _split_overflowing_chunk(chunk)
                if split_pair_inv is not None and cnt_inv < 2 and cnt_inv_total <= 2:
                    left_c, right_c = split_pair_inv
                    pending_ver.popleft()
                    pending_ver.appendleft(right_c)
                    pending_ver.appendleft(left_c)
                    ver_overflow_splits += 1
                    _save_verify_ckpt()
                    continue
                _save_verify_ckpt()
                raise exc
            split_pair = _split_overflowing_chunk(chunk)
            if split_pair is not None:
                left_c, right_c = split_pair
                pending_ver.popleft()
                pending_ver.appendleft(right_c)
                pending_ver.appendleft(left_c)
                ver_overflow_splits += 1
                _save_verify_ckpt()
                continue
            if isinstance(exc, StrataCallTimeoutError):
                cnt_to = ver_unsplittable_timeouts.get(chunk_sha, 0) + 1
                ver_unsplittable_timeouts[chunk_sha] = cnt_to
                _save_verify_ckpt()
                if cnt_to >= 2:
                    raise exc
            if should_yield is not None and should_yield():
                _save_verify_ckpt()
                raise WatcherYieldRequested("yielded_to_foreground_chat")
            try:
                condensed_ver = _consolidate_list_via_model(
                    model_caller,
                    label="prior_chunk_observations",
                    items=prior_ver_notes,
                    stage_prefix="verify_notes_consolidate",
                    should_yield=should_yield,
                    checkpoint_state=ckpt_obj_full,
                    save_ckpt_fn=_save_verify_ckpt,
                )
            except WatcherYieldRequested:
                _save_verify_ckpt()
                raise
            if condensed_ver is not None:
                prior_ver_notes = condensed_ver
                ver_overflow_splits += 1
                _save_verify_ckpt()
                continue
            if isinstance(exc, (OutputLengthExceededError, StrataCallTimeoutError)):
                raise exc
            return {
                "knowledge_verified": False,
                "context_budget_exceeded": True,
                "token_budget": exc.budget,
                "verification_reason": str(exc),
                "unsupported_claims": ["context_budget_exceeded"],
                "verified_claims": [],
                "hypotheses_or_recommendations": [],
                "verification_invocation": ver_invocations[-1] if ver_invocations else None,
                "verification_invocations": ver_invocations,
                "evidence_coverage": _build_coverage_manifest(
                    full_trace=full_trace,
                    initial_chunks=initial_ver_chunks,
                    dispatched_chunks=ver_dispatched,
                    succeeded_chunks=ver_succeeded,
                    pending_count=1 + len(pending_ver),
                    overflow_splits=ver_overflow_splits,
                    synthesized=False,
                    eff_chunk_chars=eff_chunk_chars,
                    all_auth_ids=all_ver_auth_ids,
                ),
            }

    ver_coverage = _build_coverage_manifest(
        full_trace=full_trace,
        initial_chunks=initial_ver_chunks,
        dispatched_chunks=ver_dispatched,
        succeeded_chunks=ver_succeeded,
        pending_count=len(pending_ver),
        overflow_splits=ver_overflow_splits,
        synthesized=bool(parsed),
        eff_chunk_chars=eff_chunk_chars,
        all_auth_ids=all_ver_auth_ids,
    )
    k_verified = _require_bool(parsed, "knowledge_verified")
    v_reason = _require_str(parsed, "verification_reason")
    unsup_key = "unresolved_factual_claims" if "unresolved_factual_claims" in parsed else "unsupported_claims"
    unsup = _require_str_list(parsed, unsup_key) if unsup_key in parsed else []
    verified_claims = _require_str_list(parsed, "verified_claims") if "verified_claims" in parsed else []
    hyps = _require_str_list(parsed, "hypotheses_or_recommendations") if "hypotheses_or_recommendations" in parsed else []
    claim_verdicts_raw = parsed.get("claim_verdicts") if isinstance(parsed.get("claim_verdicts"), list) else []
    claim_verdicts: list[dict[str, Any]] = []
    # Build authoritative (msg_id -> {part_id -> serialized_part_text}) map from full_trace to validate bindings & quotes
    auth_parts_by_msg: dict[str, dict[str, str]] = {}
    for _tm in full_trace:
        _tmid = str(_tm.get("msg_id") or "")
        _pmap: dict[str, str] = {}
        for _pi, _tp in enumerate(_tm.get("parts") or []):
            _pid = str(_tp.get("id") or _tp.get("part_index") or _pi)
            _pmap[_pid] = json.dumps(_tp, ensure_ascii=False)
        if _tmid:
            auth_parts_by_msg[_tmid] = _pmap

    cand_claims_list = [c for c in (cand.get("claims") or []) if isinstance(c, dict)]
    cand_claims_by_id = {str(c.get("claim_id") or "").strip(): c for c in cand_claims_list if str(c.get("claim_id") or "").strip()}
    seen_verdict_ids: set[str] = set()

    def _norm_ws(s: str) -> str:
        return " ".join(str(s or "").split()).strip().lower()

    allowed_cv_keys = {"claim_id", "statement", "status", "reason", "evidence_refs"}
    for cv in claim_verdicts_raw:
        if not isinstance(cv, dict):
            unsup.append("Invalid non-object entry in claim_verdicts")
            continue
        unexpected_cv_keys = sorted(set(cv.keys()) - allowed_cv_keys)
        cid_v = str(cv.get("claim_id") or "").strip()
        st_v = str(cv.get("status") or "").strip().lower()
        stmt_v = str(cv.get("statement") or "").strip()
        reason_v = str(cv.get("reason") or "").strip()
        refs_v = cv.get("evidence_refs") if isinstance(cv.get("evidence_refs"), list) else []
        bound_stmt = stmt_v
        if cid_v and cid_v in cand_claims_by_id:
            bound_stmt = str(cand_claims_by_id[cid_v].get("statement") or "").strip() or stmt_v
        if unexpected_cv_keys:
            unsup.append(f"Claim {cid_v or stmt_v}: unexpected claim_verdict fields {unexpected_cv_keys}")
            st_v = "unsupported"
        if not cid_v:
            unsup.append("claim_verdict missing claim_id")
            st_v = "unsupported"
        elif cid_v in seen_verdict_ids:
            unsup.append(f"Duplicate claim_verdict for claim_id {cid_v}")
            st_v = "unsupported"
        else:
            seen_verdict_ids.add(cid_v)

        if st_v not in ("supported", "unsupported", "contradicted"):
            unsup.append(f"Claim {cid_v or bound_stmt}: invalid verdict status '{st_v}'")
            st_v = "unsupported"
        elif cand_claims_by_id and cid_v:
            if cid_v not in cand_claims_by_id:
                unsup.append(f"Extra/unknown claim_verdict ID '{cid_v}' not in candidate.claims")
                st_v = "unsupported"
            elif stmt_v and _norm_ws(stmt_v) != _norm_ws(bound_stmt):
                unsup.append(f"Claim {cid_v}: mismatched statement field in claim_verdict")
                st_v = "unsupported"

        if st_v == "supported":
            if not reason_v:
                st_v = "unsupported"
                unsup.append(f"Claim {cid_v or bound_stmt}: supported verdict missing reason")
            if not refs_v:
                st_v = "unsupported"
                unsup.append(f"Claim {cid_v or bound_stmt}: supported verdict has empty evidence_refs")
            else:
                all_refs_ok = True
                for rf in refs_v:
                    if not isinstance(rf, dict):
                        all_refs_ok = False
                        break
                    rmid = str(rf.get("msg_id") or "").strip()
                    rpid = str(rf.get("part_id") or "").strip()
                    rquote = str(rf.get("quote") or "").strip()
                    if not rmid or not rpid or not rquote:
                        all_refs_ok = False
                        break
                    part_txt = (auth_parts_by_msg.get(rmid) or {}).get(rpid)
                    if part_txt is None:
                        all_refs_ok = False
                        break
                    if _norm_ws(rquote) not in _norm_ws(part_txt):
                        # Also check unescaped decoded text inside part JSON (e.g. quotes/newlines)
                        try:
                            p_obj = json.loads(part_txt)
                            flat_text = json.dumps(p_obj, ensure_ascii=False)
                            raw_fields = []
                            if isinstance(p_obj, dict):
                                for _k in ("text",):
                                    if isinstance(p_obj.get(_k), str):
                                        raw_fields.append(p_obj[_k])
                                st_p = p_obj.get("state")
                                if isinstance(st_p, dict):
                                    for _sk in ("output", "error"):
                                        if isinstance(st_p.get(_sk), str):
                                            raw_fields.append(st_p[_sk])
                                    if isinstance(st_p.get("input"), (dict, str)):
                                        raw_fields.append(json.dumps(st_p["input"], ensure_ascii=False) if isinstance(st_p["input"], dict) else st_p["input"])
                            haystack = _norm_ws(flat_text + "\n" + "\n".join(raw_fields))
                            if _norm_ws(rquote) not in haystack:
                                all_refs_ok = False
                                break
                        except Exception:
                            all_refs_ok = False
                            break
                if not all_refs_ok:
                    st_v = "unsupported"
                    unsup.append(f"Claim {cid_v or bound_stmt}: supported verdict lacks valid msg_id+part_id+quote binding in trace")
        elif st_v in ("unsupported", "contradicted"):
            if bound_stmt and bound_stmt not in unsup:
                unsup.append(bound_stmt)
        claim_verdicts.append({**cv, "claim_id": cid_v, "statement": bound_stmt, "status": st_v})

    if cand.get("contract_version") in SUPPORTED_CONTRACT_VERSIONS and not cand_claims_by_id:
        unsup.append(f"{cand.get('contract_version')} candidate missing structured claims for verification")
    if cand_claims_by_id:
        if not claim_verdicts:
            unsup.append("Verifier returned empty claim_verdicts for candidate with structured claims")
        else:
            for ocid in cand_claims_by_id:
                if ocid not in seen_verdict_ids:
                    unsup.append(f"Missing verifier verdict for claim {ocid}")
            for vid in seen_verdict_ids:
                if vid not in cand_claims_by_id:
                    unsup.append(f"Extra verifier verdict for unknown claim {vid}")

    if unsup:
        k_verified = False
    return {
        "knowledge_verified": k_verified,
        "verification_reason": v_reason,
        "unsupported_claims": unsup,
        "verified_claims": verified_claims,
        "claim_verdicts": claim_verdicts,
        "verification_identity": {
            "verify_input_sha": verify_input_sha,
            "canonical_candidate_sha": canonical_cand_sha,
            "raw_trace_sha256": raw_trace_sha,
            "prompt_schema_version": CURRENT_CONTRACT_VERSION,
        },
        "hypotheses_or_recommendations": hyps,
        "verification_invocation": ver_invocations[-1] if ver_invocations else None,
        "verification_invocations": ver_invocations,
        "evidence_coverage": ver_coverage,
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


def _strip_opencode_read_wrapper(raw_output: str) -> str | None:
    """Backward-compatible wrapper around parse_opencode_read_output()."""
    return parse_opencode_read_output(raw_output).get("inner_text")


def assess_knowledge_application(
    session_id: str,
    messages: list[dict[str, Any]],
    *,
    retrieved_path: str,
    retrieved_content: str,
    read_msg_index: int = 0,
    read_part_index: int = 0,
    partial_read: bool = False,
    file_changed_since_read: bool | str = False,
    max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
    model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
    should_yield: Callable[[], bool] | None = None,
    checkpoint_path: Path | None = None,
) -> dict[str, Any]:
    """C02: Model-driven assessment with per-message part_id/tool/part-level chronology validation."""
    complete, comp_reason = is_session_complete(messages)
    if not complete:
        return {
            "application_status": "UNKNOWN",
            "demonstrated_benefit": False,
            "assessment_reason": f"Session incomplete ({comp_reason}); cannot assess application.",
            "cited_evidence": [],
            "assessment_invocation": None,
        }

    full_trace, valid_msg_ids, _, all_app_auth_ids = _build_lossless_trace(messages)
    msg_index_map = {m["msg_id"]: idx for idx, m in enumerate(full_trace)}
    msg_part_ids_map: dict[str, dict[str, int]] = {}
    msg_part_tool_map: dict[tuple[str, str], str] = {}
    msg_tools_map: dict[str, set[str]] = {}
    for m in full_trace:
        mid = m["msg_id"]
        pids: dict[str, int] = {}
        tset: set[str] = set()
        for p_idx, p in enumerate(m.get("parts") or []):
            pid = p.get("id")
            if isinstance(pid, str) and pid.strip():
                pids[pid.strip()] = p_idx
            if p.get("type") == "tool":
                tname = str(p.get("tool") or "")
                tset.add(tname)
                if isinstance(pid, str) and pid.strip():
                    msg_part_tool_map[(mid, pid.strip())] = tname
        msg_part_ids_map[mid] = pids
        msg_tools_map[mid] = tset

    sys_msg = (
        "You are an AIOps Knowledge Application Auditor. "
        "Assess whether the retrieved Experience file actually informed the assistant's investigation, method, tool actions, or conceptual answer in this session. "
        "Return `NOT_APPLIED` if the session read the file but performed unrelated work, or if `partial_read` omitted the core lesson. "
        "Conceptual answers without tool calls CAN be `APPLIED` if the reasoning/answer demonstrably uses the retrieved lesson. "
        "Return `UNKNOWN` if evidence is insufficient or if the answer relied solely on pre-existing knowledge without traceable Experience adoption. "
        "Cite exact `msg_id`, optional `part_id`, and `tool` (or \"none\" for conceptual text) occurring at or after the read. "
        "Return ONLY strict JSON: {\"application_status\": \"APPLIED\"|\"NOT_APPLIED\"|\"UNKNOWN\", "
        "\"demonstrated_benefit\": boolean, \"assessment_reason\": string, "
        "\"cited_evidence\": [{\"msg_id\": string, \"part_id\": string|null, \"tool\": string, \"explanation\": string}]}."
    )
    eff_chunk_chars = _compute_effective_chunk_chars(
        requested_max_chars=max_chunk_chars,
        sys_prompt=sys_msg + retrieved_content,
        catalog_view=[],
    )
    initial_app_chunks = _chunk_lossless_trace(full_trace, eff_chunk_chars)
    pending_app: deque[list[dict[str, Any]]] = deque(initial_app_chunks)
    app_overflow_splits = 0
    app_dispatched = 0
    app_succeeded: list[list[dict[str, Any]]] = []
    prior_notes: list[dict[str, Any]] = []
    parsed: dict[str, Any] = {}
    inv_meta: dict[str, Any] | None = None
    retrieved_text = retrieved_content
    app_chunks_done = 0
    assess_input_sha = _sha256_text(
        json.dumps(
            {
                "session_id": session_id,
                "retrieved_path": retrieved_path,
                "retrieved_content_sha": _sha256_text(retrieved_content),
                "partial_read": partial_read,
                "file_changed_since_read": file_changed_since_read,
                "eff_chunk_chars": eff_chunk_chars,
                "trace_sha": _sha256_text(json.dumps(full_trace, sort_keys=True, ensure_ascii=False)),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
    )
    app_ckpt_obj: dict[str, Any] = {}
    app_ckpt_chunks: dict[str, dict[str, Any]] = {}
    app_unsplittable_timeouts: dict[str, int] = {}
    if checkpoint_path is not None and checkpoint_path.is_file():
        try:
            loaded_app = json.loads(checkpoint_path.read_text(encoding="utf-8"))
            if isinstance(loaded_app, dict) and loaded_app.get("assess_input_sha") == assess_input_sha:
                app_ckpt_obj = loaded_app
                if isinstance(loaded_app.get("chunks"), dict):
                    app_ckpt_chunks = loaded_app["chunks"]
                if isinstance(loaded_app.get("app_unsplittable_timeouts"), dict):
                    app_unsplittable_timeouts = {str(k): int(v) for k, v in loaded_app["app_unsplittable_timeouts"].items()}
                if isinstance(loaded_app.get("pending_chunks"), list) and loaded_app["pending_chunks"]:
                    pending_app = deque(loaded_app["pending_chunks"])
                    app_succeeded = loaded_app.get("succeeded_chunks") if isinstance(loaded_app.get("succeeded_chunks"), list) else []
                    prior_notes = loaded_app.get("prior_notes") if isinstance(loaded_app.get("prior_notes"), list) else []
                    if isinstance(loaded_app.get("retrieved_text"), str):
                        retrieved_text = loaded_app["retrieved_text"]
                    app_overflow_splits = int(loaded_app.get("overflow_splits") or 0)
                    app_dispatched = int(loaded_app.get("dispatched_chunks") or 0)
                    app_chunks_done = int(loaded_app.get("chunks_done") or 0)
        except Exception:
            app_ckpt_obj = {}
            app_ckpt_chunks = {}

    def _save_assess_ckpt() -> None:
        if checkpoint_path is None:
            return
        try:
            app_ckpt_obj["assess_input_sha"] = assess_input_sha
            app_ckpt_obj["chunks"] = app_ckpt_chunks
            app_ckpt_obj["app_unsplittable_timeouts"] = app_unsplittable_timeouts
            app_ckpt_obj["pending_chunks"] = list(pending_app)
            app_ckpt_obj["succeeded_chunks"] = app_succeeded
            app_ckpt_obj["prior_notes"] = prior_notes
            app_ckpt_obj["retrieved_text"] = retrieved_text
            app_ckpt_obj["overflow_splits"] = app_overflow_splits
            app_ckpt_obj["dispatched_chunks"] = app_dispatched
            app_ckpt_obj["chunks_done"] = app_chunks_done
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_ak = checkpoint_path.with_name(f".{checkpoint_path.name}.tmp.{os.getpid()}")
            tmp_ak.write_text(json.dumps(app_ckpt_obj, ensure_ascii=False), encoding="utf-8")
            tmp_ak.replace(checkpoint_path)
        except Exception:
            pass

    while pending_app:
        if should_yield is not None and should_yield():
            _save_assess_ckpt()
            raise WatcherYieldRequested("yielded_to_foreground_chat")
        chunk = pending_app.popleft()
        chunk_sha = _sha256_text(json.dumps(chunk, ensure_ascii=False))
        is_last = len(pending_app) == 0
        app_dispatched += 1
        try:
            if not is_last:
                if chunk_sha in app_ckpt_chunks:
                    prior_notes.append(app_ckpt_chunks[chunk_sha]["note"])
                    app_succeeded.append(chunk)
                    app_chunks_done += 1
                    continue
                sys_c = "Inspect trace chunk for actions/reasoning related to the retrieved Experience. Return JSON: {\"notes\": [\"...\"]}."
                u_c = json.dumps({"retrieved_path": retrieved_path, "trace_chunk": chunk}, ensure_ascii=False)
                try:
                    note_obj, _ = _invoke_and_validate_with_repair(
                        model_caller,
                        [{"role": "system", "content": sys_c}, {"role": "user", "content": u_c}],
                        stage=f"assess_chunk_{app_chunks_done + 1}",
                        input_sha=_sha256_text(u_c),
                        required_list_key="notes",
                        repair_schema_hint='JSON {"notes": ["..."]}',
                        should_yield=should_yield,
                        checkpoint_state=app_ckpt_obj,
                        save_ckpt_fn=_save_assess_ckpt,
                    )
                except WatcherYieldRequested:
                    pending_app.appendleft(chunk)
                    _save_assess_ckpt()
                    raise
                prior_notes.append(note_obj)
                app_ckpt_chunks[chunk_sha] = {"note": note_obj}
                app_succeeded.append(chunk)
                app_chunks_done += 1
                _save_assess_ckpt()
                continue

            u_payload = json.dumps(
                {
                    "session_id": session_id,
                    "retrieved_path": retrieved_path,
                    "retrieved_content": retrieved_text,
                    "partial_read": partial_read,
                    "file_changed_since_read": file_changed_since_read,
                    "prior_chunk_notes": prior_notes,
                    "trace_chunk": chunk,
                },
                ensure_ascii=False,
            )
            try:
                parsed, app_invs = _invoke_and_validate_with_repair(
                    model_caller,
                    [{"role": "system", "content": sys_msg}, {"role": "user", "content": u_payload}],
                    stage="assess_final",
                    input_sha=_sha256_text(u_payload),
                    expected_keys=("application_status",),
                    repair_schema_hint='JSON {"application_status": "APPLIED"|"NOT_APPLIED"|"UNKNOWN", "demonstrated_benefit": bool, "assessment_reason": str, "cited_evidence": [...]}',
                    should_yield=should_yield,
                    checkpoint_state=app_ckpt_obj,
                    save_ckpt_fn=_save_assess_ckpt,
                )
            except WatcherYieldRequested:
                pending_app.appendleft(chunk)
                _save_assess_ckpt()
                raise
            last_inv = app_invs[-1] if app_invs else {}
            inv_meta = {
                "request_id": last_inv.get("request_id"),
                "model": last_inv.get("model"),
                "input_sha256": _sha256_text(u_payload),
                "preflight_tokens": last_inv.get("preflight_tokens"),
                "token_count_mode": last_inv.get("token_count_mode"),
                "overflow_recovered": app_overflow_splits > 0,
                "prompt_tokens": last_inv.get("prompt_tokens", 0),
                "completion_tokens": last_inv.get("completion_tokens", 0),
                "elapsed_s": last_inv.get("elapsed_s", 0.0),
            }
            app_succeeded.append(chunk)
            break
        except (ContextBudgetExceededError, OutputLengthExceededError, StrataCallTimeoutError) as exc:
            split_pair = _split_overflowing_chunk(chunk)
            if split_pair is not None:
                left_c, right_c = split_pair
                pending_app.appendleft(right_c)
                pending_app.appendleft(left_c)
                app_overflow_splits += 1
                _save_assess_ckpt()
                continue
            if isinstance(exc, StrataCallTimeoutError):
                cnt_to = app_unsplittable_timeouts.get(chunk_sha, 0) + 1
                app_unsplittable_timeouts[chunk_sha] = cnt_to
                _save_assess_ckpt()
                if cnt_to >= 2:
                    raise exc
            if should_yield is not None and should_yield():
                pending_app.appendleft(chunk)
                _save_assess_ckpt()
                raise WatcherYieldRequested("yielded_to_foreground_chat")
            try:
                condensed_notes = _consolidate_list_via_model(
                    model_caller,
                    label="prior_chunk_notes",
                    items=prior_notes,
                    stage_prefix="assess_notes_consolidate",
                    should_yield=should_yield,
                    checkpoint_state=app_ckpt_obj,
                    save_ckpt_fn=_save_assess_ckpt,
                )
            except WatcherYieldRequested:
                pending_app.appendleft(chunk)
                _save_assess_ckpt()
                raise
            if condensed_notes is not None:
                prior_notes = condensed_notes
                pending_app.appendleft(chunk)
                app_overflow_splits += 1
                _save_assess_ckpt()
                continue
            if is_last and len(retrieved_text) > 1:
                if should_yield is not None and should_yield():
                    pending_app.appendleft(chunk)
                    _save_assess_ckpt()
                    raise WatcherYieldRequested("yielded_to_foreground_chat")
                try:
                    condensed_ret = _summarize_text_slices(
                        model_caller,
                        label="retrieved_content",
                        text=retrieved_text,
                        stage_prefix="assess_retrieved_consolidate",
                        should_yield=should_yield,
                        checkpoint_state=app_ckpt_obj,
                        save_ckpt_fn=_save_assess_ckpt,
                    )
                except WatcherYieldRequested:
                    pending_app.appendleft(chunk)
                    _save_assess_ckpt()
                    raise
                if condensed_ret is not None:
                    retrieved_text = condensed_ret
                    pending_app.appendleft(chunk)
                    app_overflow_splits += 1
                    _save_assess_ckpt()
                    continue
            if isinstance(exc, (OutputLengthExceededError, StrataCallTimeoutError)):
                raise exc
            return {
                "application_status": "UNKNOWN",
                "demonstrated_benefit": False,
                "context_budget_exceeded": True,
                "token_budget": exc.budget,
                "assessment_reason": str(exc),
                "cited_evidence": [],
                "assessment_invocation": None,
                "evidence_coverage": _build_coverage_manifest(
                    full_trace=full_trace,
                    initial_chunks=initial_app_chunks,
                    dispatched_chunks=app_dispatched,
                    succeeded_chunks=app_succeeded,
                    pending_count=1 + len(pending_app),
                    overflow_splits=app_overflow_splits,
                    synthesized=False,
                    eff_chunk_chars=eff_chunk_chars,
                    all_auth_ids=all_app_auth_ids,
                ),
            }

    app_coverage = _build_coverage_manifest(
        full_trace=full_trace,
        initial_chunks=initial_app_chunks,
        dispatched_chunks=app_dispatched,
        succeeded_chunks=app_succeeded,
        pending_count=len(pending_app),
        overflow_splits=app_overflow_splits,
        synthesized=bool(parsed),
        eff_chunk_chars=eff_chunk_chars,
        all_auth_ids=all_app_auth_ids,
    )

    app_st = _require_str(parsed, "application_status").upper()
    if app_st not in ("APPLIED", "NOT_APPLIED", "UNKNOWN"):
        raise ValueError(f"Strict schema error: invalid application_status '{app_st}'")
    benefit = _require_bool(parsed, "demonstrated_benefit")
    reason = _require_str(parsed, "assessment_reason")
    cites = parsed.get("cited_evidence")
    if not isinstance(cites, list):
        raise ValueError("Strict schema type mismatch: 'cited_evidence' must be list")

    # V6-06 Backend Evidence Validation: verify every cited msg_id, part_id, tool, and chronology
    valid_cites: list[dict[str, Any]] = []
    invalid_cite_reasons: list[str] = []
    for c_item in cites:
        if not isinstance(c_item, dict):
            invalid_cite_reasons.append("citation_not_dict")
            continue
        cmid = str(c_item.get("msg_id") or "")
        cpid = c_item.get("part_id")
        ctool = str(c_item.get("tool") or "")
        if cmid not in valid_msg_ids:
            invalid_cite_reasons.append(f"nonexistent_msg_id:{cmid}")
            continue
        m_pos = msg_index_map.get(cmid, -1)
        if m_pos < read_msg_index:
            invalid_cite_reasons.append(f"precedes_read:{cmid}")
            continue
        if cpid is not None and str(cpid).strip():
            cpid_s = str(cpid).strip()
            if cpid_s not in msg_part_ids_map.get(cmid, {}):
                invalid_cite_reasons.append(f"part_not_in_msg:{cpid_s}@{cmid}")
                continue
            p_pos = msg_part_ids_map[cmid][cpid_s]
            if m_pos == read_msg_index and p_pos <= read_part_index:
                invalid_cite_reasons.append(f"part_precedes_or_equals_read:{cpid_s}@{cmid}")
                continue
            if ctool not in ("none", "text", "") and msg_part_tool_map.get((cmid, cpid_s)) != ctool:
                invalid_cite_reasons.append(f"tool_mismatch_on_part:{ctool}!={msg_part_tool_map.get((cmid, cpid_s))}")
                continue
        if ctool not in ("none", "text", "") and ctool not in msg_tools_map.get(cmid, set()):
            invalid_cite_reasons.append(f"tool_not_in_msg:{ctool}@{cmid}")
            continue
        valid_cites.append(c_item)

    if invalid_cite_reasons:
        return {
            "application_status": "UNKNOWN",
            "demonstrated_benefit": False,
            "assessment_reason": f"Backend rejected invalid Model citations ({', '.join(invalid_cite_reasons)}); original: {reason}",
            "cited_evidence": valid_cites,
            "invalid_citations": invalid_cite_reasons,
            "assessment_invocation": inv_meta,
            "evidence_coverage": app_coverage,
        }
    if app_st == "APPLIED" and (not valid_cites or partial_read):
        return {
            "application_status": "UNKNOWN" if not valid_cites else "NOT_APPLIED",
            "demonstrated_benefit": False,
            "assessment_reason": f"Downgraded APPLIED ({'missing valid post-read citations' if not valid_cites else 'partial_read=True'}): {reason}",
            "cited_evidence": valid_cites,
            "assessment_invocation": inv_meta,
            "evidence_coverage": app_coverage,
        }
    return {
        "application_status": app_st,
        "demonstrated_benefit": benefit,
        "assessment_reason": reason,
        "cited_evidence": valid_cites,
        "assessment_invocation": inv_meta,
        "evidence_coverage": app_coverage,
    }


class AutoLearningStore:
    """Thread-safe lifecycle store with write-ahead tx journal, crash recovery, and persistent assessments."""

    def __init__(
        self,
        data_dir: Path,
        *,
        library_root: Path | None = None,
        max_chunk_chars: int = DEFAULT_TRACE_CHUNK_CHARS,
        model_caller: Callable[..., dict[str, Any]] = default_strata_model_caller,
        auto_admit: bool | None = None,
        auto_admit_policy: dict[str, bool] | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.root = self.data_dir / "auto_learning"
        self.cand_dir = self.root / "candidates"
        self.trace_dir = self.root / "traces"
        self.checkpoint_dir = self.root / "checkpoints"
        self.db_path = self.root / "candidates.json"
        self.tx_journal_path = self.root / "tx_journal.json"
        self.tx_history_path = self.root / "tx_history.jsonl"
        self.library_root = Path(library_root) if library_root else (self.data_dir / "harness_library" / "aiops")
        self.max_chunk_chars = max_chunk_chars
        self.model_caller = model_caller
        self.auto_admit = (os.environ.get("AIOPS_AUTO_LEARNING_AUTO_ADMIT", "0") == "1") if auto_admit is None else bool(auto_admit)
        env_eval_admit = os.environ.get("AIOPS_AUTO_LEARNING_AUTO_ADMIT_EVAL", "").strip()
        pol: dict[str, bool] = {
            "operational": bool(self.auto_admit),
            "evaluation": bool(self.auto_admit) or (env_eval_admit == "1"),
            "unknown": False,
        }
        if isinstance(auto_admit_policy, dict):
            for k in ("operational", "evaluation"):
                if k in auto_admit_policy:
                    pol[k] = bool(auto_admit_policy[k])
        pol["unknown"] = False
        self.auto_admit_policy = pol
        self.recovery_required: bool = False
        self.recovery_error: str | None = None
        self.last_agents_refresh_error: str | None = None
        self.last_agents_refresh_status: dict[str, Any] | None = None
        self._lock = threading.RLock()
        self._session_locks_guard = threading.Lock()
        self._session_locks: dict[str, threading.Lock] = {}
        self.root.mkdir(parents=True, exist_ok=True)
        self.cand_dir.mkdir(parents=True, exist_ok=True)
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        self.recover_incomplete_transactions()

    def should_auto_admit_scope(self, provenance_scope: str | None) -> bool:
        sc = str(provenance_scope or "").strip().lower()
        if sc in ("operational", "operational_verified"):
            return bool(self.auto_admit_policy.get("operational", False))
        if sc in ("evaluation", "evaluation/test", "test"):
            return bool(self.auto_admit_policy.get("evaluation", False))
        return False

    def _get_session_lock(self, session_id: str) -> threading.Lock:
        with self._session_locks_guard:
            if session_id not in self._session_locks:
                self._session_locks[session_id] = threading.Lock()
            return self._session_locks[session_id]

    def _append_tx_history(self, entry: dict[str, Any]) -> None:
        try:
            with self.tx_history_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def recover_incomplete_transactions(self) -> bool:
        """C03: Recover from interrupted transaction; preserve corrupt journal & block mutations if recovery fails."""
        with self._lock:
            if not self.tx_journal_path.is_file():
                return False
            raw = self.tx_journal_path.read_text(encoding="utf-8")
            try:
                tx = json.loads(raw)
            except json.JSONDecodeError as exc:
                bak = self.tx_journal_path.with_suffix(f".json.corrupt.{int(time.time())}.bak")
                bak.write_text(raw, encoding="utf-8")
                self.recovery_required = True
                self.recovery_error = f"Corrupt tx_journal.json preserved (backup={bak.name}): {exc}"
                self._append_tx_history({"event": "RECOVERY_REQUIRED", "at": _now_iso(), "error": self.recovery_error})
                return False
            if not isinstance(tx, dict):
                self.recovery_required = True
                self.recovery_error = "tx_journal.json root is not a JSON object"
                return False
            if tx.get("status") != "IN_PROGRESS":
                self._append_tx_history({"event": "CLEANUP_NON_ACTIVE", "status": tx.get("status"), "at": _now_iso()})
                self.tx_journal_path.unlink(missing_ok=True)
                return False

            try:
                for item in reversed(tx.get("file_backups") or []):
                    fpath = Path(item["path"])
                    if item.get("existed") and item.get("content_b64") is not None:
                        fpath.parent.mkdir(parents=True, exist_ok=True)
                        tmp = fpath.with_suffix(fpath.suffix + f".rec.{os.getpid()}")
                        tmp.write_bytes(base64.b64decode(item["content_b64"]))
                        tmp.replace(fpath)
                    elif not item.get("existed") and fpath.is_file():
                        fpath.unlink()
                for d_str in tx.get("created_dirs") or []:
                    d_p = Path(d_str)
                    if d_p.is_dir() and not any(d_p.iterdir()):
                        d_p.rmdir()
                self._append_tx_history({"event": "RECOVERED_IN_PROGRESS", "started_at": tx.get("started_at"), "recovered_at": _now_iso()})
                self.tx_journal_path.unlink(missing_ok=True)
                return True
            except Exception as exc:
                self.recovery_required = True
                self.recovery_error = f"Recovery failed: {type(exc).__name__}: {exc}"
                self._append_tx_history({"event": "RECOVERY_FAILED", "at": _now_iso(), "error": self.recovery_error})
                return False

    def _begin_tx(self, file_paths: list[Path], created_dirs: list[Path] | None = None) -> dict[str, Any]:
        backups = []
        for fp in file_paths:
            if fp.is_file():
                backups.append({"path": str(fp), "existed": True, "content_b64": base64.b64encode(fp.read_bytes()).decode("ascii")})
            else:
                backups.append({"path": str(fp), "existed": False, "content_b64": None})
        tx = {
            "status": "IN_PROGRESS",
            "started_at": _now_iso(),
            "file_backups": backups,
            "created_dirs": [str(d) for d in (created_dirs or [])],
        }
        tmp = self.tx_journal_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tx, indent=2), encoding="utf-8")
        tmp.replace(self.tx_journal_path)
        return tx

    def _commit_tx(self) -> None:
        self._append_tx_history({"event": "COMMITTED", "at": _now_iso()})
        self.tx_journal_path.unlink(missing_ok=True)

    def _rollback_tx(self) -> None:
        self._append_tx_history({"event": "ROLLED_BACK", "at": _now_iso()})
        self.recover_incomplete_transactions()

    def _load(self) -> dict[str, Any]:
        if not self.db_path.is_file():
            return {"candidates": {}, "reflected_sessions": {}, "application_assessments": {}, "assessment_history": []}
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
        data.setdefault("application_assessments", {})
        data.setdefault("assessment_history", [])
        return data

    def _save(self, state: dict[str, Any]) -> None:
        tmp = self.db_path.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for attempt in range(5):
            try:
                tmp.replace(self.db_path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02)

    def needs_reflection(self, session_id: str, messages: list[dict[str, Any]]) -> bool:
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

    def pending_post_reflection_stage(self, session_id: str, messages: list[dict[str, Any]]) -> str | None:
        """Return 'admission' or 'registry_sync' if reflection already succeeded for this trace_sha but a later stage failed."""
        if not messages:
            return None
        raw_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
        with self._lock:
            state = self._load()
            prev = (state.get("reflected_sessions") or {}).get(session_id)
            if not isinstance(prev, dict) or prev.get("raw_trace_sha256") != raw_sha:
                return None
            if prev.get("admission_pending"):
                return "admission"
            if prev.get("registry_sync_pending"):
                return "registry_sync"
            return None

    def _collect_existing_catalog(
        self,
        prov_scope: str,
        evaluation_scope: str | None,
        *,
        exclude_candidate_id: str | None = None,
        state_override: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        from .knowledge_sync import validate_evaluation_scope
        if isinstance(state_override, dict):
            all_cands = list((state_override.get("candidates") or {}).values())
        else:
            with self._lock:
                state = self._load()
                all_cands = list((state.get("candidates") or {}).values())
        if exclude_candidate_id:
            all_cands = [c for c in all_cands if str(c.get("candidate_id") or "") != exclude_candidate_id]
        if prov_scope in ("operational", "operational_verified"):
            return [
                c for c in all_cands
                if str(c.get("provenance_scope") or "").strip().lower() in ("operational", "operational_verified")
            ]
        if prov_scope in ("evaluation", "evaluation/test", "test"):
            norm_eval = validate_evaluation_scope(evaluation_scope) if evaluation_scope else evaluation_scope
            return [
                c for c in all_cands
                if str(c.get("provenance_scope") or "").strip().lower() in ("operational", "operational_verified")
                or (
                    str(c.get("provenance_scope") or "").strip().lower() in ("evaluation", "evaluation/test", "test")
                    and validate_evaluation_scope(c.get("evaluation_scope")) == norm_eval
                )
            ]
        return []

    def _model_reevaluate_semantic_relation(
        self,
        cand_like: dict[str, Any],
        current_catalog: list[dict[str, Any]],
        *,
        should_yield: Callable[[], bool] | None = None,
        checkpoint_state: dict[str, Any] | None = None,
        save_ckpt_fn: Callable[[], None] | None = None,
    ) -> dict[str, Any] | None:
        """Re-evaluate semantic_relation against updated catalog via model (never regex/string equality)."""
        cat_view = _build_full_catalog_view(current_catalog)
        valid_ids = {str(c.get("candidate_id") or "") for c in current_catalog if c.get("candidate_id")}
        sys_dedup = (
            "You are an AIOps Knowledge Deduplication Auditor. "
            "Compare the candidate lesson against the CURRENT `existing_catalog` and determine its semantic relation. "
            "Return ONLY a single valid JSON object with keys: "
            "`semantic_relation` (\"unique\"|\"duplicate\"|\"supersedes\"|\"contradicts\"), "
            "`target_id` (string or null), `relation_reason` (string)."
        )
        usr_dedup = json.dumps(
            {
                "candidate": {
                    "category": cand_like.get("category"),
                    "title": cand_like.get("session_title") or cand_like.get("title"),
                    "cue": cand_like.get("cue"),
                    "applicability_conditions": cand_like.get("applicability_conditions"),
                    "generalized_lesson": cand_like.get("generalized_lesson"),
                },
                "existing_catalog": cat_view,
            },
            ensure_ascii=False,
        )
        try:
            parsed, _ = _invoke_and_validate_with_repair(
                self.model_caller,
                [{"role": "system", "content": sys_dedup}, {"role": "user", "content": usr_dedup}],
                stage="dedup_reevaluate",
                input_sha=_sha256_text(usr_dedup),
                expected_keys=("semantic_relation",),
                repair_schema_hint='JSON {"semantic_relation": "unique"|"duplicate"|"supersedes"|"contradicts", "target_id": str|null, "relation_reason": str}',
                should_yield=should_yield,
                checkpoint_state=checkpoint_state,
                save_ckpt_fn=save_ckpt_fn,
            )
        except ValueError:
            return None
        rel = str(parsed.get("semantic_relation") or "").strip().lower()
        if rel not in ("unique", "duplicate", "supersedes", "contradicts"):
            return None
        tid = parsed.get("target_id")
        if rel in ("duplicate", "supersedes", "contradicts"):
            if not isinstance(tid, str) or tid not in valid_ids:
                return None
        else:
            tid = None
        return {
            "relation": rel,
            "target_id": tid,
            "reason": str(parsed.get("relation_reason") or "").strip(),
        }

    def resume_pending_stage(self, session_id: str) -> dict[str, Any]:
        """Resume pending admission or registry_sync for a session without re-running reflection."""
        if self.recovery_required:
            return {"ok": False, "outcome": "recovery_required", "error_code": "RECOVERY_REQUIRED", "error": self.recovery_error}
        sess_lock = self._get_session_lock(session_id)
        with sess_lock:
            with self._lock:
                state = self._load()
                prev = (state.get("reflected_sessions") or {}).get(session_id) or {}
                cid = str(prev.get("candidate_id") or "")
                cand = (state.get("candidates") or {}).get(cid)
            if not cand:
                return {"ok": False, "outcome": "failed", "error": f"Candidate not found for session {session_id}"}
            if prev.get("admission_pending"):
                cand_scope = str(cand.get("provenance_scope") or "").strip().lower() or "unknown"
                cand_eval = cand.get("evaluation_scope")
                adm: dict[str, Any] = {"ok": False, "error_code": "CATALOG_CONFLICT"}
                for _cas_try in range(4):
                    cur_cat = self._collect_existing_catalog(cand_scope, cand_eval, exclude_candidate_id=cid)
                    cur_cat_sha = _compute_effective_catalog_sha(cur_cat)
                    if cand.get("catalog_sha_at_reflect") and self.should_auto_admit_scope(cand_scope):
                        if cur_cat_sha != cand.get("catalog_sha_at_reflect"):
                            new_rel = self._model_reevaluate_semantic_relation(cand, cur_cat)
                            if not isinstance(new_rel, dict):
                                return {
                                    "ok": False,
                                    "outcome": "dedup_reeval_failed",
                                    "candidate": cand,
                                    "error": "Model failed to return valid semantic_relation against updated catalog.",
                                }
                            with self._lock:
                                st_re = self._load()
                                if cid in st_re.get("candidates", {}):
                                    c_re = st_re["candidates"][cid]
                                    c_re["semantic_relation"] = new_rel
                                    c_re["dedup_status"] = new_rel["relation"]
                                    if new_rel["relation"] == "supersedes" and isinstance(new_rel.get("target_id"), str) and new_rel["target_id"] in st_re.get("candidates", {}):
                                        c_re["supersedes"] = new_rel["target_id"]
                                        c_re["version"] = int(st_re["candidates"][new_rel["target_id"]].get("version") or 1) + 1
                                    else:
                                        c_re["supersedes"] = None
                                    c_re["catalog_sha_at_reflect"] = cur_cat_sha
                                    cand = c_re
                                self._save(st_re)
                    cand_ver_res = {
                        "knowledge_verified": bool(cand.get("knowledge_verified")),
                        "unresolved_factual_claims": list(cand.get("unresolved_factual_claims") or []),
                        "unsupported_claims": list(cand.get("unsupported_claims") or []),
                    }
                    cand_rel_type = str(cand.get("dedup_status") or "").strip().lower() or "unique"
                    if not self._is_auto_admit_eligible(cand, cand_scope, cand_ver_res, cand_rel_type):
                        return {
                            "ok": False,
                            "outcome": "auto_admission_blocked",
                            "error_code": "AUTO_ADMISSION_POLICY_DENIED",
                            "candidate": cand,
                            "error": f"Auto-admission blocked by current policy or factual integrity gate for scope={cand_scope}.",
                        }
                    art_sha = str(cand.get("verified_artifact_sha256") or cand.get("sha256") or "")
                    adm = self.review_candidate(
                        cid,
                        action="admit",
                        expected_sha256=art_sha,
                        review_note="Resumed auto-admission after transient failure.",
                        admission_actor="auto",
                        expected_catalog_sha=cur_cat_sha if cand.get("catalog_sha_at_reflect") else None,
                    )
                    if adm.get("error_code") == "CATALOG_CONFLICT":
                        continue
                    break
                if adm.get("registry_sync_pending") or adm.get("registry_sync_error"):
                    err_rs = adm.get("registry_sync_error") or "registry_or_pointer_sync_pending"
                    with self._lock:
                        st_rs = self._load()
                        if session_id in st_rs.get("reflected_sessions", {}):
                            st_rs["reflected_sessions"][session_id]["admission_pending"] = False
                            st_rs["reflected_sessions"][session_id]["registry_sync_pending"] = True
                            st_rs["reflected_sessions"][session_id]["registry_sync_error"] = err_rs
                        if cid in st_rs.get("candidates", {}):
                            st_rs["candidates"][cid]["admission_retry_pending"] = False
                            st_rs["candidates"][cid]["registry_sync_pending"] = True
                        self._save(st_rs)
                    return {
                        "ok": False,
                        "outcome": "registry_sync_failed",
                        "candidate": adm.get("candidate") or cand,
                        "registry_sync_pending": True,
                        "registry_sync_error": err_rs,
                    }
                if not adm.get("ok"):
                    return {"ok": False, "outcome": "admission_failed", "candidate": cand, "error": adm.get("error") or adm.get("error_code")}
                with self._lock:
                    st_ok = self._load()
                    if session_id in st_ok.get("reflected_sessions", {}):
                        st_ok["reflected_sessions"][session_id]["admission_pending"] = False
                        st_ok["reflected_sessions"][session_id]["registry_sync_pending"] = False
                    if cid in st_ok.get("candidates", {}):
                        st_ok["candidates"][cid]["admission_retry_pending"] = False
                        st_ok["candidates"][cid]["registry_sync_pending"] = False
                    self._save(st_ok)
                return {"ok": True, "outcome": "admitted", "candidate": adm.get("candidate") or cand}
            if prev.get("registry_sync_pending"):
                reg_err = self._sync_admitted_registries(cand)
                if reg_err:
                    return {
                        "ok": False,
                        "outcome": "registry_sync_failed",
                        "candidate": cand,
                        "registry_sync_pending": True,
                        "registry_sync_error": reg_err,
                    }
                cand_scope = str(cand.get("provenance_scope") or "").strip().lower() or "unknown"
                is_eval_sc = cand_scope in ("evaluation", "evaluation/test", "test")
                ev_sc = str(cand.get("evaluation_scope") or "").strip() if is_eval_sc else None
                ws_dir = (self.data_dir / "workspace" / "eval_scopes" / ev_sc) if (is_eval_sc and ev_sc) else (self.data_dir / "workspace" / "portal_live")
                if (ws_dir / "AGENTS.md").is_file():
                    from .knowledge_sync import refresh_portal_agents_pointers
                    ref_res = refresh_portal_agents_pointers(
                        self.data_dir,
                        workspace_dir=ws_dir,
                        auto_learning_store=self,
                        scope=("evaluation" if is_eval_sc else "operational"),
                        evaluation_scope=ev_sc,
                    )
                else:
                    ref_res = {"ok": True, "skipped": "workspace_agents_not_provisioned"}
                self.last_agents_refresh_status = ref_res
                self.last_agents_refresh_error = None if ref_res.get("ok") else ref_res.get("error")
                if not ref_res.get("ok"):
                    err_ref = ref_res.get("error") or "pointer_refresh_failed"
                    with self._lock:
                        st_rf = self._load()
                        if session_id in st_rf.get("reflected_sessions", {}):
                            st_rf["reflected_sessions"][session_id]["registry_sync_pending"] = True
                            st_rf["reflected_sessions"][session_id]["registry_sync_error"] = err_ref
                        if cid in st_rf.get("candidates", {}):
                            st_rf["candidates"][cid]["registry_sync_pending"] = True
                        self._save(st_rf)
                    return {
                        "ok": False,
                        "outcome": "registry_sync_failed",
                        "candidate": cand,
                        "agents_refresh": ref_res,
                        "registry_sync_pending": True,
                        "registry_sync_error": err_ref,
                    }
                with self._lock:
                    st_rs_ok = self._load()
                    if session_id in st_rs_ok.get("reflected_sessions", {}):
                        st_rs_ok["reflected_sessions"][session_id]["registry_sync_pending"] = False
                        st_rs_ok["reflected_sessions"][session_id]["registry_sync_error"] = None
                    if cid in st_rs_ok.get("candidates", {}):
                        st_rs_ok["candidates"][cid]["registry_sync_pending"] = False
                    self._save(st_rs_ok)
                return {"ok": True, "outcome": "registry_synced", "candidate": cand, "agents_refresh": ref_res}
            return {"ok": True, "outcome": "noop", "candidate": cand}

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

    def reclassify_candidate_provenance(
        self,
        updates: dict[str, dict[str, Any]] | None = None,
        *,
        script_updates: dict[str, dict[str, Any]] | None = None,
        research_updates: dict[str, dict[str, Any]] | None = None,
        target_workspace: Path | None = None,
        dry_run: bool = True,
        expected_db_sha256: str | None = None,
        _inject_failure: bool = False,
    ) -> dict[str, Any]:
        """Dry-run-capable, transaction-backed provenance reclassification across candidates, registries, INDEX.md, and AGENTS.md without deleting any records or artifacts."""
        from .knowledge_sync import refresh_portal_agents_pointers, validate_evaluation_scope

        with self._lock:
            cur_sha = _sha256_bytes(self.db_path.read_bytes()) if self.db_path.is_file() else None
            if expected_db_sha256 is not None and cur_sha != expected_db_sha256:
                return {
                    "ok": False,
                    "applied": False,
                    "error_code": "STALE_DB_HASH",
                    "error": "candidates.json changed since dry-run; aborting reclassification.",
                }
            state = self._load()
            cands = state.get("candidates") or {}
            lib_root = self.data_dir / "harness_library" / "aiops"
            idx_path = lib_root / "INDEX.md"
            scripts_reg_path = lib_root / "scripts_registry.json"
            research_reg_path = lib_root / "research_registry.json"
            agents_path = (Path(target_workspace) / "AGENTS.md") if target_workspace else None

            scripts_reg = json.loads(scripts_reg_path.read_text(encoding="utf-8")) if scripts_reg_path.is_file() else {"scripts": []}
            research_reg = json.loads(research_reg_path.read_text(encoding="utf-8")) if research_reg_path.is_file() else {"notes": []}
            scripts_raw = scripts_reg.get("scripts") or scripts_reg.get("items") or {}
            research_raw = research_reg.get("notes") or research_reg.get("research") or research_reg.get("research_notes") or research_reg.get("items") or {}
            scripts_list = list(scripts_raw.values()) if isinstance(scripts_raw, dict) else list(scripts_raw)
            research_list = list(research_raw.values()) if isinstance(research_raw, dict) else list(research_raw)
            scripts_by_id = {str(s.get("script_id")): s for s in scripts_list if isinstance(s, dict)}
            research_by_id = {str(r.get("research_id")): r for r in research_list if isinstance(r, dict)}

            changes: list[dict[str, Any]] = []
            for cid, meta in (updates or {}).items():
                if cid not in cands or not isinstance(meta, dict):
                    return {
                        "ok": False,
                        "applied": False,
                        "error_code": "INVALID_MIGRATION_INPUT",
                        "error": f"Unknown candidate_id or invalid metadata: {cid}",
                    }
                c = cands[cid]
                new_scope = str(meta.get("provenance_scope") or "").strip().lower() or "unknown"
                if new_scope not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test", "unknown"):
                    return {
                        "ok": False,
                        "applied": False,
                        "error_code": "INVALID_MIGRATION_INPUT",
                        "error": f"Invalid provenance_scope '{new_scope}' for {cid}",
                    }
                new_eval = meta.get("evaluation_scope", c.get("evaluation_scope"))
                if new_scope in ("evaluation", "evaluation/test", "test"):
                    new_eval = validate_evaluation_scope(new_eval)
                    if not new_eval:
                        return {
                            "ok": False,
                            "applied": False,
                            "error_code": "INVALID_EVALUATION_SCOPE",
                            "error": f"Missing or unsafe evaluation_scope for {cid}",
                        }
                else:
                    new_eval = None
                changes.append(
                    {
                        "kind": "candidate",
                        "candidate_id": cid,
                        "before_scope": c.get("provenance_scope") or "unknown",
                        "after_scope": new_scope,
                        "before_eval_scope": c.get("evaluation_scope"),
                        "after_eval_scope": new_eval,
                    }
                )

            scr_changes: list[dict[str, Any]] = []
            for sid, meta in (script_updates or {}).items():
                if sid not in scripts_by_id or not isinstance(meta, dict):
                    return {
                        "ok": False,
                        "applied": False,
                        "error_code": "INVALID_MIGRATION_INPUT",
                        "error": f"Unknown script_id or invalid metadata: {sid}",
                    }
                s_obj = scripts_by_id[sid]
                new_scope = str(meta.get("provenance_scope") or "").strip().lower() or "unknown"
                new_eval = validate_evaluation_scope(meta.get("evaluation_scope", s_obj.get("evaluation_scope"))) if new_scope in ("evaluation", "evaluation/test", "test") else None
                if new_scope in ("evaluation", "evaluation/test", "test") and not new_eval:
                    return {"ok": False, "applied": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": f"Invalid evaluation_scope for {sid}"}
                scr_changes.append({"kind": "script", "script_id": sid, "before_scope": s_obj.get("provenance_scope") or "unknown", "after_scope": new_scope, "after_eval_scope": new_eval})

            res_changes: list[dict[str, Any]] = []
            for rid, meta in (research_updates or {}).items():
                if rid not in research_by_id or not isinstance(meta, dict):
                    return {
                        "ok": False,
                        "applied": False,
                        "error_code": "INVALID_MIGRATION_INPUT",
                        "error": f"Unknown research_id or invalid metadata: {rid}",
                    }
                r_obj = research_by_id[rid]
                new_scope = str(meta.get("provenance_scope") or "").strip().lower() or "unknown"
                new_eval = validate_evaluation_scope(meta.get("evaluation_scope", r_obj.get("evaluation_scope"))) if new_scope in ("evaluation", "evaluation/test", "test") else None
                if new_scope in ("evaluation", "evaluation/test", "test") and not new_eval:
                    return {"ok": False, "applied": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": f"Invalid evaluation_scope for {rid}"}
                res_changes.append({"kind": "research", "research_id": rid, "before_scope": r_obj.get("provenance_scope") or "unknown", "after_scope": new_scope, "after_eval_scope": new_eval})

            hashes_before = {
                "candidates_json": cur_sha,
                "index_md": _sha256_bytes(idx_path.read_bytes()) if idx_path.is_file() else None,
                "scripts_registry_json": _sha256_bytes(scripts_reg_path.read_bytes()) if scripts_reg_path.is_file() else None,
                "research_registry_json": _sha256_bytes(research_reg_path.read_bytes()) if research_reg_path.is_file() else None,
                "agents_md": _sha256_bytes(agents_path.read_bytes()) if (agents_path and agents_path.is_file()) else None,
            }
            plan = {
                "ok": True,
                "dry_run": dry_run,
                "applied": False,
                "db_sha256_before": cur_sha,
                "hashes_before": hashes_before,
                "changes_count": len(changes),
                "script_changes_count": len(scr_changes),
                "research_changes_count": len(res_changes),
                "changes": changes,
                "script_changes": scr_changes,
                "research_changes": res_changes,
            }
            if dry_run:
                return plan

            tx_paths = [self.db_path, idx_path]
            created_dirs: list[Path] = []
            if scr_changes or scripts_reg_path.is_file():
                tx_paths.append(scripts_reg_path)
            if res_changes or research_reg_path.is_file():
                tx_paths.append(research_reg_path)
            if agents_path and agents_path.is_file():
                tx_paths.append(agents_path)
            for ch in changes:
                if ch["after_scope"] in ("evaluation", "evaluation/test", "test") and ch["after_eval_scope"]:
                    ev_scope_dir = self.library_root / "eval_harnesses" / ch["after_eval_scope"]
                    ev_dir = ev_scope_dir / ch["candidate_id"]
                    if not ev_scope_dir.exists() and ev_scope_dir not in created_dirs:
                        created_dirs.append(ev_scope_dir)
                    elif not ev_dir.exists() and ev_dir not in created_dirs:
                        created_dirs.append(ev_dir)
                    tx_paths.append(ev_dir / "EXPERIENCE.md")
                    tx_paths.append(ev_scope_dir / "INDEX.md")
            self._begin_tx(tx_paths, created_dirs=created_dirs)
            try:
                idx_text = idx_path.read_text(encoding="utf-8") if idx_path.is_file() else ""
                idx_changed = False
                for ch in changes:
                    cid = ch["candidate_id"]
                    c = cands[cid]
                    c["provenance_scope"] = ch["after_scope"]
                    c["evaluation_scope"] = ch["after_eval_scope"]
                    if ch["after_scope"] in ("evaluation", "evaluation/test", "test", "unknown") and idx_text:
                        hdr = f"## `harnesses/{cid}/`"
                        if hdr in idx_text:
                            lines_kept: list[str] = []
                            skip = False
                            for ln in idx_text.splitlines():
                                if ln.strip() == hdr:
                                    skip = True
                                    continue
                                if skip and ln.strip().startswith("## "):
                                    skip = False
                                if not skip:
                                    lines_kept.append(ln)
                            idx_text = "\n".join(lines_kept).strip() + "\n"
                            idx_changed = True
                    if ch["after_scope"] in ("evaluation", "evaluation/test", "test") and ch["after_eval_scope"]:
                        src_art = self.library_root / "harnesses" / cid / "EXPERIENCE.md"
                        if src_art.is_file():
                            ev_dir = self.library_root / "eval_harnesses" / ch["after_eval_scope"] / cid
                            ev_dir.mkdir(parents=True, exist_ok=True)
                            ev_art = ev_dir / "EXPERIENCE.md"
                            if not ev_art.is_file():
                                ev_art.write_bytes(src_art.read_bytes())
                            ev_idx = self.library_root / "eval_harnesses" / ch["after_eval_scope"] / "INDEX.md"
                            ev_hdr = f"## `eval_harnesses/{ch['after_eval_scope']}/{cid}/`"
                            ev_idx_txt = ev_idx.read_text(encoding="utf-8") if ev_idx.is_file() else f"# Eval Library — {ch['after_eval_scope']}\n"
                            if ev_hdr not in ev_idx_txt:
                                ev_idx_txt = ev_idx_txt.rstrip() + f"\n\n{ev_hdr}\n- harness: `{ev_art.as_posix()}` — {c.get('category', 'general')} v{c.get('version', 1)}\n"
                                ev_idx.write_text(ev_idx_txt, encoding="utf-8")
                if idx_changed and idx_path.is_file():
                    tmp_idx = idx_path.with_suffix(".md.tmp")
                    tmp_idx.write_text(idx_text, encoding="utf-8")
                    tmp_idx.replace(idx_path)

                if scr_changes:
                    for ch in scr_changes:
                        s_obj = scripts_by_id[ch["script_id"]]
                        s_obj["provenance_scope"] = ch["after_scope"]
                        s_obj["evaluation_scope"] = ch["after_eval_scope"]
                    tmp_scr = scripts_reg_path.with_suffix(".json.tmp")
                    tmp_scr.write_text(json.dumps(scripts_reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    tmp_scr.replace(scripts_reg_path)

                if res_changes:
                    for ch in res_changes:
                        r_obj = research_by_id[ch["research_id"]]
                        r_obj["provenance_scope"] = ch["after_scope"]
                        r_obj["evaluation_scope"] = ch["after_eval_scope"]
                    tmp_res = research_reg_path.with_suffix(".json.tmp")
                    tmp_res.write_text(json.dumps(research_reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    tmp_res.replace(research_reg_path)

                if _inject_failure:
                    raise RuntimeError("injected_migration_failure")

                self._save(state)
                agents_refresh = None
                if agents_path and agents_path.is_file() and target_workspace is not None:
                    agents_refresh = refresh_portal_agents_pointers(
                        self.data_dir,
                        workspace_dir=Path(target_workspace),
                        auto_learning_store=self,
                        scope="operational",
                    )
                    if not agents_refresh.get("ok"):
                        raise RuntimeError(f"agents_refresh_failed: {agents_refresh.get('error')}")
                self._commit_tx()
                plan["applied"] = True
                plan["agents_refresh"] = agents_refresh
                plan["db_sha256_after"] = _sha256_bytes(self.db_path.read_bytes()) if self.db_path.is_file() else None
                plan["hashes_after"] = {
                    "candidates_json": plan["db_sha256_after"],
                    "index_md": _sha256_bytes(idx_path.read_bytes()) if idx_path.is_file() else None,
                    "scripts_registry_json": _sha256_bytes(scripts_reg_path.read_bytes()) if scripts_reg_path.is_file() else None,
                    "research_registry_json": _sha256_bytes(research_reg_path.read_bytes()) if research_reg_path.is_file() else None,
                    "agents_md": _sha256_bytes(agents_path.read_bytes()) if (agents_path and agents_path.is_file()) else None,
                }
                return plan
            except Exception as exc:
                self._rollback_tx()
                return {"ok": False, "applied": False, "rolled_back": True, "error": f"{type(exc).__name__}: {exc}"}

    def _allocate_candidate_id(self, cands: dict[str, Any], session_id: str, raw_sha: str) -> str:
        base_id = f"auto_{_sha256_text(f'{session_id}:{raw_sha}')[:10]}"
        if base_id not in cands:
            return base_id
        rev = 2
        while f"{base_id}_r{rev}" in cands:
            rev += 1
        return f"{base_id}_r{rev}"

    def record_from_session(
        self,
        session_id: str,
        messages: list[dict[str, Any]],
        *,
        session_title: str = "",
        provenance_scope: str | None = None,
        evaluation_scope: str | None = None,
        should_yield: Callable[[], bool] | None = None,
        stage_callback: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Run lossless Model reflection -> verification -> bounded self-correction -> re-verification."""
        from .knowledge_sync import validate_evaluation_scope

        prov_scope = str(provenance_scope or "").strip().lower() or "unknown"
        if prov_scope not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test", "unknown"):
            prov_scope = "unknown"
        if prov_scope in ("evaluation", "evaluation/test", "test"):
            valid_eval = validate_evaluation_scope(evaluation_scope)
            if not valid_eval:
                prov_scope = "unknown"
                evaluation_scope = None
            else:
                evaluation_scope = valid_eval
        else:
            evaluation_scope = None
        if self.recovery_required:
            return {
                "ok": False,
                "outcome": "recovery_required",
                "error_code": "RECOVERY_REQUIRED",
                "error": self.recovery_error or "Learning store requires recovery.",
            }
        sess_lock = self._get_session_lock(session_id)
        with sess_lock:
            with self._lock:
                state = self._load()
                all_cands = list((state.get("candidates") or {}).values())
                if prov_scope in ("operational", "operational_verified"):
                    existing_catalog = [
                        c for c in all_cands
                        if str(c.get("provenance_scope") or "").strip().lower() in ("operational", "operational_verified")
                    ]
                elif prov_scope in ("evaluation", "evaluation/test", "test"):
                    existing_catalog = [
                        c for c in all_cands
                        if str(c.get("provenance_scope") or "").strip().lower() in ("operational", "operational_verified")
                        or (
                            str(c.get("provenance_scope") or "").strip().lower() in ("evaluation", "evaluation/test", "test")
                            and validate_evaluation_scope(c.get("evaluation_scope")) == evaluation_scope
                        )
                    ]
                else:
                    existing_catalog = []

            raw_bytes = json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
            raw_sha = _sha256_bytes(raw_bytes)
            trace_path = self.trace_dir / f"{session_id}_{raw_sha[:12]}.json"
            if not trace_path.is_file():
                tmp_tr = trace_path.with_suffix(".tmp")
                tmp_tr.write_bytes(raw_bytes)
                tmp_tr.replace(trace_path)

            ckpt_path = self.checkpoint_dir / f"{session_id}_{raw_sha[:12]}.json"
            stage_ckpt_path = self.checkpoint_dir / f"{session_id}_{raw_sha[:12]}.stages.json"
            caller_id = (
                getattr(self.model_caller, "__qualname__", None)
                or getattr(self.model_caller, "__name__", None)
                or type(self.model_caller).__name__
            )
            current_catalog_sha = _compute_effective_catalog_sha(existing_catalog)
            model_rev = getattr(self.model_caller, "model_id", None) or os.environ.get("STRATA_MODEL_ID", "qwen4-35b-a3b-compact")
            stage_ctx_sha = _sha256_bytes(
                json.dumps(
                    {
                        "raw_trace_sha": raw_sha,
                        "provenance_scope": prov_scope,
                        "evaluation_scope": evaluation_scope,
                        "max_chunk_chars": self.max_chunk_chars,
                        "model_caller": caller_id,
                        "model_id": str(model_rev),
                        "prompt_schema_version": CURRENT_CONTRACT_VERSION,
                    },
                    sort_keys=True,
                    ensure_ascii=False,
                ).encode("utf-8")
            )

            def _load_stage_ckpt() -> dict[str, Any]:
                if not stage_ckpt_path.is_file():
                    return {}
                compatible_stage_ctx_shas = {
                    stage_ctx_sha,
                    *[
                        _sha256_bytes(
                            json.dumps(
                                {
                                    "raw_trace_sha": raw_sha,
                                    "provenance_scope": prov_scope,
                                    "evaluation_scope": evaluation_scope,
                                    "max_chunk_chars": self.max_chunk_chars,
                                    "model_caller": caller_id,
                                    "model_id": str(model_rev),
                                    "prompt_schema_version": ver,
                                },
                                sort_keys=True,
                                ensure_ascii=False,
                            ).encode("utf-8")
                        )
                        for ver in SUPPORTED_CONTRACT_VERSIONS
                    ],
                }
                try:
                    obj = json.loads(stage_ckpt_path.read_text(encoding="utf-8"))
                    if isinstance(obj, dict) and obj.get("stage_ctx_sha") in compatible_stage_ctx_shas:
                        return obj
                except Exception:
                    pass
                return {}

            def _save_stage_ckpt(obj: dict[str, Any]) -> None:
                obj["stage_ctx_sha"] = stage_ctx_sha
                obj["raw_trace_sha"] = raw_sha
                stage_ckpt_path.parent.mkdir(parents=True, exist_ok=True)
                tmp_sc = stage_ckpt_path.with_name(f".{stage_ckpt_path.name}.tmp.{os.getpid()}")
                tmp_sc.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
                tmp_sc.replace(stage_ckpt_path)

            def _is_sha256_hex(val: Any) -> bool:
                s = str(val or "").strip()
                return len(s) == 64 and all(c in "0123456789abcdef" for c in s)

            def _is_compatible_v54_reflection(obj: Any) -> bool:
                if not isinstance(obj, dict) or obj.get("contract_version") not in SUPPORTED_CONTRACT_VERSIONS:
                    return False
                if not obj.get("eligible"):
                    return True
                cls = obj.get("claims")
                if not isinstance(cls, list) or not cls:
                    return False
                mids = set(obj.get("valid_msg_ids") or [])
                ok_s, _ = validate_candidate_schema(obj, mids if mids else None)
                return ok_s

            def _is_compatible_v54_verification(ver_obj: Any, cand_obj: dict[str, Any]) -> bool:
                if not isinstance(ver_obj, dict):
                    return False
                vid = ver_obj.get("verification_identity")
                if not isinstance(vid, dict) or vid.get("prompt_schema_version") not in SUPPORTED_CONTRACT_VERSIONS:
                    return False
                if not _is_sha256_hex(vid.get("verify_input_sha")) or not _is_sha256_hex(vid.get("canonical_candidate_sha")):
                    return False
                if not _is_sha256_hex(vid.get("raw_trace_sha256")) or str(vid.get("raw_trace_sha256") or "") != raw_sha:
                    return False
                exp_canon = _sha256_bytes(json.dumps(_canonical_candidate_for_verification(cand_obj), sort_keys=True, ensure_ascii=False).encode("utf-8"))
                if str(vid.get("canonical_candidate_sha") or "") != exp_canon:
                    return False
                if ver_obj.get("knowledge_verified"):
                    c_ids = [str(c.get("claim_id") or "").strip() for c in (cand_obj.get("claims") or []) if isinstance(c, dict) and str(c.get("claim_id") or "").strip()]
                    cvs = ver_obj.get("claim_verdicts")
                    if not c_ids or not isinstance(cvs, list) or len(cvs) != len(c_ids):
                        return False
                    v_map = {str(v.get("claim_id") or "").strip(): v for v in cvs if isinstance(v, dict) and str(v.get("claim_id") or "").strip()}
                    if set(v_map.keys()) != set(c_ids) or any(str(v.get("status") or "").lower() != "supported" for v in v_map.values()):
                        return False
                return True

            stage_state = _load_stage_ckpt()
            if not isinstance(stage_state.get("catalog_snapshot"), list):
                stage_state["catalog_snapshot"] = copy.deepcopy(existing_catalog)
                stage_state["catalog_snapshot_sha"] = current_catalog_sha
                _save_stage_ckpt(stage_state)
            job_catalog = stage_state["catalog_snapshot"]
            if stage_callback is not None:
                stage_callback("reflection")
            if _is_compatible_v54_reflection(stage_state.get("reflection")):
                reflection = copy.deepcopy(stage_state["reflection"])
            else:
                if "reflection" in stage_state:
                    for _stale_k in ("reflection", "initial_verify", "repair_reflect", "repair_verify"):
                        stage_state.pop(_stale_k, None)
                    _save_stage_ckpt(stage_state)
                try:
                    reflection = model_reflect_session(
                        session_id,
                        messages,
                        session_title=session_title,
                        existing_catalog=job_catalog,
                        max_chunk_chars=self.max_chunk_chars,
                        model_caller=self.model_caller,
                        should_yield=should_yield,
                        checkpoint_path=ckpt_path,
                    )
                except WatcherYieldRequested:
                    return {
                        "ok": False,
                        "outcome": "yielded_to_chat",
                        "session_id": session_id,
                        "trace_sha256": raw_sha,
                        "checkpoint_saved": ckpt_path.is_file() or stage_ckpt_path.is_file(),
                    }
                if reflection.get("eligible"):
                    stage_state["reflection"] = copy.deepcopy(reflection)
                    _save_stage_ckpt(stage_state)
            if not reflection.get("eligible"):
                if ckpt_path.is_file() and not reflection.get("retry_pending"):
                    ckpt_path.unlink(missing_ok=True)
                if stage_ckpt_path.is_file() and not reflection.get("retry_pending"):
                    stage_ckpt_path.unlink(missing_ok=True)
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
                if reflection.get("retry_pending"):
                    return {
                        "ok": False,
                        "outcome": "retry_pending",
                        "retry_pending": True,
                        "eligible": False,
                        "session_id": session_id,
                        "reason": reflection.get("reason"),
                    }
                if reflection.get("context_budget_exceeded"):
                    return {
                        "ok": False,
                        "outcome": "failed",
                        "retry_pending": False,
                        "context_budget_exceeded": True,
                        "eligible": False,
                        "session_id": session_id,
                        "reason": reflection.get("reason"),
                    }
                return {
                    "ok": True,
                    "outcome": "no_learning",
                    "retry_pending": False,
                    "eligible": False,
                    "session_id": session_id,
                    "reason": reflection.get("reason"),
                }

            valid_msg_ids = set(reflection.pop("valid_msg_ids", []))
            schema_ok, schema_reason = validate_candidate_schema(reflection, valid_msg_ids)
            try:
                if stage_callback is not None:
                    stage_callback("verification")
                if isinstance(stage_state.get("initial_verify"), dict) and _is_compatible_v54_verification(stage_state["initial_verify"].get("ver_res"), reflection):
                    iv = stage_state["initial_verify"]
                    ver_res = copy.deepcopy(iv["ver_res"])
                else:
                    if "initial_verify" in stage_state:
                        stage_state.pop("initial_verify", None)
                        stage_state.pop("repair_verify", None)
                        _save_stage_ckpt(stage_state)
                    ver_res = (
                        model_verify_knowledge(
                            reflection,
                            messages,
                            max_chunk_chars=self.max_chunk_chars,
                            model_caller=self.model_caller,
                            should_yield=should_yield,
                            checkpoint_path=ckpt_path,
                        )
                        if schema_ok
                        else {
                            "knowledge_verified": False,
                            "verification_reason": f"Skipped verification because schema invalid: {schema_reason}",
                            "unsupported_claims": [],
                            "verified_claims": [],
                            "hypotheses_or_recommendations": [],
                            "verification_invocation": None,
                        }
                    )
                    stage_state["initial_verify"] = {"ver_res": copy.deepcopy(ver_res)}
                    _save_stage_ckpt(stage_state)

                self_correction_attempted = False
                initial_verification = None
                initial_invocations = list((reflection.get("provenance") or {}).get("invocations") or [])
                if (not schema_ok) or (schema_ok and not ver_res["knowledge_verified"]):
                    self_correction_attempted = True
                    initial_verification = ver_res
                    fb = (
                        {
                            "schema_error": schema_reason,
                            "valid_msg_ids": sorted(valid_msg_ids),
                            "draft_candidate": {
                                "category": reflection.get("category"),
                                "title": reflection.get("session_title"),
                                "cue": reflection.get("cue"),
                                "applicability_conditions": reflection.get("applicability_conditions"),
                                "generalized_lesson": reflection.get("generalized_lesson"),
                                "claims": reflection.get("claims") or [],
                                "evidence_citations": reflection.get("evidence_citations") or [],
                            },
                            "note": "Fix schema or citation msg_id using ONLY exact msg_ids from valid_msg_ids.",
                        }
                        if not schema_ok
                        else {
                            "draft_candidate": {
                                "category": reflection.get("category"),
                                "title": reflection.get("session_title"),
                                "cue": reflection.get("cue"),
                                "applicability_conditions": reflection.get("applicability_conditions"),
                                "generalized_lesson": reflection.get("generalized_lesson"),
                                "claims": reflection.get("claims") or [],
                                "hypotheses_or_recommendations": reflection.get("hypotheses_or_recommendations") or [],
                                "evidence_citations": reflection.get("evidence_citations") or [],
                            },
                            "supported_claims": ver_res.get("verified_claims") or [],
                            "unsupported_claims": ver_res.get("unsupported_claims") or [],
                            "claim_verdicts": ver_res.get("claim_verdicts") or [],
                            "verification_reason": ver_res["verification_reason"],
                            "instruction": "Preserve supported claims; fix, remove, or demote unsupported claims into hypotheses_or_recommendations (or set should_learn=false if no grounded value remains). Do NOT invent new unverified claims.",
                        }
                    )
                    if stage_callback is not None:
                        stage_callback("repair")
                    repair_ckpt_path = ckpt_path.with_name(f"{ckpt_path.stem}.repair{ckpt_path.suffix}") if ckpt_path is not None else None
                    if _is_compatible_v54_reflection(stage_state.get("repair_reflect")):
                        revised = copy.deepcopy(stage_state["repair_reflect"])
                    else:
                        if "repair_reflect" in stage_state:
                            stage_state.pop("repair_reflect", None)
                            stage_state.pop("repair_verify", None)
                            _save_stage_ckpt(stage_state)
                        revised = model_reflect_session(
                            session_id,
                            messages,
                            session_title=session_title,
                            existing_catalog=job_catalog,
                            correction_feedback=fb,
                            max_chunk_chars=self.max_chunk_chars,
                            model_caller=self.model_caller,
                            should_yield=should_yield,
                            checkpoint_path=repair_ckpt_path,
                        )
                        stage_state["repair_reflect"] = copy.deepcopy(revised)
                        _save_stage_ckpt(stage_state)
                    rev_invs = list((revised.get("provenance") or {}).get("invocations") or revised.get("invocations") or [])
                    if revised.get("eligible"):
                        rev_msg_ids = set(revised.pop("valid_msg_ids", []))
                        rev_schema_ok, rev_schema_reason = validate_candidate_schema(revised, rev_msg_ids)
                        if rev_schema_ok:
                            reflection = revised
                            schema_ok, schema_reason = rev_schema_ok, rev_schema_reason
                            if _is_compatible_v54_verification(stage_state.get("repair_verify"), reflection):
                                ver_res = copy.deepcopy(stage_state["repair_verify"])
                            else:
                                if "repair_verify" in stage_state:
                                    stage_state.pop("repair_verify", None)
                                    _save_stage_ckpt(stage_state)
                                ver_res = model_verify_knowledge(
                                    reflection,
                                    messages,
                                    max_chunk_chars=self.max_chunk_chars,
                                    model_caller=self.model_caller,
                                    should_yield=should_yield,
                                    checkpoint_path=repair_ckpt_path,
                                )
                                stage_state["repair_verify"] = copy.deepcopy(ver_res)
                                _save_stage_ckpt(stage_state)
                    (reflection.setdefault("provenance", {}))["repair_history"] = {
                        "initial_invocations": initial_invocations,
                        "revised_invocations": rev_invs,
                    }
            except WatcherYieldRequested:
                return {
                    "ok": False,
                    "outcome": "yielded_to_chat",
                    "session_id": session_id,
                    "trace_sha256": raw_sha,
                    "checkpoint_saved": ckpt_path.is_file() or stage_ckpt_path.is_file(),
                }

            cur_catalog_sha_pre_pub = str(stage_state.get("catalog_snapshot_sha") or "")
            cas_published = False
            for _cas_pub_try in range(4):
                cur_catalog_pre_pub = self._collect_existing_catalog(prov_scope, evaluation_scope)
                cur_catalog_sha_pre_pub = _compute_effective_catalog_sha(cur_catalog_pre_pub)
                if (
                    cur_catalog_sha_pre_pub != stage_state.get("catalog_snapshot_sha")
                    and reflection.get("eligible")
                    and schema_ok
                ):
                    if should_yield is not None and should_yield():
                        return {
                            "ok": False,
                            "outcome": "yielded_to_chat",
                            "session_id": session_id,
                            "trace_sha256": raw_sha,
                            "checkpoint_saved": ckpt_path.is_file() or stage_ckpt_path.is_file(),
                        }
                    new_rel = self._model_reevaluate_semantic_relation(reflection, cur_catalog_pre_pub)
                    if not isinstance(new_rel, dict):
                        return {
                            "ok": False,
                            "outcome": "dedup_reeval_failed",
                            "session_id": session_id,
                            "trace_sha256": raw_sha,
                            "error": "Model failed to return valid semantic_relation against updated catalog.",
                        }
                    reflection["semantic_relation"] = new_rel
                    stage_state["catalog_snapshot"] = copy.deepcopy(cur_catalog_pre_pub)
                    stage_state["catalog_snapshot_sha"] = cur_catalog_sha_pre_pub
                    stage_state["reflection"] = copy.deepcopy(reflection)
                    _save_stage_ckpt(stage_state)

                with self._lock:
                    state = self._load()
                    cands = state["candidates"]
                    cur_cat_in_lock = self._collect_existing_catalog(prov_scope, evaluation_scope, state_override=state)
                    cur_cat_sha_in_lock = _compute_effective_catalog_sha(cur_cat_in_lock)
                    if (
                        reflection.get("eligible")
                        and schema_ok
                        and cur_cat_sha_in_lock != stage_state.get("catalog_snapshot_sha")
                    ):
                        # Catalog changed concurrently while model was inferring; release lock and re-evaluate.
                        continue

                    prov = reflection["provenance"]
                    prov["lossless_trace_path"] = str(trace_path)
                    msg_count = prov["message_count"]

                    valid_ids_in_lock = {str(c.get("candidate_id") or "") for c in cur_cat_in_lock}
                    rel = reflection.get("semantic_relation") or {}
                    rel_type = rel.get("relation") or "unique"
                    target_id = rel.get("target_id")
                    version = 1
                    supersedes: str | None = None
                    if rel_type == "supersedes" and isinstance(target_id, str) and target_id in valid_ids_in_lock and target_id in cands:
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
                        "verified_claims": ver_res.get("verified_claims", []),
                        "claim_verdicts": ver_res.get("claim_verdicts", []),
                        "verification_identity": ver_res.get("verification_identity", {}),
                        "hypotheses_or_recommendations": list(reflection.get("hypotheses_or_recommendations") or []),
                        "verifier_hypotheses_or_recommendations": list(ver_res.get("hypotheses_or_recommendations") or []),
                        "verification_invocation": ver_res["verification_invocation"],
                        "self_correction_attempted": self_correction_attempted,
                        "initial_verification": initial_verification,
                        "stale_flag": False,
                        "stale_reason": None,
                        "provenance_scope": prov_scope,
                        "evaluation_scope": evaluation_scope,
                        "catalog_sha_at_reflect": cur_cat_sha_in_lock,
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
                    if cand["knowledge_verified"]:
                        cand["verified_artifact_sha256"] = art_sha
                        cand["verified_source_revision"] = raw_sha
                    else:
                        cand["verified_artifact_sha256"] = None
                        cand["verified_source_revision"] = None

                    if stage_callback is not None:
                        stage_callback("admission")
                    will_auto_admit = self._is_auto_admit_eligible(cand, prov_scope, ver_res, rel_type)
                    cand["admission_retry_pending"] = bool(will_auto_admit)
                    cands[candidate_id] = cand
                    state["reflected_sessions"][session_id] = {
                        "eligible": True,
                        "retry_pending": False,
                        "admission_pending": bool(will_auto_admit),
                        "candidate_id": candidate_id,
                        "message_count": msg_count,
                        "last_message_id": prov.get("last_message_id"),
                        "raw_trace_sha256": raw_sha,
                        "lossless_trace_path": str(trace_path),
                        "provenance_scope": prov_scope,
                        "evaluation_scope": evaluation_scope,
                        "catalog_sha_at_reflect": cur_cat_sha_in_lock,
                        "checked_at": _now_iso(),
                    }
                    self._save(state)
                    if ckpt_path.is_file():
                        ckpt_path.unlink(missing_ok=True)
                    if stage_ckpt_path.is_file():
                        stage_ckpt_path.unlink(missing_ok=True)
                    repair_ckpt_cleanup = ckpt_path.with_name(f"{ckpt_path.stem}.repair{ckpt_path.suffix}")
                    if repair_ckpt_cleanup.is_file():
                        repair_ckpt_cleanup.unlink(missing_ok=True)
                    cas_published = True
                    cur_catalog_sha_pre_pub = cur_cat_sha_in_lock
                    break

            if not cas_published:
                return {
                    "ok": False,
                    "outcome": "catalog_conflict",
                    "session_id": session_id,
                    "trace_sha256": raw_sha,
                    "error": "Scoped catalog changed repeatedly during publication; retry pending.",
                }
            auto_admission: dict[str, Any] | None = None
            if will_auto_admit:
                if stage_callback is not None:
                    stage_callback("registry_sync")
                expected_cat_for_adm = cur_catalog_sha_pre_pub
                for _adm_cas in range(3):
                    auto_admission = self.review_candidate(
                        candidate_id,
                        action="admit",
                        expected_sha256=art_sha,
                        review_note="Auto-admitted by verified knowledge policy (schema_valid + knowledge_verified + full_coverage + zero_unsupported_claims + verified_artifact_sha256).",
                        admission_actor="auto",
                        expected_catalog_sha=expected_cat_for_adm,
                    )
                    if auto_admission.get("error_code") != "CATALOG_CONFLICT":
                        break
                    cur_cat_adm_re = self._collect_existing_catalog(prov_scope, evaluation_scope, exclude_candidate_id=candidate_id)
                    expected_cat_for_adm = _compute_effective_catalog_sha(cur_cat_adm_re)
                    new_rel_adm = self._model_reevaluate_semantic_relation(cand, cur_cat_adm_re)
                    if not isinstance(new_rel_adm, dict):
                        auto_admission = {"ok": False, "error_code": "DEDUP_REEVAL_FAILED", "error": "Model failed to re-evaluate semantic_relation on catalog conflict."}
                        break
                    with self._lock:
                        st_r = self._load()
                        if candidate_id in st_r.get("candidates", {}):
                            cr = st_r["candidates"][candidate_id]
                            cr["semantic_relation"] = new_rel_adm
                            cr["dedup_status"] = new_rel_adm["relation"]
                            if new_rel_adm["relation"] == "supersedes" and isinstance(new_rel_adm.get("target_id"), str) and new_rel_adm["target_id"] in st_r.get("candidates", {}):
                                cr["supersedes"] = new_rel_adm["target_id"]
                                cr["version"] = int(st_r["candidates"][new_rel_adm["target_id"]].get("version") or 1) + 1
                            else:
                                cr["supersedes"] = None
                            cr["catalog_sha_at_reflect"] = expected_cat_for_adm
                            cand = cr
                        if session_id in st_r.get("reflected_sessions", {}):
                            st_r["reflected_sessions"][session_id]["catalog_sha_at_reflect"] = expected_cat_for_adm
                        self._save(st_r)
                    if not self._is_auto_admit_eligible(cand, prov_scope, ver_res, new_rel_adm["relation"]):
                        with self._lock:
                            st_na = self._load()
                            if session_id in st_na.get("reflected_sessions", {}):
                                st_na["reflected_sessions"][session_id]["admission_pending"] = False
                            if candidate_id in st_na.get("candidates", {}):
                                st_na["candidates"][candidate_id]["admission_retry_pending"] = False
                            self._save(st_na)
                        auto_admission = None
                        will_auto_admit = False
                        break
                if auto_admission and (auto_admission.get("registry_sync_pending") or auto_admission.get("registry_sync_error")):
                    cand = auto_admission.get("candidate") or cand
                    with self._lock:
                        st_adm_rs = self._load()
                        if session_id in st_adm_rs.get("reflected_sessions", {}):
                            st_adm_rs["reflected_sessions"][session_id]["admission_pending"] = False
                            st_adm_rs["reflected_sessions"][session_id]["registry_sync_pending"] = True
                        if candidate_id in st_adm_rs.get("candidates", {}):
                            st_adm_rs["candidates"][candidate_id]["admission_retry_pending"] = False
                            st_adm_rs["candidates"][candidate_id]["registry_sync_pending"] = True
                        self._save(st_adm_rs)
                elif auto_admission and auto_admission.get("ok") and isinstance(auto_admission.get("candidate"), dict):
                    cand = auto_admission["candidate"]
                    with self._lock:
                        st_adm_ok = self._load()
                        if session_id in st_adm_ok.get("reflected_sessions", {}):
                            st_adm_ok["reflected_sessions"][session_id]["admission_pending"] = False
                        if candidate_id in st_adm_ok.get("candidates", {}):
                            st_adm_ok["candidates"][candidate_id]["admission_retry_pending"] = False
                        self._save(st_adm_ok)
                elif auto_admission and not auto_admission.get("ok"):
                    with self._lock:
                        st_fail = self._load()
                        if session_id in st_fail.get("reflected_sessions", {}):
                            st_fail["reflected_sessions"][session_id]["admission_pending"] = True
                        if candidate_id in st_fail.get("candidates", {}):
                            st_fail["candidates"][candidate_id]["admission_retry_pending"] = True
                        self._save(st_fail)
                    return {
                        "ok": False,
                        "outcome": "admission_failed",
                        "eligible": True,
                        "candidate": cand,
                        "auto_admission": auto_admission,
                        "error": auto_admission.get("error") or auto_admission.get("error_code"),
                    }
            reg_err = (auto_admission or {}).get("registry_sync_error")
            reg_pend = bool((auto_admission or {}).get("registry_sync_pending") or reg_err)
            if reg_pend:
                return {
                    "ok": False,
                    "outcome": "registry_sync_failed",
                    "eligible": True,
                    "candidate": cand,
                    "auto_admission": auto_admission,
                    "registry_sync_pending": True,
                    "registry_sync_error": reg_err,
                    "error": reg_err,
                }
            if auto_admission and auto_admission.get("ok"):
                outcome = "admitted"
            elif cand.get("knowledge_verified"):
                outcome = "candidate_recorded"
            else:
                outcome = "verification_failed"
            return {
                "ok": True,
                "outcome": outcome,
                "eligible": True,
                "candidate": cand,
                "auto_admission": auto_admission,
                "registry_sync_error": None,
            }

    def _build_index_without_entry(self, idx_path: Path, entry_id: str) -> str | None:
        if not idx_path.is_file():
            return None
        idx_text = idx_path.read_text(encoding="utf-8")
        header = f"## `harnesses/{entry_id}/`"
        if header not in idx_text:
            return None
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
        return "\n".join(out_lines).strip() + "\n"

    def _verify_v54_contract_for_admission(self, cand: dict[str, Any]) -> tuple[bool, str]:
        """Fail-closed check that any candidate being admitted carries valid v5.4 contract, claims, 1-to-1 supported verdicts, and verified SHA bindings."""
        def _is_sha256_hex(val: Any) -> bool:
            s = str(val or "").strip()
            return len(s) == 64 and all(c in "0123456789abcdef" for c in s)

        if cand.get("contract_version") not in SUPPORTED_CONTRACT_VERSIONS:
            return False, f"v5.4+ admission blocked: missing or untrusted contract_version ({cand.get('contract_version')!r})"
        claims = cand.get("claims")
        if not isinstance(claims, list) or not claims:
            return False, "v5.4 admission blocked: missing non-empty claims"
        claim_ids = [str(c.get("claim_id") or "").strip() for c in claims if isinstance(c, dict) and str(c.get("claim_id") or "").strip()]
        if len(claim_ids) != len(claims) or len(set(claim_ids)) != len(claims):
            return False, "v5.4 admission blocked: duplicate or missing claim_id"
        verdicts = cand.get("claim_verdicts")
        if not isinstance(verdicts, list) or not verdicts:
            return False, "v5.4 admission blocked: missing claim_verdicts"
        verdict_map = {str(v.get("claim_id") or "").strip(): v for v in verdicts if isinstance(v, dict) and str(v.get("claim_id") or "").strip()}
        if set(verdict_map.keys()) != set(claim_ids) or len(verdicts) != len(claim_ids):
            return False, "v5.4 admission blocked: claim_verdicts do not match claims 1-to-1"
        if any(str(v.get("status") or "").lower() != "supported" for v in verdict_map.values()):
            return False, "v5.4 admission blocked: not all claim_verdicts are supported"
        vid = cand.get("verification_identity")
        if (
            not isinstance(vid, dict)
            or vid.get("prompt_schema_version") not in SUPPORTED_CONTRACT_VERSIONS
            or not _is_sha256_hex(vid.get("verify_input_sha"))
            or not _is_sha256_hex(vid.get("canonical_candidate_sha"))
            or not _is_sha256_hex(vid.get("raw_trace_sha256"))
        ):
            return False, "v5.4 admission blocked: missing or invalid verification_identity digests"
        prov = cand.get("provenance") or {}
        prov_trace_sha = str(prov.get("raw_trace_sha256") or "").strip()
        if not _is_sha256_hex(prov_trace_sha) or str(vid.get("raw_trace_sha256") or "").strip() != prov_trace_sha:
            return False, "v5.4 admission blocked: verification_identity.raw_trace_sha256 mismatch"
        if str(cand.get("verified_source_revision") or "").strip() != prov_trace_sha:
            return False, "v5.4 admission blocked: verified_source_revision mismatch"
        if cand.get("sha256") or cand.get("verified_artifact_sha256") or cand.get("artifact_path"):
            if not _is_sha256_hex(cand.get("sha256")) or str(cand.get("verified_artifact_sha256") or "").lower() != str(cand.get("sha256") or "").lower():
                return False, "v5.4 admission blocked: verified_artifact_sha256 mismatch"
        expected_canon_sha = _sha256_bytes(json.dumps(_canonical_candidate_for_verification(cand), sort_keys=True, ensure_ascii=False).encode("utf-8"))
        if str(vid.get("canonical_candidate_sha") or "") != expected_canon_sha:
            return False, "v5.4 admission blocked: canonical_candidate_sha mismatch"
        return True, "v5.4_contract_ok"

    def _is_auto_admit_eligible(
        self,
        cand: dict[str, Any],
        prov_scope: str,
        ver_res: dict[str, Any],
        rel_type: str,
    ) -> bool:
        """Centralized fail-closed auto-admission gate: requires scope policy, schema, verification, full coverage, zero unsupported claims, and v5.4 contract."""
        if not self.should_auto_admit_scope(prov_scope) or self.recovery_required:
            return False
        if not cand.get("schema_valid") or not cand.get("knowledge_verified"):
            return False
        cov = cand.get("evidence_coverage")
        if not isinstance(cov, dict) or cov.get("full_coverage") is not True:
            return False
        if ver_res.get("unresolved_factual_claims") or ver_res.get("unsupported_claims"):
            return False
        if rel_type in ("duplicate", "contradicts"):
            return False
        v54_ok, _ = self._verify_v54_contract_for_admission(cand)
        if not v54_ok:
            return False
        return True

    def review_candidate(
        self,
        candidate_id: str,
        *,
        action: str,
        expected_sha256: str,
        review_note: str = "",
        target_library_root: Path | None = None,
        admission_actor: str = "manual",
        expected_catalog_sha: str | None = None,
    ) -> dict[str, Any]:
        """V6-02 & V6-03: Full transactional admission/reject/mark_stale with trace SHA verification & tx journal."""
        if self.recovery_required:
            return {
                "ok": False,
                "outcome": "recovery_required",
                "error_code": "RECOVERY_REQUIRED",
                "error": self.recovery_error or "Learning store requires recovery.",
            }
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

            lib_root = Path(target_library_root) if target_library_root else self.library_root
            idx_path = lib_root / "INDEX.md"

            if act in ("reject", "mark_stale"):
                self._begin_tx([idx_path, self.db_path])
                try:
                    if act == "reject":
                        cand["admission_status"] = "REJECTED"
                        cand["reviewed_at"] = _now_iso()
                        cand["review_note"] = review_note or "Rejected by Owner review"
                    else:
                        cand["stale_flag"] = True
                        cand["stale_reason"] = review_note or "Marked stale by Owner/QA"
                        cand["reviewed_at"] = _now_iso()
                    cand["lifecycle_state"] = _compute_lifecycle_state(cand)
                    new_idx = self._build_index_without_entry(idx_path, candidate_id)
                    if new_idx is not None:
                        tmp_idx = idx_path.with_suffix(".md.tmp")
                        tmp_idx.write_text(new_idx, encoding="utf-8")
                        tmp_idx.replace(idx_path)
                    self._save(state)
                    self._commit_tx()
                    from .knowledge_sync import refresh_portal_agents_pointers
                    ref_res = refresh_portal_agents_pointers(self.data_dir, auto_learning_store=self)
                    self.last_agents_refresh_status = ref_res
                    self.last_agents_refresh_error = None if ref_res.get("ok") else ref_res.get("error")
                    return {"ok": True, "candidate": cand, "agents_refresh": ref_res}
                except Exception as exc:
                    self._rollback_tx()
                    return {"ok": False, "error_code": "REVIEW_ROLLBACK", "error": f"{type(exc).__name__}: {exc}"}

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
            if str(cand.get("verified_artifact_sha256") or "").lower() != actual_sha.lower():
                return {
                    "ok": False,
                    "error_code": "VERIFIED_HASH_MISMATCH",
                    "error": "Artifact hash does not match verified_artifact_sha256 (tampered or unverified).",
                }

            # V6-03: Read actual raw lossless trace on disk and recompute SHA-256!
            prov = cand.get("provenance") or {}
            trace_path_str = prov.get("lossless_trace_path")
            if not trace_path_str or not Path(trace_path_str).is_file():
                return {
                    "ok": False,
                    "error_code": "TRACE_MISSING",
                    "error": "Lossless raw trace file is missing on disk; cannot verify provenance.",
                }
            actual_trace_sha = _sha256_bytes(Path(trace_path_str).read_bytes())
            if actual_trace_sha != prov.get("raw_trace_sha256") or actual_trace_sha != cand.get("verified_source_revision"):
                return {
                    "ok": False,
                    "error_code": "TRACE_HASH_MISMATCH",
                    "error": "Actual raw trace SHA-256 on disk does not match verified_source_revision.",
                }

            cand_scope = str(cand.get("provenance_scope") or "").strip().lower() or "unknown"
            if cand_scope not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test"):
                return {
                    "ok": False,
                    "error_code": "UNKNOWN_PROVENANCE_SCOPE",
                    "error": "Cannot admit unknown-provenance candidate into operational library.",
                }
            cov = cand.get("evidence_coverage") or {}
            if cov.get("full_coverage") is not True:
                return {
                    "ok": False,
                    "error_code": "INCOMPLETE_EVIDENCE_COVERAGE",
                    "error": "Cannot admit candidate without full evidence coverage.",
                }
            if cand.get("unresolved_factual_claims") or cand.get("unsupported_claims"):
                return {
                    "ok": False,
                    "error_code": "UNSUPPORTED_CLAIMS_BLOCKED",
                    "error": "Cannot admit candidate with unresolved or unsupported factual claims.",
                }
            v54_ok, v54_reason = self._verify_v54_contract_for_admission(cand)
            if not v54_ok:
                return {
                    "ok": False,
                    "error_code": "V54_CONTRACT_VIOLATION",
                    "error": v54_reason,
                }
            if admission_actor == "auto":
                if not self.should_auto_admit_scope(cand_scope):
                    return {
                        "ok": False,
                        "error_code": "AUTO_ADMISSION_DISABLED",
                        "error": f"Auto-admission policy is disabled for provenance_scope={cand_scope}.",
                    }
                if str(cand.get("dedup_status") or "").strip().lower() in ("duplicate", "contradicts"):
                    return {
                        "ok": False,
                        "error_code": "DEDUP_BLOCKED",
                        "error": f"Auto-admission blocked for dedup_status={cand.get('dedup_status')}.",
                    }
            cur_cat_adm = self._collect_existing_catalog(
                cand_scope,
                cand.get("evaluation_scope"),
                exclude_candidate_id=candidate_id,
                state_override=state,
            )
            cur_cat_adm_sha = _compute_effective_catalog_sha(cur_cat_adm)
            if expected_catalog_sha is not None and cur_cat_adm_sha != expected_catalog_sha:
                return {
                    "ok": False,
                    "error_code": "CATALOG_CONFLICT",
                    "current_catalog_sha": cur_cat_adm_sha,
                    "error": "Scoped catalog changed before admission; re-evaluate semantic relation.",
                }
            if admission_actor == "auto" and cand.get("catalog_sha_at_reflect") and cur_cat_adm_sha != cand.get("catalog_sha_at_reflect"):
                return {
                    "ok": False,
                    "error_code": "CATALOG_CONFLICT",
                    "current_catalog_sha": cur_cat_adm_sha,
                    "error": "Scoped catalog changed since reflection/dedup; re-evaluate semantic relation.",
                }
            if str(cand.get("dedup_status") or "").strip().lower() == "supersedes":
                valid_adm_ids = {str(c.get("candidate_id") or "") for c in cur_cat_adm}
                sup_chk = cand.get("supersedes") or (cand.get("semantic_relation") or {}).get("target_id")
                if not isinstance(sup_chk, str) or sup_chk not in valid_adm_ids or sup_chk not in state.get("candidates", {}):
                    return {
                        "ok": False,
                        "error_code": "INVALID_SUPERSEDE_TARGET",
                        "error": "Supersede target_id is missing or not in effective scoped catalog.",
                    }
                cand["supersedes"] = sup_chk
                cand["version"] = int(state["candidates"][sup_chk].get("version") or 1) + 1
            is_eval_scope = cand_scope in ("evaluation", "evaluation/test", "test")
            if is_eval_scope:
                from .knowledge_sync import validate_evaluation_scope
                ev_dir_name = validate_evaluation_scope(cand.get("evaluation_scope"))
                if not ev_dir_name:
                    return {
                        "ok": False,
                        "error_code": "INVALID_EVALUATION_SCOPE",
                        "error": "Evaluation candidate requires a valid non-empty evaluation_scope.",
                    }
                entry_dir = lib_root / "eval_harnesses" / ev_dir_name / candidate_id
            else:
                entry_dir = lib_root / "harnesses" / candidate_id
            dst_exp = entry_dir / "EXPERIENCE.md"
            created_dirs = [] if entry_dir.exists() else [entry_dir]
            tx_targets = [dst_exp, self.db_path] if is_eval_scope else [dst_exp, idx_path, self.db_path]
            self._begin_tx(tx_targets, created_dirs=created_dirs)

            try:
                entry_dir.mkdir(parents=True, exist_ok=True)
                tmp_dst = entry_dir / f".EXPERIENCE.md.tmp.{os.getpid()}"
                tmp_dst.write_bytes(raw_bytes)
                tmp_dst.replace(dst_exp)

                if not is_eval_scope:
                    idx_text = idx_path.read_text(encoding="utf-8") if idx_path.is_file() else f"# Library — {lib_root.name}\n"
                    cands = state.get("candidates") or {}
                    sup_id = cand.get("supersedes")
                    if cand.get("dedup_status") == "supersedes" and isinstance(sup_id, str) and sup_id in cands:
                        # Remove superseded entry from idx_text atomically in the same INDEX.md write
                        sup_header = f"## `harnesses/{sup_id}/`"
                        if sup_header in idx_text:
                            lines_kept: list[str] = []
                            skip = False
                            for ln in idx_text.splitlines():
                                if ln.strip() == sup_header:
                                    skip = True
                                    continue
                                if skip and ln.strip().startswith("## "):
                                    skip = False
                                if not skip:
                                    lines_kept.append(ln)
                            idx_text = "\n".join(lines_kept).strip() + "\n"
                        cands[sup_id]["stale_flag"] = True
                        cands[sup_id]["stale_reason"] = f"Superseded by admitted {candidate_id} (v{cand.get('version', 1)})"
                        cands[sup_id]["lifecycle_state"] = _compute_lifecycle_state(cands[sup_id])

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
                cand["admission_actor"] = "auto" if str(admission_actor).strip().lower() == "auto" else "manual"
                cand["admission_reason"] = review_note or ("Auto-admitted by policy" if cand["admission_actor"] == "auto" else "Admitted by Owner review")
                cand["admission_retry_pending"] = False
                cand["admitted_at"] = _now_iso()
                cand["admitted_path"] = str(dst_exp)
                cand["admitted_sha256"] = actual_sha
                cand["review_note"] = cand["admission_reason"]
                cand["lifecycle_state"] = _compute_lifecycle_state(cand)
                sid_ref = str(cand.get("session_id") or "")
                if sid_ref and sid_ref in state.get("reflected_sessions", {}):
                    state["reflected_sessions"][sid_ref]["admission_pending"] = False
                    state["reflected_sessions"][sid_ref]["registry_sync_pending"] = True
                self._save(state)
                self._commit_tx()
            except Exception as exc:
                self._rollback_tx()
                return {"ok": False, "error_code": "ADMISSION_ROLLBACK", "error": f"{type(exc).__name__}: {exc}"}

        # Run registry sync & AGENTS.md refresh OUTSIDE self._lock so status reads never block on Strata inference
        reg_err = self._sync_admitted_registries(cand)
        cand_scope_r = str(cand.get("provenance_scope") or "").strip().lower() or "unknown"
        is_eval_r = cand_scope_r in ("evaluation", "evaluation/test", "test")
        ev_sc_r = str(cand.get("evaluation_scope") or "").strip() if is_eval_r else None
        ws_dir_r = (self.data_dir / "workspace" / "eval_scopes" / ev_sc_r) if (is_eval_r and ev_sc_r) else (self.data_dir / "workspace" / "portal_live")
        if (ws_dir_r / "AGENTS.md").is_file():
            from .knowledge_sync import refresh_portal_agents_pointers
            ref_res = refresh_portal_agents_pointers(
                self.data_dir,
                workspace_dir=ws_dir_r,
                auto_learning_store=self,
                scope=("evaluation" if is_eval_r else "operational"),
                evaluation_scope=ev_sc_r,
            )
        else:
            ref_res = {"ok": True, "skipped": "workspace_agents_not_provisioned"}
        self.last_agents_refresh_status = ref_res
        self.last_agents_refresh_error = None if ref_res.get("ok") else ref_res.get("error")
        pub_err = reg_err or (None if ref_res.get("ok") else (ref_res.get("error") or "pointer_refresh_failed"))
        sid_ref = str(cand.get("session_id") or "")
        cid_ref = str(cand.get("candidate_id") or "")
        with self._lock:
            st_pub = self._load()
            if sid_ref and sid_ref in st_pub.get("reflected_sessions", {}):
                st_pub["reflected_sessions"][sid_ref]["registry_sync_pending"] = bool(pub_err)
                st_pub["reflected_sessions"][sid_ref]["registry_sync_error"] = pub_err
            if cid_ref and cid_ref in st_pub.get("candidates", {}):
                st_pub["candidates"][cid_ref]["registry_sync_pending"] = bool(pub_err)
            self._save(st_pub)
        return {
            "ok": not bool(pub_err),
            "candidate": cand,
            "agents_refresh": ref_res,
            "registry_sync_pending": bool(pub_err),
            "registry_sync_error": pub_err,
        }

    def model_verify_research_claims(
        self,
        *,
        sources: list[str],
        claims: list[str],
        trace_messages: list[dict[str, Any]],
        evidence_citations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """F10.2: Model-driven per-claim verification against actual fetched tool outputs (no duplicate-claim or unfetched-source bypass)."""
        clean_claims = [c.strip() for c in claims if isinstance(c, str) and c.strip()]
        if not sources or not clean_claims:
            return {"research_verified": False, "claim_bindings": [], "contradictions": [], "uncertainty": ["missing_sources_or_claims"]}
        source_evidence: list[dict[str, Any]] = []
        for m_idx, m in enumerate(trace_messages):
            mid = str((m.get("info") or {}).get("id") or f"msg_{m_idx}")
            for p_idx, p in enumerate(m.get("parts") or []):
                if p.get("type") != "tool":
                    continue
                st = p.get("state") or {}
                if st.get("status") != "completed":
                    continue
                out = str(st.get("output") or "")
                inp = st.get("input") or {}
                source_evidence.append(
                    {
                        "msg_id": mid,
                        "part_id": str(p.get("id") or st.get("callID") or f"part_{p_idx}"),
                        "tool": str(p.get("tool") or ""),
                        "input": inp,
                        "output_sha256": _sha256_text(out),
                        "output": out,
                    }
                )
        sys_p = (
            "You are a strict research verification engine. Verify EACH claim individually against actual fetched sources and tool responses. "
            "Return ONLY valid JSON: "
            '{"research_verified": bool, "claim_bindings": [{"claim": str, "source": str, "msg_id": str, "part_id": str, "supported": bool, "evidence_excerpt": str}], '
            '"contradictions": [str], "uncertainty": [str]}. '
            "Never assign a claim to an unfetched source or one that does not support it; set research_verified=false if any claim is unsupported or contradicted."
        )
        # Preserve full tool outputs via 12KB chunks so middle/tail bytes are never silently dropped
        ev_for_model: list[dict[str, Any]] = []
        for e in source_evidence:
            raw_o = e["output"]
            if len(raw_o) <= 12000:
                chunks = [raw_o]
            else:
                chunks = [raw_o[i : i + 12000] for i in range(0, len(raw_o), 12000)]
            ev_for_model.append(
                {
                    "msg_id": e["msg_id"],
                    "part_id": e["part_id"],
                    "tool": e["tool"],
                    "input": e["input"],
                    "output_sha256": e["output_sha256"],
                    "output_chunks": chunks,
                    "chunk_count": len(chunks),
                }
            )
        user_p = json.dumps(
            {
                "sources": sources,
                "claims": clean_claims,
                "evidence_citations": evidence_citations,
                "tool_responses": ev_for_model,
            },
            ensure_ascii=False,
        )
        inv, _ = _invoke_model_with_budget(
            self.model_caller,
            [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}],
            stage="research_claim_verification",
        )
        parsed = _validate_model_invocation_output(inv, expected_keys=("research_verified",))
        raw_bindings = parsed.get("claim_bindings") if isinstance(parsed.get("claim_bindings"), list) else []
        valid_bindings: list[dict[str, Any]] = []
        ev_by_mp = {(e["msg_id"], e["part_id"]): e for e in source_evidence}
        bound_claims_set: set[str] = set()
        for b in raw_bindings:
            if not isinstance(b, dict):
                continue
            claim_txt = str(b.get("claim") or "").strip()
            src = str(b.get("source") or "").strip()
            mid = str(b.get("msg_id") or "").strip()
            pid = str(b.get("part_id") or "").strip()
            excerpt = str(b.get("evidence_excerpt") or "").strip()
            ev_rec = ev_by_mp.get((mid, pid))
            if not (b.get("supported") is True and claim_txt in clean_claims and src in sources and ev_rec and excerpt):
                continue
            # Verify source URL/doc actually matches the tool's fetched input target (never arbitrary substring in unrelated output)
            inp_obj = ev_rec["input"] if isinstance(ev_rec["input"], dict) else {}
            fetched_targets = [
                str(inp_obj.get(k) or "").strip()
                for k in ("url", "filePath", "query")
                if str(inp_obj.get(k) or "").strip()
            ]
            cmd_str = str(inp_obj.get("command") or "")
            source_matched = (src in fetched_targets) or (bool(cmd_str) and src in cmd_str)
            if not source_matched:
                continue
            full_out = ev_rec["output"]
            # Verify evidence_excerpt actually appears in the full tool output (normalized whitespace)
            norm_out = re.sub(r"\s+", " ", full_out).strip()
            norm_exc = re.sub(r"\s+", " ", excerpt).strip()
            if norm_exc not in norm_out:
                continue
            bound_claims_set.add(claim_txt)
            valid_bindings.append(
                {
                    "claim": claim_txt,
                    "source": src,
                    "msg_id": mid,
                    "part_id": pid,
                    "evidence_hash": ev_rec["output_sha256"],
                    "evidence_excerpt": excerpt,
                }
            )
        contradictions = [str(x).strip() for x in (parsed.get("contradictions") or []) if str(x).strip()]
        uncertainty = [str(x).strip() for x in (parsed.get("uncertainty") or []) if str(x).strip()]
        all_claims_bound = all(c in bound_claims_set for c in clean_claims)
        verified = bool(parsed.get("research_verified") is True and all_claims_bound and not contradictions)
        return {
            "research_verified": verified,
            "claim_bindings": valid_bindings,
            "bound_claims": sorted(bound_claims_set),
            "contradictions": contradictions,
            "uncertainty": uncertainty,
            "raw_output": inv.get("content"),
        }

    def model_verify_script_execution(
        self,
        *,
        script_path: Path,
        script_content: str,
        command: str,
        exit_code: int,
        raw_stdout: str,
        raw_stderr: str,
        session_goal: str,
    ) -> dict[str, Any]:
        """F10.3: Model-driven verification of operational/unit script test evidence (not hardcoded to pytest/unittest)."""
        sys_p = (
            "You are a strict AIOps script verification engine. Evaluate whether the execution evidence proves the script "
            "was genuinely tested and achieved its technical/operational assertions (for Linux, Windows, SQL, Docker, HAProxy, pytest, etc.). "
            "Exit code 0 alone is NOT sufficient (e.g. echo, syntax-only, or unrelated checks must be rejected). "
            "Return ONLY valid JSON: "
            '{"script_verified": bool, "assertions_passed": bool, "goal_matched": bool, "test_method": str, "verification_reason": str, "failed_checks": [str]}.'
        )
        user_p = json.dumps(
            {
                "script_path": script_path.as_posix(),
                "script_content": script_content,
                "command": command,
                "exit_code": exit_code,
                "raw_stdout": raw_stdout,
                "raw_stderr": raw_stderr,
                "session_goal": session_goal,
            },
            ensure_ascii=False,
        )
        inv, _ = _invoke_model_with_budget(
            self.model_caller,
            [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}],
            stage="script_execution_verification",
        )
        parsed = _validate_model_invocation_output(inv, expected_keys=("script_verified",))
        failed = [str(x).strip() for x in (parsed.get("failed_checks") or []) if str(x).strip()]
        ok = bool(
            parsed.get("script_verified") is True
            and parsed.get("assertions_passed") is True
            and parsed.get("goal_matched") is True
            and not failed
        )
        return {
            "model_verified": ok,
            "assertions_passed": bool(parsed.get("assertions_passed") is True),
            "goal_matched": bool(parsed.get("goal_matched") is True),
            "test_method": str(parsed.get("test_method") or "operational"),
            "verification_reason": str(parsed.get("verification_reason") or ""),
            "failed_count": len(failed),
            "error_count": 0,
            "raw_output": inv.get("content"),
        }

    def _sync_admitted_registries(self, cand: dict[str, Any]) -> None:
        """Wire F03/F10 script & F05 research registries with authoritative proof & model verification; never swallow errors."""
        import shlex
        errors: list[str] = []
        try:
            from .knowledge_sync import register_research_note, register_validated_script
        except Exception as exc:
            err_imp = f"registry_import_error:{type(exc).__name__}:{exc}"
            self.last_registry_sync_error = err_imp
            return err_imp
        trace_msgs: list[dict[str, Any]] = []
        prov = cand.get("provenance") or {}
        tp = Path(str(prov.get("lossless_trace_path") or "")) if prov.get("lossless_trace_path") else None
        if tp and tp.is_file():
            try:
                loaded_msgs = json.loads(tp.read_text(encoding="utf-8"))
                if isinstance(loaded_msgs, list):
                    trace_msgs = loaded_msgs
            except Exception as exc:
                errors.append(f"trace_load:{type(exc).__name__}:{exc}")

        prev_reg_status = dict(cand.get("registry_sync_status") or {})
        res_done = prev_reg_status.get("research") == "ok"
        scr_done = prev_reg_status.get("script") == "ok"
        res_status = prev_reg_status.get("research") or "skipped"
        scr_status = prev_reg_status.get("script") or "skipped"

        try:
            if not res_done and (cand.get("category") in ("verified_research", "research") or cand.get("sources")):
                trace_urls: list[str] = []
                for m in trace_msgs:
                    for p in m.get("parts") or []:
                        if p.get("type") != "tool":
                            continue
                        st = p.get("state") or {}
                        inp = st.get("input") or {}
                        for k_u in ("url", "filePath"):
                            v_u = str(inp.get(k_u) or "").strip()
                            if not v_u:
                                continue
                            if (v_u.startswith("http://") or v_u.startswith("https://")) or (
                                k_u == "filePath"
                                and not v_u.endswith(("EXPERIENCE.md", "INDEX.md"))
                                and "/research/res_" not in v_u
                            ):
                                if v_u not in trace_urls:
                                    trace_urls.append(v_u)
                sources = [
                    str(s).strip()
                    for s in (cand.get("sources") or trace_urls)
                    if str(s).strip() and not str(s).strip().startswith("session:")
                ]
                raw_rc = [str(x).strip() for x in (cand.get("research_claims") or []) if isinstance(x, str) and str(x).strip()]
                claims = raw_rc if raw_rc else ([str(cand.get("generalized_lesson") or "").strip()] if str(cand.get("generalized_lesson") or "").strip() else [])
                cites = [c for c in (cand.get("evidence_citations") or []) if isinstance(c, dict)]
                ver_r = self.model_verify_research_claims(
                    sources=sources,
                    claims=claims,
                    trace_messages=trace_msgs,
                    evidence_citations=cites,
                )
                register_research_note(
                    self.data_dir,
                    topic=str(cand.get("session_title") or cand.get("candidate_id") or "research"),
                    cue=str(cand.get("cue") or ""),
                    sources=sources,
                    verified_claims=claims,
                    applicability_conditions=list(cand.get("applicability_conditions") or []),
                    uncertainty=list(set(list(cand.get("ephemeral_observations") or []) + ver_r.get("uncertainty", []) + ver_r.get("contradictions", []))),
                    version=f"{cand.get('version', 1)}.0.0",
                    claim_bindings=ver_r.get("claim_bindings") or [],
                    verified_by_model=bool(cand.get("knowledge_verified") and ver_r.get("research_verified")),
                    trace_binding={
                        "session_id": cand.get("session_id"),
                        "candidate_id": cand.get("candidate_id"),
                        "verified_source_revision": cand.get("verified_source_revision"),
                    },
                    provenance_scope=str(cand.get("provenance_scope") or "operational"),
                    evaluation_scope=cand.get("evaluation_scope"),
                )
                res_status = "ok"
        except Exception as exc:
            res_status = "pending"
            errors.append(f"research_sync:{type(exc).__name__}:{exc}")

        try:
            if not scr_done and trace_msgs:
                exec_snap_dir = Path(os.environ.get("AIOPS_EXEC_SNAPSHOT_DIR", str(self.root / "exec_snapshots")))
                written_paths: dict[str, dict[str, Any]] = {}
                for m in trace_msgs:
                    mid = str((m.get("info") or {}).get("id") or "")
                    for p in m.get("parts") or []:
                        if p.get("type") != "tool":
                            continue
                        tool_n = str(p.get("tool") or "")
                        st = p.get("state") or {}
                        if st.get("status") != "completed":
                            continue
                        inp = st.get("input") or {}
                        meta = st.get("metadata") or {}
                        pid = str(p.get("id") or st.get("callID") or "")
                        cid = str(st.get("callID") or p.get("callID") or "")
                        if tool_n in ("write", "edit"):
                            fp = str(inp.get("filePath") or "")
                            if fp.endswith(".py") and "/scratch/" in fp.replace("\\", "/"):
                                norm_fp = Path(fp).resolve().as_posix() if Path(fp).exists() else Path(fp).as_posix()
                                written_paths[norm_fp] = {"filePath": fp, "msg_id": mid, "part_id": pid}
                        elif tool_n in ("bash", "exec-rw", "exec-ro") and written_paths:
                            cmd = str(inp.get("command") or "")
                            out = str(st.get("output") or "")
                            stderr_txt = str(meta.get("stderr") or st.get("error") or "")
                            exit_code = meta.get("exit") if "exit" in meta else st.get("exitCode")
                            try:
                                tokens = shlex.split(cmd)
                            except Exception:
                                tokens = cmd.split()
                            has_compound = any(op in tokens for op in ("&&", "||", ";", "|"))
                            # Authoritative execution-time snapshot verification: must match session_id, call_id, command, exit_code, non-empty tool_output_sha256, and CAS blob
                            exec_snap = None
                            snap_file = exec_snap_dir / f"{cand.get('session_id')}_{cid}.json"
                            if snap_file.is_file():
                                candidate_snap = json.loads(snap_file.read_text(encoding="utf-8"))
                                snap_out_sha = str(candidate_snap.get("tool_output_sha256") or "") if isinstance(candidate_snap, dict) else ""
                                if (
                                    isinstance(candidate_snap, dict)
                                    and candidate_snap.get("session_id") == cand.get("session_id")
                                    and candidate_snap.get("call_id") == cid
                                    and candidate_snap.get("command") == cmd
                                    and candidate_snap.get("exit_code") == exit_code
                                    and len(snap_out_sha) == 64
                                    and snap_out_sha == _sha256_text(out)
                                ):
                                    exec_snap = candidate_snap
                            snap_arts: dict[str, dict[str, Any]] = {}
                            for art in (exec_snap or {}).get("artifacts") or []:
                                if isinstance(art, dict) and art.get("filePath"):
                                    a_fp = str(art["filePath"])
                                    a_norm = Path(a_fp).resolve().as_posix() if Path(a_fp).exists() else Path(a_fp).as_posix()
                                    snap_arts[a_norm] = art
                            for norm_fp, sinfo in list(written_paths.items()):
                                sfp = sinfo["filePath"]
                                sp_obj = Path(sfp)
                                if not sp_obj.is_file():
                                    continue
                                sname = sp_obj.name
                                invoked = (not has_compound) and any(
                                    tok == sfp or tok == norm_fp or tok.endswith(f"/scratch/{sname}") or tok == sname
                                    for tok in tokens
                                )
                                if not invoked:
                                    continue
                                art_rec = snap_arts.get(norm_fp) or {}
                                exec_sha = art_rec.get("executed_artifact_sha256") if isinstance(art_rec.get("executed_artifact_sha256"), str) else None
                                cas_bp = art_rec.get("cas_blob_path")
                                if not exec_sha or not isinstance(cas_bp, str) or not Path(cas_bp).is_file():
                                    exec_sha = None
                                elif _sha256_bytes(Path(cas_bp).read_bytes()) != exec_sha:
                                    exec_sha = None
                                disk_sha = _sha256_bytes(sp_obj.read_bytes())
                                exec_ok = isinstance(exit_code, int) and not isinstance(exit_code, bool) and exit_code == 0
                                test_res: dict[str, Any] = {"model_verified": False, "assertions_passed": False, "failed_count": 0, "error_count": 0}
                                if exec_ok and exec_sha and exec_sha == disk_sha and mid and pid and cid:
                                    test_res = self.model_verify_script_execution(
                                        script_path=sp_obj,
                                        script_content=sp_obj.read_text(encoding="utf-8", errors="replace"),
                                        command=cmd,
                                        exit_code=exit_code,
                                        raw_stdout=out,
                                        raw_stderr=stderr_txt,
                                        session_goal=str(cand.get("session_title") or cand.get("cue") or sname),
                                    )
                                register_validated_script(
                                    self.data_dir,
                                    sp_obj,
                                    cue=str(cand.get("cue") or sname),
                                    source_session_id=str(cand.get("session_id") or ""),
                                    test_command=cmd,
                                    test_passed=bool(exec_ok and test_res.get("model_verified") and test_res.get("assertions_passed")),
                                    test_output_sha256=_sha256_text(out + "\n" + stderr_txt),
                                    exit_code=exit_code if isinstance(exit_code, int) and not isinstance(exit_code, bool) else None,
                                    executed_artifact_sha256=exec_sha,
                                    raw_stdout=out,
                                    raw_stderr=stderr_txt,
                                    test_results=test_res,
                                    trace_binding={
                                        "session_id": cand.get("session_id"),
                                        "candidate_id": cand.get("candidate_id"),
                                        "msg_id": mid,
                                        "part_id": pid,
                                        "call_id": cid,
                                        "exec_snapshot_path": str(snap_file) if exec_snap else None,
                                        "cas_blob_path": cas_bp,
                                        "lossless_trace_sha256": prov.get("raw_trace_sha256"),
                                    },
                                    provenance_scope=str(cand.get("provenance_scope") or "operational"),
                                    evaluation_scope=cand.get("evaluation_scope"),
                                )
                if scr_status != "pending":
                    scr_status = "ok"
        except Exception as exc:
            scr_status = "pending"
            errors.append(f"script_sync:{type(exc).__name__}:{exc}")
        reg_err_local = "; ".join(errors) if errors else None
        self.last_registry_sync_error = reg_err_local
        reg_sync_state = {"research": res_status, "script": scr_status, "error": reg_err_local}
        cand["registry_sync_status"] = reg_sync_state
        with self._lock:
            st_reg = self._load()
            cid_k = str(cand.get("candidate_id") or "")
            if cid_k in st_reg.get("candidates", {}):
                st_reg["candidates"][cid_k]["registry_sync_status"] = reg_sync_state
            sid_k = str(cand.get("session_id") or "")
            if sid_k in st_reg.get("reflected_sessions", {}) and reg_err_local:
                st_reg["reflected_sessions"][sid_k]["registry_sync_pending"] = True
                st_reg["reflected_sessions"][sid_k]["registry_sync_error"] = reg_err_local
            self._save(st_reg)
        return reg_err_local

    def audit_historical_recoverability(self) -> dict[str, Any]:
        """F01 read-only audit: inspect existing candidates for legacy truncation and trace recoverability without overwriting."""
        with self._lock:
            state = self._load()
        cands = state.get("candidates") or {}
        findings: list[dict[str, Any]] = []
        for cid, c in cands.items():
            if not isinstance(c, dict):
                continue
            title = str(c.get("session_title") or "")
            cue = str(c.get("cue") or "")
            prov = c.get("provenance") or {}
            trace_p = Path(str(prov.get("lossless_trace_path") or "")) if prov.get("lossless_trace_path") else None
            has_trace = bool(trace_p and trace_p.is_file())
            invs = prov.get("invocations") or []
            has_raw_inv = any(isinstance(iv, dict) and bool(iv.get("raw_output")) for iv in invs)
            findings.append(
                {
                    "candidate_id": cid,
                    "title_len": len(title),
                    "cue_len": len(cue),
                    "possible_legacy_title_cap": len(title) == 200,
                    "possible_legacy_cue_cap": len(cue) == 240,
                    "lossless_trace_available": has_trace,
                    "raw_invocation_preserved": has_raw_inv,
                    "recoverable": has_trace,
                }
            )
        return {
            "total_candidates": len(findings),
            "possible_legacy_truncated": sum(1 for f in findings if f["possible_legacy_title_cap"] or f["possible_legacy_cue_cap"]),
            "recoverable_count": sum(1 for f in findings if f["recoverable"]),
            "items": findings,
        }

    def reconcile_admission_library(self, *, repair_index: bool = False) -> dict[str, Any]:
        """Reconcile ADMITTED candidates against harnesses/<id>/EXPERIENCE.md and INDEX.md; optional non-destructive index repair."""
        with self._lock:
            state = self._load()
            cands = state.get("candidates") or {}
            idx_path = self.library_root / "INDEX.md"
            idx_txt = idx_path.read_text(encoding="utf-8", errors="replace") if idx_path.is_file() else ""
            missing_artifacts: list[str] = []
            missing_from_index: list[str] = []
            hash_mismatches: list[str] = []
            repaired_index: list[str] = []
            for cid, c in cands.items():
                if not isinstance(c, dict):
                    continue
                if c.get("admission_status") != "ADMITTED" or c.get("stale_flag"):
                    continue
                exp_p = self.library_root / "harnesses" / cid / "EXPERIENCE.md"
                if not exp_p.is_file():
                    missing_artifacts.append(cid)
                    continue
                disk_sha = _sha256_bytes(exp_p.read_bytes())
                exp_sha = c.get("admitted_sha256") or c.get("verified_artifact_sha256")
                if exp_sha and disk_sha != exp_sha:
                    hash_mismatches.append(cid)
                    continue
                header = f"## `harnesses/{cid}/`"
                if header not in idx_txt:
                    if repair_index:
                        cat = str(c.get("category") or "operational_experience")
                        cue = str(c.get("cue") or c.get("session_title") or cid).strip()
                        entry = (
                            f"\n{header}\n"
                            f"- harness: `harnesses/{cid}/EXPERIENCE.md` — {cat} v1\n"
                            f"- why:     `harnesses/{cid}/EXPERIENCE.md`\n"
                            f"- cue:     {cue}\n"
                        )
                        idx_txt = idx_txt.rstrip() + "\n" + entry
                        repaired_index.append(cid)
                    else:
                        missing_from_index.append(cid)
            if repair_index and repaired_index:
                tmp = idx_path.with_name(f".INDEX.tmp.{os.getpid()}")
                tmp.write_text(idx_txt, encoding="utf-8")
                tmp.replace(idx_path)
            return {
                "ok": not missing_artifacts and not hash_mismatches and (not missing_from_index or bool(repaired_index)),
                "missing_artifacts": missing_artifacts,
                "missing_from_index": missing_from_index,
                "hash_mismatches": hash_mismatches,
                "repaired_index": repaired_index,
            }

    def needs_assessment(self, session_id: str, messages: list[dict[str, Any]]) -> bool:
        """Read-only prescan check: return True if any EXPERIENCE.md read lacks a valid cached assessment."""
        if self.recovery_required:
            return False
        complete, _ = is_session_complete(messages)
        if not complete:
            return False
        raw_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
        snap_dir = Path(os.environ.get("AIOPS_READ_SNAPSHOT_DIR", str(self.root / "read_snapshots")))
        cas_dir = Path(os.environ.get("AIOPS_CAS_DIR", str(self.root / "cas_blobs")))
        with self._lock:
            stored = dict((self._load().get("application_assessments") or {}))
        for m_idx, m in enumerate(messages):
            info = m.get("info") or {}
            mid = str(info.get("id") or f"unindexed_msg_{m_idx}")
            for p_idx, p in enumerate(m.get("parts") or []):
                if p.get("type") != "tool" or p.get("tool") != "read":
                    continue
                st = p.get("state") or {}
                if st.get("status") != "completed":
                    continue
                out_txt = str(st.get("output") or "")
                inp = st.get("input") or {}
                fp = str(inp.get("filePath") or "")
                if "EXPERIENCE.md" not in fp or not out_txt.strip():
                    continue
                part_ident = str(p.get("id") or st.get("callID") or f"part_{p_idx}")
                assess_key = f"{session_id}:{mid}:{part_ident}:{_sha256_text(fp)[:8]}"
                partial_read = bool(inp.get("offset") is not None or inp.get("limit") is not None or (st.get("metadata") or {}).get("truncated"))
                call_id = str(st.get("callID") or p.get("callID") or "")
                snapshot = load_read_snapshot(snap_dir, session_id, call_id)
                prov_cmp = compare_artifact_read_to_disk(
                    out_txt,
                    Path(fp),
                    partial_read=partial_read,
                    snapshot=snapshot,
                    session_id=session_id,
                    call_id=call_id or None,
                    msg_id=mid,
                    part_id=part_ident,
                    cas_dir=cas_dir,
                )
                existing = stored.get(assess_key)
                if not _is_assessment_fresh(existing, raw_sha, prov_cmp):
                    return True
        return False

    def assess_session_retrievals(
        self,
        session_id: str,
        messages: list[dict[str, Any]],
        *,
        session_title: str = "",
        should_yield: Callable[[], bool] | None = None,
    ) -> list[dict[str, Any]]:
        """C01 & C06: Persistent assessment keyed by (session, msg, part/call, artifact) with CRLF-safe provenance."""
        if self.recovery_required:
            return []
        complete, _ = is_session_complete(messages)
        if not complete:
            return []
        raw_sha = _sha256_text(json.dumps(messages, sort_keys=True, ensure_ascii=False))
        sess_lock = self._get_session_lock(session_id)
        results: list[dict[str, Any]] = []

        with sess_lock:
            for m_idx, m in enumerate(messages):
                info = m.get("info") or {}
                mid = str(info.get("id") or f"unindexed_msg_{m_idx}")
                for p_idx, p in enumerate(m.get("parts") or []):
                    if p.get("type") != "tool" or p.get("tool") != "read":
                        continue
                    st = p.get("state") or {}
                    if st.get("status") != "completed":
                        continue
                    out_txt = str(st.get("output") or "")
                    inp = st.get("input") or {}
                    fp = str(inp.get("filePath") or "")
                    if "EXPERIENCE.md" not in fp or not out_txt.strip():
                        continue
                    part_ident = str(p.get("id") or st.get("callID") or f"part_{p_idx}")
                    assess_key = f"{session_id}:{mid}:{part_ident}:{_sha256_text(fp)[:8]}"
                    partial_read = bool(inp.get("offset") is not None or inp.get("limit") is not None or (st.get("metadata") or {}).get("truncated"))
                    snap_dir = Path(os.environ.get("AIOPS_READ_SNAPSHOT_DIR", str(self.root / "read_snapshots")))
                    cas_dir = Path(os.environ.get("AIOPS_CAS_DIR", str(self.root / "cas_blobs")))
                    call_id = str(st.get("callID") or p.get("callID") or "")
                    snapshot = load_read_snapshot(snap_dir, session_id, call_id)
                    prov_cmp = compare_artifact_read_to_disk(
                        out_txt,
                        Path(fp),
                        partial_read=partial_read,
                        snapshot=snapshot,
                        session_id=session_id,
                        call_id=call_id or None,
                        msg_id=mid,
                        part_id=part_ident,
                        cas_dir=cas_dir,
                    )
                    with self._lock:
                        state = self._load()
                        existing = (state.get("application_assessments") or {}).get(assess_key)
                        if _is_assessment_fresh(existing, raw_sha, prov_cmp):
                            results.append(existing)
                            continue

                    assess_ckpt = self.checkpoint_dir / f"{session_id}_{raw_sha[:12]}_{_sha256_text(assess_key)[:8]}.assess.json"
                    app_res = assess_knowledge_application(
                        session_id,
                        messages,
                        retrieved_path=fp,
                        retrieved_content=out_txt,
                        read_msg_index=m_idx,
                        read_part_index=p_idx,
                        partial_read=partial_read,
                        file_changed_since_read=prov_cmp["file_changed_since_read"],
                        max_chunk_chars=self.max_chunk_chars,
                        model_caller=self.model_caller,
                        should_yield=should_yield,
                        checkpoint_path=assess_ckpt,
                    )
                    if assess_ckpt.is_file():
                        assess_ckpt.unlink(missing_ok=True)
                    record = {
                        "assessment_key": assess_key,
                        "session_id": session_id,
                        "msg_id": mid,
                        "part_id": part_ident,
                        "part_index": p_idx,
                        "call_id": st.get("callID"),
                        "session_title": session_title,
                        "filePath": fp,
                        "raw_trace_sha256": raw_sha,
                        "assessed_at": _now_iso(),
                        **prov_cmp,
                        **app_res,
                    }
                    with self._lock:
                        state = self._load()
                        state["application_assessments"][assess_key] = record
                        state["assessment_history"].append(record)
                        self._save(state)
                    results.append(record)
        return results

    def get_stored_assessments(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return dict((self._load().get("application_assessments") or {}))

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
            op_stored = 0
            op_usable = 0
            ev_archived = 0
            unk_stored = 0
            for c in cands:
                ps = str(c.get("provenance_scope") or "").strip().lower() or "unknown"
                if ps in ("operational", "operational_verified"):
                    op_stored += 1
                    if str(c.get("admission_status") or "").upper() == "ADMITTED" and not c.get("stale_flag"):
                        op_usable += 1
                elif ps in ("evaluation", "evaluation/test", "test"):
                    ev_archived += 1
                else:
                    unk_stored += 1
            teacher_dir = self.data_dir / "knowledge_teacher" / "candidate_experiences"
            teacher_cnt = len(list(teacher_dir.rglob("EXP-*.md"))) if teacher_dir.is_dir() else 0
            from .knowledge_sync import _collect_verified_experience_catalog
            op_usable_entries, op_skipped = _collect_verified_experience_catalog(
                self.data_dir, auto_learning_store=self, scope="operational"
            )
            op_usable = len(op_usable_entries)
            excluded_by_prov = [s for s in op_skipped if str(s).startswith(("non_operational_scope:", "unlinked_index_entry:"))]
            return {
                "auto_reflection_enabled": auto_reflection_enabled,
                "model_driven": True,
                "lossless_chunked_trace": True,
                "auto_promote": bool(self.auto_admit),
                "auto_admit_enabled": bool(self.auto_admit or any(self.auto_admit_policy.values())),
                "auto_admit_policy": dict(self.auto_admit_policy),
                "requires_owner_admission": not bool(self.auto_admit_policy.get("operational", False)),
                "live_reflect_501_preserved": True,
                "teacher_mcp_enabled": False,
                "total_candidates": len(cands),
                "stale_candidates": sum(1 for c in cands if c.get("stale_flag")),
                "counts_by_lifecycle_state": counts,
                "provenance_counts": {
                    "total_stored_candidates": len(cands),
                    "operational_stored": op_stored,
                    "operational_usable": op_usable,
                    "evaluation_archived": ev_archived,
                    "unknown_provenance": unk_stored,
                    "teacher_experiences": teacher_cnt,
                    "excluded_by_provenance": len(excluded_by_prov),
                },
                "reflected_sessions_count": len(state.get("reflected_sessions") or {}),
                "application_assessments_count": len(state.get("application_assessments") or {}),
                "recovery_required": self.recovery_required,
                "recovery_error": self.recovery_error,
                "last_agents_refresh_error": self.last_agents_refresh_error,
                "last_agents_refresh_status": self.last_agents_refresh_status,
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


def _is_assessment_fresh(stored: Any, raw_sha: str, prov_cmp: dict[str, Any]) -> bool:
    """Unified freshness predicate for both assessment cache reuse and GET retrieval-evidence."""
    return (
        isinstance(stored, dict)
        and stored.get("raw_trace_sha256") == raw_sha
        and stored.get("artifact_content_sha256") == prov_cmp.get("artifact_content_sha256")
        and stored.get("current_disk_sha256") == prov_cmp.get("current_disk_sha256")
        and stored.get("cas_integrity_verified") == prov_cmp.get("cas_integrity_verified")
        and stored.get("revision_status") == prov_cmp.get("revision_status")
        and stored.get("file_changed_since_read") == prov_cmp.get("file_changed_since_read")
    )


def collect_opencode_retrieval_evidence(
    oc_url: str,
    workspace_dir: str,
    *,
    store: AutoLearningStore | None = None,
    limit_sessions: int = 100,
) -> list[dict[str, Any]]:
    """V6-01 & V6-05: Factual retrieval telemetry joined with stored persistent assessments (no inference on GET)."""
    qdir = urllib.parse.quote(workspace_dir, safe="")
    try:
        with urllib.request.urlopen(f"{oc_url.rstrip('/')}/session?directory={qdir}", timeout=3) as r:
            sessions = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return []
    if not isinstance(sessions, list):
        return []
    stored_assessments = store.get_stored_assessments() if store is not None else {}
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
        raw_sha = _sha256_text(json.dumps(msgs or [], sort_keys=True, ensure_ascii=False))
        for m_idx, m in enumerate(msgs or []):
            info = m.get("info") or {}
            mid = str(info.get("id") or f"unindexed_msg_{m_idx}")
            for p_idx, p in enumerate(m.get("parts") or []):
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
                    snap_dir = Path(os.environ.get("AIOPS_READ_SNAPSHOT_DIR", str(store.root / "read_snapshots" if store else "/data/aiops-qwen4/auto_learning/read_snapshots")))
                    cas_dir = Path(os.environ.get("AIOPS_CAS_DIR", str(store.root / "cas_blobs" if store else "/data/aiops-qwen4/auto_learning/cas_blobs")))
                    call_id = str(st.get("callID") or p.get("callID") or "")
                    part_ident = str(p.get("id") or st.get("callID") or f"part_{p_idx}")
                    snapshot = load_read_snapshot(snap_dir, sid, call_id)
                    prov_cmp = compare_artifact_read_to_disk(
                        out_txt,
                        Path(fp),
                        partial_read=partial_read,
                        snapshot=snapshot,
                        session_id=sid,
                        call_id=call_id or None,
                        msg_id=mid,
                        part_id=part_ident,
                        cas_dir=cas_dir,
                    )
                    assess_key = f"{sid}:{mid}:{part_ident}:{_sha256_text(fp)[:8]}"

                    stored = stored_assessments.get(assess_key)
                    if isinstance(stored, dict) and _is_assessment_fresh(stored, raw_sha, prov_cmp):
                        app_info = {
                            "application_status": stored.get("application_status", "UNKNOWN"),
                            "demonstrated_benefit": stored.get("demonstrated_benefit"),
                            "assessment_reason": stored.get("assessment_reason"),
                            "cited_evidence": stored.get("cited_evidence", []),
                            "assessment_invocation": stored.get("assessment_invocation"),
                        }
                    elif isinstance(stored, dict):
                        app_info = {
                            "application_status": "UNKNOWN",
                            "demonstrated_benefit": None,
                            "assessment_reason": "Stale cached verdict: trace, CAS, or disk revision changed; awaiting re-assessment.",
                            "historical_assessment": {
                                "application_status": stored.get("application_status"),
                                "demonstrated_benefit": stored.get("demonstrated_benefit"),
                                "assessed_at": stored.get("assessed_at"),
                                "revision_status": stored.get("revision_status"),
                            },
                        }
                    else:
                        app_info = {
                            "application_status": "UNKNOWN",
                            "demonstrated_benefit": None,
                            "assessment_reason": "Awaiting background/explicit Model assessment for current session revision.",
                        }

                    evidence.append(
                        {
                            "session_id": sid,
                            "msg_id": mid,
                            "part_id": part_ident,
                            "assessment_key": assess_key,
                            "session_title": s.get("title"),
                            "filePath": fp,
                            "discovery_status": "DISCOVERED" if is_index else "RETRIEVED",
                            "retrieval_status": "PARTIAL_READ" if partial_read else "RETRIEVED",
                            "analysis_status": "ANALYZED" if (app_info.get("application_status") in ("APPLIED", "NOT_APPLIED")) else ("UNKNOWN" if app_info.get("application_status") == "UNKNOWN" else "INCOMPLETE"),
                            "evidence_references": app_info.get("cited_evidence", []),
                            "contract_version": "v2.1",
                            **prov_cmp,
                            "output_bytes": len(out_txt.encode("utf-8")),
                            **app_info,
                        }
                    )
    return evidence
