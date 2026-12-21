"""Parallel=1/2/3 direct Strata & OpenCode native concurrency + cancellation isolation runner."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_eval.hw_runner import parse_engine_slice, read_eviction_counter, read_free_mib, read_vmstat
from knowledge.k2hw_followup.direct_256k import check_safety_thresholds
from knowledge.k2r_eval.runner import OpenCodeClient, is_safe_lab_permission
from knowledge.k2r_eval.scorer import extract_session_telemetry, sanitize_text


def is_safe_k2hw_permission(perm_req: Dict[str, Any]) -> Tuple[bool, str]:
    """Allow safe read-only Lab commands (including awk/sql comparison operators) and in-workspace reads."""
    perm_type = str(perm_req.get("permission") or "")
    patterns = perm_req.get("patterns") or []
    meta = perm_req.get("metadata") or {}
    cmd = str(meta.get("command") or (patterns[0] if patterns else "") or "").strip()

    if perm_type in ("read", "glob", "grep", "list", "skill"):
        return True, f"allow_readonly_{perm_type}"
    if perm_type == "bash":
        lower = cmd.lower()
        # Reject mutating/destructive commands or shell output redirection outside /dev/null
        if any(bad in lower for bad in ("rm ", "mkfs", "dd ", "chmod ", "chown ", "systemctl", "docker ", "kill ", "exec-rw")):
            return False, "reject_mutating_bash"
        if " > " in cmd or cmd.startswith(">"):
            # Allow only if '>' is inside quotes (awk/python/sql comparison) or '2>/dev/null'
            if "awk " not in lower and "python3 " not in lower and "select " not in lower:
                return False, "reject_shell_redirect"
        return is_safe_lab_permission(perm_req)
    return False, f"reject_{perm_type}"


def run_direct_parallel(parallel_n: int, engine_log_path: Path) -> Dict[str, Any]:
    """Run 3 concurrent direct Strata /v1/chat/completions requests with distinct markers."""
    prompts = [
        ("REQ1", f"P{parallel_n}_ALPHA_91", "Trả lời đúng 1 dòng chứa mã P{n}_ALPHA_91 và kết quả phép tính 17 * 23 = ?".replace("{n}", str(parallel_n))),
        ("REQ2", f"P{parallel_n}_BRAVO_82", "Trả lời đúng 1 dòng chứa mã P{n}_BRAVO_82 và kết quả phép tính 19 * 29 = ?".replace("{n}", str(parallel_n))),
        ("REQ3", f"P{parallel_n}_CHARLIE_73", "Trả lời đúng 1 dòng chứa mã P{n}_CHARLIE_73 và kết quả phép tính 23 * 31 = ?".replace("{n}", str(parallel_n))),
    ]
    ev_before = read_eviction_counter(engine_log_path)
    vm_before = read_vmstat()
    ram_before = read_free_mib()
    t_suite0 = time.time()

    def call_one(item: Tuple[str, str, str]) -> Dict[str, Any]:
        rid, marker, text = item
        t0 = time.time()
        req = urllib.request.Request(
            "http://127.0.0.1:8080/v1/chat/completions",
            data=json.dumps({
                "model": "qwen4-35b-a3b-compact",
                "messages": [{"role": "user", "content": text}],
                "max_tokens": 256,
            }).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as r:
            body = json.loads(r.read().decode("utf-8"))
        t1 = time.time()
        ans = str(((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        other_markers = [m for _, m, _ in prompts if m != marker]
        return {
            "req_id": rid,
            "marker": marker,
            "t_start": round(t0 - t_suite0, 3),
            "t_end": round(t1 - t_suite0, 3),
            "elapsed_s": round(t1 - t0, 3),
            "marker_present": marker in ans,
            "cross_leak": any(om in ans for om in other_markers),
            "usage": body.get("usage") or {},
            "answer": ans,
        }

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(call_one, prompts))

    suite_wall_s = round(time.time() - t_suite0, 3)
    ev_after = read_eviction_counter(engine_log_path)
    vm_after = read_vmstat()
    ram_after = read_free_mib()
    engine_slice = parse_engine_slice(engine_log_path, ev_before["line_count"])

    # Compute pairwise temporal overlap between requests
    overlaps = 0
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            if max(results[i]["t_start"], results[j]["t_start"]) < min(results[i]["t_end"], results[j]["t_end"]):
                overlaps += 1

    total_out_toks = sum(int((r["usage"] or {}).get("completion_tokens") or 0) for r in results)
    return {
        "parallel_asked": parallel_n,
        "suite_wall_s": suite_wall_s,
        "pairwise_overlaps": overlaps,
        "all_markers_clean": all(r["marker_present"] and not r["cross_leak"] for r in results),
        "aggregate_decode_tok_s": round(total_out_toks / suite_wall_s, 2) if suite_wall_s > 0 else 0.0,
        "tasks_per_min": round(len(results) / (suite_wall_s / 60.0), 2) if suite_wall_s > 0 else 0.0,
        "evictions_delta": (ev_after["evictions"] - ev_before["evictions"]) if (ev_before["evictions"] is not None and ev_after["evictions"] is not None) else None,
        "ram_before_mib": ram_before,
        "ram_after_mib": ram_after,
        "vmstat_delta": {k: vm_after.get(k, 0) - vm_before.get(k, 0) for k in ("pswpin", "pswpout", "pgmajfault")},
        "engine_slice": engine_slice,
        "requests": results,
    }


def run_concurrent_opencode_with_cancel(
    workspace_dir: str,
    prompts: List[Tuple[str, str]],
    cancel_index: Optional[int] = None,
    cancel_after_s: float = 4.0,
    wall_budget_s: int = 600,
    poll_interval_s: float = 1.5,
    opencode_url: str = "http://127.0.0.1:4096",
) -> Dict[str, Any]:
    """Launch N OpenCode sessions concurrently via prompt_async; optionally abort one to test isolation."""
    client = OpenCodeClient(opencode_url, workspace_dir)
    sessions: List[Dict[str, Any]] = []
    t0 = time.time()

    for label, prompt in prompts:
        st, ses = client.request("POST", "/session", {"title": f"K2HWR {label}"})
        if st not in (200, 201) or not isinstance(ses, dict) or not ses.get("id"):
            raise RuntimeError(f"Create session failed: {st} {ses}")
        sid = ses["id"]
        st_a, body_a = client.request("POST", f"/session/{sid}/prompt_async", {"parts": [{"type": "text", "text": prompt}]}, timeout=30)
        if st_a not in (200, 202, 204):
            raise RuntimeError(f"prompt_async failed for {sid}: {st_a} {body_a}")
        sessions.append({"label": label, "session_id": sid, "t_submit": round(time.time() - t0, 3), "cancelled": False, "done": False})

    handled_perms = set()
    cancel_sent = False
    timed_out = False

    while True:
        elapsed = time.time() - t0
        if elapsed >= wall_budget_s:
            timed_out = True
            for s in sessions:
                if not s["done"]:
                    client.request("POST", f"/session/{s['session_id']}/abort", {})
            break

        if cancel_index is not None and not cancel_sent and elapsed >= cancel_after_s:
            target_sid = sessions[cancel_index]["session_id"]
            client.request("POST", f"/session/{target_sid}/abort", {})
            sessions[cancel_index]["cancelled"] = True
            sessions[cancel_index]["done"] = True
            sessions[cancel_index]["t_done"] = round(time.time() - t0, 3)
            cancel_sent = True

        # Handle pending permissions for our sessions only
        p_st, pending = client.request("GET", "/permission", timeout=15)
        our_sids = {s["session_id"] for s in sessions}
        if p_st == 200 and isinstance(pending, list):
            for req in pending:
                if req.get("sessionID") not in our_sids:
                    continue
                rid = req.get("id")
                if not rid or rid in handled_perms:
                    continue
                allow, _ = is_safe_k2hw_permission(req)
                client.request("POST", f"/permission/{rid}/reply", {"reply": "once" if allow else "reject"}, timeout=15)
                handled_perms.add(rid)

        s_st, status_map = client.request("GET", "/session/status", timeout=15)
        status_map = status_map if (s_st == 200 and isinstance(status_map, dict)) else {}

        all_done = True
        for s in sessions:
            if s["done"]:
                continue
            sid = s["session_id"]
            st_type = (status_map.get(sid) or {}).get("type") if isinstance(status_map.get(sid), dict) else None
            if st_type in (None, "idle"):
                m_st, msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
                if m_st == 200 and isinstance(msgs, list):
                    tel = extract_session_telemetry(msgs)
                    if tel["terminal_stop"] or (tel["assistant_turns"] > 0 and tel["last_completed_ts"] is not None):
                        s["done"] = True
                        s["t_done"] = round(time.time() - t0, 3)
                        continue
            all_done = False

        if all_done:
            break
        time.sleep(poll_interval_s)

    out_sessions = []
    for s in sessions:
        m_st, msgs = client.request("GET", f"/session/{s['session_id']}/message", timeout=30)
        messages = msgs if (m_st == 200 and isinstance(msgs, list)) else []
        tel = extract_session_telemetry(messages)
        out_sessions.append({
            "label": s["label"],
            "session_id": s["session_id"],
            "cancelled_by_test": s["cancelled"],
            "t_submit": s["t_submit"],
            "t_done": s.get("t_done"),
            "terminal_stop": tel["terminal_stop"],
            "last_finish": tel["last_finish"],
            "tokens": tel["tokens"],
            "tool_calls_count": tel["tool_calls_count"],
            "native_tool_errors": tel["native_tool_errors"],
            "nested_ok_false_errors": tel["nested_ok_false_errors"],
            "final_answer": tel["final_answer"],
            "raw_messages_sanitized": json.loads(sanitize_text(json.dumps(messages, ensure_ascii=False))),
        })

    return {"timed_out": timed_out, "wall_clock_s": round(time.time() - t0, 2), "sessions": out_sessions}
