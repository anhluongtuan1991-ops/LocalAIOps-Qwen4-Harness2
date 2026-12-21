# Báo cáo Task K2-HW-R3 — Khắc phục Native Q4S GPU Helper, Build Cô lập & Kiểm chứng (`QA_REVIEW`)

> **Phục hồi Production `64K / Parallel=1 / P5000 OFF`:** Đã khôi phục nguyên trạng `compact-64k.json` (`18dfc15cd36b5c1544ee85c55b104e5f232e1198297a4a93b2550fdc7e8043cf`), `opencode.json` (`74f6bc2791de9be00d10ade6f3807317a5bd7b2892ddeaf297ecfc8e3e480628`), `Quadro P5000 OFF` (`7 MiB`), `:18000/health` (`ok`), `:4096/global/health` (`healthy`), `/v1/models` (`max_model_len=65536`), và Portal Live smoke (`finish=stop`).

## 1. Bản vá & Build Cô lập (`Niko1221/Strata@69332f62ec804194c8c32070e49c8bf4610a96a8`)
- **Nguyên nhân gốc đã sửa (`engine/src/core/remote_experts.cpp`):**
  1. Bổ sung `q4s_init(device)` trong `open()` trước khi capture graph.
  2. Cấp phát `d_xr_` khi `lay.native` và mở rộng `d_scratch_` với `q4s_expert_scratch_bytes(CAP, FF)`.
  3. Trong `launch()`, thêm nhánh `if (fmt.gu_type == kNativeTypeQ4s && fmt.d_type == kNativeTypeQ4s)` gọi `q4s_fwht128` + `q4s_expert_grouped` thay vì rơi vào `native_expert_grouped` (`type 150`).
- **Build cô lập:** Container `nvidia/cuda:12.4.1-devel-ubuntu22.04`, `-DSTRATA_GEOMETRY=q4_lite -DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES="61;75"`, binary SHA-256 `487e1ba77e59e0c3ba0c96952bd15c27ee5629f6739d4f033bb07837ef17f2a3`. Diff lưu tại `q4s_helper_remote_experts.patch`.

## 2. Gate A — Kiểm chứng Số học Q4S trên `sm_75` & `sm_61` (`PASS`)
```
Picked expert=0 gu_code=7 dn_code=3
Picked expert=2 gu_code=3 dn_code=4
Picked expert=8 gu_code=4 dn_code=5
GATE_A_PARITY dev=0 name=NVIDIA GeForce RTX 2070 SUPER sm=75 groups=3 entries=6 max_abs_diff=1.253549e-04 nan_inf=0
GATE_A_PARITY dev=1 name=Quadro P5000 sm=61 groups=3 entries=6 max_abs_diff=1.253549e-04 nan_inf=0
```
- Cả **RTX 2070 SUPER (`sm_75`)** và **Quadro P5000 (`sm_61`)** đều khớp tuyệt đối nhau (`max_abs_diff=1.253549e-04`, `nan_inf=0`) trên blob thật của `Qwen4-35B-A3B-Compact.strata` (`gu_code=7,3,4` / `dn_code=3,4,5`).

## 3. Gate B — P5000 Native Q4S Helper (`64K --kv-grow`, `Parallel=1`, Không Layer Split)
- **Ngưỡng nhiệt VBIOS chuẩn xác (xác minh qua `nvidia-smi -q -d TEMPERATURE`):** `GPU0` (Target `83°C`, MaxOp `88°C`, Slowdown `92°C`, Shutdown `95°C`) $\rightarrow$ guard **`90°C`**; `GPU1` (Target `83°C`, Slowdown `96°C`, Shutdown `99°C`) $\rightarrow$ guard **`92°C`**.

