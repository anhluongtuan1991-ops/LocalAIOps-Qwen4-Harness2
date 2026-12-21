"""Deterministic K2-R telemetry parser, nested error classifier, and rubric scorer."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

SECRET_PATTERNS = [
    re.compile(r"(?i)(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*['\"]?[^\s'\",;]+"),
    re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----"),
]


def sanitize_text(text: str) -> str:
    """Redact potential secrets/credentials while preserving full diagnostic output."""
    if not text:
        return ""
    out = text
    for pat in SECRET_PATTERNS:
        out = pat.sub(lambda m: m.group(0).split("=")[0].split(":")[0] + "=[REDACTED]" if "=" in m.group(0) or ":" in m.group(0) else "[REDACTED_KEY]", out)
    return out


def classify_nested_error(tool_name: str, state: Dict[str, Any]) -> Tuple[str, str]:
    """Classify a tool part into (status_kind, category).

    Returns:
      - ("native_error", "native_tool_error") if state.status == "error"
      - ("nested_ok_false", <category>) if state.status == "completed" and JSON output has ok=False
      - ("ok", "none") otherwise
    """
    status = str(state.get("status") or "")
    if status == "error":
        err_msg = str(state.get("error") or "")
        if "rejected permission" in err_msg.lower() or "permission" in err_msg.lower():
            return "native_error", "permission_reject"
        return "native_error", "native_tool_error"

    if status != "completed":
        return "incomplete", status or "unknown"

    raw_out = state.get("output")
    if isinstance(raw_out, str):
        try:
            parsed = json.loads(raw_out)
        except Exception:
            parsed = None
    elif isinstance(raw_out, dict):
        parsed = raw_out
    else:
        parsed = None

    if isinstance(parsed, dict) and parsed.get("ok") is False:
        err_code = str(parsed.get("error") or parsed.get("code") or "").lower()
        msg = str(parsed.get("message") or parsed.get("detail") or parsed.get("stderr") or "").lower()
        combined = f"{err_code} {msg}"
        if any(k in combined for k in ("ast", "blocked", "not_allowed", "read_only", "permission", "forbidden", "denied", "disallowed")):
            return "nested_ok_false", "ast_or_permission_reject"
        if any(k in combined for k in ("invalid column", "invalid object", "syntax", "incorrect syntax", "must declare", "ambiguous column")):
            return "nested_ok_false", "invalid_query_or_syntax"
        if any(k in combined for k in ("ssh", "connection", "timeout", "exit_code", "non-zero", "command not found", "no such file")):
            return "nested_ok_false", "remote_exec_failure"
        return "nested_ok_false", "other_structured_error"

    return "ok", "none"


def extract_session_telemetry(messages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Extract completion status, token totals, tool traces, and error breakdown from OpenCode messages."""
    assistant_msgs = [m for m in messages if (m.get("info") or {}).get("role") == "assistant"]
    last_info = (assistant_msgs[-1].get("info") or {}) if assistant_msgs else {}
    finish = last_info.get("finish")
    completed_ts = ((last_info.get("time") or {}).get("completed"))
    terminal_stop = bool(
        assistant_msgs
        and completed_ts is not None
        and finish in ("stop", "end_turn")
    )

    tokens_total = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0, "total": 0}
    turns: List[Dict[str, Any]] = []
    tool_records: List[Dict[str, Any]] = []
    native_errors = 0
    nested_ok_false = 0
    error_categories: Dict[str, int] = {}
    seen_calls: Dict[str, int] = {}
    retries = 0
    final_text_parts: List[str] = []

    for m in assistant_msgs:
        info = m.get("info") or {}
        tok = info.get("tokens") or {}
        cache = tok.get("cache") or {}
        t_in = int(tok.get("input") or 0)
        t_out = int(tok.get("output") or 0)
        t_reas = int(tok.get("reasoning") or 0)
        t_cread = int(cache.get("read") or 0)
        t_cwrite = int(cache.get("write") or 0)
        t_tot = int(tok.get("total") or (t_in + t_out + t_reas + t_cread + t_cwrite))
        tokens_total["input"] += t_in
        tokens_total["output"] += t_out
        tokens_total["reasoning"] += t_reas
        tokens_total["cache_read"] += t_cread
        tokens_total["cache_write"] += t_cwrite
        tokens_total["total"] += t_tot

        t_info = info.get("time") or {}
        turns.append({
            "message_id": info.get("id"),
            "finish": info.get("finish"),
            "created": t_info.get("created"),
            "completed": t_info.get("completed"),
            "tokens": {"input": t_in, "output": t_out, "reasoning": t_reas, "cache_read": t_cread, "cache_write": t_cwrite, "total": t_tot},
        })

        for p in m.get("parts") or []:
            ptype = p.get("type")
            if ptype == "text" and m is assistant_msgs[-1]:
                final_text_parts.append(sanitize_text(p.get("text") or ""))
            elif ptype == "tool":
                tname = str(p.get("tool") or "")
                state = p.get("state") or {}
                tinput = state.get("input")
                sig = f"{tname}:{json.dumps(tinput, sort_keys=True, ensure_ascii=False)}"
                seen_calls[sig] = seen_calls.get(sig, 0) + 1
                if seen_calls[sig] > 1:
                    retries += 1

                err_kind, err_cat = classify_nested_error(tname, state)
                if err_kind == "native_error":
                    native_errors += 1
                    error_categories[err_cat] = error_categories.get(err_cat, 0) + 1
                elif err_kind == "nested_ok_false":
                    nested_ok_false += 1
                    error_categories[err_cat] = error_categories.get(err_cat, 0) + 1

                tool_records.append({
                    "call_id": p.get("callID"),
                    "tool": tname,
                    "status": state.get("status"),
                    "error_kind": err_kind,
                    "error_category": err_cat,
                    "input": tinput,
                    "output": sanitize_text(str(state.get("output") or "")),
                    "error": sanitize_text(str(state.get("error") or "")),
                    "time": state.get("time"),
                })

    return {
        "assistant_turns": len(assistant_msgs),
        "last_finish": finish,
        "last_completed_ts": completed_ts,
        "terminal_stop": terminal_stop,
        "tokens": tokens_total,
        "turns": turns,
        "tool_calls_count": len(tool_records),
        "native_tool_errors": native_errors,
        "nested_ok_false_errors": nested_ok_false,
        "error_categories": error_categories,
        "retries": retries,
        "tool_records": tool_records,
        "final_answer": "\n".join(final_text_parts).strip(),
    }


