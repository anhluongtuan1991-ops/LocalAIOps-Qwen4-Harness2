"""Accurate, provenance-preserving parser for OpenCode JSONL trajectories and Strata engine logs."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_TRACEBACK_RE = re.compile(r"Traceback \(most recent call last\):")
_PY_EXC_RE = re.compile(
    r"^(?:[A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)|SyntaxError|IndentationError|ImportError|ModuleNotFoundError):",
    re.MULTILINE,
)
_SQL_ERR_RE = re.compile(
    r"(?:^|\n)\s*(?:"
    r"Msg \d+,\s*Level \d+,\s*State \d+|"
    r"ERROR:\s+(?:syntax error|relation\s+\"[^\"]+\"\s+does not exist|column\s+\"[^\"]+\"\s+does not exist|permission denied|database\s+\"[^\"]+\"\s+does not exist)|"
    r"(?:SqlException|pytds\.tds_base\.OperationalError|pg8000\.exceptions\.\w+Error)|"
    r"Login failed for user\s+'[^']+'|"
    r"Invalid object name\s+'[^']+'|"
    r"Invalid column name\s+'[^']+'"
    r")",
    re.IGNORECASE,
)
_DOMAIN_ERR_RE = re.compile(
    r"(?:^|\n)\s*(?:"
    r"Connection refused|No route to host|Temporary failure in name resolution|"
    r"Permission denied(?:\s*\(publickey|\s*:)|"
    r"HTTP/\d(?:\.\d)?\s+[45]\d\d\b"
    r")",
    re.IGNORECASE,
)
_ENGINE_PROMPT_RE = re.compile(
    r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)"
)
_EVICTIONS_RE = re.compile(r"\bevictions=(\d+)\b")


def _extract_json_payload(text: str) -> dict[str, Any] | None:
    s = text.strip()
    if not s.startswith("{"):
        return None
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _retry_target_key(tool_name: str, inp: dict[str, Any]) -> str:
    if tool_name == "bash":
        cmd = str(inp.get("command") or "").strip()
        if "runtime.inventory" in cmd and "exec " in cmd:
            parts = cmd.split()
            for idx, tok in enumerate(parts):
                if tok == "exec" and idx + 1 < len(parts):
                    return f"inventory_exec:{parts[idx + 1]}"
        first = cmd.splitlines()[0][:40] if cmd else ""
        return f"bash:{first}"
    if tool_name in ("read", "write", "edit"):
        return f"{tool_name}:{inp.get('filePath') or inp.get('path') or ''}"
    return f"{tool_name}:{json.dumps(inp, sort_keys=True)[:60]}"


def parse_trajectory_events(trajectory_path: Path) -> dict[str, Any]:
    """Parse OpenCode JSONL trajectory with callID deduplication, real error detection, and retry linking."""
    if not trajectory_path.is_file():
        return {
            "tool_calls": 0,
            "tool_status_completed": 0,
            "native_tool_errors": 0,
            "execution_errors": 0,
            "domain_errors": 0,
            "unknown_execution_status": 0,
            "failed_attempts": 0,
            "retries": 0,
            "recovered_failures": 0,
            "retries_unknown": 0,
            "steps": 0,
            "tokens": {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "reasoning": 0},
            "session_errors": [],
            "tool_records": [],
        }

    # Dedup tool_use events by (sessionID, callID) keeping the latest state & first/last line provenance
    dedup_order: list[tuple[str, str]] = []
    by_call: dict[tuple[str, str], dict[str, Any]] = {}
    steps = 0
    tokens = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0, "reasoning": 0}
    session_errors: list[dict[str, Any]] = []

    for line_no, raw in enumerate(trajectory_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        s = raw.strip()
        if not s.startswith("{"):
            continue
        try:
            ev = json.loads(s)
        except json.JSONDecodeError:
            continue
        et = ev.get("type")
        sid = str(ev.get("sessionID") or "")
        part = ev.get("part") or {}

        if et == "error":
            err = ev.get("error") or {}
            session_errors.append({
                "line_no": line_no,
                "name": str(err.get("name") or "Error"),
                "message": str((err.get("data") or {}).get("message") or err.get("message") or ""),
            })
            continue

        if et == "step_finish":
            steps += 1
            tk = part.get("tokens") or {}
            ca = tk.get("cache") or {}
            tokens["input"] += int(tk.get("input") or 0)
            tokens["output"] += int(tk.get("output") or 0)
            tokens["reasoning"] += int(tk.get("reasoning") or 0)
            tokens["cache_read"] += int(ca.get("read") or 0)
            tokens["cache_write"] += int(ca.get("write") or 0)
            continue

        if et != "tool_use":
            continue

        call_id = str(part.get("callID") or f"line_{line_no}")
        key = (sid, call_id)
        if key not in by_call:
            dedup_order.append(key)
        by_call[key] = {"line_no": line_no, "session_id": sid, "call_id": call_id, "part": part}

    tool_records: list[dict[str, Any]] = []
    tool_status_completed = 0
    native_tool_errors = 0
    execution_errors = 0
    domain_errors = 0
    unknown_execution_status = 0
    failed_attempts = 0
    retries = 0
    recovered_failures = 0
    retries_unknown = 0

    last_failed_by_target: dict[str, int] = {}

    for idx, key in enumerate(dedup_order):
        rec = by_call[key]
        part = rec["part"]
        tool_name = str(part.get("tool") or "")
        st = part.get("state") or {}
        status = str(st.get("status") or "unknown")
        inp = st.get("input") if isinstance(st.get("input"), dict) else {}
        out_raw = st.get("output")
        out_txt = out_raw if isinstance(out_raw, str) else json.dumps(out_raw, ensure_ascii=False) if out_raw is not None else ""
        meta = st.get("metadata") if isinstance(st.get("metadata"), dict) else {}
        tm = st.get("time") if isinstance(st.get("time"), dict) else {}
        dur_ms = int(tm.get("end", 0) - tm.get("start", 0)) if (tm.get("end") and tm.get("start")) else 0

        exit_code = meta.get("exit")
        if exit_code is None and "exit_code" in meta:
            exit_code = meta.get("exit_code")

        if status == "completed":
            tool_status_completed += 1

        is_native_err = status == "error" or bool(st.get("error"))
        if is_native_err:
            native_tool_errors += 1

        parsed_json = _extract_json_payload(out_txt)
        structured_ok = parsed_json.get("ok") if (parsed_json and "ok" in parsed_json) else None

        has_traceback = bool(_TRACEBACK_RE.search(out_txt) and _PY_EXC_RE.search(out_txt))
        has_sql_err = bool(_SQL_ERR_RE.search(out_txt))
        nonzero_exit = exit_code is not None and int(exit_code) != 0
        structured_fail = structured_ok is False

        is_exec_err = bool(nonzero_exit or structured_fail or has_traceback or has_sql_err)
        if is_exec_err:
            execution_errors += 1

        # Domain error only when not normal inventory metadata JSON (which has "systems"/"groups" keys)
        is_inventory_meta = bool(parsed_json and ("systems" in parsed_json or "groups" in parsed_json))
        has_domain_err = False if is_inventory_meta else bool(_DOMAIN_ERR_RE.search(out_txt))
        if has_domain_err and not is_exec_err:
            domain_errors += 1

        is_unknown_status = False
        if not is_native_err and not is_exec_err and status != "completed":
            is_unknown_status = True
        elif tool_name == "bash" and exit_code is None and structured_ok is None and not is_native_err and not is_exec_err:
            is_unknown_status = True
        if is_unknown_status:
            unknown_execution_status += 1

        failed = is_native_err or is_exec_err
        if failed:
            failed_attempts += 1

        reasons: list[str] = []
        if is_native_err:
            reasons.append("native_error")
        if nonzero_exit:
            reasons.append(f"nonzero_exit:{exit_code}")
        if structured_fail:
            reasons.append("structured_ok_false")
        if has_traceback:
            reasons.append("python_traceback")
        if has_sql_err:
            reasons.append("sql_error")
        if has_domain_err:
            reasons.append("domain_error")
        if is_unknown_status:
            reasons.append("unknown_status")

        target_key = _retry_target_key(tool_name, inp)
        linked_retry_of: int | None = None
        if target_key in last_failed_by_target:
            prev_idx = last_failed_by_target[target_key]
            retries += 1
            linked_retry_of = prev_idx
            if not failed and not is_unknown_status:
                recovered_failures += 1
                del last_failed_by_target[target_key]
            elif is_unknown_status:
                retries_unknown += 1
            else:
                last_failed_by_target[target_key] = idx
        elif failed:
            last_failed_by_target[target_key] = idx

        tool_records.append({
            "index": idx,
            "line_no": rec["line_no"],
            "session_id": sid,
            "call_id": call_id,
            "tool": tool_name,
            "status": status,
            "exit_code": exit_code,
            "structured_ok": structured_ok,
            "failed": failed,
            "reasons": reasons,
            "linked_retry_of": linked_retry_of,
            "dur_ms": dur_ms,
        })

    return {
        "tool_calls": len(dedup_order),
        "tool_status_completed": tool_status_completed,
        "native_tool_errors": native_tool_errors,
        "execution_errors": execution_errors,
        "domain_errors": domain_errors,
        "unknown_execution_status": unknown_execution_status,
        "failed_attempts": failed_attempts,
        "retries": retries,
        "recovered_failures": recovered_failures,
        "retries_unknown": retries_unknown,
        "steps": steps,
        "tokens": tokens,
        "session_errors": session_errors,
        "tool_records": tool_records,
    }


def parse_strata_engine_slice(
    txt: str,
    *,
    baseline_evictions: int | None = None,
    isolated: bool = True,
) -> dict[str, Any]:
    """Parse Strata engine log slice using cumulative counter delta (never line counting)."""
    reqs: list[dict[str, Any]] = []
    eviction_counters: list[int] = []
    engine_restarted = False

    for line in txt.splitlines():
        if "engine started:" in line:
            engine_restarted = True
        ev_m = _EVICTIONS_RE.search(line)
        if ev_m:
            eviction_counters.append(int(ev_m.group(1)))
        m = _ENGINE_PROMPT_RE.search(line)
        if m:
            reqs.append({
                "prompt_total": int(m.group(1)),
                "reused": int(m.group(2)),
                "prefill_read": int(m.group(3)),
                "prefill_ms": int(m.group(4)),
                "prefill_tps": float(m.group(5)),
                "generated": int(m.group(6)),
                "decode_ms": int(m.group(7)),
                "decode_tps": float(m.group(8)),
            })

    eviction_end = eviction_counters[-1] if eviction_counters else baseline_evictions
    eviction_reset = False
    if len(eviction_counters) >= 2:
        for prev, curr in zip(eviction_counters, eviction_counters[1:]):
            if curr < prev:
                eviction_reset = True
                break
    if baseline_evictions is not None and eviction_end is not None and eviction_end < baseline_evictions:
        eviction_reset = True

    if (
        isolated
        and not engine_restarted
        and not eviction_reset
        and baseline_evictions is not None
        and eviction_end is not None
    ):
        eviction_delta: int | str = eviction_end - baseline_evictions
    else:
        eviction_delta = "UNKNOWN"

    return {
        "llm_requests": len(reqs),
        "total_reused": sum(r["reused"] for r in reqs),
        "total_prefill_read": sum(r["prefill_read"] for r in reqs),
        "total_prefill_ms": sum(r["prefill_ms"] for r in reqs),
        "total_generated": sum(r["generated"] for r in reqs),
        "total_decode_ms": sum(r["decode_ms"] for r in reqs),
        "eviction_baseline": baseline_evictions,
        "eviction_counters_observed": eviction_counters,
        "eviction_cumulative_min": min(eviction_counters) if eviction_counters else None,
        "eviction_cumulative_max": max(eviction_counters) if eviction_counters else None,
        "eviction_end": eviction_end,
        "eviction_delta": eviction_delta,
        "eviction_reset_or_restart": engine_restarted or eviction_reset,
        "requests": reqs,
    }
