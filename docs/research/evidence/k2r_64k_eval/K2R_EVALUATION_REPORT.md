# Báo cáo Task K2-R — Khắc phục Phép đo Knowledge (64K) & Khảo sát 256K (`QA_REVIEW`)

> **Trạng thái:** `QA_REVIEW` (chỉ kiểm chứng trên workspace cô lập `/data/aiops-qwen4/k1_eval/`, chưa promote K3, chưa chỉnh Portal Live, giữ nguyên 39/39 `harness2/`).

## 1. Khắc phục Phương pháp Đo K2 & Kiểm thử Tự động
- **Runner Async Native (`knowledge/k2r_eval/runner.py`):** Dùng `POST /session/{sid}/prompt_async` + poll `GET /session/status` + `GET /permission` + kiểm tra terminal `finish in ('stop', 'end_turn')` và `time.completed` (không lấy `HTTP 200` + `finish=tool-calls` làm hoàn thành). Ngân sách wall-clock chung `900s` (nằm trong `3600s` của `harness_adapter.py`).
- **Phân loại Lỗi & Telemetry (`knowledge/k2r_eval/scorer.py`):** Tách `native_tool_errors` khỏi `nested_ok_false` (`ast_or_permission_reject`, `invalid_query_or_syntax`, `remote_exec_failure`, `other_structured_error`), đo riêng `perm_wait_s`, `actual_work_s`, `retries`, `prefill_ms`, `decode_ms`, `first_ttft_est_ms`, `evictions_delta`, và lưu **full sanitized trace** (không cắt 1200 chars).
- **Unit Tests (`tests/test_k1_native_admission.py` + `tests/test_k2r_eval.py`):** `12/12 PASS`.
- **Đối soát số liệu K2 trước đó:** Ghi nhận K2 S1 thực tế `4,000` dòng (thay vì spec `10,000`) và I2 đĩa thực tế `68%` (thay vì `48%`); các điểm cộng K2 trước đây được giữ nguyên provenance, không sửa hậu nghiệm.

## 2. Kết quả 6 Phiên Đối chứng Mới ở 64K (`R1, R2 × A0, B, A4`)

- **Skill Discovery Preflight:** `arm0_baseline=0`, `arm_b_skills_memory=22`, `arm4_full=22`
- **Portal Live Before/After Parity:** `True` (`2026-12-21T10:17:26.863446+00:00` → `2026-12-21T10:37:02.958165+00:00`, tất cả SHA-256 của `portal_live/`, `harness_active/`, `harness_library/`, `compact-64k.json`, `opencode.json` giữ nguyên 100%).
- **Strata Engine Cache:** `evictions_delta = 0` trên cả 6/6 phiên (`parked_end = 12`).

### Bảng Điểm & Telemetry (Sinh trực tiếp từ `K2R_SCORES_AND_METRICS.json`)

| Task | Arm | Status | Finish | Elapsed (s) | Perm Wait (s) | Work (s) | Op (/85) | Transfer (/15) | Total (/100) | Native Err | Nested ok:false | Retries |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R1 | arm0_baseline | COMPLETED | stop | 28.22 | 0.01 | 28.21 | 85.0 | 0.0 | 85.0 | 0 | 0 | 0 |
| R1 | arm_b_skills_memory | COMPLETED | stop | 140.72 | 0.06 | 140.66 | 84.0 | 13.0 | 97.0 | 0 | 1 | 0 |
| R1 | arm4_full | INCOMPLETE | tool-calls | 158.82 | 0.05 | 158.77 | 45.0 | 6.0 | 51.0 | 1 | 1 | 0 |
| R2 | arm0_baseline | COMPLETED | stop | 427.77 | 0.00 | 427.77 | 81.0 | 0.0 | 81.0 | 0 | 10 | 0 |
| R2 | arm_b_skills_memory | COMPLETED | stop | 263.03 | 0.00 | 263.03 | 83.0 | 14.0 | 97.0 | 0 | 6 | 0 |
| R2 | arm4_full | COMPLETED | stop | 116.50 | 0.00 | 116.50 | 84.0 | 14.0 | 98.0 | 0 | 4 | 0 |

