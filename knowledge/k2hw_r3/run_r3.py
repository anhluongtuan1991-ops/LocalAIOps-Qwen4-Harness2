"""K2-HW-R3: Isolated Q4S Helper candidate Gate B & Gate C (RAM + Parallel=2/3) suite."""
from __future__ import annotations

import copy
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_followup.parallel_runner import run_concurrent_opencode_with_cancel, run_direct_parallel
from knowledge.k2hw_followup.run_followup import build_opencode_3_prompts
from knowledge.k2hw_followup.safe_switcher import (
    BACKUP_CFG_PATH,
    STRATA_STATE_DIR,
    restore_production_64k_p1,
    set_flag,
    start_strata_profile,
)
from knowledge.k2hw_r2.r2_runner import run_opencode_with_active_guard
from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture

CANDIDATE_EXE = "/data/aiops-qwen4/k2hw_r3_build/Strata/engine/build_k2hw_r3/strata"
CUDA12_LIB = "/home/anhlt/.local/share/strata/components/shapes/q4_lite/engine/0.1.84-linux-x86_64-cuda-cuda12"
WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r3_results")


def switch_candidate(
    tag: str,
    parallel: int = 1,
    ctx: int = 65536,
    helper_slots: int = 0,
    kv_resident: int = 0,
) -> Dict[str, Any]:
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    cfg["exe"] = CANDIDATE_EXE
    args = list(cfg["args"])
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", str(ctx))
    if kv_resident > 0:
        args = [a for a in args if a != "--kv-grow"]
        args = set_flag(args, "--kv-resident", str(kv_resident))
    if helper_slots > 0:
        args = set_flag(args, "--expert-cache-device1", str(helper_slots))
        cfg["env"] = dict(
            cfg.get("env") or {},
            CUDA_VISIBLE_DEVICES="0,1",
            CUDA_DEVICE_ORDER="PCI_BUS_ID",
            LD_LIBRARY_PATH=CUDA12_LIB,
        )
    else:
        cfg["env"] = dict(cfg.get("env") or {}, LD_LIBRARY_PATH=CUDA12_LIB)

    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["gpu_roles"] = {"0": "main", "1": "off"}
    cfg["gpu"] = 0
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r3-{tag}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r3-{tag}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=ctx, workspace_dir=WORKSPACE_DIR)
    info["engine_log"] = cfg["log"]
    return info


