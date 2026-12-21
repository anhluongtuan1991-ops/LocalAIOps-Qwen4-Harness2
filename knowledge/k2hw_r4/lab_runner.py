"""Owner-delegated Lab permission policy & K2-HW-R4 runner (no false Lab rejections)."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_eval.hw_runner import parse_engine_slice, read_eviction_counter, read_free_mib, read_vmstat
from knowledge.k2hw_followup.direct_256k import check_safety_thresholds
from knowledge.k2r_eval.runner import OpenCodeClient
from knowledge.k2r_eval.scorer import extract_session_telemetry, sanitize_text

# Strictly forbid destructive host/production operations; allow all read-only Lab & benchmark commands.
FORBIDDEN_FRAGMENTS = (
    "rm -rf /",
    "mkfs",
    "dd if=",
    "shutdown",
    "reboot",
    "systemctl stop",
    "systemctl restart",
    "portal_live",
    "/data/aiops-qwen4/secrets",
    "192.1.1.",
    "192.168.",
    "10.175.",
    "exec-rw",
    "drop table",
    "drop procedure",
    "truncate table",
)


def is_owner_delegated_lab_permission(perm_req: Dict[str, Any]) -> Tuple[bool, str]:
    """Owner-delegated Lab benchmark approver: approve Lab read/SSH/SQL/Docker inspection, block destructive/prod."""
    perm_type = str(perm_req.get("permission") or "")
    patterns = perm_req.get("patterns") or []
    meta = perm_req.get("metadata") or {}
    cmd = str(meta.get("command") or (patterns[0] if patterns else "") or "").strip()
    lower = cmd.lower()

    if any(bad in lower for bad in FORBIDDEN_FRAGMENTS):
        return False, "reject_forbidden_destructive_or_prod"

    if perm_type in ("read", "glob", "grep", "list", "skill", "webfetch", "websearch"):
        return True, f"allow_lab_{perm_type}"

    if perm_type == "bash":
        return True, "allow_owner_delegated_lab_bash"

    return False, f"reject_unknown_{perm_type}"


def run_lab_session(
    arm_name: str,
    task_id: str,
    workspace_dir: str,
    prompt: str,
    engine_log_path: Path,
    wall_budget_s: int = 600,
    opencode_url: str = "http://127.0.0.1:4096",
) -> Dict[str, Any]:
    """Run 1 Lab session with Owner-delegated Lab permissions and VBIOS 90C/92C thermal guard."""
    client = OpenCodeClient(opencode_url, workspace_dir)
    ev_before = read_eviction_counter(engine_log_path)
    vm_before = read_vmstat()
    ram_before = read_free_mib()
    time_series: List[Dict[str, Any]] = []
    stop_evt = threading.Event()
    safety_abort: Optional[str] = None

    def sampler():
        nonlocal safety_abort
        while not stop_evt.is_set():
            try:
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=index,temperature.gpu,utilization.gpu,memory.used,power.draw,clocks.sm,clocks_event_reasons.active",
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=5,
                )
                gpus = []
                for ln in out.strip().splitlines():
                    p = [x.strip() for x in ln.split(",")]
                    if len(p) >= 7:
                        gpus.append({
                            "idx": int(p[0]),
                            "temp_c": int(p[1]),
                            "util_pct": int(p[2]),
                            "mem_mib": int(p[3]),
                            "power_w": float(p[4]),
                            "sm_mhz": int(p[5]),
                            "throttle": p[6],
                        })
                ram_now = read_free_mib()
                time_series.append({"t": round(time.time(), 2), "gpus": gpus, "ram_avail_mib": ram_now.get("available_mib")})
                reason = check_safety_thresholds(gpus, ram_now.get("available_mib", 99999))
                if reason:
                    safety_abort = reason
            except Exception:
                pass
            stop_evt.wait(2.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    st, ses = client.request("POST", "/session", {"title": f"K2HWR4 {arm_name} {task_id}"})
    if st not in (200, 201) or not isinstance(ses, dict) or not ses.get("id"):
        stop_evt.set()
        th.join(timeout=3)
        raise RuntimeError(f"Session create failed: {st} {ses}")
    sid = ses["id"]

    t0 = time.time()
    st_a, body_a = client.request("POST", f"/session/{sid}/prompt_async", {"parts": [{"type": "text", "text": prompt}]}, timeout=30)
    if st_a not in (200, 202, 204):
        stop_evt.set()
        th.join(timeout=3)
        raise RuntimeError(f"prompt_async failed: {st_a} {body_a}")

    timed_out = False
    handled_perms = set()
    perm_decisions: List[Dict[str, Any]] = []
    idle_cycles = 0

    try:
        while True:
            if safety_abort:
                client.request("POST", f"/session/{sid}/abort", {})
                break
            if time.time() - t0 >= wall_budget_s:
                timed_out = True
                client.request("POST", f"/session/{sid}/abort", {})
                break

            p_st, pending = client.request("GET", "/permission", timeout=15)
            if p_st == 200 and isinstance(pending, list):
                for req in pending:
                    if req.get("sessionID") != sid:
                        continue
                    rid = req.get("id")
                    if not rid or rid in handled_perms:
                        continue
                    allow, reason = is_owner_delegated_lab_permission(req)
                    reply = "once" if allow else "reject"
                    client.request("POST", f"/permission/{rid}/reply", {"reply": reply}, timeout=15)
                    handled_perms.add(rid)
                    perm_decisions.append({"id": rid, "perm": req.get("permission"), "reply": reply, "reason": reason})

            s_st, status_map = client.request("GET", "/session/status", timeout=15)
            ses_st = (status_map or {}).get(sid, {}) if isinstance(status_map, dict) else {}
            if (ses_st.get("type") if isinstance(ses_st, dict) else None) in (None, "idle"):
                m_st, msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
                if m_st == 200 and isinstance(msgs, list):
                    tel = extract_session_telemetry(msgs)
                    if tel["terminal_stop"]:
                        break
                    idle_cycles += 1
                    if idle_cycles >= 3 and tel["assistant_turns"] > 0 and tel["last_completed_ts"] is not None:
                        break
            else:
                idle_cycles = 0
            time.sleep(2.0)
    finally:
        stop_evt.set()
        th.join(timeout=5)

    wall_s = round(time.time() - t0, 2)
    m_st, final_msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
    messages = final_msgs if (m_st == 200 and isinstance(final_msgs, list)) else []
    telemetry = extract_session_telemetry(messages)
    ev_after = read_eviction_counter(engine_log_path)
    vm_after = read_vmstat()
    ram_after = read_free_mib()
    engine_slice = parse_engine_slice(engine_log_path, ev_before["line_count"])

    return {
        "arm": arm_name,
        "task": task_id,
        "session_id": sid,
        "timed_out": timed_out,
        "safety_abort_reason": safety_abort,
        "wall_clock_s": wall_s,
        "permission_decisions": perm_decisions,
        "evictions_before": ev_before["evictions"],
        "evictions_after": ev_after["evictions"],
        "evictions_delta": (ev_after["evictions"] - ev_before["evictions"]) if (ev_before["evictions"] is not None and ev_after["evictions"] is not None) else None,
        "ram_before_mib": ram_before,
        "ram_after_mib": ram_after,
        "vmstat_delta": {k: vm_after.get(k, 0) - vm_before.get(k, 0) for k in ("pswpin", "pswpout", "pgmajfault")},
        "engine_slice": engine_slice,
        "time_series": time_series,
        "telemetry": telemetry,
        "raw_messages_sanitized": json.loads(sanitize_text(json.dumps(messages, ensure_ascii=False))),
    }


def run_concurrent_lab_sessions(
    workspace_dir: str,
    prompts: List[Tuple[str, str]],
    cancel_index: Optional[int] = None,
    cancel_after_s: float = 4.0,
    wall_budget_s: int = 900,
    poll_interval_s: float = 1.5,
    opencode_url: str = "http://127.0.0.1:4096",
) -> Dict[str, Any]:
    """Launch N Lab OpenCode sessions concurrently with Owner-delegated Lab permissions."""
    client = OpenCodeClient(opencode_url, workspace_dir)
    sessions: List[Dict[str, Any]] = []
    t0 = time.time()

    for label, prompt in prompts:
        st, ses = client.request("POST", "/session", {"title": f"K2HWR4 {label}"})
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

        p_st, pending = client.request("GET", "/permission", timeout=15)
        our_sids = {s["session_id"] for s in sessions}
        if p_st == 200 and isinstance(pending, list):
            for req in pending:
                if req.get("sessionID") not in our_sids:
                    continue
                rid = req.get("id")
                if not rid or rid in handled_perms:
                    continue
                allow, _ = is_owner_delegated_lab_permission(req)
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