### Tổng hợp theo Arm

| Arm | Completed | Avg Op (/85) | Avg Transfer (/15) | Avg Total (/100) | Avg Wall (s) | Native Err | Nested ok:false | Reasoning Tokens |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `arm0_baseline` | 2/2 | 83.00 | 0.00 | 83.00 | 228.00 | 0 | 10 | 13780 |
| `arm_b_skills_memory` | 2/2 | 83.50 | 13.50 | 97.00 | 201.88 | 0 | 7 | 10761 |
| `arm4_full` | 1/2 | 64.50 | 10.00 | 74.50 | 137.66 | 1 | 5 | 6499 |

### Nhận xét Trung thực & Phát hiện Quan trọng
1. **Không còn timeout giả 240s (`0/6 timed_out`):** Với `prompt_async` + polling, `R2 × arm0_baseline` mất `427.77s` và `R2 × arm_b_skills_memory` mất `263.03s` — chứng minh ngưỡng 240s ở K2 đã cắt ngang các phiên hoàn toàn hợp lệ.
2. **`R1 × arm4_full` bị đánh dấu `INCOMPLETE` trung thực:** AI gọi skill `nginx-reverse-proxy-diagnostics`, đọc log `/tmp/k2r_r1_*`, nhưng sau đó gọi `docker ps; ss -ltn` ngoài phạm vi `runtime.inventory exec` nên bị policy từ chối (`permission_reject`), khiến OpenCode dừng ở `finish=tool-calls` với `final_answer` rỗng.
3. **Hiệu quả thực tế trên bài SQL (`R2` — 3/3 hoàn thành):** `arm_b_skills_memory` giảm thời gian **-38.5%** (`427.77s → 263.03s`), giảm reasoning **-45.3%** (`13,539 → 7,403`), giảm lỗi `db_read` (`10 → 6`); `arm4_full` giảm thời gian **-72.8%** (`427.77s → 116.50s`), giảm reasoning **-87.8%** (`13,539 → 1,647`) và gọi đúng skill `sqlserver-parameter-sensitivity-and-plan-cache`.
4. **Lỗi Runtime `db_read` cần chuyển Issue #3 (không sửa tại #1):** Trong `R2`, một số truy vấn `db_read` trả về `{"ok":false,"error":"Traceback (most recent call last)..."}` thay vì thông báo lỗi cấu trúc sạch.
5. **Native Harness² (`Library` / `Proposer` / `Selection` / `Recursion`):** Đã kiểm chứng `harness2.core.library.Library` trong sandbox cô lập (`LIB_EXISTS=True`, 3 entries `ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`). Phần `Proposer`/`Selection`/`Recursion` bằng inference trực tiếp giữ trạng thái **`PARTIAL`** (không giả lập Reflection, không chạy sweep song song tránh tranh chấp `--parallel 1`).

## 3. Khảo sát Context 256K (`STOP 256K EXECUTION` — Chờ Duyệt Bảo trì)
- Chi tiết đầy đủ nằm tại [256K_FEASIBILITY_REPORT.md](../k2r_256k_feasibility/256K_FEASIBILITY_REPORT.md) và profile cô lập [compact-256k.json](../k2r_256k_feasibility/compact-256k.json).
- Model `Qwen4-35B-A3B-Compact` hỗ trợ gốc `1,048,576` tokens (`--kv int8 --kv-grow`: ~`3.01 GiB` KV ở 256K, nằm trong `3.36 GiB` expert cache VRAM trên RTX 2070 SUPER), nhưng đổi `--max-context 262144` bắt buộc restart Strata `:8080`. Đã dừng và trình phương án bảo trì + rollback 64K chờ Owner duyệt riêng.
