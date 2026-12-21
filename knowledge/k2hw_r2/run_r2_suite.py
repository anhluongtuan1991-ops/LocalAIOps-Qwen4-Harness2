"""Orchestrator for K2-HW-R2: Phase B (P5000 Helper) and Phase C (Parallel=2/3 + KV Resident)."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_followup.parallel_runner import run_concurrent_opencode_with_cancel, run_direct_parallel
from knowledge.k2hw_followup.run_followup import build_opencode_3_prompts
from knowledge.k2hw_followup.safe_switcher import restore_production_64k_p1
from knowledge.k2hw_r2.r2_runner import (
    run_opencode_with_active_guard,
    switch_64k_kv_resident_parallel,
    switch_64k_p5000_helper,
    switch_64k_p5000_peer_device,
)
from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture

WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r2_results")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"

    try:
        if mode in ("all", "helper"):
            print("=== PHASE B: P5000 NATIVE HELPER EXPERT CACHE (NO LAYER SPLIT) ===", flush=True)
            helper_results: List[Dict[str, Any]] = []
            for slots in (1024, 2048):
                print(f"[HELPER_SWITCH] slots={slots}", flush=True)
                try:
                    sw_h = switch_64k_p5000_helper(slots, WORKSPACE_DIR)
                except Exception as e:
                    print(f"[HELPER_BLOCKED] slots={slots} err={e}", flush=True)
                    helper_results.append({"slots": slots, "status": "BLOCKED", "error": str(e)})
                    break

                eng_log = Path(sw_h["engine_log"])
                startup_lines = eng_log.read_text(encoding="utf-8", errors="replace").splitlines()[:120] if eng_log.exists() else []
                runs: List[Dict[str, Any]] = []
                arm_aborted = False

                for wid, task_key in (("W1_R1", "R1"), ("W2_R2", "R2")):
                    fix = seed_r1_nginx_fixture() if task_key == "R1" else seed_r2_mssql_fixture()
                    res = run_opencode_with_active_guard(
                        f"HELPER_{slots}", wid, WORKSPACE_DIR, TASKS[task_key]["prompt"], eng_log, wall_budget_s=600
                    )
                    res["fixture"] = fix
                    runs.append(res)
                    ts = res["time_series"]
                    max_t0 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 0), default=0)
                    max_t1 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 1), default=0)
                    max_m1 = max((g["mem_mib"] for x in ts for g in x["gpus"] if g["idx"] == 1), default=0)
                    tel = res["telemetry"]
                    es = res["engine_slice"]
                    print(
                        f"[HELPER_{slots}_{wid}] stop={tel['terminal_stop']} wall={res['wall_clock_s']}s "
                        f"dec={es.get('avg_decode_tok_s')} exp_hit={es.get('avg_expert_hit_pct')}% "
                        f"T0={max_t0}C T1={max_t1}C VRAM1={max_m1}MiB abort={res['safety_abort_reason']}",
                        flush=True,
                    )
                    if res["safety_abort_reason"]:
                        arm_aborted = True
                        break

                helper_results.append({
                    "slots": slots,
                    "switch_info": sw_h,
                    "startup_log_head": startup_lines,
                    "runs": runs,
                    "arm_aborted": arm_aborted,
                })
                (OUT_DIR / f"helper_{slots}.json").write_text(
                    json.dumps(helper_results[-1], indent=2, ensure_ascii=False), encoding="utf-8"
                )
                if arm_aborted or any(
                    max((g["temp_c"] for x in r["time_series"] for g in x["gpus"] if g["idx"] == 1), default=0) >= 80
                    for r in runs
                ):
                    print(f"[HELPER_STOP] Stopping helper scaling after slots={slots} due to thermal threshold.", flush=True)
                    break
                time.sleep(20)

        if mode in ("all", "peer"):
            print("=== PHASE B2: P5000 NATIVE --peer-device 1 (NO LAYER SPLIT) ===", flush=True)
            try:
                sw_peer = switch_64k_p5000_peer_device(WORKSPACE_DIR)
                eng_log = Path(sw_peer["engine_log"])
                startup_lines = eng_log.read_text(encoding="utf-8", errors="replace").splitlines()[:120] if eng_log.exists() else []
                runs_peer = []
                for wid, task_key in (("W1_R1", "R1"), ("W2_R2", "R2")):
                    fix = seed_r1_nginx_fixture() if task_key == "R1" else seed_r2_mssql_fixture()
                    res = run_opencode_with_active_guard(
                        "PEER_DEV1", wid, WORKSPACE_DIR, TASKS[task_key]["prompt"], eng_log, wall_budget_s=600
                    )
                    res["fixture"] = fix
                    runs_peer.append(res)
                    if res["safety_abort_reason"]:
                        break
                (OUT_DIR / "peer_device1.json").write_text(
                    json.dumps({"status": "RUN", "switch_info": sw_peer, "startup_log_head": startup_lines, "runs": runs_peer}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception as e:
                print(f"[PEER_DEVICE1_BLOCKED] err={e}", flush=True)
                eng_log = Path("/home/anhlt/.local/state/strata/launch/k2hw-r2-peer-device1.engine.log")
                tail = eng_log.read_text(encoding="utf-8", errors="replace").splitlines()[-40:] if eng_log.exists() else []
                (OUT_DIR / "peer_device1.json").write_text(
                    json.dumps({"status": "BLOCKED", "error": str(e), "engine_log_tail": tail}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )

        if mode in ("all", "parallel_res"):
            print("=== PHASE C: PARALLEL=2 / 3 + 64K KV-RESIDENT 20480 (P5000 OFF) ===", flush=True)
            for p_n in (2, 3):
                time.sleep(15)
                print(f"[PAR_RES_SWITCH] P{p_n} + kv-resident 20480", flush=True)
                try:
                    sw_p = switch_64k_kv_resident_parallel(p_n, WORKSPACE_DIR, resident_cells=20480)
                except Exception as e:
                    print(f"[PAR_RES_BLOCKED] P{p_n} err={e}", flush=True)
                    (OUT_DIR / f"par_res_P{p_n}.json").write_text(
                        json.dumps({"parallel": p_n, "status": "BLOCKED", "error": str(e)}, indent=2), encoding="utf-8"
                    )
                    break

                eng_log = Path(sw_p["engine_log"])
                startup_lines = eng_log.read_text(encoding="utf-8", errors="replace").splitlines()[:120] if eng_log.exists() else []
                direct_p = run_direct_parallel(p_n, eng_log)
                print(
                    f"[PAR_RES_P{p_n}_DIRECT] wall={direct_p['suite_wall_s']}s clean={direct_p['all_markers_clean']} "
                    f"agg_tok_s={direct_p['aggregate_decode_tok_s']} tasks_min={direct_p['tasks_per_min']}",
                    flush=True,
                )

                oc_prompts = build_opencode_3_prompts(f"RES_P{p_n}")
                oc_p = run_concurrent_opencode_with_cancel(WORKSPACE_DIR, oc_prompts, cancel_index=None, wall_budget_s=600)
                stops = sum(1 for s in oc_p["sessions"] if s["terminal_stop"])
                print(f"[PAR_RES_P{p_n}_OPENCODE] wall={oc_p['wall_clock_s']}s stops={stops}/3 timed_out={oc_p['timed_out']}", flush=True)

                cancel_test = None
                if p_n == 2 and stops >= 2 and not oc_p["timed_out"]:
                    cancel_prompts = build_opencode_3_prompts(f"RES_P{p_n}_CANCEL")
                    cancel_test = run_concurrent_opencode_with_cancel(
                        WORKSPACE_DIR, cancel_prompts, cancel_index=0, cancel_after_s=4.0, wall_budget_s=600
                    )
                    print(
                        f"[PAR_RES_P{p_n}_CANCEL] stops={[s['terminal_stop'] for s in cancel_test['sessions']]} wall={cancel_test['wall_clock_s']}s",
                        flush=True,
                    )

                out_obj = {
                    "parallel": p_n,
                    "switch_info": sw_p,
                    "startup_log_head": startup_lines,
                    "direct_parallel": direct_p,
                    "opencode_concurrent": oc_p,
                    "cancel_isolation": cancel_test,
                }
                (OUT_DIR / f"par_res_P{p_n}.json").write_text(json.dumps(out_obj, indent=2, ensure_ascii=False), encoding="utf-8")

                if p_n == 2 and (not direct_p["all_markers_clean"] or oc_p["timed_out"] or stops < 2):
                    print("[PAR_RES_STOP] P2+kv-resident did not reach >=2/3 stops cleanly; halting P3.", flush=True)
                    break
    finally:
        print("=== RESTORING 64K / PARALLEL=1 / P5000 OFF ===", flush=True)
        restored = restore_production_64k_p1(WORKSPACE_DIR)
        (OUT_DIR / "restore_proof.json").write_text(json.dumps(restored, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
