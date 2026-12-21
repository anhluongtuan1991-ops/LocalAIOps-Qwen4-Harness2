"""K2-HW-R2 runner with true active-request cancellation on thermal/RAM guard & full time series."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_eval.hw_runner import parse_engine_slice, read_eviction_counter, read_free_mib, read_vmstat
from knowledge.k2hw_followup.direct_256k import check_safety_thresholds
from knowledge.k2hw_followup.parallel_runner import is_safe_k2hw_permission
from knowledge.k2hw_followup.safe_switcher import (
    BACKUP_CFG_PATH,
    STRATA_STATE_DIR,
    set_flag,
    start_strata_profile,
)
from knowledge.k2r_eval.runner import OpenCodeClient
from knowledge.k2r_eval.scorer import extract_session_telemetry, sanitize_text


def switch_64k_p5000_helper(expert_slots: int, workspace_dir: str) -> Dict[str, Any]:
    """Configure RTX 2070 SUPER as Main (CUDA0) + Quadro P5000 as Helper Expert Cache ONLY (no layer split)."""
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = set_flag(list(cfg["args"]), "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--expert-cache-device1", str(expert_slots))
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    # Keep gpu=0 as main, expose both GPUs in PCI_BUS_ID order so CUDA1=P5000 is visible for --expert-cache-device1
    cfg["env"] = dict(cfg.get("env") or {}, CUDA_VISIBLE_DEVICES="0,1", CUDA_DEVICE_ORDER="PCI_BUS_ID")
    cfg["gpu_roles"] = {"0": "main", "1": "off"}
    cfg["gpu"] = 0
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r2-helper-{expert_slots}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r2-helper-{expert_slots}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=1, expected_ctx=65536, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def switch_64k_p5000_peer_device(workspace_dir: str) -> Dict[str, Any]:
    """Configure RTX 2070 SUPER as Main (CUDA0) + Quadro P5000 as native --peer-device 1 (no layer split)."""
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = [a for a in list(cfg["args"]) if a != "--kv-grow"]
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--peer-device", "1")
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["env"] = dict(cfg.get("env") or {}, CUDA_VISIBLE_DEVICES="0,1", CUDA_DEVICE_ORDER="PCI_BUS_ID")
    cfg["gpu_roles"] = {"0": "main", "1": "off"}
    cfg["gpu"] = 0
    cfg["log"] = str(STRATA_STATE_DIR / "k2hw-r2-peer-device1.engine.log")
    cfg_path = STRATA_STATE_DIR / "k2hw-r2-peer-device1.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=1, expected_ctx=65536, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def switch_64k_kv_resident_parallel(parallel: int, workspace_dir: str, resident_cells: int = 20480) -> Dict[str, Any]:
    """Configure 64K + --kv-resident 20480 + --parallel N (P5000 OFF) to isolate VRAM OOM in P2/P3."""
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    args = [a for a in list(cfg["args"]) if a != "--kv-grow"]
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--kv-resident", str(resident_cells))
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r2-64k-res-p{parallel}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r2-64k-res-p{parallel}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=65536, workspace_dir=workspace_dir)
    info["engine_log"] = cfg["log"]
    return info


def run_opencode_with_active_guard(
    arm_name: str,
    task_id: str,
    workspace_dir: str,
    prompt: str,
    engine_log_path: Path,
    wall_budget_s: int = 600,
    opencode_url: str = "http://127.0.0.1:4096",
) -> Dict[str, Any]:
    """Run 1 OpenCode session with active thermal/RAM abort (aborts session immediately on >=85C or RAM <4GiB)."""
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

    st, ses = client.request("POST", "/session", {"title": f"K2HWR2 {arm_name} {task_id}"})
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
                    allow, _ = is_safe_k2hw_permission(req)
                    client.request("POST", f"/permission/{rid}/reply", {"reply": "once" if allow else "reject"}, timeout=15)
                    handled_perms.add(rid)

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