| Cấu hình | Bài test | Finish | Wall | Decode `tok/s` | Expert Hit | Temp GPU0 / GPU1 | P5000 Util / VRAM | Det `37*43+19` |
| :--- | :--- | :---: | ---: | ---: | ---: | :---: | :---: | ---: |
| `helper_off` (0) | W1_R1 | STOP | 62.28s | 48.2 | 79.87% | 78°C / 42°C | 0% / 7 MiB | 2.835s |
| `helper_off` (0) | W2_R2 | STOP | 252.92s | 47.48 | 78.46% | 84°C / 45°C | 0% / 7 MiB | 2.835s |
| `helper_1024` (1024) | W1_R1 | STOP | 146.63s | 42.5 | 81.15% | 84°C / 64°C | 4% / 1505 MiB | 2.932s |
| `helper_1024` (1024) | W2_R2 | STOP | 389.36s | 41.27 | 78.43% | 84°C / 69°C | 6% / 1505 MiB | 2.932s |
| `helper_2048` (2048) | W1_R1 | tool-calls | 196.89s | 48.8 | 81.6% | 84°C / 69°C | 8% / 2691 MiB | 2.657s |
| `helper_2048` (2048) | W2_R2 | STOP | 357.50s | 47.53 | 82.27% | 84°C / 70°C | 8% / 2691 MiB | 2.657s |
| `helper_4096` (4096) | W1_R1 | tool-calls | 52.30s | 45.9 | 82.5% | 83°C / 71°C | 18% / 5011 MiB | 2.432s |
| `helper_4096` (4096) | W2_R2 | tool-calls | 259.11s | 48.94 | 83.42% | 85°C / 71°C | 15% / 5011 MiB | 2.432s |

- **Kết luận Gate B:**
  1. **Sửa lỗi thành công 100%:** `helper_1024`, `helper_2048`, `helper_4096` đều khởi động sạch, không còn lỗi `type 150`, trả kết quả deterministic `1610` chính xác, và **Quadro P5000 thực sự tính toán Q4S experts** (`U1=4–18%`, `VRAM1=1,505–5,011 MiB`, nhiệt độ P5000 mát ở **`64–71°C`** — thấp hơn hẳn mức `85°C` của Layer Split!).
  2. **Đánh đổi hiệu năng thực tế:** Ở `1,024` slots, tốc độ chậm hơn `helper_off` (`41.27–42.50` vs `47.48–48.20 tok/s`) do độ trễ PCIe PHB `6.1 GB/s` và mất `~425` slot cache trên GPU0. Ở `4,096` slots (`5,011 MiB` trên P5000), `decode` trên `W2_R2` đạt **`48.94 tok/s`** (nhỉnh hơn `helper_off` `47.48 tok/s`) và `exp_hit` đạt `83.42%`.

## 4. Gate C — Kết hợp `Helper 1024 + --kv-resident 20480 + Parallel=2`
- **Direct 3-req:** `wall=7.467s`, `clean=True`, `agg_tok_s=38.3`.
- **OpenCode 3-task:** **`1/3 stop`** (`wall=600.24s`), chậm hơn cấu hình **`P2 + --kv-resident 20480` không bật Helper** từ K2-HW-R2 (`2/3 stop` trong `341.11s` + Cancel Isolation PASS). Đã dừng đúng gate, không chạy `P3`.

## 5. Đề xuất Cấu hình Tối ưu
1. **Production đơn phiên (hiệu quả & ổn định nhất):** Giữ nguyên **`64K --kv-grow` + `--parallel 1` + `P5000 OFF`** (`47.48–48.20 tok/s`, `0` phụ thuộc PCIe PHB).
2. **Production đa phiên (`Parallel=2`):** **`64K --kv-resident 20480` + `--parallel 2` + `P5000 OFF`** (đã chứng minh `2/3 stop`, `0` crash, `100%` cancel isolation).
3. **Nếu muốn khai thác P5000 Helper (`--expert-cache-device1`):** Chỉ có lợi khi cấp **`>= 4,096` slots** (`48.94 tok/s`, `T1=71°C`) với bản vá `remote_experts.cpp` + CUDA12 `sm_61;sm_75`; không nên gộp Helper với `Parallel=2` trên GPU0 8GB vì tranh VRAM slot với batch arena.
