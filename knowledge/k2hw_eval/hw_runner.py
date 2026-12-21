"""K2-HW runner with pre/post eviction counters, GPU/RAM/swap/IO time series, and thermal guard."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2r_eval.runner import OpenCodeClient, is_safe_lab_permission
from knowledge.k2r_eval.scorer import extract_session_telemetry, sanitize_text


def read_vmstat() -> Dict[str, int]:
    out: Dict[str, int] = {}
    p = Path("/proc/vmstat")
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.split()
        if len(parts) == 2 and parts[0] in ("pswpin", "pswpout", "pgmajfault"):
            out[parts[0]] = int(parts[1])
    return out


def read_free_mib() -> Dict[str, int]:
    txt = subprocess.check_output(["free", "-m"], text=True)
    for ln in txt.splitlines():
        if ln.startswith("Mem:"):
            p = ln.split()
            return {"total_mib": int(p[1]), "used_mib": int(p[2]), "available_mib": int(p[6])}
    return {}


def read_eviction_counter(log_path: Path) -> Dict[str, Any]:
    """Read the latest conversation-cache eviction counter & line count from engine log."""
    if not log_path.exists():
        return {"line_count": 0, "evictions": None, "parked": None}
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    ev = None
    pk = None
    for ln in reversed(lines):
        m = re.search(r"conversation cache: parked \d+ tokens .* parked=(\d+) bytes=\d+ evictions=(\d+)", ln)
        if m:
            pk = int(m.group(1))
            ev = int(m.group(2))
            break
    return {"line_count": len(lines), "evictions": ev, "parked": pk}


def parse_engine_slice(log_path: Path, start_line: int) -> Dict[str, Any]:
    if not log_path.exists():
        return {}
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[start_line:]
    prefills, decodes, kv_events, expert_hits = [], [], [], []
    for ln in lines:
        mp = re.search(
            r"prompt (\d+) tokens = (\d+) reused \+ (\d+) read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)",
            ln,
        )
        if mp:
            prefills.append({
                "prompt_tokens": int(mp.group(1)),
                "reused_tokens": int(mp.group(2)),
                "read_tokens": int(mp.group(3)),
                "prefill_ms": int(mp.group(4)),
                "prefill_tok_s": float(mp.group(5)),
            })
            decodes.append({
                "generated_tokens": int(mp.group(6)),
                "decode_ms": int(mp.group(7)),
                "decode_tok_s": float(mp.group(8)),
            })
        mkv = re.search(r"K/V grown to (\d+) cells \(([\d.]+) GiB\)", ln)
        if mkv:
            kv_events.append({"cells": int(mkv.group(1)), "gib": float(mkv.group(2))})
        me = re.search(r"decode expert cache hit rate: ([\d.]+)%", ln)
        if me:
            expert_hits.append(float(me.group(1)))
    return {
        "llm_calls": len(prefills),
        "max_prompt_tokens": max((x["prompt_tokens"] for x in prefills), default=0),
        "total_prefill_ms": sum(x["prefill_ms"] for x in prefills),
        "total_decode_ms": sum(x["decode_ms"] for x in decodes),
        "first_ttft_ms": prefills[0]["prefill_ms"] if prefills else None,
        "avg_decode_tok_s": round(sum(x["decode_tok_s"] for x in decodes) / len(decodes), 2) if decodes else None,
        "kv_growth_peak": max(kv_events, key=lambda x: x["cells"]) if kv_events else None,
        "avg_expert_hit_pct": round(sum(expert_hits) / len(expert_hits), 2) if expert_hits else None,
    }


def run_hw_trial(
    arm_name: str,
    task_id: str,
    workspace_dir: str,
    prompt: str,
    engine_log_path: Path,
    wall_clock_budget_s: int = 900,
    opencode_url: str = "http://127.0.0.1:4096",
) -> Dict[str, Any]:
    """Run one K2-HW trial with continuous GPU/RAM sampling & pre/post eviction tracking."""
    client = OpenCodeClient(opencode_url, workspace_dir)
    ev_before = read_eviction_counter(engine_log_path)
    vm_before = read_vmstat()
    ram_before = read_free_mib()

    gpu_samples: List[Dict[str, Any]] = []
    stop_evt = threading.Event()
    safety_abort_reason: Optional[str] = None

    def sampler():
        nonlocal safety_abort_reason
        while not stop_evt.is_set():
            try:
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=index,temperature.gpu,utilization.gpu,memory.used,power.draw",
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=5,
                )
                row = {"t": round(time.time(), 2), "gpus": []}
                for ln in out.strip().splitlines():
                    p = [x.strip() for x in ln.split(",")]
                    if len(p) >= 5:
                        temp = int(p[1])
                        row["gpus"].append({
                            "idx": int(p[0]),
                            "temp_c": temp,
                            "util_pct": int(p[2]),
                            "mem_mib": int(p[3]),
                            "power_w": float(p[4]),
                        })
                        if temp >= 85:
                            safety_abort_reason = f"GPU{p[0]} temp={temp}C >= 85C"
                gpu_samples.append(row)
                ram_now = read_free_mib()
                if ram_now.get("available_mib", 99999) < 4096:
                    safety_abort_reason = f"RAM available={ram_now.get('available_mib')} MiB < 4096 MiB"
            except Exception:
                pass
            stop_evt.wait(2.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    st, ses = client.request("POST", "/session", {"title": f"K2HW {arm_name} {task_id}"})
    if st not in (200, 201) or not isinstance(ses, dict) or not ses.get("id"):
        stop_evt.set()
        th.join(timeout=3)
        raise RuntimeError(f"Create session failed: {st} {ses}")
    sid = ses["id"]

    t0 = time.time()
    st_async, async_body = client.request("POST", f"/session/{sid}/prompt_async", {"parts": [{"type": "text", "text": prompt}]}, timeout=30)
    if st_async not in (200, 202, 204):
        stop_evt.set()
        th.join(timeout=3)
        raise RuntimeError(f"prompt_async failed: {st_async} {async_body}")

    timed_out = False
    perm_wait_s = 0.0
    handled_perms = set()
    idle_cycles = 0

    try:
        while True:
            if safety_abort_reason:
                client.request("POST", f"/session/{sid}/abort", {})
                break
            if time.time() - t0 >= wall_clock_budget_s:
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
                    tp0 = time.time()
                    # Also allow read-only bash on /tmp/k2hw_long_*
                    meta = req.get("metadata") or {}
                    cmd = str(meta.get("command") or (req.get("patterns") or [""])[0] or "").strip()
                    if req.get("permission") == "bash" and any(x in cmd for x in ("/tmp/k2hw_long_120k", "/tmp/k2hw_long_220k")) and not any(bad in cmd.lower() for bad in ("rm ", "mv ", "cp ", ">", "chmod", "chown")):
                        allow = True
                    else:
                        allow, _ = is_safe_lab_permission(req)
                    reply = "once" if allow else "reject"
                    client.request("POST", f"/permission/{rid}/reply", {"reply": reply}, timeout=15)
                    perm_wait_s += time.time() - tp0
                    handled_perms.add(rid)

            s_st, status_map = client.request("GET", "/session/status", timeout=15)
            ses_st = (status_map or {}).get(sid, {}) if isinstance(status_map, dict) else {}
            if (ses_st.get("type") if isinstance(ses_st, dict) else None) in (None, "idle"):
                m_st, msgs = client.request("GET", f"/session/{sid}/message", timeout=30)
                if m_st == 200 and isinstance(msgs, list):
                    tel_chk = extract_session_telemetry(msgs)
                    if tel_chk["terminal_stop"]:
                        break
                    idle_cycles += 1
                    if idle_cycles >= 3 and tel_chk["assistant_turns"] > 0 and tel_chk["last_completed_ts"] is not None:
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

    gpu_peaks: Dict[int, Dict[str, Any]] = {}
    for s in gpu_samples:
        for g in s["gpus"]:
            idx = g["idx"]
            cur = gpu_peaks.setdefault(idx, {"max_temp_c": 0, "max_mem_mib": 0, "max_util_pct": 0, "max_power_w": 0.0})
            cur["max_temp_c"] = max(cur["max_temp_c"], g["temp_c"])
            cur["max_mem_mib"] = max(cur["max_mem_mib"], g["mem_mib"])
            cur["max_util_pct"] = max(cur["max_util_pct"], g["util_pct"])
            cur["max_power_w"] = max(cur["max_power_w"], g["power_w"])

    return {
        "arm": arm_name,
        "task": task_id,
        "session_id": sid,
        "timed_out": timed_out,
        "safety_abort_reason": safety_abort_reason,
        "wall_clock_s": wall_s,
        "perm_wait_s": round(perm_wait_s, 3),
        "actual_work_s": round(max(0.0, wall_s - perm_wait_s), 2),
        "evictions_before": ev_before["evictions"],
        "evictions_after": ev_after["evictions"],
        "evictions_delta": (ev_after["evictions"] - ev_before["evictions"]) if (ev_before["evictions"] is not None and ev_after["evictions"] is not None) else None,
        "ram_before_mib": ram_before,
        "ram_after_mib": ram_after,
        "vmstat_delta": {k: vm_after.get(k, 0) - vm_before.get(k, 0) for k in ("pswpin", "pswpout", "pgmajfault")},
        "gpu_peaks": gpu_peaks,
        "engine_slice": engine_slice,
        "telemetry": telemetry,
        "raw_messages_sanitized": json.loads(sanitize_text(json.dumps(messages, ensure_ascii=False))),
    }
