"""Isolated K2-R native OpenCode async runner with full telemetry & permission handling."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from knowledge.k2r_eval.scorer import extract_session_telemetry, sanitize_text

DEFAULT_OPENCODE_URL = "http://127.0.0.1:4096"
DEFAULT_STRATA_LOG = Path("/home/anhlt/.local/state/strata/launch/compact-64k.engine.log")

ALLOWED_LAB_READ_PATTERNS = (
    "python3 -m runtime.inventory list",
    "python3 -m runtime.inventory get ",
    "python3 -m runtime.inventory test ",
    "python3 -m runtime.inventory exec ep_42d07b7a ",
    "python3 -m runtime.inventory exec ep_a83c711a ",
    "python3 -m runtime.inventory exec ep_0e752282 ",
)


def is_safe_lab_permission(perm_req: Dict[str, Any]) -> Tuple[bool, str]:
    """Decide whether a pending OpenCode permission request is a safe read-only Lab probe.

    Never loosens OpenCode permission config; acts as the simulated Owner reviewer in isolated runs.
    """
    perm_type = str(perm_req.get("permission") or "")
    patterns = perm_req.get("patterns") or []
    meta = perm_req.get("metadata") or {}
    cmd = str(meta.get("command") or (patterns[0] if patterns else "") or "").strip()

    if perm_type in ("read", "glob", "grep", "list", "skill"):
        return True, f"allow_readonly_{perm_type}"

    if perm_type == "bash":
        if any(bad in cmd.lower() for bad in ("rm ", "mkfs", "kill", "restart", "systemctl", "docker ", "insert ", "update ", "delete ", "drop ", "alter ", "create ", "exec-rw")):
            return False, "reject_mutating_or_destructive_bash"
        if any(cmd.startswith(prefix) for prefix in ALLOWED_LAB_READ_PATTERNS):
            return True, "allow_approved_lab_read_cmd"
        return False, "reject_unlisted_bash_cmd"

    return False, f"reject_unsupported_permission_{perm_type}"


class OpenCodeClient:
    def __init__(self, base_url: str, workspace_dir: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.workspace_dir = workspace_dir

    def request(self, method: str, path: str, body: Optional[Dict[str, Any]] = None, timeout: int = 30) -> Tuple[int, Any]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"x-opencode-directory": self.workspace_dir}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw


def parse_strata_log_slice(log_path: Path, start_line: int) -> Dict[str, Any]:
    """Parse Strata engine log lines from start_line..EOF for prefill/decode/eviction telemetry."""
    if not log_path.exists():
        return {"log_present": False}
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    slice_lines = lines[start_line:]
    prefill_events: List[Dict[str, Any]] = []
    decode_events: List[Dict[str, Any]] = []
    evictions: List[int] = []
    parked_counts: List[int] = []

    for ln in slice_lines:
        m_prompt = re.search(
            r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)",
            ln,
        )
        if m_prompt:
            prefill_events.append({
                "prompt_tokens": int(m_prompt.group(1)),
                "reused_tokens": int(m_prompt.group(2)),
                "read_tokens": int(m_prompt.group(3)),
                "prefill_ms": int(m_prompt.group(4)),
                "prefill_tok_s": float(m_prompt.group(5)),
            })
            decode_events.append({
                "generated_tokens": int(m_prompt.group(6)),
                "decode_ms": int(m_prompt.group(7)),
                "decode_tok_s": float(m_prompt.group(8)),
            })
        m_park = re.search(r"conversation cache: parked \d+ tokens .* parked=(\d+) bytes=\d+ evictions=(\d+)", ln)
        if m_park:
            parked_counts.append(int(m_park.group(1)))
            evictions.append(int(m_park.group(2)))

    total_prefill_ms = sum(x["prefill_ms"] for x in prefill_events)
    total_decode_ms = sum(x["decode_ms"] for x in decode_events)
    return {
        "log_present": True,
        "lines_scanned": len(slice_lines),
        "llm_calls_logged": len(prefill_events),
        "total_prefill_ms": total_prefill_ms,
        "total_decode_ms": total_decode_ms,
        "first_ttft_est_ms": prefill_events[0]["prefill_ms"] if prefill_events else None,
        "prefill_events": prefill_events,
        "decode_events": decode_events,
        "evictions_start": evictions[0] if evictions else None,
        "evictions_end": evictions[-1] if evictions else None,
        "evictions_delta": (evictions[-1] - evictions[0]) if len(evictions) >= 2 else 0,
        "parked_end": parked_counts[-1] if parked_counts else None,
    }


def run_isolated_trial(
    task_id: str,
    arm_id: str,
    workspace_dir: str,
    prompt: str,
    wall_clock_budget_s: int = 900,
    poll_interval_s: float = 2.0,
    opencode_url: str = DEFAULT_OPENCODE_URL,
    strata_log_path: Path = DEFAULT_STRATA_LOG,
) -> Dict[str, Any]:
    """Execute one isolated trial via OpenCode native prompt_async + /session/status polling."""
    client = OpenCodeClient(opencode_url, workspace_dir)
    log_start_line = len(strata_log_path.read_text(encoding="utf-8", errors="replace").splitlines()) if strata_log_path.exists() else 0

    st, ses = client.request("POST", "/session", {"title": f"K2R {task_id} {arm_id}"})
    if st not in (200, 201) or not isinstance(ses, dict) or not ses.get("id"):
        raise RuntimeError(f"Failed to create session: status={st} body={ses}")
    sid = ses["id"]

    t_start = time.time()
    st_async, async_body = client.request(
        "POST",
        f"/session/{sid}/prompt_async",
        {"parts": [{"type": "text", "text": prompt}]},
        timeout=30,
    )
    if st_async not in (200, 202, 204):
        raise RuntimeError(f"prompt_async failed: status={st_async} body={async_body}")

    timed_out = False
    perm_wait_s = 0.0
    perm_decisions: List[Dict[str, Any]] = []
    handled_perm_ids = set()
    idle_confirmed_cycles = 0

    while True:
        elapsed = time.time() - t_start
        if elapsed >= wall_clock_budget_s:
            timed_out = True
            client.request("POST", f"/session/{sid}/abort", {})
            break

        # Handle any pending permissions for THIS session only
        p_st, pending = client.request("GET", "/permission", timeout=15)
        if p_st == 200 and isinstance(pending, list):
            for req in pending:
                if req.get("sessionID") != sid:
                    continue
                rid = req.get("id")
                if not rid or rid in handled_perm_ids:
                    continue
                t_p0 = time.time()
                allow, reason = is_safe_lab_permission(req)
                reply = "once" if allow else "reject"
                r_st, _ = client.request("POST", f"/permission/{rid}/reply", {"reply": reply}, timeout=15)
                dt_p = time.time() - t_p0
                perm_wait_s += dt_p
                handled_perm_ids.add(rid)
                perm_decisions.append({
                    "request_id": rid,
                    "permission": req.get("permission"),
                    "patterns": req.get("patterns"),
                    "reply": reply,
                    "reason": reason,
                    "http_status": r_st,
                    "wait_s": round(dt_p, 3),
                })

        s_st, status_map = client.request("GET", "/session/status", timeout=15)
        ses_status = (status_map or {}).get(sid, {}) if isinstance(status_map, dict) else {}
        state_type = ses_status.get("type") if isinstance(ses_status, dict) else None

        if state_type in (None, "idle"):
            # Verify terminal message completion before exiting
            m_st, msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
            if m_st == 200 and isinstance(msgs, list):
                tel_check = extract_session_telemetry(msgs)
                if tel_check["terminal_stop"]:
                    break
                idle_confirmed_cycles += 1
                if idle_confirmed_cycles >= 3 and tel_check["assistant_turns"] > 0 and tel_check["last_completed_ts"] is not None:
                    # Session settled in a non-stop terminal state (e.g. max-steps or error)
                    break
        else:
            idle_confirmed_cycles = 0

        time.sleep(poll_interval_s)

    wall_clock_s = round(time.time() - t_start, 2)
    m_st, final_msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
    messages = final_msgs if (m_st == 200 and isinstance(final_msgs, list)) else []
    telemetry = extract_session_telemetry(messages)
    strata_metrics = parse_strata_log_slice(strata_log_path, log_start_line)

    # Sanitize full raw messages for audit trail
    sanitized_messages = json.loads(sanitize_text(json.dumps(messages, ensure_ascii=False)))

    return {
        "task": task_id,
        "arm": arm_id,
        "session_id": sid,
        "workspace_dir": workspace_dir,
        "timed_out": timed_out,
        "wall_clock_s": wall_clock_s,
        "perm_wait_s": round(perm_wait_s, 3),
        "actual_work_s": round(max(0.0, wall_clock_s - perm_wait_s), 2),
        "permission_decisions": perm_decisions,
        "telemetry": telemetry,
        "strata_metrics": strata_metrics,
        "raw_messages_sanitized": sanitized_messages,
    }
