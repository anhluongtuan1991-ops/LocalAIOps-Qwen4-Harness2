"""K2-HW-R4 orchestrator: P5000 max Helper (auto), 512K/1M context ramp, and unblocked Parallel=2/3."""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_followup.direct_256k import run_direct_step
from knowledge.k2hw_followup.parallel_runner import run_direct_parallel
from knowledge.k2hw_followup.run_followup import build_opencode_3_prompts
from knowledge.k2hw_followup.safe_switcher import (
    BACKUP_CFG_PATH,
    STRATA_STATE_DIR,
    restore_production_64k_p1,
    set_flag,
    start_strata_profile,
)
from knowledge.k2hw_r3.run_r3 import CANDIDATE_EXE, CUDA12_LIB, run_deterministic_probe
from knowledge.k2hw_r4.lab_runner import run_concurrent_lab_sessions, run_lab_session
from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture

WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r4_results")


def switch_r4_candidate(
    tag: str,
    parallel: int = 1,
    ctx: int = 65536,
    helper_arg: str = "",
    kv_resident: int = 0,
    use_candidate_bin: bool = True,
) -> Dict[str, Any]:
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    if use_candidate_bin:
        cfg["exe"] = CANDIDATE_EXE
    args = list(cfg["args"])
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", str(ctx))
    if kv_resident > 0:
        args = [a for a in args if a != "--kv-grow"]
        args = set_flag(args, "--kv-resident", str(kv_resident))
    if helper_arg:
        args = set_flag(args, "--expert-cache-device1", helper_arg)
        cfg["env"] = dict(
            cfg.get("env") or {},
            CUDA_VISIBLE_DEVICES="0,1",
            CUDA_DEVICE_ORDER="PCI_BUS_ID",
            LD_LIBRARY_PATH=CUDA12_LIB,
        )
    elif use_candidate_bin:
        cfg["env"] = dict(cfg.get("env") or {}, LD_LIBRARY_PATH=CUDA12_LIB)

    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["gpu_roles"] = {"0": "main", "1": "off"}
    cfg["gpu"] = 0
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r4-{tag}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r4-{tag}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")
    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=ctx, workspace_dir=WORKSPACE_DIR)
    info["engine_log"] = cfg["log"]
    return info


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"

    try:
        if mode in ("all", "helper_max"):
            print("=== R4 PHASE 1: P5000 MAX HELPER (auto) vs HELPER OFF (UNBLOCKED LAB) ===", flush=True)
            for tag, h_arg in (("helper_off", ""), ("helper_auto", "auto")):
                print(f"[R4_HELPER] {tag} arg={h_arg or 'none'}", flush=True)
                try:
                    sw = switch_r4_candidate(tag, parallel=1, ctx=65536, helper_arg=h_arg, kv_resident=0, use_candidate_bin=True)
                except Exception as e:
                    print(f"[R4_HELPER_FAIL] {tag} err={e}", flush=True)
                    (OUT_DIR / f"{tag}.json").write_text(json.dumps({"status": "FAILED", "error": str(e)}, indent=2), encoding="utf-8")
                    continue

                eng_log = Path(sw["engine_log"])
                det = run_deterministic_probe(tag)
                runs: List[Dict[str, Any]] = []
                for wid, task_key in (("W1_R1", "R1"), ("W2_R2", "R2")):
                    fix = seed_r1_nginx_fixture() if task_key == "R1" else seed_r2_mssql_fixture()
                    res = run_lab_session(tag, wid, WORKSPACE_DIR, TASKS[task_key]["prompt"], eng_log, wall_budget_s=600)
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
                        f"[R4_HELPER_RUN] {tag} {wid} stop={tel['terminal_stop']} wall={res['wall_clock_s']}s "
                        f"dec={es.get('avg_decode_tok_s')} exp_hit={es.get('avg_expert_hit_pct')}% "
                        f"T0={max_t0}C T1={max_t1}C U1={max_u1}% M1={max_m1}MiB abort={res['safety_abort_reason']}",
                        flush=True,
                    )
                    if res["safety_abort_reason"]:
                        break

                log_txt = eng_log.read_text(encoding="utf-8", errors="replace") if eng_log.exists() else ""
                cuda1_lines = [ln for ln in log_txt.splitlines() if "CUDA1" in ln or "expert cache" in ln.lower()][:20]
                (OUT_DIR / f"{tag}.json").write_text(
                    json.dumps({"switch_info": sw, "det_probe": det, "cuda1_lines": cuda1_lines, "runs": runs}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                time.sleep(15)

        if mode in ("all", "ctx_ramp"):
            print("=== R4 PHASE 2: CONTEXT RAMP 512K -> 1M (KV-RESIDENT 20480, P5000 AUTO, P1) ===", flush=True)
            for ctx_len, target_tok, seed in ((524288, 380000, 404), (1048576, 750000, 505)):
                tag = f"ctx_{ctx_len}"
                print(f"[R4_CTX] ctx={ctx_len} target_input={target_tok}", flush=True)
                try:
                    sw = switch_r4_candidate(tag, parallel=1, ctx=ctx_len, helper_arg="auto", kv_resident=20480, use_candidate_bin=True)
                except Exception as e:
                    print(f"[R4_CTX_BLOCKED] ctx={ctx_len} err={e}", flush=True)
                    (OUT_DIR / f"{tag}.json").write_text(json.dumps({"ctx": ctx_len, "status": "BLOCKED", "error": str(e)}, indent=2), encoding="utf-8")
                    break

                eng_log = Path(sw["engine_log"])
                res = run_direct_step(target_tok, seed, eng_log, timeout_s=1800)
                pt = (res.get("usage") or {}).get("prompt_tokens")
                print(
                    f"[R4_CTX_DONE] ctx={ctx_len} http={res['http_status']} prompt_tok={pt} "
                    f"acc={res['accuracy']['matched']}/{res['accuracy']['total']} wall={res['wall_clock_s']}s "
                    f"abort={res['safety_abort_reason']}",
                    flush=True,
                )
                (OUT_DIR / f"{tag}.json").write_text(json.dumps({"switch_info": sw, "direct": res}, indent=2, ensure_ascii=False), encoding="utf-8")
                if res["safety_abort_reason"] or res["http_status"] != 200:
                    break
                time.sleep(15)

        if mode in ("all", "parallel_2_3"):
            print("=== R4 PHASE 3: PARALLEL=2 & PARALLEL=3 (64K KV-RESIDENT 20480, P5000 AUTO, UNBLOCKED LAB) ===", flush=True)
            for p_n in (2, 3):
                time.sleep(15)
                tag = f"res_p{p_n}"
                print(f"[R4_PAR] P{p_n}", flush=True)
                try:
                    sw = switch_r4_candidate(tag, parallel=p_n, ctx=65536, helper_arg="auto", kv_resident=20480, use_candidate_bin=True)
                except Exception as e:
                    print(f"[R4_PAR_FAIL] P{p_n} err={e}", flush=True)
                    (OUT_DIR / f"{tag}.json").write_text(json.dumps({"parallel": p_n, "status": "FAILED", "error": str(e)}, indent=2), encoding="utf-8")
                    break

                eng_log = Path(sw["engine_log"])
                direct_p = run_direct_parallel(p_n, eng_log)
                oc_prompts = build_opencode_3_prompts(f"R4_P{p_n}")
                oc_p = run_concurrent_lab_sessions(WORKSPACE_DIR, oc_prompts, cancel_index=None, wall_budget_s=900)
                stops = sum(1 for s in oc_p["sessions"] if s["terminal_stop"])
                print(
                    f"[R4_PAR_DONE] P{p_n} direct_wall={direct_p['suite_wall_s']}s agg_tok_s={direct_p['aggregate_decode_tok_s']} "
                    f"oc_stops={stops}/3 oc_wall={oc_p['wall_clock_s']}s timed_out={oc_p['timed_out']}",
                    flush=True,
                )
                cancel_test = None
                if stops >= 2 and not oc_p["timed_out"]:
                    c_prompts = build_opencode_3_prompts(f"R4_P{p_n}_CANCEL")
                    cancel_test = run_concurrent_lab_sessions(WORKSPACE_DIR, c_prompts, cancel_index=0, cancel_after_s=4.0, wall_budget_s=900)
                    print(f"[R4_PAR_CANCEL] P{p_n} stops={[s['terminal_stop'] for s in cancel_test['sessions']]}", flush=True)

                (OUT_DIR / f"{tag}.json").write_text(
                    json.dumps({"switch_info": sw, "direct": direct_p, "opencode": oc_p, "cancel": cancel_test}, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
                if p_n == 2 and (not direct_p["all_markers_clean"] or oc_p["timed_out"] or stops < 2):
                    break
    finally:
        print("=== RESTORING 64K / PARALLEL=1 / P5000 OFF ===", flush=True)
        restored = restore_production_64k_p1(WORKSPACE_DIR)
        (OUT_DIR / "restore_proof.json").write_text(json.dumps(restored, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
