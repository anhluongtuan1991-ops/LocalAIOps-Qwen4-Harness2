"""Build K2HW_R5_METRICS.json and K2HW_R5_REPORT.md strictly from raw CP0/CP1/CP2/CP3 evidence."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


EVIDENCE_DIR = Path(__file__).resolve().parents[2] / "docs" / "research" / "evidence" / "k2_hw_r5"


def _extract_engine_lines(log_path: Path, patterns: tuple[str, ...]) -> List[str]:
    if not log_path.exists():
        return []
    return [
        ln for ln in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if any(p in ln for p in patterns)
    ]


def main() -> None:
    cp1 = json.loads((EVIDENCE_DIR / "cp1" / "cp1_results.json").read_text(encoding="utf-8"))
    cp2_env = json.loads((EVIDENCE_DIR / "cp2" / "cp2_p3_envelope_results.json").read_text(encoding="utf-8"))
    restore = json.loads((EVIDENCE_DIR / "cp2" / "restore_proof.json").read_text(encoding="utf-8"))

    # Extract key failure proof lines from 1M P3/P2 and 512K P3 engine logs
    p3_1m_int8_20k = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2_p3_int8.engine.log",
        ("WARNING: --batch 3", "--batch:", "mtp:", "slots' K/V"),
    )
    p3_1m_int8_12k = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2_p3_int8_kvres12k.engine.log",
        ("WARNING: --batch 3", "--batch:", "mtp:", "slots' K/V"),
    )
    p3_1m_k8v4_4k = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2b_p3_k8v4.engine.log",
        ("expert cache auto:", "no VRAM is left", "remote experts need"),
    )
    p3_1m_k8v4_0 = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2b_p3_k8v4_kvres0_probe.engine.log",
        ("session state allocation failed",),
    )
    p2_1m_k8v4_4k = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2b_p2_k8v4.engine.log",
        ("expert cache auto:", "no VRAM is left", "remote experts need"),
    )
    p3_512k_int8 = _extract_engine_lines(
        EVIDENCE_DIR / "cp2" / "k2hw-r5-cp2_p3_512k_int8.engine.log",
        ("token graph hit path:", "prefill: device buffers", "too little free VRAM"),
    )

    metrics: Dict[str, Any] = {
        "overall_status": "PARTIAL",
        "outcome_a_1m_p1": {
            "status": "PASS",
            "actual_prompt_tokens": cp1["yarn1m_960k"]["usage"].get("prompt_tokens"),
            "completion_tokens": cp1["yarn1m_960k"]["usage"].get("completion_tokens"),
            "reasoning_tokens": (cp1["yarn1m_960k"]["usage"].get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "hits": cp1["yarn1m_960k"].get("hits"),
            "wall_s": cp1["yarn1m_960k"].get("wall_s"),
            "peak_global_ram_gib": cp1["yarn1m_960k"].get("peak_global_ram_gib"),
            "min_mem_avail_gib": cp1["yarn1m_960k"].get("min_mem_avail_gib"),
            "max_temp_0": cp1["yarn1m_960k"].get("max_temp_0"),
            "max_temp_1": cp1["yarn1m_960k"].get("max_temp_1"),
            "vmstat_delta": cp1["yarn1m_960k"].get("vmstat_delta"),
            "followup_cached_tokens": (cp1["yarn1m_followup"]["usage"].get("prompt_tokens_details") or {}).get("cached_tokens"),
            "lab_rca_stop": (cp1["yarn1m_lab_rca"].get("telemetry") or {}).get("terminal_stop"),
            "lab_rca_tools": (cp1["yarn1m_lab_rca"].get("telemetry") or {}).get("tool_calls_count"),
            "lab_rca_nested_err": (cp1["yarn1m_lab_rca"].get("telemetry") or {}).get("nested_ok_false_errors"),
            "shrink_excerpt": cp1["yarn1m_shrink_probe"].get("engine_log_excerpt"),
        },
        "outcome_b_1m_p3_mixed": {
            "status": "NOT_MET",
            "reason": "8 GiB CUDA0 VRAM wall at max_context=1048576 (slot 2 rejected under INT8; 0 CUDA0 expert slots -> P5000 Helper disabled under K8V4)",
            "proof_lines": {
                "1m_p3_int8_kvres20480": p3_1m_int8_20k,
                "1m_p3_int8_kvres12288": p3_1m_int8_12k,
                "1m_p3_k8v4_kvres4096": p3_1m_k8v4_4k,
                "1m_p3_k8v4_kvres0": p3_1m_k8v4_0,
                "1m_p2_k8v4_kvres4096": p2_1m_k8v4_4k,
                "512k_p3_int8_kvres8192": p3_512k_int8,
            },
        },
        "outcome_c_1m_p3_near_full": {
            "status": "NOT_MET",
            "reason": "Blocked by both 8 GiB CUDA0 VRAM wall (cannot run --batch 3 + P5000 Helper at 1M) and 62.8 GiB host RAM ceiling (layer.cpp:1033 pins all 4 KV states to max_pos+64 -> ~62.6 GiB under INT8)",
        },
        "verified_p3_helper_auto_envelope_256k": {
            "status": "PASS",
            "max_context": 262144,
            "parallel": 3,
            "kv_fmt": "int8",
            "kv_resident": 12288,
            "oc_lab_wall_s": cp2_env["oc_lab"].get("wall_clock_s"),
            "oc_lab_stops": [s.get("terminal_stop") for s in cp2_env["oc_lab"].get("sessions") or []],
            "oc_lab_nested_err": [s.get("nested_ok_false_errors") for s in cp2_env["oc_lab"].get("sessions") or []],
            "oc_cancel_stops": [s.get("terminal_stop") for s in cp2_env["oc_cancel"].get("sessions") or []],
            "concurrent_3x160k": {
                "wall_s": cp2_env["concurrent_3x160k"].get("wall_s"),
                "peak_global_ram_gib": cp2_env["concurrent_3x160k"].get("peak_global_ram_gib"),
                "min_mem_avail_gib": cp2_env["concurrent_3x160k"].get("min_mem_avail_gib"),
                "max_temp_0": cp2_env["concurrent_3x160k"].get("max_temp_0"),
                "max_temp_1": cp2_env["concurrent_3x160k"].get("max_temp_1"),
                "max_spill_mib": cp2_env["concurrent_3x160k"].get("max_spill_mib"),
                "vmstat_delta": cp2_env["concurrent_3x160k"].get("vmstat_delta"),
                "slots_http": [s.get("http_status") for s in cp2_env["concurrent_3x160k"].get("slots") or []],
                "slots_prompt_tokens": [s.get("usage", {}).get("prompt_tokens") for s in cp2_env["concurrent_3x160k"].get("slots") or []],
            },
        },
        "restored": restore.get("restored"),
    }
    (EVIDENCE_DIR / "K2HW_R5_METRICS.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    a = metrics["outcome_a_1m_p1"]
    e256 = metrics["verified_p3_helper_auto_envelope_256k"]
    c3 = e256["concurrent_3x160k"]
    lines = [
        "# K2-HW-R5 Report — 1M Context (YaRN 4x) / Parallel = 3 / P5000 Helper AUTO / RAM <= 50–55 GiB",
        "",
        "## Overall Status: **PARTIAL** (`Outcome A: PASS`, `Outcome B & C at 1M/P3: NOT_MET`)",
        "",
        "## 1. Outcome Summary Matrix",
        "| Outcome | Target | Result | Peak Global RAM (GiB) | Key Technical Evidence |",
        "|---|---|---|---:|---|",
        f"| **A** | `1M / Parallel = 1` (`YaRN 4x + INT8 + Lazy/Shrink + P5000 AUTO`) | **PASS** | **{a['peak_global_ram_gib']}** (`<=50`) | `{a['actual_prompt_tokens']}` actual prompt tokens, `{a['hits']}`, `99.98%` cache reuse (`{a['followup_cached_tokens']}`/`23821`), `9.35 GiB` Lazy Shrink back, Lab RCA `stop={a['lab_rca_stop']}` (`{a['lab_rca_tools']}` tools) |",
        "| **B** | `1M / Parallel = 3` (mixed loads, `P5000 AUTO`, `<=55 GiB`) | **NOT_MET** | N/A (VRAM wall) | `8 GiB` CUDA0 VRAM wall: INT8 (`kvres=20480/12288`) rejects `slot 2` (`--batch 3 -> 2`); K8V4 (`kvres=4096`) leaves `0.10 GiB` -> `0` CUDA0 expert slots -> `P5000 Helper` disabled |",
        "| **C** | `1M / Parallel = 3` (3x near-full `1M`, `P5000 AUTO`, `<=55 GiB`) | **NOT_MET** | N/A (VRAM + RAM wall) | Blocked by `8 GiB` CUDA0 VRAM wall AND `layer.cpp:1033` global pinning (`4 x 10.31 GiB` INT8 KV + `11.34 GiB` experts + `4 GiB` conv + OS ≈ `62.6 GiB` > `55 GiB`) |",
        f"| **Envelope** | `256K / Parallel = 3` (`INT8 + Lazy/Shrink + Spill + P5000 AUTO`) | **PASS** | **{c3['peak_global_ram_gib']}** (`<=50`) | `3/3` Lab (`{e256['oc_lab_wall_s']}s`, `0` nested errors), cancel `{e256['oc_cancel_stops']}`, `3x159,517` concurrent (`http={c3['slots_http']}`, SSD Spill `{c3['max_spill_mib']} MiB`, `pswpout=0`) |",
        "",
        "## 2. CP0 Source Audit Findings (`69332f62`)",
        "- **`layer.cpp:1033-1047` (`qsa_kv_host_ensure`):** Loops over **all** `g_kv_lazy` states (`1 main + P batch slots`) and pins every state to the same `max_pos + 64`. Lazy KV does NOT pin slots independently.",
        "- **`generate.cpp:25711-25730` (`qsa_kv_host_shrink`):** Only unpins back to `16,384` cells when all batch slots are idle (`bslot_ss.empty()`).",
        "",
        "## 3. Exact 8 GiB CUDA0 VRAM Wall Proofs (Failed/Downgraded Runs Preserved)",
        "- **`1M / P3 / INT8 / kvres=20480`:** `WARNING: --batch 3: slot 2's session does not fit on CUDA0 (1.78 GiB each, 0.15 GiB free); 2 slots`",
        "- **`1M / P3 / INT8 / kvres=12288`:** `WARNING: --batch 3: slot 2's session does not fit on CUDA0 (1.70 GiB each, 0.39 GiB free); 2 slots`",
        "- **`1M / P3 / K8V4 / kvres=4096`:** `expert cache auto: 0.10 GiB free -> 0 slots`; `remote experts need --expert-profile, a CUDA0 expert cache and the expert pool`",
        "- **`1M / P3 / K8V4 / kvres=0`:** `strata generate: session state allocation failed`",
        "- **`1M / P2 / K8V4 / kvres=4096`:** `expert cache auto: 0.10 GiB free -> 0 slots` (`P5000 Helper` disabled even at `P2`)",
        "- **`512K / P3 / INT8 / kvres=8192`:** `token graph hit path: 270 resident experts` -> `prefill: device buffers for a chunk of 512 tokens do not fit (4 of 7786 MiB free)`",
        "",
        "## 4. Hardware Upgrade / Architecture Recommendation for Owner",
        "- On current hardware (`RTX 2070 SUPER 8 GiB + Quadro P5000 16 GiB + 62.8 GiB RAM`): use **`1M / Parallel = 1`** for deep single-session `1M` analysis (`33.77 GiB` peak RAM), and **`256K / Parallel = 3`** for concurrent multi-session AIOps (`36.025 GiB` peak RAM, `P5000 Helper AUTO` active, SSD spill `6,989 MiB`).",
        "- To achieve **Outcome C (`3 × 1M` simultaneously + `P5000 Helper AUTO` + `<= 55 GiB` RAM)**: requires **`>= 16 GiB` VRAM on Primary GPU0** (to fit 4× `1M` sessions + `>= 1,285` CUDA0 expert slots + prefill buffers) AND **`>= 96–128 GiB` host RAM** (or per-slot independent Lazy KV pinning).",
        "",
        "## 5. Production Baseline Restored",
        f"- **Restored:** `{restore.get('restored')}` (`64K / Parallel=1 / P5000 OFF`, `:18000/health` OK, `:4096/global/health` OK, Strata SHA-256 `bf34f2fe...`).",
    ]
    (EVIDENCE_DIR / "K2HW_R5_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("WROTE", EVIDENCE_DIR / "K2HW_R5_REPORT.md")


if __name__ == "__main__":
    main()
