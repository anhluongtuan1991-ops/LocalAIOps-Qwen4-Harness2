# Báo cáo Task K2-HW — Đối chứng Tối ưu Strata 256K / GPU phụ / RAM / NVMe (`QA_REVIEW`)

> **Trạng thái phục hồi Production:** Đã khôi phục nguyên trạng **64K baseline** (`compact-64k.json` SHA-256 `18dfc15cd36b5c1544ee85c55b104e5f232e1198297a4a93b2550fdc7e8043cf`, `opencode.json` SHA-256 `74f6bc2791de9be00d10ade6f3807317a5bd7b2892ddeaf297ecfc8e3e480628`), `Quadro P5000 OFF` (`7 MiB`), `:18000/health` (`ok`), `:4096/global/health` (`healthy`), và Portal Live smoke (`ses_d6799ad80ffeI1JEmaG6mK5ehw`, `finish=stop`).

## 1. Kiểm kê Phần cứng & Provenance
- **Strata Binary:** `0.1.84-linux-x86_64-cuda-cuda12/strata` (SHA-256 `53e91d2f3a0c57dcf43e885a8ac1604a0495eb2c91cb10b65254347ee5428f6d`), wrapper `0.1.85`.
- **Model:** `Compact.gguf` (SHA-256 `877e816c801c87b115b8b17756c54be9b27cdfd6947e7f16313652cd2d793b40`).
- **GPU Topology (`nvidia-smi topo -m`):** `GPU0` RTX 2070 SUPER (`sm_75`, 8 GiB, PCIe `0000:82:00.0`, `x8`) và `GPU1` Quadro P5000 (`sm_61`, 16 GiB, PCIe `0000:84:00.0`, `x16`) nối qua **PHB** trên **NUMA node 1**.
- **CPU & RAM:** Dual Intel Xeon E5-2680 v4 (56 threads, 2 NUMA nodes), `64,284 MiB` RAM (`33,571 MiB` available baseline).
- **SSD:** 2 NVMe (`nvme0n1` TEAM TM8FP6001T 953.9G, `nvme1n1` SSTC E130 Plus 476.9G) gộp LVM `/data` (`ext4`), PLE chạy `--ple-io direct`.
- **Harness² Integrity:** `39/39` file `harness2/` nguyên vẹn, `Parallel=1`, `effort: high`, `thinking: on`, `--spec 3`, `--spec-long-ctx 3072`.

## 2. Bảng Đối sánh Thực nghiệm Arms A–D

| Arm | Workload | Status | Finish | Wall (s) | Max Ctx | Prefill (ms) | Decode (tok/s) | Expert Hit | Evict Δ | Temp GPU0/1 | VRAM GPU0/1 | Swap/MajFault |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: |
| Arm A | W1_R1 | COMPLETED | stop | 80.39 | 24665 | 16320 | 48.57 | 76.47% | 1 | 80/41°C | 7217/7 MiB | in=0/maj=659 |
| Arm A | W2_R2 | COMPLETED | stop | 212.85 | 35019 | 23211 | 45.93 | 77.5% | 1 | 84/45°C | 7217/7 MiB | in=9/maj=7 |
| Arm A | W3_LONG_120K | COMPLETED | stop | 60.33 | 28202 | 19459 | 46.04 | 73.12% | 1 | 84/45°C | 7217/7 MiB | in=1/maj=2 |
| Arm B | W1_R1 | INCOMPLETE | tool-calls | 52.30 | 21396 | 21650 | 46.8 | 78.35% | None | 78/45°C | 7299/7 MiB | in=0/maj=9 |
| Arm B | W2_R2 | COMPLETED | stop | 100.50 | 29627 | 25207 | 46.75 | 76.79% | None | 84/45°C | 7299/7 MiB | in=7/maj=5 |
| Arm B | W3_LONG_120K | INCOMPLETE | tool-calls | 74.56 | 27041 | 17595 | 43.78 | 73.12% | 0 | 84/46°C | 7299/7 MiB | in=1/maj=3 |
| Arm B | W4_NEAR_220K | INCOMPLETE | tool-calls | 191.00 | 32916 | 24279 | 44.13 | 75.43% | 0 | 84/48°C | 7299/7 MiB | in=1/maj=1 |
| Arm C | W1_R1 | THERMAL_ABORT | none | 247.03 | 13856 | 16289 | 40.9 | 82.1% | None | 85/49°C | 7307/7 MiB | in=4/maj=42 |
| Arm C | W2_R2 | COMPLETED | stop | 162.72 | 34128 | 40739 | 43.44 | 80.47% | 0 | 84/50°C | 7307/7 MiB | in=15/maj=31 |
| Arm C | W3_LONG_120K | THERMAL_ABORT | none | 80.46 | 0 | 0 | 0 | -% | 0 | 85/50°C | 7307/7 MiB | in=0/maj=1 |
| Arm C | W4_NEAR_220K | INCOMPLETE | tool-calls | 335.34 | 25014 | 32883 | 39.15 | 74.42% | 0 | 84/50°C | 7309/7 MiB | in=1/maj=42 |
| Arm D | W1_R1 | THERMAL_ABORT | none | 44.21 | 0 | 0 | 0 | -% | None | 59/85°C | 5733/13749 MiB | in=0/maj=0 |
| Arm D | W2_R2 | THERMAL_ABORT | none | 2.14 | 0 | 0 | 0 | -% | None | 59/85°C | 5733/13749 MiB | in=0/maj=0 |
| Arm D | W3_LONG_120K | THERMAL_ABORT | none | 6.09 | 0 | 0 | 0 | -% | None | 62/85°C | 5733/13749 MiB | in=0/maj=0 |
| Arm D | W4_NEAR_220K | THERMAL_ABORT | none | 2.10 | 0 | 0 | 0 | -% | None | 53/85°C | 5733/13749 MiB | in=0/maj=0 |

