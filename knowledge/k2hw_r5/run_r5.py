"""K2-HW-R5 Runner: 1M Context (YaRN 4x) / Lazy KV + Shrink / SSD Spill / Parallel 1-3."""
from __future__ import annotations

import copy
import json
import os
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from knowledge.k2hw_eval.hw_runner import parse_engine_slice, read_vmstat
from knowledge.k2hw_followup.safe_switcher import (
    BACKUP_CFG_PATH,
    STRATA_STATE_DIR,
    restore_production_64k_p1,
    set_flag,
    start_strata_profile,
)
from knowledge.k2hw_r3.run_r3 import CANDIDATE_EXE, CUDA12_LIB
from knowledge.k2hw_r4.lab_runner import run_concurrent_lab_sessions, run_lab_session

WORKSPACE_DIR = "/data/aiops-qwen4/k1_eval/arms/arm_b_skills_memory"
SPILL_DIR = Path("/data/aiops-qwen4/k1_eval/r5_spill_test")
OUT_DIR = Path("/data/aiops-qwen4/k1_eval/k2hw_r5_results")

GPU_TEMP_LIMITS_C = {0: 90, 1: 92}
MIN_MEM_AVAIL_MIB = 7987  # ~7.8 GiB safety floor -> global used <= 55.0 GiB on 62.78 GiB host


def read_proc_meminfo() -> Dict[str, int]:
    fields = {}
    wanted = {
        "MemTotal", "MemAvailable", "MemFree", "Cached",
        "SReclaimable", "Unevictable", "Mlocked", "SwapTotal", "SwapFree",
    }
    try:
        for ln in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            k = ln.split(":", 1)[0].strip()
            if k in wanted:
                v = int(ln.split(":", 1)[1].strip().split()[0])  # KiB
                fields[k] = v
    except Exception:
        pass
    if "MemTotal" in fields and "MemAvailable" in fields:
        fields["GlobalUsedKiB"] = fields["MemTotal"] - fields["MemAvailable"]
        fields["GlobalUsedGiB"] = round(fields["GlobalUsedKiB"] / (1024 * 1024), 3)
        fields["MemAvailGiB"] = round(fields["MemAvailable"] / (1024 * 1024), 3)
    return fields


def find_strata_child_pid() -> Optional[int]:
    try:
        out = subprocess.check_output(["pgrep", "-f", "strata --serve"], text=True, timeout=3)
        pids = [int(x.strip()) for x in out.strip().splitlines() if x.strip().isdigit()]
        return pids[-1] if pids else None
    except Exception:
        return None


def read_smaps_rollup(pid: Optional[int]) -> Dict[str, int]:
    if not pid:
        return {}
    p = Path(f"/proc/{pid}/smaps_rollup")
    out: Dict[str, int] = {}
    try:
        for ln in p.read_text(encoding="utf-8").splitlines():
            parts = ln.split()
            if len(parts) >= 2 and parts[0].rstrip(":") in ("Rss", "Pss", "Locked", "Swap"):
                out[parts[0].rstrip(":")] = int(parts[1])
    except Exception:
        pass
    return out


def sample_system_snapshot(strata_pid: Optional[int]) -> Dict[str, Any]:
    mem = read_proc_meminfo()
    gpus = []
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=index,temperature.gpu,utilization.gpu,memory.used,power.draw,pcie.link.gen.current",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=5,
        )
        for ln in out.strip().splitlines():
            p = [x.strip() for x in ln.split(",")]
            if len(p) >= 6:
                gpus.append({
                    "idx": int(p[0]),
                    "temp_c": int(p[1]),
                    "util_pct": int(p[2]),
                    "mem_mib": int(p[3]),
                    "power_w": float(p[4]),
                    "pcie_gen": int(p[5]),
                })
    except Exception:
        pass
    smaps = read_smaps_rollup(strata_pid)
    spill_bytes = sum(f.stat().st_size for f in SPILL_DIR.rglob("*") if f.is_file()) if SPILL_DIR.exists() else 0
    return {
        "t": round(time.time(), 2),
        "mem": mem,
        "gpus": gpus,
        "smaps_kib": smaps,
        "spill_bytes": spill_bytes,
    }


