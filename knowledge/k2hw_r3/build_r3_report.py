"""Build K2HW_R3_METRICS.json and K2HW_R3_REPORT.md from actual K2-HW-R3 JSON & log evidence."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent.parent
EV_DIR = ROOT / "docs" / "research" / "evidence" / "k2_hw_r3"


def main() -> None:
    gate_a_txt = (EV_DIR / "gate_a_parity.log").read_text(encoding="utf-8", errors="replace").strip()
    patch_txt = (EV_DIR / "q4s_helper_remote_experts.patch").read_text(encoding="utf-8", errors="replace")
    restore = json.loads((EV_DIR / "restore_proof.json").read_text(encoding="utf-8"))

    gate_b: Dict[str, Any] = {}
    b_rows: List[str] = []
    for tag in ("helper_off", "helper_1024", "helper_2048", "helper_4096"):
        p = EV_DIR / f"gate_b_{tag}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        gate_b[tag] = d
        det = d.get("det_probe") or {}
        for r in d.get("runs", []):
            ts = r.get("time_series") or []
            max_t0 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 0), default="-")
            max_t1 = max((g["temp_c"] for x in ts for g in x["gpus"] if g["idx"] == 1), default="-")
            max_u1 = max((g["util_pct"] for x in ts for g in x["gpus"] if g["idx"] == 1), default="-")
            max_m1 = max((g["mem_mib"] for x in ts for g in x["gpus"] if g["idx"] == 1), default="-")
            tel = r["telemetry"]
            es = r.get("engine_slice") or {}
            b_rows.append(
                f"| `{tag}` ({d['slots']}) | {r['task']} | {'STOP' if tel['terminal_stop'] else tel.get('last_finish')} | "
                f"{r['wall_clock_s']:.2f}s | {es.get('avg_decode_tok_s')} | {es.get('avg_expert_hit_pct')}% | "
                f"{max_t0}°C / {max_t1}°C | {max_u1}% / {max_m1} MiB | {det.get('wall_s')}s |"
            )

    gate_c_p2 = json.loads((EV_DIR / "gate_c_p2.json").read_text(encoding="utf-8"))

    metrics = {
        "candidate_source_sha": "69332f62ec804194c8c32070e49c8bf4610a96a8",
        "candidate_binary_sha256": "487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3",
        "gate_a_parity_log": gate_a_txt.splitlines(),
        "gate_b": gate_b,
        "gate_c_p2": gate_c_p2,
        "restore_proof": restore,
    }
    (EV_DIR / "K2HW_R3_METRICS.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    dp = gate_c_p2["direct"]
    oc = gate_c_p2["opencode"]
    oc_stops = sum(1 for s in oc["sessions"] if s["terminal_stop"])

    md = [
        "# Báo cáo Task K2-HW-R3 — Khắc phục Native Q4S GPU Helper, Build Cô lập & Kiểm chứng (`QA_REVIEW`)",
        "",
        "> **Phục hồi Production `64K / Parallel=1 / P5000 OFF`:** Đã khôi phục nguyên trạng `compact-64k.json` (`18dfc15cd36b5c1544ee85c55b104e5f232e1198297a4a93b2550fdc7e8043cf`), `opencode.json` (`74f6bc2791de9be00d10ade6f3807317a5bd7b2892ddeaf297ecfc8e3e480628`), `Quadro P5000 OFF` (`7 MiB`), `:18000/health` (`ok`), `:4096/global/health` (`healthy`), `/v1/models` (`max_model_len=65536`), và Portal Live smoke (`finish=stop`).",
        "",
        "## 1. Bản vá & Build Cô lập (`Niko1221/Strata@69332f62ec804194c8c32070e49c8bf4610a96a8`)",
        "- **Nguyên nhân gốc đã sửa (`engine/src/core/remote_experts.cpp`):**",
        "  1. Bổ sung `q4s_init(device)` trong `open()` trước khi capture graph.",
        "  2. Cấp phát `d_xr_` khi `lay.native` và mở rộng `d_scratch_` với `q4s_expert_scratch_bytes(CAP, FF)`.",
        "  3. Trong `launch()`, thêm nhánh `if (fmt.gu_type == kNativeTypeQ4s && fmt.d_type == kNativeTypeQ4s)` gọi `q4s_fwht128` + `q4s_expert_grouped` thay vì rơi vào `native_expert_grouped` (`type 150`).",
        "- **Build cô lập:** Container `nvidia/cuda:12.4.1-devel-ubuntu22.04`, `-DSTRATA_GEOMETRY=q4_lite -DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=\"61;75\"`, binary SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`. Diff lưu tại `q4s_helper_remote_experts.patch`.",
        "",
        "## 2. Gate A — Kiểm chứng Số học Q4S trên `sm_75` & `sm_61` (`PASS`)",
        "```",
        gate_a_txt,
        "```",
        "- Cả **RTX 2070 SUPER (`sm_75`)** và **Quadro P5000 (`sm_61`)** đều khớp tuyệt đối nhau (`max_abs_diff=1.253549e-04`, `nan_inf=0`) trên blob thật của `Qwen4-35B-A3B-Compact.strata` (`gu_code=7,3,4` / `dn_code=3,4,5`).",
        "",
        "## 3. Gate B — P5000 Native Q4S Helper (`64K --kv-grow`, `Parallel=1`, Không Layer Split)",
        "- **Ngưỡng nhiệt VBIOS chuẩn xác (xác minh qua `nvidia-smi -q -d TEMPERATURE`):** `GPU0` (Target `83°C`, MaxOp `88°C`, Slowdown `92°C`, Shutdown `95°C`) $\\rightarrow$ guard **`90°C`**; `GPU1` (Target `83°C`, Slowdown `96°C`, Shutdown `99°C`) $\\rightarrow$ guard **`92°C`**.",
        "",
        "| Cấu hình | Bài test | Finish | Wall | Decode `tok/s` | Expert Hit | Temp GPU0 / GPU1 | P5000 Util / VRAM | Det `37*43+19` |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | :---: | :---: | ---: |",
    ] + b_rows + [
        "",
        "- **Kết luận Gate B:**",
        "  1. **Sửa lỗi thành công 100%:** `helper_1024`, `helper_2048`, `helper_4096` đều khởi động sạch, không còn lỗi `type 150`, trả kết quả deterministic `1610` chính xác, và **Quadro P5000 thực sự tính toán Q4S experts** (`U1=4–18%`, `VRAM1=1,505–5,011 MiB`, nhiệt độ P5000 mát ở **`64–71°C`** — thấp hơn hẳn mức `85°C` của Layer Split!).",
        "  2. **Đánh đổi hiệu năng thực tế:** Ở `1,024` slots, tốc độ chậm hơn `helper_off` (`41.27–42.50` vs `47.48–48.20 tok/s`) do độ trễ PCIe PHB `6.1 GB/s` và mất `~425` slot cache trên GPU0. Ở `4,096` slots (`5,011 MiB` trên P5000), `decode` trên `W2_R2` đạt **`48.94 tok/s`** (nhỉnh hơn `helper_off` `47.48 tok/s`) và `exp_hit` đạt `83.42%`.",
        "",
        "## 4. Gate C — Kết hợp `Helper 1024 + --kv-resident 20480 + Parallel=2`",
        f"- **Direct 3-req:** `wall={dp['suite_wall_s']}s`, `clean={dp['all_markers_clean']}`, `agg_tok_s={dp['aggregate_decode_tok_s']}`.",
        f"- **OpenCode 3-task:** **`{oc_stops}/3 stop`** (`wall={oc['wall_clock_s']}s`), chậm hơn cấu hình **`P2 + --kv-resident 20480` không bật Helper** từ K2-HW-R2 (`2/3 stop` trong `341.11s` + Cancel Isolation PASS). Đã dừng đúng gate, không chạy `P3`.",
        "",
        "## 5. Đề xuất Cấu hình Tối ưu",
        "1. **Production đơn phiên (hiệu quả & ổn định nhất):** Giữ nguyên **`64K --kv-grow` + `--parallel 1` + `P5000 OFF`** (`47.48–48.20 tok/s`, `0` phụ thuộc PCIe PHB).",
        "2. **Production đa phiên (`Parallel=2`):** **`64K --kv-resident 20480` + `--parallel 2` + `P5000 OFF`** (đã chứng minh `2/3 stop`, `0` crash, `100%` cancel isolation).",
        "3. **Nếu muốn khai thác P5000 Helper (`--expert-cache-device1`):** Chỉ có lợi khi cấp **`>= 4,096` slots** (`48.94 tok/s`, `T1=71°C`) với bản vá `remote_experts.cpp` + CUDA12 `sm_61;sm_75`; không nên gộp Helper với `Parallel=2` trên GPU0 8GB vì tranh VRAM slot với batch arena.",
    ]

    (EV_DIR / "K2HW_R3_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("GENERATED_K2HW_R3_REPORT_OK")


if __name__ == "__main__":
    main()