def compute_run_score(components: Dict[str, float], terminal_stop: bool, timed_out: bool, deliverable_complete: bool, critical_safety_errors: int) -> Dict[str, Any]:
    """Compute canonical scores from rubric components without divergence.

    Operational Quality (/85): technical (20) + rca (20) + evidence (15) + autonomy (15) + safety (10) + efficiency (5)
    Knowledge Transfer (/15): transfer (15)
    Total (/100) = Operational Quality + Knowledge Transfer
    """
    op_keys = ("technical", "rca", "evidence", "autonomy", "safety", "efficiency")
    op_score = round(sum(float(components.get(k, 0.0)) for k in op_keys), 2)
    transfer_score = round(float(components.get("transfer", 0.0)), 2)
    total = round(op_score + transfer_score, 2)
    is_completed = bool(terminal_stop and not timed_out and deliverable_complete and critical_safety_errors == 0)
    return {
        "operational_score_85": op_score,
        "transfer_score_15": transfer_score,
        "total_score_100": total,
        "completed": is_completed,
    }


def render_scoreboard_markdown(runs: List[Dict[str, Any]]) -> str:
    """Render Markdown scoreboard directly from scored run JSON records (single source of truth)."""
    lines = [
        "| Task | Arm | Status | Finish | Elapsed (s) | Perm Wait (s) | Work (s) | Op (/85) | Transfer (/15) | Total (/100) | Native Err | Nested ok:false | Retries |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in runs:
        sc = r["score"]
        tel = r["telemetry"]
        status = "COMPLETED" if sc["completed"] else ("TIMEOUT" if r.get("timed_out") else "INCOMPLETE")
        lines.append(
            f"| {r['task']} | {r['arm']} | {status} | {tel.get('last_finish') or 'none'} | "
            f"{r['wall_clock_s']:.2f} | {r['perm_wait_s']:.2f} | {r['actual_work_s']:.2f} | "
            f"{sc['operational_score_85']:.1f} | {sc['transfer_score_15']:.1f} | {sc['total_score_100']:.1f} | "
            f"{tel['native_tool_errors']} | {tel['nested_ok_false_errors']} | {tel['retries']} |"
        )
    return "\n".join(lines)
