"""K2-HW-R7: 512K / Parallel=3 / P5000 Helper AUTO with --no-prefill-borrow + STRATA_OWNED_PRICE=exact."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict

from knowledge.k2hw_followup.safe_switcher import (
    STRATA_STATE_DIR,
    restore_production_256k_p3,
    set_flag,
    start_strata_profile,
)
from knowledge.k2hw_r3.run_r3 import CANDIDATE_EXE, CUDA12_LIB
from knowledge.k2hw_r4.lab_runner import run_concurrent_lab_sessions
from knowledge.k2hw_r5.run_r5 import (
    build_reasoning_1m_prompt,
    find_strata_child_pid,
    post_concurrent_chats_monitored,
    sample_system_snapshot,
)

LAB_WORKSPACE = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
PROD_256K_CFG = STRATA_STATE_DIR / "compact-256k-p3.json"
R7_SPILL_DIR = Path("/data/aiops-qwen4/k1_eval/r7_spill_test")
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r7_native_exact")


def start_r7_512k_exact(extra_reserve_mib: int = 192, parallel: int = 3, tag: str = "k2hw-r7-512k-exact") -> Dict[str, Any]:
    R7_SPILL_DIR.mkdir(parents=True, exist_ok=True)
    cfg = copy.deepcopy(json.loads(PROD_256K_CFG.read_text(encoding="utf-8")))
    cfg["exe"] = CANDIDATE_EXE
    args = list(cfg["args"])
    args = set_flag(args, "--max-context", "524288")
    args = set_flag(args, "--rope-scaling", "yarn")
    args = set_flag(args, "--rope-scale", "2")
    args = set_flag(args, "--yarn-orig-ctx", "262144")
    args = set_flag(args, "--kv", "int8")
    args = [a for a in args if a != "--kv-grow"]
    args = set_flag(args, "--kv-resident", "4096")
    args = set_flag(args, "--expert-cache", "auto")
    args = set_flag(args, "--expert-cache-device1", "auto")
    args = set_flag(args, "--prefill", "256")
    if "--no-prefill-borrow" not in args:
        args.append("--no-prefill-borrow")
    args = set_flag(args, "--vram-reserve-mib", str(extra_reserve_mib))
    args = set_flag(args, "--conversation-cache-mib", "4096")
    args = set_flag(args, "--conversation-cache-slots", "12")
    args = set_flag(args, "--conversation-cache-min-tokens", "2000")
    args = set_flag(args, "--conversation-spill-dir", str(R7_SPILL_DIR))
    args = set_flag(args, "--conversation-spill-mib", "16384")
    args = set_flag(args, "--ple-io", "direct")
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")

    cfg["env"] = dict(
        cfg.get("env") or {},
        CUDA_VISIBLE_DEVICES="0,1",
        CUDA_DEVICE_ORDER="PCI_BUS_ID",
        LD_LIBRARY_PATH=CUDA12_LIB,
        STRATA_KV_HOST_LAZY="1",
        STRATA_KV_HOST_SHRINK="1",
        STRATA_OWNED_PRICE="exact",
        STRATA_PF_ALLOC_TRACE="1",
        STRATA_PREFILL_CPU_SHARE="auto",
    )
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["gpu_roles"] = {"0": "main", "1": "helper"}
    cfg["gpu"] = 0
    cfg["effort"] = "high"
    cfg["thinking"] = "on"
    cfg["log"] = str(STRATA_STATE_DIR / f"{tag}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"{tag}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=524288, workspace_dir=LAB_WORKSPACE)
    child_pid = find_strata_child_pid()
    argv_actual = ""
    if child_pid:
        argv_actual = Path(f"/proc/{child_pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
    info["child_pid"] = child_pid
    info["argv_actual"] = argv_actual
    info["engine_log"] = cfg["log"]
    info["config_path"] = str(cfg_path)
    info["startup_snapshot"] = sample_system_snapshot(child_pid)
    return info


def main() -> None:
    import sys
    parallel = 2 if (len(sys.argv) > 1 and sys.argv[1] == "p2") else 3
    tag = "k2hw-r7-512k-p2-exact" if parallel == 2 else "k2hw-r7-512k-exact"
    out_name = "r7_512k_p2_results.json" if parallel == 2 else "r7_results.json"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pre_snap = sample_system_snapshot(find_strata_child_pid())
    print(f"[R7_P{parallel}_PRE] ram_used={pre_snap['mem'].get('GlobalUsedGiB')}GiB avail={pre_snap['mem'].get('MemAvailGiB')}GiB", flush=True)

    sw: Dict[str, Any] | None = None
    startup_err = ""
    try:
        sw = start_r7_512k_exact(extra_reserve_mib=192, parallel=parallel, tag=tag)
        print(f"[R7_P{parallel}_READY] pid={sw['child_pid']} ram={sw['startup_snapshot']['mem'].get('GlobalUsedGiB')}GiB", flush=True)
    except Exception as e:
        startup_err = str(e)
        print(f"[R7_P{parallel}_STARTUP_FAIL] {startup_err}", flush=True)

    if not sw:
        (OUT_DIR / out_name).write_text(
            json.dumps({"pre_snap": pre_snap, "parallel": parallel, "status": "STARTUP_FAILED", "error": startup_err}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return

    eng_log = Path(sw["engine_log"])
    pid = sw["child_pid"]
    eng_txt = eng_log.read_text(encoding="utf-8", errors="replace") if eng_log.exists() else ""
    startup_traces = [ln for ln in eng_txt.splitlines() if any(k in ln for k in ("STRATA_OWNED_PRICE", "PF_ALLOC", "expert cache", "CUDA1:", "--batch", "prefill"))]
    print(f"[R7_P{parallel}_TRACE] lines={len(startup_traces)}", flush=True)

    # 1. Brief concurrent OpenCode Lab tasks (direct tools)
    lab_prompts = [
        ("R7_512_PG", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) trạng thái `lab-pg`: role primary/replica và số kết nối active."),
        ("R7_512_INFRA", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) `lab-infra` Nginx `:18080/health` và HAProxy `:18081/health`."),
    ]
    if parallel >= 3:
        lab_prompts.append(("R7_512_LOG", "Dùng trực tiếp tool `read`, đọc `/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory/scratch/k2hw_p_log.txt` và nêu dịch vụ/mã lỗi."))
    oc_res = run_concurrent_lab_sessions(LAB_WORKSPACE, lab_prompts, cancel_index=None, wall_budget_s=900)
    oc_stops = [s.get("terminal_stop") for s in oc_res.get("sessions") or []]
    print(f"[R7_P{parallel}_OC] oc_stops={oc_stops} wall={oc_res.get('wall_clock_s')}s", flush=True)

    # 2. Mixed representative workload: 1 long (~485K actual prompt tokens) + (parallel-1) short independent concurrently
    p_long, f_long = build_reasoning_1m_prompt(485000, seed=977)
    p_s1 = "Phân tích ngắn gọn bằng tiếng Việt: khi PostgreSQL báo `ERR_PG_POOL_EXHAUSTED active=100 max=100`, cần kiểm tra 2 thông số/trạng thái nào trước tiên?"
    mixed_prompts = [("long_485k", p_long), ("short_pg", p_s1)]
    if parallel >= 3:
        p_s2 = "Phân tích ngắn gọn bằng tiếng Việt: vì sao Nginx trả HTTP 502 trong khi HAProxy backend vẫn UP?"
        mixed_prompts.append(("short_nginx", p_s2))
    res_mixed = post_concurrent_chats_monitored(
        mixed_prompts,
        engine_log_path=eng_log,
        child_pid=pid,
        timeout_s=3000,
        max_tokens=2048,
    )
    long_slot = res_mixed["slots"][0] if res_mixed.get("slots") else {}
    long_hits = {k: (v in (long_slot.get("content") or "")) for k, v in f_long.items() if k != "false_positive"}
    print(
        f"[R7_P{parallel}_MIXED] wall={res_mixed['wall_s']}s peak_ram={res_mixed['peak_global_ram_gib']}GiB "
        f"abort={res_mixed['safety_abort']} http={[s['http_status'] for s in res_mixed['slots']]} "
        f"tok={[s['usage'].get('prompt_tokens') for s in res_mixed['slots']]} long_hits={long_hits}",
        flush=True,
    )

    out = {
        "pre_snap": pre_snap,
        "parallel": parallel,
        "status": "COMPLETED",
        "switch": sw,
        "startup_traces": startup_traces,
        "oc_lab": oc_res,
        "mixed_workload": {"long_facts": f_long, "long_hits": long_hits, **res_mixed},
    }
    (OUT_DIR / out_name).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    finally:
        print("=== RESTORING PERMANENT 256K / PARALLEL=3 / P5000 AUTO BASELINE ===", flush=True)
        rp = restore_production_256k_p3(LAB_WORKSPACE)
        (OUT_DIR / "restore_256k_proof.json").write_text(json.dumps(rp, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_256K_COMPLETE", flush=True)