## 3. Phân tích Kỹ thuật & Kết luận Từng Arm
1. **Arm A (64K `--kv-grow`, P5000 OFF — Production Baseline):** Ổn định nhất (**`3/3 COMPLETED`**), `W2_R2` `212.85s` (`45.93 tok/s`), `W3_LONG_120K` giải quyết bằng truy xuất phân đoạn chỉ `60.33s` (`46.04 tok/s`). GPU0 đạt đỉnh `84°C` dưới tải liên tục.
2. **Arm B (256K `--kv-grow`, P5000 OFF):** Khởi động & chạy ổn định với `262,144` context (`7,299 MiB` VRAM), `W2_R2` nhanh nhất toàn bộ thử nghiệm (**`100.50s`**, `46.75 tok/s`). Tuy nhiên `W1_R1`, `W3_LONG_120K`, `W4_NEAR_220K` dừng ở `finish=tool-calls` do policy từ chối lệnh bash ngoài whitelist (không phải lỗi OOM/Strata).
3. **Arm C (256K `--kv-resident 20480`, P5000 OFF):** KV Streaming qua pinned RAM làm **chậm đáng kể** (`W2_R2` `162.72s` vs `100.50s` của Arm B, prefill `40.7s` vs `25.2s`, decode `43.44 tok/s`), đồng thời kéo dài thời gian tải khiến GPU0 chạm ngưỡng bảo vệ **`85°C`** ở `W1_R1` & `W3_LONG_120K`.
4. **Arm D (256K + RTX 2070 SUPER + Quadro P5000 `--layer-split auto`):** Ngay khi phân bổ layers 10–39 lên Quadro P5000 (`13,749 MiB` VRAM, `100%` util, `173.77W`), **nhiệt độ P5000 vọt lên `85°C` chỉ trong `44s`**, kích hoạt thermal abort. Không an toàn để vận hành thường trực do hạn chế tản nhiệt vật lý của card blower P5000 trong khung máy hiện tại.
5. **Arm E (512K / 1M):** **BỎ QUA** đúng theo điều kiện an toàn của chỉ thị Owner (do Arm C & Arm D chạm ngưỡng nhiệt 85°C, và phần cứng hiện tại không có headroom tản nhiệt cho tải prefill dài hơn ở 512K/1M).

## 4. Khuyến nghị Tối ưu
- **Giữ nguyên Production Baseline (`64K --kv-grow`, P5000 OFF, `--parallel 1`)** là cấu hình ổn định và an toàn nhiệt nhất hiện nay (`3/3 COMPLETED`).
- **Không bật Quadro P5000** cho tải liên tục nếu chưa cải thiện tản nhiệt vật lý (P5000 chạm `85°C` trong `44s`).
- **Không dùng `--kv-resident 20480`** vì chậm hơn `--kv-grow` ~62% ở prefill/wall-clock.
- Nếu muốn mở rộng lên **256K (`Arm B: --max-context 262144 --kv-grow`)** trong tương lai, cần kiểm soát tản nhiệt GPU0 (đang chạm `84°C` dưới tải liên tục) và mở rộng thử nghiệm `W3/W4` với đọc chunk lớn hơn sau khi tinh chỉnh policy bash đọc `/tmp`.
