"""Orchestrate the 6 isolated 64K K2-R trials (R1, R2 x arm0_baseline, arm_b_skills_memory, arm4_full)."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2r_eval.fixtures import TASKS, seed_r1_nginx_fixture, seed_r2_mssql_fixture
from knowledge.k2r_eval.runner import OpenCodeClient, run_isolated_trial

ARMS_ROOT = Path("/data/aiops-qwen4/k1_eval/arms")
OUT_ROOT = Path("/data/aiops-qwen4/k1_eval/k2r_results")
TRACES_DIR = OUT_ROOT / "traces"

ARMS = ["arm0_baseline", "arm_b_skills_memory", "arm4_full"]
TASK_IDS = ["R1", "R2"]


def sha256_file(path: Path) -> str:
    if not path.exists() or not path.is_file():
        return "MISSING"
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def capture_live_proof(label: str) -> Dict[str, Any]:
    """Capture timestamped SHA-256 & runtime proof of Portal Live and active configs."""
    files = {
        "portal_live_AGENTS_md": Path("/data/aiops-qwen4/workspace/portal_live/AGENTS.md"),
        "portal_live_LongTermMEMORY_md": Path("/data/aiops-qwen4/workspace/portal_live/LongTermMEMORY.md"),
        "portal_live_systemprompt_md": Path("/data/aiops-qwen4/workspace/portal_live/systemprompt.md"),
        "portal_live_opencode_json": Path("/data/aiops-qwen4/workspace/portal_live/opencode.json"),
        "harness_active_systemprompt_md": Path("/data/aiops-qwen4/harness_active/systemprompt.md"),
        "harness_active_LongTermMEMORY_md": Path("/data/aiops-qwen4/harness_active/LongTermMEMORY.md"),
        "harness_library_INDEX_md": Path("/data/aiops-qwen4/harness_library/aiops/INDEX.md"),
        "strata_compact_64k_json": Path("/home/anhlt/.local/state/strata/launch/compact-64k.json"),
        "opencode_global_json": Path("/home/anhlt/.config/opencode/opencode.json"),
    }
    hashes = {
        k: {"path": str(p), "bytes": p.stat().st_size if p.exists() else 0, "sha256": sha256_file(p)}
        for k, p in files.items()
    }
    ps_out = subprocess.check_output("ps -eo pid,etimes,cmd | grep -E 'strata|opencode|web_server' | grep -v grep", shell=True, text=True)
    gpu_out = subprocess.check_output("nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader", shell=True, text=True)
    ram_out = subprocess.check_output("free -m", shell=True, text=True)
    return {
        "label": label,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "deployed_app_sha": subprocess.check_output(["git", "-C", "/data/aiops-qwen4/app", "rev-parse", "HEAD"], text=True).strip(),
        "file_hashes": hashes,
        "processes": ps_out.strip().splitlines(),
        "gpu": gpu_out.strip().splitlines(),
        "ram_free_m": ram_out.strip().splitlines(),
    }


def ensure_arm_b() -> None:
    """Create isolated arm_b_skills_memory = arm2_memory_only + 22 skills from arm1_skills_only (no candidate_experiences)."""
    arm_b = ARMS_ROOT / "arm_b_skills_memory"
    arm1 = ARMS_ROOT / "arm1_skills_only"
    arm2 = ARMS_ROOT / "arm2_memory_only"
    if arm_b.exists():
        shutil.rmtree(arm_b)
    shutil.copytree(arm2, arm_b)
    skills_dst = arm_b / ".opencode" / "skills"
    if skills_dst.exists():
        shutil.rmtree(skills_dst)
    shutil.copytree(arm1 / ".opencode" / "skills", skills_dst)
    exp_dir = arm_b / "candidate_experiences"
    if exp_dir.exists():
        shutil.rmtree(exp_dir)


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    TRACES_DIR.mkdir(parents=True, exist_ok=True)

    resume = "--resume" in sys.argv
    if not resume:
        ensure_arm_b()
        before_proof = capture_live_proof("before_k2r_6runs")
        (OUT_ROOT / "BEFORE_BASELINE_PROOF.json").write_text(json.dumps(before_proof, indent=2, ensure_ascii=False), encoding="utf-8")

    # Verify skill discovery counts across the 3 arms
    skill_counts: Dict[str, int] = {}
    for arm in ARMS:
        arm_dir = str(ARMS_ROOT / arm)
        client = OpenCodeClient("http://127.0.0.1:4096", arm_dir)
        st, sk = client.request("GET", "/skill", timeout=15)
        skill_counts[arm] = len(sk) if (st == 200 and isinstance(sk, list)) else -1
    print("PREFLIGHT_SKILLS:", skill_counts, flush=True)

    runs: List[Dict[str, Any]] = []
    for task_id in TASK_IDS:
        prompt = TASKS[task_id]["prompt"]
        for arm in ARMS:
            trace_file = TRACES_DIR / f"{task_id}_{arm}.json"
            if resume and trace_file.exists():
                cached = json.loads(trace_file.read_text(encoding="utf-8"))
                row = {k: v for k, v in cached.items() if k != "raw_messages_sanitized"}
                row["trace_file"] = str(trace_file)
                runs.append(row)
                print(f"[RESUME_SKIP] {task_id} x {arm} | sid={cached.get('session_id')}", flush=True)
                continue

            fixture_info = seed_r1_nginx_fixture() if task_id == "R1" else seed_r2_mssql_fixture()
            print(f"[START] {task_id} x {arm} | fixture={json.dumps(fixture_info, ensure_ascii=False)}", flush=True)
            t0 = time.time()
            result = run_isolated_trial(
                task_id=task_id,
                arm_id=arm,
                workspace_dir=str(ARMS_ROOT / arm),
                prompt=prompt,
                wall_clock_budget_s=900,
                poll_interval_s=2.0,
            )
            result["fixture_proof"] = fixture_info
            trace_file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

            # Compact summary row without raw_messages_sanitized
            row = {k: v for k, v in result.items() if k != "raw_messages_sanitized"}
            row["trace_file"] = str(trace_file)
            runs.append(row)

            tel = result["telemetry"]
            print(
                f"[DONE] {task_id} x {arm} | sid={result['session_id']} | "
                f"stop={tel['terminal_stop']} finish={tel['last_finish']} timed_out={result['timed_out']} | "
                f"wall={result['wall_clock_s']}s perm_wait={result['perm_wait_s']}s | "
                f"tools={tel['tool_calls_count']} nat_err={tel['native_tool_errors']} nested_err={tel['nested_ok_false_errors']} retries={tel['retries']} | "
                f"tokens={tel['tokens']}",
                flush=True,
            )

    after_proof = capture_live_proof("after_k2r_6runs")
    (OUT_ROOT / "AFTER_BASELINE_PROOF.json").write_text(json.dumps(after_proof, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = {
        "preflight_skills": skill_counts,
        "runs": runs,
    }
    (OUT_ROOT / "k2r_summary_6_runs.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("ALL_6_RUNS_FINISHED", flush=True)


if __name__ == "__main__":
    main()