def check_r5_safety(snap: Dict[str, Any]) -> Optional[str]:
    mem = snap.get("mem") or {}
    avail_kib = mem.get("MemAvailable", 999999999)
    if avail_kib < MIN_MEM_AVAIL_MIB * 1024:
        return f"RAM_SAFETY_FLOOR_BREACH: MemAvailable={avail_kib/1024:.1f} MiB < {MIN_MEM_AVAIL_MIB} MiB (GlobalUsed={mem.get('GlobalUsedGiB')} GiB)"
    for g in snap.get("gpus") or []:
        lim = GPU_TEMP_LIMITS_C.get(g["idx"], 90)
        if g["temp_c"] >= lim:
            return f"THERMAL_LIMIT: GPU{g['idx']} temp={g['temp_c']}C >= {lim}C"
    return None


def switch_r5_candidate(
    tag: str,
    *,
    parallel: int = 1,
    ctx: int = 1048576,
    kv_fmt: str = "int8",
    kv_resident: int = 20480,
    conv_cache_mib: int = 4096,
    spill_mib: int = 16384,
    lazy: bool = True,
    shrink: bool = True,
    yarn: bool = True,
    helper_arg: str = "auto",
) -> Dict[str, Any]:
    SPILL_DIR.mkdir(parents=True, exist_ok=True)
    cfg = copy.deepcopy(json.loads(BACKUP_CFG_PATH.read_text(encoding="utf-8")))
    cfg["exe"] = CANDIDATE_EXE
    args = list(cfg["args"])
    args = set_flag(args, "--spec", "3")
    args = set_flag(args, "--spec-long-ctx", "3072")
    args = set_flag(args, "--max-context", str(ctx))
    args = set_flag(args, "--kv", kv_fmt)
    if kv_resident > 0:
        args = [a for a in args if a != "--kv-grow"]
        args = set_flag(args, "--kv-resident", str(kv_resident))
    args = set_flag(args, "--conversation-cache-mib", str(conv_cache_mib))
    args = set_flag(args, "--conversation-cache-slots", "12")
    args = set_flag(args, "--conversation-cache-min-tokens", "2000")
    args = set_flag(args, "--conversation-spill-dir", str(SPILL_DIR))
    args = set_flag(args, "--conversation-spill-mib", str(spill_mib))
    if helper_arg:
        args = set_flag(args, "--expert-cache-device1", helper_arg)
    if yarn and ctx > 262144:
        scale = max(2, ctx // 262144)
        args = set_flag(args, "--rope-scaling", "yarn")
        args = set_flag(args, "--rope-scale", str(scale))
        args = set_flag(args, "--yarn-orig-ctx", "262144")

    cfg["env"] = dict(
        cfg.get("env") or {},
        CUDA_VISIBLE_DEVICES="0,1" if helper_arg else "0",
        CUDA_DEVICE_ORDER="PCI_BUS_ID",
        LD_LIBRARY_PATH=CUDA12_LIB,
        STRATA_KV_HOST_LAZY="1" if lazy else "0",
        STRATA_KV_HOST_SHRINK="1" if shrink else "0",
    )
    cfg["args"] = args
    cfg["args_written"] = list(args)
    cfg["args_derived"] = list(args)
    cfg["gpu_roles"] = {"0": "main", "1": "helper" if helper_arg else "off"}
    cfg["gpu"] = 0
    cfg["log"] = str(STRATA_STATE_DIR / f"k2hw-r5-{tag}.engine.log")
    cfg_path = STRATA_STATE_DIR / f"k2hw-r5-{tag}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1) + "\n", encoding="utf-8")

    info = start_strata_profile(cfg_path, parallel=parallel, expected_ctx=ctx, workspace_dir=WORKSPACE_DIR)
    child_pid = find_strata_child_pid()
    argv_actual = ""
    if child_pid:
        try:
            argv_actual = Path(f"/proc/{child_pid}/cmdline").read_bytes().replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
        except Exception:
            pass

    info["child_pid"] = child_pid
    info["argv_actual"] = argv_actual
    info["engine_log"] = cfg["log"]
    info["kv_fmt"] = kv_fmt
    info["lazy"] = lazy
    info["shrink"] = shrink
    info["startup_snapshot"] = sample_system_snapshot(child_pid)
    return info


def restore_production_baseline() -> Dict[str, Any]:
    return restore_production_64k_p1(workspace_dir=WORKSPACE_DIR)


def build_reasoning_1m_prompt(target_tokens: int, seed: int) -> Tuple[str, Dict[str, str]]:
    """Build a near-full context prompt with conflicting/distant facts across start, middle, and end."""
    rng = random.Random(seed)
    facts = {
        "trace_id": f"TRC-{rng.randint(10000, 99999)}",
        "override_host": f"db-shard-{rng.randint(10, 99)}",
        "root_error": f"ERR_POOL_EXHAUSTED_{rng.randint(100, 999)}",
        "false_positive": f"WARN_CACHE_MISS_{rng.randint(100, 999)}",
    }
    noise_unit = "2026-12-22T01:00:00Z INFO gw-node-01 route=/api/v1/ping status=200 latency=4ms bytes=128\n"
    tok_per_line = len(noise_unit) / 1.85
    n_lines = max(200, int((target_tokens - 400) / tok_per_line))
    half = n_lines // 2

    body = (
        f"[START_CLUSTER_LOG] trace_id={facts['trace_id']} svc=auth-proxy status=DEGRADED "
        f"initial_suspect=redis_timeout note='Wait for config override in middle segment before concluding.'\n"
        + (noise_unit * half)
        + f"[MIDDLE_CONFIG_AUDIT] trace_id={facts['trace_id']} override_active_db={facts['override_host']} "
        f"false_positive_alert={facts['false_positive']} (explicitly marked NON-CAUSAL distractor; "
        f"actual causal link requires correlating {facts['override_host']} with end-of-log pool saturation).\n"
        + (noise_unit * (n_lines - half))
        + f"[END_DB_TELEMETRY] host={facts['override_host']} error_code={facts['root_error']} "
        f"active_conn=250 max_conn=250 wait_ms=18400 cascading_to=auth-proxy\n"
    )
    prompt = (
        "Đọc toàn bộ log dài dưới đây và thực hiện phân tích nguyên nhân gốc (RCA) bằng tiếng Việt:\n"
        "1. Nêu chính xác `trace_id` ở đầu log.\n"
        "2. Giải thích vì sao `redis_timeout` và cảnh báo ở giữa log không phải nguyên nhân gốc, và nêu tên `override_active_db` ở giữa log.\n"
        "3. Kết nối dữ kiện giữa đầu, giữa và cuối log để nêu `error_code` thực sự ở cuối log và cơ chế lan truyền lỗi tới `auth-proxy`.\n\n"
        + body
    )
    return prompt, facts


def post_chat_monitored(
    messages: List[Dict[str, str]],
    *,
    engine_log_path: Path,
    child_pid: Optional[int],
    timeout_s: int = 2400,
    max_tokens: int = 2048,
) -> Dict[str, Any]:
    vm_before = read_vmstat()
    log_off = engine_log_path.stat().st_size if engine_log_path.exists() else 0
    stop_evt = threading.Event()
    series: List[Dict[str, Any]] = []
    abort_reason: Optional[str] = None

    def sampler():
        nonlocal abort_reason
        while not stop_evt.is_set():
            snap = sample_system_snapshot(child_pid)
            series.append(snap)
            ab = check_r5_safety(snap)
            if ab and not abort_reason:
                abort_reason = ab
                stop_evt.set()
                break
            stop_evt.wait(1.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    t0 = time.time()
    payload = json.dumps({
        "model": "qwen4-35b-a3b-compact",
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8080/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    http_status = 0
    resp_json: Dict[str, Any] = {}
    err_txt = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            http_status = resp.status
            resp_json = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        http_status = e.code
        err_txt = e.read().decode("utf-8", errors="replace")
    except Exception as e:
        err_txt = str(e)
    finally:
        stop_evt.set()
        th.join(timeout=5)

    wall_s = round(time.time() - t0, 2)
    vm_after = read_vmstat()
    vm_delta = {k: vm_after.get(k, 0) - vm_before.get(k, 0) for k in vm_before}
    new_log = ""
    if engine_log_path.exists():
        with open(engine_log_path, "r", encoding="utf-8", errors="replace") as fh:
            fh.seek(log_off)
            new_log = fh.read()

    msg = ((resp_json.get("choices") or [{}])[0].get("message") or {})
    return {
        "http_status": http_status,
        "wall_s": wall_s,
        "usage": resp_json.get("usage") or {},
        "content": msg.get("content") or "",
        "reasoning_content": msg.get("reasoning_content") or "",
        "error": err_txt,
        "safety_abort": abort_reason,
        "vmstat_delta": vm_delta,
        "engine_slice": parse_engine_slice(engine_log_path, log_off),
        "engine_log_excerpt": [ln for ln in new_log.splitlines() if any(k in ln for k in ("lazy", "unpinned", "spill", "CUDA1", "slot"))][:30],
        "peak_global_ram_gib": max((s["mem"].get("GlobalUsedGiB", 0) for s in series), default=0),
        "min_mem_avail_gib": min((s["mem"].get("MemAvailGiB", 999) for s in series), default=0),
        "peak_strata_rss_gib": round(max(((s.get("smaps_kib") or {}).get("Rss", 0) for s in series), default=0) / (1024 * 1024), 3),
        "peak_strata_locked_gib": round(max(((s.get("smaps_kib") or {}).get("Locked", 0) for s in series), default=0) / (1024 * 1024), 3),
        "max_temp_0": max((g["temp_c"] for s in series for g in s["gpus"] if g["idx"] == 0), default=0),
        "max_temp_1": max((g["temp_c"] for s in series for g in s["gpus"] if g["idx"] == 1), default=0),
        "max_spill_mib": round(max((s.get("spill_bytes", 0) for s in series), default=0) / (1024 * 1024), 2),
        "samples_count": len(series),
    }


def run_cp1() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # 1. Baseline 256K native RoPE short/medium RCA for matched quality comparison
    print("[CP1] Step 1: 256K Native RoPE matched short prompt", flush=True)
    sw_base = switch_r5_candidate("cp1_base256k", parallel=1, ctx=262144, kv_fmt="int8", yarn=False)
    p_short, f_short = build_reasoning_1m_prompt(24000, seed=101)
    res_base_short = post_chat_monitored(
        [{"role": "user", "content": p_short}],
        engine_log_path=Path(sw_base["engine_log"]),
        child_pid=sw_base["child_pid"],
    )
    print(f"[CP1_BASE256K] http={res_base_short['http_status']} tok={res_base_short['usage'].get('prompt_tokens')} peak_ram={res_base_short['peak_global_ram_gib']}GiB", flush=True)

    # 2. Switch to YaRN 1M + Lazy KV + Shrink + SSD Spill (P1)
    print("[CP1] Step 2: YaRN 1M (P1, INT8, Lazy+Shrink, Spill)", flush=True)
    sw_1m = switch_r5_candidate("cp1_yarn1m_p1", parallel=1, ctx=1048576, kv_fmt="int8", yarn=True, lazy=True, shrink=True)
    eng_log = Path(sw_1m["engine_log"])

    # 2a. Matched short prompt on YaRN 1M + follow-up reuse
    res_yarn_short = post_chat_monitored(
        [{"role": "user", "content": p_short}],
        engine_log_path=eng_log,
        child_pid=sw_1m["child_pid"],
    )
    res_yarn_followup = post_chat_monitored(
        [
            {"role": "user", "content": p_short},
            {"role": "assistant", "content": res_yarn_short["content"]},
            {"role": "user", "content": "Tóm tắt ngắn gọn trong 2 câu: host nào là nguyên nhân gốc và mã lỗi gì?"},
        ],
        engine_log_path=eng_log,
        child_pid=sw_1m["child_pid"],
    )
    print(
        f"[CP1_YARN_SHORT] http={res_yarn_short['http_status']} tok={res_yarn_short['usage'].get('prompt_tokens')} "
        f"followup_cached={((res_yarn_followup['usage'].get('prompt_tokens_details') or {}).get('cached_tokens'))} "
        f"peak_ram={res_yarn_short['peak_global_ram_gib']}GiB",
        flush=True,
    )

    # 2b. Unseen Lab AIOps RCA task via OpenCode on YaRN 1M (P1)
    lab_task = (
        "Thực hiện điều tra sự cố Lab (read-only) trên `lab-pg` và `lab-infra`: "
        "kiểm tra kết nối/trạng thái dịch vụ và báo cáo ngắn gọn nguyên nhân bất thường nếu có."
    )
    res_lab_1m = run_lab_session(
        "r5_cp1",
        "R5_LAB_RCA",
        WORKSPACE_DIR,
        lab_task,
        eng_log,
        wall_budget_s=600,
    )
    lab_tel = res_lab_1m.get("telemetry") or {}
    print(
        f"[CP1_LAB_RCA] stop={lab_tel.get('terminal_stop')} tools={lab_tel.get('tool_calls_count')} "
        f"nested_err={lab_tel.get('nested_ok_false_errors')}",
        flush=True,
    )

    # 2c. Near-full 1M YaRN extrapolation + multi-hop RCA (~960K actual prompt tokens)
    p_960k, f_960k = build_reasoning_1m_prompt(960000, seed=707)
    res_960k = post_chat_monitored(
        [{"role": "user", "content": p_960k}],
        engine_log_path=eng_log,
        child_pid=sw_1m["child_pid"],
        timeout_s=3000,
    )
    hits_960k = {k: (v in res_960k["content"]) for k, v in f_960k.items() if k != "false_positive"}
    print(
        f"[CP1_960K] http={res_960k['http_status']} tok={res_960k['usage'].get('prompt_tokens')} "
        f"hits={hits_960k} wall={res_960k['wall_s']}s peak_ram={res_960k['peak_global_ram_gib']}GiB abort={res_960k['safety_abort']}",
        flush=True,
    )

    # 2d. Shrink check after idle/short request
    time.sleep(5)
    p_tiny = "Trả lời ngắn gọn: 2 + 2 = ?"
    res_shrink_probe = post_chat_monitored(
        [{"role": "user", "content": p_tiny}],
        engine_log_path=eng_log,
        child_pid=sw_1m["child_pid"],
    )
    print(f"[CP1_SHRINK_PROBE] peak_ram={res_shrink_probe['peak_global_ram_gib']}GiB locked={res_shrink_probe['peak_strata_locked_gib']}GiB", flush=True)

    out = {
        "base256k_switch": sw_base,
        "base256k_short": {"facts": f_short, **res_base_short},
        "yarn1m_switch": sw_1m,
        "yarn1m_short": {"facts": f_short, **res_yarn_short},
        "yarn1m_followup": res_yarn_followup,
        "yarn1m_lab_rca": res_lab_1m,
        "yarn1m_960k": {"facts": f_960k, "hits": hits_960k, **res_960k},
        "yarn1m_shrink_probe": res_shrink_probe,
    }
    (OUT_DIR / "cp1_results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "cp1"
    try:
        if mode == "cp1":
            run_cp1()
    finally:
        print("=== RESTORING PRODUCTION 64K / P1 / P5000 OFF ===", flush=True)
        rp = restore_production_baseline()
        (OUT_DIR / "restore_proof.json").write_text(json.dumps(rp, indent=2, ensure_ascii=False), encoding="utf-8")
        print("RESTORE_COMPLETE", flush=True)
