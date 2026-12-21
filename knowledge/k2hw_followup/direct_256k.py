"""Direct Strata 256K capacity test (80K -> 120K -> 215K) with full GPU/RAM/KV telemetry."""
from __future__ import annotations

import json
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from knowledge.k2hw_eval.hw_runner import parse_engine_slice, read_eviction_counter, read_free_mib, read_vmstat


# VBIOS-calibrated thermal hard-stop thresholds (from nvidia-smi -q -d TEMPERATURE):
# GPU0 (RTX 2070 SUPER): Target=83C, MaxOp=88C, Slowdown=92C, Shutdown=95C -> stop at >=90C
# GPU1 (Quadro P5000):   Target=83C, Slowdown=96C, Shutdown=99C             -> stop at >=92C
GPU_TEMP_LIMITS_C = {0: 90, 1: 92}


def check_safety_thresholds(gpus: List[Dict[str, Any]], available_ram_mib: int) -> Optional[str]:
    for g in gpus:
        idx = int(g.get("idx", 0))
        limit = GPU_TEMP_LIMITS_C.get(idx, 90)
        if g.get("temp_c", 0) >= limit:
            return f"GPU{idx} temp={g.get('temp_c')}C >= {limit}C"
        thr = str(g.get("throttle") or "").lower()
        if "hw_thermal_slowdown" in thr and "not active" not in thr:
            return f"GPU{idx} hw_thermal_slowdown active"
    if available_ram_mib < 4096:
        return f"RAM available={available_ram_mib} MiB < 4096 MiB"
    return None


def extract_marker_accuracy(text: str, facts: Dict[str, str]) -> Dict[str, Any]:
    hits = {k: (v in text) for k, v in facts.items()}
    return {"matched": sum(1 for v in hits.values() if v), "total": len(facts), "hits": hits}


def count_tokens_strata(text: str) -> Optional[int]:
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8080/tokenize",
            data=json.dumps({"content": text}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode("utf-8"))
            toks = data.get("tokens")
            return len(toks) if isinstance(toks, list) else None
    except Exception:
        return None


def build_calibrated_corpus(target_tokens: int, seed: int) -> tuple[str, Dict[str, str], Optional[int]]:
    rng = random.Random(seed)
    facts = {
        "start": f"TRC-{rng.randint(10000, 99999)}",
        "middle": f"SID-{rng.randint(1000, 9999)}",
        "end": f"ERR-{rng.randint(50000, 59999)}",
    }
    noise_unit = "2026-12-21T12:00:00Z INFO gw-node-01 route=/api/v1/ping status=200 latency=4ms bytes=128\n"
    unit_tok = count_tokens_strata(noise_unit * 20)
    tok_per_line = (unit_tok / 20.0) if unit_tok else (len(noise_unit) / 3.8)
    n_lines = max(100, int((target_tokens - 150) / tok_per_line))
    half = n_lines // 2

    body = (
        f"START_EVENT: trace_id={facts['start']} host=lab-infra-01 status=DEGRADED\n"
        + (noise_unit * half)
        + f"MIDDLE_EVENT: blocking_session_id={facts['middle']} wait_type=ASYNC_NETWORK_IO\n"
        + (noise_unit * (n_lines - half))
        + f"END_EVENT: error_code={facts['end']} backend=hl7_api hrsp_5xx=17\n"
    )
    prompt = (
        "Đọc toàn bộ log dưới đây và trích xuất chính xác 3 giá trị: "
        "`trace_id` ở đầu log, `blocking_session_id` ở giữa log, và `error_code` ở cuối log. "
        "Trả lời ngắn gọn bằng tiếng Việt kèm 3 mã đó.\n\n"
        + body
    )
    actual_tok = count_tokens_strata(prompt)
    return prompt, facts, actual_tok


def run_direct_step(target_tokens: int, seed: int, engine_log_path: Path, timeout_s: int = 600) -> Dict[str, Any]:
    prompt, facts, tok_est = build_calibrated_corpus(target_tokens, seed)
    ev_before = read_eviction_counter(engine_log_path)
    vm_before = read_vmstat()
    ram_before = read_free_mib()

    time_series: List[Dict[str, Any]] = []
    stop_evt = threading.Event()
    safety_abort: Optional[str] = None

    def sampler():
        nonlocal safety_abort
        while not stop_evt.is_set():
            try:
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=index,temperature.gpu,utilization.gpu,memory.used,power.draw,clocks.sm,clocks_event_reasons.active",
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=5,
                )
                gpus = []
                for ln in out.strip().splitlines():
                    p = [x.strip() for x in ln.split(",")]
                    if len(p) >= 7:
                        gpus.append({
                            "idx": int(p[0]),
                            "temp_c": int(p[1]),
                            "util_pct": int(p[2]),
                            "mem_mib": int(p[3]),
                            "power_w": float(p[4]),
                            "sm_mhz": int(p[5]),
                            "throttle": p[6],
                        })
                ram_now = read_free_mib()
                time_series.append({"t": round(time.time(), 2), "gpus": gpus, "ram_avail_mib": ram_now.get("available_mib")})
                reason = check_safety_thresholds(gpus, ram_now.get("available_mib", 99999))
                if reason:
                    safety_abort = reason
            except Exception:
                pass
            stop_evt.wait(2.0)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    t0 = time.time()
    status_code = 0
    resp_json: Dict[str, Any] = {}
    err_msg = ""
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8080/v1/chat/completions",
            data=json.dumps({
                "model": "qwen4-35b-a3b-compact",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 1024,
            }).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            status_code = r.status
            resp_json = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        status_code = e.code
        err_msg = e.read().decode("utf-8", "replace")
    except Exception as e:
        err_msg = str(e)
    finally:
        stop_evt.set()
        th.join(timeout=5)

    wall_s = round(time.time() - t0, 2)
    ev_after = read_eviction_counter(engine_log_path)
    vm_after = read_vmstat()
    ram_after = read_free_mib()
    engine_slice = parse_engine_slice(engine_log_path, ev_before["line_count"])

    choice = ((resp_json.get("choices") or [{}])[0]) if isinstance(resp_json, dict) else {}
    msg = choice.get("message") or {}
    content = str(msg.get("content") or "")
    usage = resp_json.get("usage") or {}
    acc = extract_marker_accuracy(content, facts)

    return {
        "target_tokens": target_tokens,
        "tokenizer_est_tokens": tok_est,
        "http_status": status_code,
        "error": err_msg,
        "safety_abort_reason": safety_abort,
        "wall_clock_s": wall_s,
        "finish_reason": choice.get("finish_reason"),
        "usage": usage,
        "facts": facts,
        "accuracy": acc,
        "answer_text": content,
        "evictions_before": ev_before["evictions"],
        "evictions_after": ev_after["evictions"],
        "evictions_delta": (ev_after["evictions"] - ev_before["evictions"]) if (ev_before["evictions"] is not None and ev_after["evictions"] is not None) else None,
        "ram_before_mib": ram_before,
        "ram_after_mib": ram_after,
        "vmstat_delta": {k: vm_after.get(k, 0) - vm_before.get(k, 0) for k in ("pswpin", "pswpout", "pgmajfault")},
        "engine_slice": engine_slice,
        "time_series": time_series,
    }