def run_deterministic_probe(tag: str) -> Dict[str, Any]:
    req = urllib.request.Request(
        "http://127.0.0.1:8080/v1/chat/completions",
        data=json.dumps({
            "model": "qwen4-35b-a3b-compact",
            "messages": [{"role": "user", "content": "Tính chính xác 37 * 43 + 19 = ? Trả lời ngắn gọn bằng tiếng Việt."}],
            "temperature": 0.0,
            "seed": 42,
            "max_tokens": 128,
        }).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.loads(r.read().decode("utf-8"))
    choice = (body.get("choices") or [{}])[0]
    return {
        "tag": tag,
        "wall_s": round(time.time() - t0, 3),
        "finish_reason": choice.get("finish_reason"),
        "content": (choice.get("message") or {}).get("content"),
        "usage": body.get("usage"),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "gate_b"
    helper_list = (("helper_off", 0), ("helper_1024", 1024), ("helper_2048", 2048), ("helper_4096", 4096))
    if mode == "gate_b_2048":
        helper_list = (("helper_2048", 2048), ("helper_4096", 4096))

    try:
        if mode in ("all", "gate_b", "gate_b_2048"):
            print("=== GATE B: CANDIDATE HELPER OFF vs ON (1024 / 2048 / 4096) ===", flush=True)
            gate_b_results: Dict[str, Any] = {}
            for tag, slots in helper_list:
                print(f"[GATE_B_SWITCH] {tag} slots={slots}", flush=True)
                try:
                    sw = switch_candidate(tag, parallel=1, ctx=65536, helper_slots=slots, kv_resident=0)
                except Exception as e:
                    print(f"[GATE_B_FAIL] {tag} err={e}", flush=True)
                    gate_b_results[tag] = {"status": "FAILED", "error": str(e)}
                    if slots > 0:
                        break
                    continue

                eng_log = Path(sw["engine_log"])
                det = run_deterministic_probe(tag)
                print(f"[GATE_B_DET] {tag} det={det['content']!r} wall={det['wall_s']}s", flush=True)

                runs: List[Dict[str, Any]] = []
                arm_aborted = False
                for wid, task_key in (("W1_R1", "R1"), ("W2_R2", "R2")):
                    fix = seed_r1_nginx_fixture() if task_key == "R1" else seed_r2_mssql_fixture()
                    res = run_opencode_with_active_guard(
                        tag, wid, WORKSPACE_DIR, TASKS[task_key]["prompt"], eng_log, wall_budget_s=600
                    )
                    res["fixture"] = fix
                    runs.append(res)
                    ts = res["time_series"]
                    max_t0 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 0), default=0)
                    max_t1 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 1), default=0)
                    max_u1 = max((g["util_pct"] for x in ts for g in x["gpus"] if g["idx"] == 1), default=0)
                    max_m1 = max((g["mem_mib"] for x in ts for g in x["gpus"] if g["idx"] == 1), default=0)
                    tel = res["telemetry"]
                    es = res["engine_slice"]
                    print(
                        f"[GATE_B_RUN] {tag} {wid} stop={tel['terminal_stop']} wall={res['wall_clock_s']}s "
                        f"dec={es.get('avg_decode_tok_s')} exp_hit={es.get('avg_expert_hit_pct')}% "
                        f"T0={max_t0}C T1={max_t1}C U1={max_u1}% M1={max_m1}MiB abort={res['safety_abort_reason']}",
                        flush=True,
                    )
                    if res["safety_abort_reason"]:
                        arm_aborted = True
                        break

                log_txt = eng_log.read_text(encoding="utf-8", errors="replace") if eng_log.exists() else ""
                remote_lines = [ln for ln in log_txt.splitlines() if "CUDA1" in ln or "remote" in ln.lower() or "helper" in ln.lower()][-30:]
                gate_b_results[tag] = {
                    "slots": slots,
                    "switch_info": sw,
                    "det_probe": det,
                    "runs": runs,
                    "arm_aborted": arm_aborted,
                    "cuda1_log_lines": remote_lines,
                }
                (OUT_DIR / f"gate_b_{tag}.json").write_text(
                    json.dumps(gate_b_results[tag], indent=2, ensure_ascii=False), encoding="utf-8"
                )
                if arm_aborted or any(
                    max((g["temp_c"] for x in r["time_series"] for g in x["gpus"] if g["idx"] == 1), default=0) >= 89
                    for r in runs
                ):
                    print(f"[GATE_B_THERMAL_STOP] Stopping Helper scaling after {tag}.", flush=True)
                    break
                time.sleep(15)

        if mode in ("all", "gate_c"):
            print("=== GATE C: CANDIDATE HELPER + KV-RESIDENT + PARALLEL=2/3 ===", flush=True)
            best_slots = int(sys.argv[2]) if len(sys.argv) > 2 else 2048
            for p_n in (2, 3):
                time.sleep(15)
                tag = f"helper_{best_slots}_res_p{p_n}"
                print(f"[GATE_C_SWITCH] {tag}", flush=True)
                try:
                    sw_c = switch_candidate(tag, parallel=p_n, ctx=65536, helper_slots=best_slots, kv_resident=20480)
                except Exception as e:
                    print(f"[GATE_C_FAIL] {tag} err={e}", flush=True)
                    (OUT_DIR / f"gate_c_p{p_n}.json").write_text(json.dumps({"error": str(e)}, indent=2), encoding="utf-8")
                    break

                eng_log = Path(sw_c["engine_log"])
                direct_p = run_direct_parallel(p_n, eng_log)
                oc_prompts = build_opencode_3_prompts(f"R3_P{p_n}")
                oc_p = run_concurrent_opencode_with_cancel(WORKSPACE_DIR, oc_prompts, cancel_index=None, wall_budget_s=600)
                stops = sum(1 for s in oc_p["sessions"] if s["terminal_stop"])
                print(
                    f"[GATE_C_DONE] P{p_n} direct_wall={direct_p['suite_wall_s']}s clean={direct_p['all_markers_clean']} "
                    f"agg_tok_s={direct_p['aggregate_decode_tok_s']} oc_stops={stops}/3 oc_wall={oc_p['wall_clock_s']}s",
                    flush=True,
                )
                cancel_test = None
                if p_n == 2 and stops >= 2 and not oc_p["timed_out"]:
                    c_prompts = build_opencode_3_prompts(f"R3_P{p_n}_CANCEL")
                    cancel_test = run_concurrent_opencode_with_cancel(
                        WORKSPACE_DIR, c_prompts, cancel_index=0, cancel_after_s=4.0, wall_budget_s=600
                    )
                    print(f"[GATE_C_CANCEL] stops={[s['terminal_stop'] for s in cancel_test['sessions']]}", flush=True)

                (OUT_DIR / f"gate_c_p{p_n}.json").write_text(
                    json.dumps({"switch_info": sw_c, "direct": direct_p, "opencode": oc_p, "cancel": cancel_test}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                if p_n == 2 and (not direct_p["all_markers_clean"] or oc_p["timed_out"] or stops < 2):
                    print("[GATE_C_STOP] P2 did not reach >=2/3 stops cleanly; halting P3.", flush=True)
                    break
    finally:
        print("=== RESTORING 64K / PARALLEL=1 / P5000 OFF ===", flush=True)
        restored = restore_production_64k_p1(WORKSPACE_DIR)
        (OUT_DIR / "restore_proof.json").write_text(json.dumps(restored, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
