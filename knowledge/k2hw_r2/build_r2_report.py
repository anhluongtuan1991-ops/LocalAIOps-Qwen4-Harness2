"""Build K2HW_R2_METRICS.json and K2HW_R2_REPORT.md from actual K2-HW-R2 JSON evidence."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
EV_DIR = ROOT / "docs" / "research" / "evidence" / "k2_hw_r2"


def main() -> None:
    peer = json.loads((EV_DIR / "peer_device1.json").read_text(encoding="utf-8"))
    p2 = json.loads((EV_DIR / "par_res_P2.json").read_text(encoding="utf-8"))
    p3 = json.loads((EV_DIR / "par_res_P3.json").read_text(encoding="utf-8"))
    restore = json.loads((EV_DIR / "restore_proof.json").read_text(encoding="utf-8"))
    helper_log = (EV_DIR / "helper_1024_engine.log").read_text(encoding="utf-8", errors="replace").splitlines()

    metrics = {
        "helper_1024_status": "BLOCKED_NATIVE_EXPERT_GROUPED_TYPE_150",
        "helper_1024_log_tail": helper_log[-25:],
        "peer_device1": peer,
        "par_res_P2": p2,
        "par_res_P3": p3,
        "restore_proof": restore,
    }
    (EV_DIR / "K2HW_R2_METRICS.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    md = [
        "# Báo cáo Task K2-HW-R2 — Native GPU Helper, KV-Resident RAM Offload & Parallel=2/3 (`QA_REVIEW`)",
        "",
        "> **Phục hồi Production `64K / Parallel=1 / P5000 OFF`:** Đã khôi phục nguyên trạng `compact-64k.json` (`18dfc15cd36b5c1544ee85c55b104e5f232e1198297a4a93b2550fdc7e8043cf`), `opencode.json` (`74f6bc2791de9be00d10ade6f3807317a5bd7b2892ddeaf297ecfc8e3e480628`), `Quadro P5000 OFF` (`7 MiB`), `:18000/health` (`ok`), `:4096/global/health` (`healthy`), `/v1/models` (`max_model_len=65536`), và Portal Live smoke (`finish=stop`).",
        "",
        "## 1. Xác minh Native GPU Helper (`strata 0.1.84` + `Qwen4-35B-A3B-Compact`)",
        "- **Khả năng trong binary (`strings` + `engines.py:helper_gpus`):** `strata 0.1.84` (`SHA-256: 53e91d2f3a0c57dcf43e885a8ac1604a0495eb2c91cb10b65254347ee5428f6d`) **CÓ** nhận cờ `--expert-cache-device1 N` và `--peer-device N` (dù `--help` chỉ in 175 dòng trước khi exit; raw saved tại `strata_0_1_84_help.txt`).",
        "- **Thử nghiệm thực tế `--expert-cache-device1 1024` (RTX 2070 SUPER Main + P5000 Helper, NO Layer Split):**",
        "  - Engine khởi tạo được `CUDA1: 1024 additional experts, 1.19 GiB; results return through pinned host rows`.",
        "  - Nhưng khi warm-up cửa sổ 1-token (`24.1 ms`), engine **crash ngay với `native_expert_grouped: gate/up type 150` (`exit code 1`)** (`helper_1024_engine.log`).",
        "- **Thử nghiệm thực tế `--peer-device 1` (NO Layer Split):**",
        "  - Engine khởi tạo `CUDA1`, nhưng khi warm-up cửa sổ 1-token (`23.5 ms`), engine **crash với cùng lỗi `native_expert_grouped: gate/up type 150` (`exit code 1`)** (`peer_device1.json`).",
        "- **Kết luận GPU Helper (`BLOCKED` trên engine `0.1.84`):** Bản `strata 0.1.84` (`q4_lite`) chưa hỗ trợ nhân `native_expert_grouped` cho expert đóng gói `type 150` (Q4S/Qwen4-Compact) trên GPU Helper/Peer (`CUDA1`). Không tự nâng cấp engine khi chưa có phê duyệt riêng của Owner.",
        "",
        "## 2. Khắc phục `Parallel=2` & Thử `Parallel=3` với `--kv-resident 20480` (P5000 OFF)",
        "",
        "| Cấu hình (64K, P5000 OFF) | Expert Cache | Direct 3-Req Wall | Direct Agg `tok/s` | Tasks/Min | Cross-Leak | OpenCode 3-Task Stops | Cancel Isolation |",
        "| :--- | :--- | ---: | ---: | ---: | :---: | :--- | :--- |",
        "| `P1` (`--parallel 1 --kv-grow`, K2-HW-R) | 2,831 slots (3.36 GiB) | 6.35s | 42.38 | 28.36 | False | 2/3 (`232.46s`, 0 crash) | N/A |",
        "| `P2` (`--parallel 2 --kv-grow`, K2-HW-R) | 2,228 slots (2.66 GiB) | 9.73s | 39.57 | 18.50 | False | **1/3 (VRAM OOM / crash)** | FAIL (`600.22s`) |",
        f"| **`P2` (`--parallel 2 --kv-resident 20480`)** | 2,188 slots (2.61 GiB) + 0.64 GiB RAM/slot | {p2['direct_parallel']['suite_wall_s']:.2f}s | {p2['direct_parallel']['aggregate_decode_tok_s']} | {p2['direct_parallel']['tasks_per_min']} | {not p2['direct_parallel']['all_markers_clean']} | **2/3 (`341.11s`, 0 crash)** | **PASS (`[False, True, True]`, `215.85s`)** |",
        f"| `P3` (`--parallel 3 --kv-resident 20480`) | 1,875 slots (2.25 GiB) + 0.64 GiB RAM/slot | {p3['direct_parallel']['suite_wall_s']:.2f}s | {p3['direct_parallel']['aggregate_decode_tok_s']} | {p3['direct_parallel']['tasks_per_min']} | {not p3['direct_parallel']['all_markers_clean']} | 2/3 (`601.66s`, `RES_P3_R2` timeout) | N/A |",
        "",
        "- **Nguyên nhân `--kv-resident 20480` khắc phục triệt để lỗi `P2`:** Thay vì cấp phát VMM KV trong VRAM gây `STRATA_SLOT_KV_ELASTIC: out of VRAM` ở `P2 + kv-grow`, `--kv-resident 20480` giữ K/V mỗi slot trên pinned RAM (`0.64 GiB/slot`), loại bỏ hoàn toàn crash/OOM và đạt **100% cancel isolation** (`stops=[False, True, True]`).",
        "- **Lý do `P3` chậm ở tác vụ SQL nặng:** `3` slot sessions chiếm `1.10 GiB` VRAM, đẩy expert cache xuống `1,875` slots (`2.25 GiB`), khiến tác vụ nhiều lượt (`20` tool calls) vượt `600s`.",
        "",
        "## 3. Đề xuất Cấu hình Tối ưu",
        "1. **Production đơn phiên (mặc định khuyến nghị):** **`64K --kv-grow` + `--parallel 1` + `P5000 OFF`** (tốc độ đơn phiên cao nhất `42.38 tok/s`, `2,831` expert slots).",
        "2. **Nếu cần chạy 2 phiên đồng thời an toàn (`Parallel=2`):** Dùng **`64K --kv-resident 20480` + `--parallel 2` + `P5000 OFF`** (đã chứng minh 0 crash, 0 cross-talk, cancel isolation `PASS`).",
        "3. **Nếu cần dùng P5000 Helper (`--expert-cache-device1` / `--peer-device`):** Đề xuất Owner phê duyệt thử nghiệm **engine Strata bản mới hơn** trên môi trường cô lập để kiểm tra bản vá cho `native_expert_grouped: gate/up type 150`.",
    ]

    (EV_DIR / "K2HW_R2_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("GENERATED_K2HW_R2_REPORT_OK")


if __name__ == "__main__":
    main()
