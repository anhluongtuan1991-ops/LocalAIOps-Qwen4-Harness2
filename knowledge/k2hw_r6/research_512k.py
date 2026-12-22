"""K2-HW-R6 Priority 2: Bounded 512K / Parallel=3 / P5000 Helper AUTO R&D (restores 256K/P3/AUTO)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from knowledge.k2hw_followup.safe_switcher import restore_production_256k_p3
from knowledge.k2hw_r4.lab_runner import run_concurrent_lab_sessions
from knowledge.k2hw_r5.run_r5 import (
    build_reasoning_1m_prompt,
    find_strata_child_pid,
    post_concurrent_chats_monitored,
    sample_system_snapshot,
    switch_r5_candidate,
)

LAB_WORKSPACE = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r6_512k")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pre_snap = sample_system_snapshot(find_strata_child_pid())
    print(f"[R6_512K_PRE] ram_used={pre_snap['mem'].get('GlobalUsedGiB')}GiB", flush=True)

    sw: Dict[str, Any] | None = None
    startup_err = ""
    try:
        sw = switch_r5_candidate(
            "r6_512k_kv4096_r704",
            parallel=3,
            ctx=524288,
            kv_fmt="int8",
            kv_resident=4096,
            conv_cache_mib=4096,
            spill_mib=16384,
            vram_reserve_mib=704,
            prefill=512,
            lazy=True,
            shrink=True,
            yarn=True,
            helper_arg="auto",
        )
        print(f"[R6_512K_READY] pid={sw['child_pid']} ram={sw['startup_snapshot']['mem'].get('GlobalUsedGiB')}GiB", flush=True)
    except Exception as e:
        startup_err = str(e)
        print(f"[R6_512K_STARTUP_FAIL] {startup_err}", flush=True)

    if not sw:
        (OUT_DIR / "r6_512k_results.json").write_text(
            json.dumps({"pre_snap": pre_snap, "status": "STARTUP_FAILED", "error": startup_err}, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return

    eng_log = Path(sw["engine_log"])
    pid = sw["child_pid"]

    # 1. Brief 3-session concurrent OpenCode Lab smoke (direct tools)
    lab_prompts = [
        ("R6_512_PG", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) trạng thái `lab-pg`: role primary/replica và số kết nối active."),
        ("R6_512_INFRA", "Dùng trực tiếp tool `bash` (`python3 -m runtime.inventory exec ...`), kiểm tra nhanh (read-only) `lab-infra` Nginx `:18080/health` và HAProxy `:18081/health`."),
        ("R6_512_LOG", "Dùng trực tiếp tool `read`, đọc `/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory/scratch/k2hw_p_log.txt` và nêu dịch vụ/mã lỗi."),
    ]
    oc_res = run_concurrent_lab_sessions(LAB_WORKSPACE, lab_prompts, cancel_index=None, wall_budget_s=600)
    oc_stops = [s.get("terminal_stop") for s in oc_res.get("sessions") or []]
    print(f"[R6_512K_OC] oc_stops={oc_stops} wall={oc_res.get('wall_clock_s')}s", flush=True)

    # 2. Mixed representative workload: 1 long (~485K actual input tokens) + 2 short independent requests
    p_long, f_long = build_reasoning_1m_prompt(485000, seed=912)
    p_s1 = "Phân tích ngắn gọn bằng tiếng Việt: khi PostgreSQL báo `ERR_PG_POOL_EXHAUSTED active=100 max=100`, cần kiểm tra 2 thông số/trạng thái nào trước tiên?"
    p_s2 = "Phân tích ngắn gọn bằng tiếng Việt: vì sao Nginx trả HTTP 502 trong khi HAProxy backend vẫn UP?"
    res_mixed = post_concurrent_chats_monitored(
        [("long_485k", p_long), ("short_pg", p_s1), ("short_nginx", p_s2)],
        engine_log_path=eng_log,
        child_pid=pid,
        timeout_s=2400,
        max_tokens=2048,
    )
    long_slot = res_mixed["slots"][0] if res_mixed.get("slots") else {}
    long_hits = {k: (v in (long_slot.get("content") or "")) for k, v in f_long.items() if k != "false_positive"}
    print(
        f"[R6_512K_MIXED] wall={res_mixed['wall_s']}s peak_ram={res_mixed['peak_global_ram_gib']}GiB "
        f"abort={res_mixed['safety_abort']} http={[s['http_status'] for s in res_mixed['slots']]} "
        f"tok={[s['usage'].get('prompt_tokens') for s in res_mixed['slots']]} long_hits={long_hits}",
        flush=True,
    )

    out = {
        "pre_snap": pre_snap,
        "status": "COMPLETED",
        "switch": sw,
        "oc_lab_3": oc_res,
        "mixed_workload": {"long_facts": f_long, "long_hits": long_hits, **res_mixed},
    }
    (OUT_DIR / "r6_512k_results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    finally:
        print("=== RESTORING PERMANENT 256K / PARALLEL=3 / P5000 AUTO BASELINE ===", flush=True)
        rp = restore_production_256k_p3(LAB_WORKSPACE)
        (OUT_DIR / "restore_256k_proof.json").write_text(json.dumps(rp, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_256K_COMPLETE", flush=True)
