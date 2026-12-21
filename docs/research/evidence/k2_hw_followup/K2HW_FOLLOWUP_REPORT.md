# Báo cáo Task K2-HW-R — 256K Thực Đo, GPU Helper, và Đối chứng Parallel=1/2/3 (`QA_REVIEW`)

> **Phục hồi Production 64K / Parallel=1 / P5000 OFF:** Đã khôi phục nguyên trạng `compact-64k.json` (`18dfc15cd36b5c1544ee85c55b104e5f232e1198297a4a93b2550fdc7e8043cf`), `opencode.json` (`74f6bc2791de9be00d10ade6f3807317a5bd7b2892ddeaf297ecfc8e3e480628`), `Quadro P5000 OFF` (`7 MiB`), `:18000/health` (`ok`), `:4096/global/health` (`healthy`), `/v1/models` (`max_model_len=65536`), và Portal Live smoke (`ses_d676b2b97ffekRi06AzK0cJki1`, `finish=stop`).

## 1. Minh bạch Provenance Hash & Sửa sai Harness
- **Làm rõ 2 hash model:** `a526dff7752830409c256966110274f023560218d2ce7bb8872e826f0638adf4` là digest file GGUF gốc (`15.26 GB`) ghi trong `Compact.gguf.prepared.json`; `877e816c801c87b115b8b17756c54be9b27cdfd6947e7f16313652cd2d793b40` là SHA-256 của file `Compact.gguf` (`3.4 GB`) đang chạy trên đĩa — không có drift.
- **Sửa test harness (`knowledge/k2hw_followup/`):**
  - `safe_switcher.py`: kiểm tra `:4096/session/status` idle trước khi tắt Strata; chỉ gửi `SIGTERM` đúng PID wrapper + child `strata` (không dùng broad `pgrep`/`kill -KILL`), xử lý zombie `<defunct>`, verify cổng `:8080` đóng.
  - `direct_256k.py` & `parallel_runner.py`: lưu full `nvidia-smi` time series, `vmstat` delta, dừng toàn arm ngay ở `>=85°C` hoặc `RAM < 4096 MiB`, bỏ chặn toán tử so sánh trong `awk`/SQL.
  - `tests/test_k2hw_followup.py`: bổ sung 4 unit tests (tổng `16/16 PASS`).

## 2. Kết quả Thực nghiệm 256K Direct (`--kv-grow` vs `--kv-resident 20480`)

| Mode (RTX 2070 SUPER, P5000 OFF, P1) | Actual `prompt_tokens` | HTTP | Fact Accuracy | Wall (s) | Max GPU0 Temp | Max VRAM0 | Min RAM Avail | Swap Out | Ghi chú |
| :--- | ---: | :---: | :---: | ---: | :---: | ---: | ---: | ---: | :--- |
| `256K --kv-grow` | - | 0 | 0/3 | 0.52 | 41°C | 7247 MiB | 41778 MiB | 0 | HTTP Error 400: Bad Request |
| `256K --kv-resident 20480` | 163787 | 200 | 3/3 | 171.48 | 84°C | 7309 MiB | 38344 MiB | 0 | OK |
| `256K --kv-resident 20480` | 245771 | 200 | 3/3 | 282.80 | 84°C | 7309 MiB | 37900 MiB | 6749 | OK |
| `256K --kv-resident 20480` | - | 400 | 0/3 | 0.32 | 57°C | 7309 MiB | 37725 MiB | 0 | {"error": {"type": "invalid_request_error", "message": "requ |

- **Kết luận 256K:** `--kv-grow` **thất bại ngay ở 80K** (`native ERR the K/V cannot grow to this prompt: no VRAM is left`, chỉ map được `16,384 cells = 1.25 GiB`). Ngược lại, **`--kv-resident 20480` (pinned RAM offload)** chạy thành công thực tế **`163,787` tokens (`171.48s`, `3/3`)** và **`245,771` tokens (`282.80s`, `3/3`)** trên RTX 2070 SUPER 8GB!

## 3. GPU Helper (Quadro P5000 không dùng Layer Split)
- **Trạng thái: `BLOCKED`** — `strata 0.1.84 --help` xác nhận bản engine cài đặt **không hỗ trợ `--expert-cache-device1` hoặc `--peer-device`**; chế độ multi-GPU duy nhất là `--layer-split` (vốn đã chạm `85°C` sau `44s` trên P5000 ở K2-HW Arm D). Không lặp layer split.

## 4. Đối chứng Parallel=1 vs Parallel=2 (64K `--kv-grow`, P5000 OFF)

| Arm | Direct 3-Req Wall | Direct Agg `tok/s` | Tasks/Min | Cross-Leak | OpenCode 3-Task Stops | Cancel Isolation |
| :--- | ---: | ---: | ---: | :---: | :---: | :--- |
| `P1` (`--parallel 1`) | 6.35s | 42.38 | 28.36 | False | 2/3 (232.46s) | N/A |
| `P2` (`--parallel 2` / `--batch 2`) | 9.73s | 39.57 | 18.5 | False | 1/3 (205.47s) | FAIL (`P2_CANCEL_R2` treo `600.22s`, `finish=None`) |
| `P3` (`--parallel 3`) | **HALTED** | - | - | - | - | Dừng theo gate an toàn sau khi `P2` không đạt |

- **Nguyên nhân gốc `P2` (`--batch 2`) suy giảm trên RTX 2070 SUPER 8GB (raw log `k2hw-r-64k-p2.engine.log`):**
  1. `--batch 2` chiếm `0.21 GiB` arena cố định + per-slot `STRATA_SLOT_KV_ELASTIC`, đẩy expert cache từ `2,831` xuống `2,228` slots và kéo free VRAM xuống **`454 MiB`** (< ngưỡng cảnh báo `512 MiB` của Strata).
  2. Conversation cache báo `slot not parked before its overwrite (its 143 tokens have no full per-slot draft K/V)`.
  3. Kết quả: `P2` chậm hơn `P1` (`39.57` vs `42.38 tok/s`), `2/3` tác vụ OpenCode dừng `finish=None`, và bài test hủy 1 phiên làm `P2_CANCEL_R2` treo `600.22s`.

## 5. Đề xuất Cấu hình Tối ưu
1. **Production hiện tại (64K):** Giữ nguyên **`64K --kv-grow` + `--parallel 1` + `P5000 OFF`** (`--spec 3 --spec-long-ctx 3072`). Tuyệt đối **không bật `--parallel 2/3`** trên RTX 2070 SUPER 8GB.
2. **Nếu Owner muốn bật 256K sau này:** Chỉ khả thi qua **`--max-context 262144 --kv-resident 20480` + `--parallel 1` + `P5000 OFF`** (đã chứng minh chạy thật `163K` & `245K` tokens `3/3` chính xác), nhưng cần chấp nhận `GPU0` đạt `84°C` dưới tải dài.
