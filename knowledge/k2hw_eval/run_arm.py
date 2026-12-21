"""Execute K2-HW workloads for a single Arm (A, B, C, or D)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture
from knowledge.k2hw_eval.hw_runner import run_hw_trial
from knowledge.k2hw_eval.long_fixtures import LONG_PROMPTS, seed_long_120k, seed_long_220k
from knowledge.k2hw_eval.switch_strata import restore_baseline, switch_to_arm

WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
OUT_ROOT = Path("/data/aiops-qwen4/k1_eval/k2hw_results")


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: run_arm.py <A|B|C|D|RESTORE>")
        sys.exit(2)

    arm = sys.argv[1].upper()
    if arm == "RESTORE":
        res = restore_baseline(WORKSPACE_DIR)
        print("RESTORE_OK:", json.dumps(res, ensure_ascii=False))
        return

    arm_dir = OUT_ROOT / f"arm_{arm}"
    traces_dir = arm_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)

    if arm == "A":
        engine_log = Path("/home/anhlt/.local/state/strata/launch/compact-64k.engine.log")
        switch_info = {"arm": "A", "mode": "live_64k_baseline_no_restart", "engine_log": str(engine_log)}
        workloads = ["W1_R1", "W2_R2", "W3_LONG_120K"]
    else:
        switch_info = switch_to_arm(arm, WORKSPACE_DIR)
        engine_log = Path(switch_info["engine_log"])
        workloads = ["W1_R1", "W2_R2", "W3_LONG_120K", "W4_NEAR_220K"]

    (arm_dir / "switch_info.json").write_text(json.dumps(switch_info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[ARM_{arm}_READY] log={engine_log}", flush=True)

    runs: List[Dict[str, Any]] = []
    for wid in workloads:
        if wid == "W1_R1":
            fix = seed_r1_nginx_fixture()
            prompt = TASKS["R1"]["prompt"]
            budget = 600
        elif wid == "W2_R2":
            fix = seed_r2_mssql_fixture()
            prompt = TASKS["R2"]["prompt"]
            budget = 600
        elif wid == "W3_LONG_120K":
            fix = seed_long_120k()
            prompt = LONG_PROMPTS["W3_LONG_120K"]
            budget = 900
        elif wid == "W4_NEAR_220K":
            fix = seed_long_220k()
            prompt = LONG_PROMPTS["W4_NEAR_220K"]
            budget = 1200
        else:
            raise ValueError(wid)

        print(f"[START] Arm {arm} | {wid}", flush=True)
        res = run_hw_trial(arm, wid, WORKSPACE_DIR, prompt, engine_log, wall_clock_budget_s=budget)
        res["fixture"] = fix
        (traces_dir / f"{wid}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")

        row = {k: v for k, v in res.items() if k != "raw_messages_sanitized"}
        runs.append(row)
        tel = res["telemetry"]
        es = res["engine_slice"]
        print(
            f"[DONE] Arm {arm} | {wid} | stop={tel['terminal_stop']} finish={tel['last_finish']} "
            f"wall={res['wall_clock_s']}s evict_delta={res['evictions_delta']} max_ctx={es.get('max_prompt_tokens')} "
            f"prefill_ms={es.get('total_prefill_ms')} decode_tok_s={es.get('avg_decode_tok_s')} "
            f"kv_peak={es.get('kv_growth_peak')} exp_hit={es.get('avg_expert_hit_pct')}% "
            f"gpu_peaks={res['gpu_peaks']} vmstat={res['vmstat_delta']}",
            flush=True,
        )

    (arm_dir / "summary.json").write_text(json.dumps({"arm": arm, "switch_info": switch_info, "runs": runs}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"ARM_{arm}_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
