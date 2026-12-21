"""End-to-end K2-HW-R orchestrator: 256K direct capacity (80K/120K/215K) + Parallel=1/2/3 + guaranteed restore."""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_followup.direct_256k import run_direct_step
from knowledge.k2hw_followup.parallel_runner import run_concurrent_opencode_with_cancel, run_direct_parallel
from knowledge.k2hw_followup.safe_switcher import (
    restore_production_64k_p1,
    switch_256k_kv_grow,
    switch_256k_kv_resident,
    switch_64k_parallel,
)
from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture

WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r_results")


def seed_inworkspace_log() -> Path:
    p = Path(WORKSPACE_DIR) / "scratch" / "k2hw_p_log.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        "2026-12-21T10:00:01Z INFO service=auth latency_ms=12 status=200\n"
        "2026-12-21T10:00:02Z ERROR service=billing code=ERR_PG_POOL_EXHAUSTED active=100 max=100\n"
        "2026-12-21T10:00:03Z INFO service=auth latency_ms=11 status=200\n",
        encoding="utf-8",
    )
    return p


def build_opencode_3_prompts(tag: str) -> List[tuple[str, str]]:
    seed_r1_nginx_fixture()
    seed_r2_mssql_fixture()
    log_p = seed_inworkspace_log()
    return [
        (f"{tag}_R1", TASKS["R1"]["prompt"]),
        (f"{tag}_R2", TASKS["R2"]["prompt"]),
        (
            f"{tag}_LOG",
            f"Đọc file `{log_p}` trong workspace và báo cáo chính xác dịch vụ bị lỗi, mã lỗi và thông số pool. Chỉ đọc file này.",
        ),
    ]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"

    try:
        if mode in ("all", "256k"):
            print("=== PHASE 1: 256K DIRECT CAPACITY (80K -> 120K -> 215K) ===", flush=True)
            sw_256 = switch_256k_kv_grow(WORKSPACE_DIR)
            eng_log = Path(sw_256["engine_log"])
            steps_256: List[Dict[str, Any]] = []
            for target_tok, seed in ((80000, 101), (120000, 202), (215000, 303)):
                print(f"[256K_DIRECT] target={target_tok}", flush=True)
                res = run_direct_step(target_tok, seed, eng_log, timeout_s=600)
                steps_256.append(res)
                es = res["engine_slice"]
                print(
                    f"[256K_DONE] target={target_tok} est={res['tokenizer_est_tokens']} "
                    f"prompt_tok={res['usage'].get('prompt_tokens')} http={res['http_status']} "
                    f"acc={res['accuracy']['matched']}/{res['accuracy']['total']} wall={res['wall_clock_s']}s "
                    f"kv_peak={es.get('kv_growth_peak')} abort={res['safety_abort_reason']}",
                    flush=True,
                )
                if res["safety_abort_reason"] or res["http_status"] != 200:
                    print("[256K_STOP_ARM] Halting remaining 256K steps due to safety/error.", flush=True)
                    break
                time.sleep(10)

            (OUT_DIR / "direct_256k.json").write_text(
                json.dumps({"switch_info": sw_256, "steps": steps_256}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        if mode in ("all", "256k_resident"):
            print("=== PHASE 1B: 256K KV-RESIDENT (PINNED RAM) DIRECT CAPACITY (80K -> 120K -> 215K) ===", flush=True)
            sw_res = switch_256k_kv_resident(WORKSPACE_DIR, resident_cells=20480)
            eng_log = Path(sw_res["engine_log"])
            steps_res: List[Dict[str, Any]] = []
            for target_tok, seed in ((80000, 101), (120000, 202), (215000, 303)):
                print(f"[256K_RES_DIRECT] target={target_tok}", flush=True)
                res = run_direct_step(target_tok, seed, eng_log, timeout_s=600)
                steps_res.append(res)
                es = res["engine_slice"]
                print(
                    f"[256K_RES_DONE] target={target_tok} est={res['tokenizer_est_tokens']} "
                    f"prompt_tok={res['usage'].get('prompt_tokens')} http={res['http_status']} "
                    f"acc={res['accuracy']['matched']}/{res['accuracy']['total']} wall={res['wall_clock_s']}s "
                    f"kv_peak={es.get('kv_growth_peak')} abort={res['safety_abort_reason']}",
                    flush=True,
                )
                if res["safety_abort_reason"] or res["http_status"] != 200:
                    print("[256K_RES_STOP_ARM] Halting remaining 256K-resident steps due to safety/error.", flush=True)
                    break
                time.sleep(10)

            (OUT_DIR / "direct_256k_resident.json").write_text(
                json.dumps({"switch_info": sw_res, "steps": steps_res}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        if mode in ("all", "parallel"):
            print("=== PHASE 2: PARALLEL=1 / 2 / 3 ON 64K KV-GROW ===", flush=True)
            par_list = [int(x) for x in sys.argv[2:]] if len(sys.argv) > 2 else [1, 2, 3]
            par_results: Dict[str, Any] = {}
            for p_n in par_list:
                time.sleep(15)
                print(f"[PARALLEL_SWITCH] P{p_n}", flush=True)
                sw_p = switch_64k_parallel(p_n, WORKSPACE_DIR)
                eng_log = Path(sw_p["engine_log"])

                direct_p = run_direct_parallel(p_n, eng_log)
                print(
                    f"[P{p_n}_DIRECT] wall={direct_p['suite_wall_s']}s overlaps={direct_p['pairwise_overlaps']} "
                    f"clean={direct_p['all_markers_clean']} agg_tok_s={direct_p['aggregate_decode_tok_s']} "
                    f"tasks_per_min={direct_p['tasks_per_min']}",
                    flush=True,
                )

                oc_prompts = build_opencode_3_prompts(f"P{p_n}")
                oc_p = run_concurrent_opencode_with_cancel(WORKSPACE_DIR, oc_prompts, cancel_index=None, wall_budget_s=600)
                stops = sum(1 for s in oc_p["sessions"] if s["terminal_stop"])
                print(f"[P{p_n}_OPENCODE] wall={oc_p['wall_clock_s']}s stops={stops}/3 timed_out={oc_p['timed_out']}", flush=True)

                cancel_test = None
                if p_n == 2:
                    cancel_prompts = build_opencode_3_prompts(f"P{p_n}_CANCEL")
                    cancel_test = run_concurrent_opencode_with_cancel(
                        WORKSPACE_DIR, cancel_prompts, cancel_index=0, cancel_after_s=4.0, wall_budget_s=600
                    )
                    c_stops = [s["terminal_stop"] for s in cancel_test["sessions"]]
                    print(f"[P{p_n}_CANCEL_ISOLATION] stops={c_stops} wall={cancel_test['wall_clock_s']}s", flush=True)

                par_results[f"P{p_n}"] = {
                    "switch_info": sw_p,
                    "direct_parallel": direct_p,
                    "opencode_concurrent": oc_p,
                    "cancel_isolation": cancel_test,
                }
                (OUT_DIR / f"parallel_P{p_n}.json").write_text(
                    json.dumps(par_results[f"P{p_n}"], indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

                # Stop advancing to P3 if P2 failed cleanliness or timed out
                if p_n == 2 and (not direct_p["all_markers_clean"] or oc_p["timed_out"] or stops < 2):
                    print("[PARALLEL_STOP] P2 did not pass cleanly; halting P3.", flush=True)
                    break
    finally:
        print("=== PHASE 3: RESTORE 64K / PARALLEL=1 / P5000 OFF ===", flush=True)
        restored = restore_production_64k_p1(WORKSPACE_DIR)
        (OUT_DIR / "restore_proof.json").write_text(json.dumps(restored, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
