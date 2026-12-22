"""K2-HW-R6 Priority 1: Go-Live 256K / Parallel=3 / P5000 Helper AUTO Production Baseline."""
from __future__ import annotations

import copy
import json
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict

from knowledge.k2hw_followup.safe_switcher import (
    BACKUP_CFG_PATH,
    STRATA_STATE_DIR,
    set_flag,
    start_strata_profile,
)
from knowledge.k2hw_r3.run_r3 import CANDIDATE_EXE, CUDA12_LIB
from knowledge.k2hw_r4.lab_runner import run_concurrent_lab_sessions
from knowledge.k2hw_r5.run_r5 import find_strata_child_pid, sample_system_snapshot

OPENCODE_CFG_PATH = Path("/home/anhlt/.config/opencode/opencode.json")
PROD_CFG_256K_PATH = STRATA_STATE_DIR / "compact-256k-p3.json"
PROD_CFG_DEFAULT_PATH = STRATA_STATE_DIR / "compact-64k.json"
PROD_SPILL_DIR = Path("/data/aiops-qwen4/data/strata_spill_prod")
PROD_ENGINE_LOG = STRATA_STATE_DIR / "compact-256k-p3.engine.log"
LAB_WORKSPACE = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r6_golive")


def build_prod_256k_config() -> Path:
    PROD_SPILL_DIR.mkdir(parents=True, exist_ok=True)
    # Read from backup if compact-64k.json was already updated
    bak = Path("/data/aiops-qwen4/backups/pre_r6_golive_20261222/compact-64k.json")
    src = bak if bak.exists() else BACKUP_CFG_PATH
    cfg = copy.deepcopy(json.loads(src.read_text(encoding="utf-8")))
    cfg["exe"] = CANDIDATE_EXE
    args = list(cfg["args"])
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", "262144")
    args = set_flag(args, "--kv", "int8")
    args = [a for a in args if a != "--kv-grow"]
    args = set_flag(args, "--kv-resident", "12288")
    args = set_flag(args, "--prefill", "4096")
    args = set_flag(args, "--expert-cache", "auto")
    args = set_flag(args, "--expert-cache-device1", "auto")
    args = set_flag(args, "--conversation-cache-mib", "4096")
    args = set_flag(args, "--conversation-cache-slots", "12")
    args = set_flag(args, "--conversation-cache-min-tokens", "2000")
    args = set_flag(args, "--conversation-spill-dir", str(PROD_SPILL_DIR))
    args = set_flag(args, "--conversation-spill-mib", "16384")
    args = set_flag(args, "--ple-io", "direct")

    cfg["env"] = dict(
        cfg.get("env") or {},
        CUDA_VISIBLE_DEVICES="0,1",
        CUDA_DEVICE_ORDER="PCI_BUS_ID",
        LD_LIBRARY_PATH=CUDA12_LIB,
        STRATA_KV_HOST_LAZY="1",
        STRATA_KV_HOST_SHRINK="1",
        STRATA_PREFILL_CPU_SHARE="auto",
    )
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["gpu_roles"] = {"0": "main", "1": "helper"}
    cfg["gpu"] = 0
    cfg["effort"] = "high"
    cfg["thinking"] = "on"
    cfg["qwen4_mtp_spec"] = 3
    cfg["log"] = str(PROD_ENGINE_LOG)

    txt = json.dumps(cfg, indent=1) + "\n"
    PROD_CFG_256K_PATH.write_text(txt, encoding="utf-8")
    # Also persist to compact-64k.json so any default launcher/web_server path uses 256K/P3/AUTO
    PROD_CFG_DEFAULT_PATH.write_text(txt, encoding="utf-8")
    return PROD_CFG_256K_PATH


def update_opencode_context_262144() -> Dict[str, Any]:
    oc = json.loads(OPENCODE_CFG_PATH.read_text(encoding="utf-8"))
    oc["provider"]["strata"]["models"]["qwen4-35b-a3b-compact"]["limit"]["context"] = 262144
    OPENCODE_CFG_PATH.write_text(json.dumps(oc, indent=2) + "\n", encoding="utf-8")
    return oc


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    smoke_only = "--smoke-only" in sys.argv
    if not smoke_only:
        oc_cfg = update_opencode_context_262144()
        cfg_path = build_prod_256k_config()
        print(f"[GOLIVE] Config written: {cfg_path} & {PROD_CFG_DEFAULT_PATH}", flush=True)
        sw = start_strata_profile(cfg_path, parallel=3, expected_ctx=262144, workspace_dir=LAB_WORKSPACE)
    else:
        oc_cfg = json.loads(OPENCODE_CFG_PATH.read_text(encoding="utf-8"))
        sw = {"reused_running_engine": True, "expected_ctx": 262144, "parallel": 3}
    child_pid = find_strata_child_pid()
    argv_actual = ""
    if child_pid:
        argv_actual = Path(f"/proc/{child_pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
    snap_ready = sample_system_snapshot(child_pid)

    with urllib.request.urlopen("http://127.0.0.1:18000/health", timeout=5) as r:
        h_18000 = json.loads(r.read().decode("utf-8"))
    with urllib.request.urlopen("http://127.0.0.1:4096/global/health", timeout=5) as r:
        h_4096 = json.loads(r.read().decode("utf-8"))

    print(f"[GOLIVE_READY] pid={child_pid} ram={snap_ready['mem'].get('GlobalUsedGiB')}GiB h18000={h_18000} h4096={h_4096}", flush=True)

    # 3-session concurrent smoke + isolated cancel (direct bash/read tools, no subagent spawn)
    prompts = [
        ("GL256_P3_PG", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) trạng thái `lab-pg`: role primary/replica và số kết nối active."),
        ("GL256_P3_INFRA", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) `lab-infra` Nginx `:18080/health` và HAProxy `:18081/health`."),
        ("GL256_P3_LOG", "Dùng trực tiếp tool `read`, đọc `/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory/scratch/k2hw_p_log.txt` và nêu dịch vụ/mã lỗi."),
    ]
    oc_smoke = run_concurrent_lab_sessions(LAB_WORKSPACE, prompts, cancel_index=None, wall_budget_s=600)
    oc_stops = [s.get("terminal_stop") for s in oc_smoke.get("sessions") or []]
    oc_cancel = run_concurrent_lab_sessions(LAB_WORKSPACE, prompts, cancel_index=0, cancel_after_s=4.0, wall_budget_s=600)
    cancel_stops = [s.get("terminal_stop") for s in oc_cancel.get("sessions") or []]
    snap_post = sample_system_snapshot(child_pid)

    eng_txt = PROD_ENGINE_LOG.read_text(encoding="utf-8", errors="replace") if PROD_ENGINE_LOG.exists() else ""
    batch_lines = [ln for ln in eng_txt.splitlines() if any(k in ln for k in ("--batch", "CUDA1:", "captured the batch window", "expert cache"))]

    print(f"[GOLIVE_SMOKE] oc_stops={oc_stops} wall={oc_smoke.get('wall_clock_s')}s cancel={cancel_stops} post_ram={snap_post['mem'].get('GlobalUsedGiB')}GiB", flush=True)

    res = {
        "opencode_config": oc_cfg,
        "switch_info": sw,
        "child_pid": child_pid,
        "argv_actual": argv_actual,
        "health_18000": h_18000,
        "health_4096": h_4096,
        "snap_ready": snap_ready,
        "snap_post": snap_post,
        "oc_smoke": oc_smoke,
        "oc_cancel": oc_cancel,
        "engine_batch_lines": batch_lines[:40],
    }
    (OUT_DIR / "golive_256k_results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
