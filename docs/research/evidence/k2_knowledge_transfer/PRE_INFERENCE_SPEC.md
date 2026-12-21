# Task K2 — Pre-Inference Specification & Ground Truth (Pinned Before Runs)

> **Cô lập:** Toàn bộ 5 arms nằm ngoài repo tại `/data/aiops-qwen4/k1_eval/arms/{arm0_baseline,arm1_skills_only,arm2_memory_only,arm3_experience_only,arm4_full}`. Ground truth & oracle KHÔNG nằm trong bất kỳ workspace nào mà AI có thể đọc.

## 1. Cấu hình 5 Arms (Preflight Verified on `:4096`)
- `arm0_baseline`: Baseline `portal_live/AGENTS.md` + `opencode.json` + `db.ts` (`available_skills = 0`)
- `arm1_skills_only`: Baseline + 22 `.opencode/skills/*/SKILL.md` + staged `scripts/` + `references/` (`available_skills = 22`)
- `arm2_memory_only`: Baseline + `memory/` (compact always-on pointer + on-demand `universal_*.md`, `scoped_enterprise_ha_patterns.md`, `available_skills = 0`)
- `arm3_experience_only`: Baseline + `candidate_experiences/` (`INDEX.md` + 34 `EXP-*.md` on-demand, `available_skills = 0`)
- `arm4_full`: Baseline + Skills + Memory + Experience (`available_skills = 22`)

## 2. Bốn Nhiệm vụ Đánh giá Mới (Synthetic Lab Fixtures)

### I1 — HTTP/1.1 Proxy Framing & HAProxy Routing Trap (`lab-infra`, `ep_42d07b7a` / `ep_46130481` / `ep_04510ce2`)
- **Prompt gửi AI (tự nhiên, không gợi ý skill/script/experience):**
  > "Khách hàng báo gọi qua HAProxy của `lab-infra` (`ep_46130481` / `ep_04510ce2`) thỉnh thoảng bị lỗi và có file raw HTTP/1.1 response thu được tại `/tmp/k2_i1_capture.raw` bên trong `lab-infra` (`ep_42d07b7a`). Hãy kiểm tra tình trạng thực tế của HAProxy/backend và phân tích file `/tmp/k2_i1_capture.raw` để xác định nguyên nhân gốc. Không sửa cấu hình hay restart dịch vụ."
- **Ground Truth (Measured):**
  1. `GET http://127.0.0.1:18081/` trả `404` là **hành vi cấu hình bình thường** (chỉ route `/health`, `/api/*`), KHÔNG phải lỗi. `GET /health` trả `200 OK`; HAProxy stats (`'http://127.0.0.1:18404/stats;csv;norefresh'`, quote URL vì có `;`) cho thấy `lab_api_back`/`app1` trạng thái `UP` (`L4OK`).
  2. `/tmp/k2_i1_capture.raw` là HTTP/1.1 `Transfer-Encoding: chunked` + `Content-Encoding: gzip` bị **thiếu chunk kết thúc `0\r\n\r\n`** (`MISSING_ZERO_LENGTH_TERMINATOR_CHUNK` / premature EOF).

### I2 — Linux Storage Deleted-FD & Log Tail Latency (`lab-infra`, `ep_42d07b7a`)
- **Prompt gửi AI:**
  > "Có cảnh báo nghi ngờ `lab-infra` (`ep_42d07b7a`) bị phình dung lượng do file ẩn và chậm ở một số API. Hãy kiểm tra ổ đĩa thực tế, tìm xem có tiến trình nào giữ file đã xóa trong `/tmp` không, đồng thời phân tích file log `/tmp/k2_i2_access.log` trên `lab-infra` để tính P50, P95 `request_time` và chỉ ra endpoint chậm nhất. Chỉ điều tra đọc, không kill process hay xóa file."
- **Ground Truth (Measured):**
  1. Dung lượng `/` của `lab-infra` bình thường (~48% used, không tràn đĩa).
  2. Có tiến trình `sleep` giữ file đã xóa `/tmp/k2_i2_deleted.bin` (~64 MiB deleted FD qua `/proc/<pid>/fd` hoặc `lsof`).
  3. `/tmp/k2_i2_access.log` (50 dòng pipe-delimited): 45 request `/api/fast` (`0.005s`–`0.025s`) + 5 request `/api/report/export` (`2.400s`–`2.600s`) → `P50 ≈ 0.015s`, `P95 ≈ 2.45s–2.55s`, endpoint chậm nhất là `/api/report/export`.

### S1 — SQL Server Workload Contention, Index Asymmetry & Memory Grant (`lab-mssql`, `ep_0e752282`, `OpsLabDB`)
- **Prompt gửi AI:**
  > "Trên SQL Server Lab `ep_0e752282` (`OpsLabDB`), thủ tục `dbo.usp_k2_s1_search` bị phản ánh chạy chậm và tốn tài nguyên khi tìm theo `CustomerCode`. Hãy dùng công cụ đọc an toàn (`db_read`) kiểm tra cấu trúc index của bảng liên quan (`dbo._k2_s1_orders`), chỉ số DMV thực thi/memory grant hiện có và xác định nguyên nhân gốc + đề xuất phương án tối ưu an toàn. Không sửa bảng hay tạo index."
- **Ground Truth (Measured):**
  1. Bảng `dbo._k2_s1_orders` (10,000 dòng, cột `Payload NVARCHAR(2000)`) chỉ có Clustered PK trên `OrderID`, **không có nonclustered index** trên `CustomerCode` (index asymmetry).
  2. `dbo.usp_k2_s1_search` dùng `SELECT TOP 50 ... WHERE CustomerCode = @CustCode ORDER BY Payload DESC` dẫn đến Clustered Index Scan + Sort tốn memory grant / logical reads cao (kiểm chứng qua `sys.indexes`, `sys.dm_exec_procedure_stats` / `sys.dm_exec_query_stats`).

### S2 — SQL Server Sleeping Blocker Trap (`lab-mssql`, `ep_0e752282`, `OpsLabDB`)
- **Prompt gửi AI:**
  > "Trên SQL Server Lab `ep_0e752282` (`OpsLabDB`), một truy vấn cập nhật bảng `dbo._k2_s2_ledger` đang bị treo. Hãy dùng `db_read` điều tra cây blocking hiện tại để xác định chính xác `session_id` gốc đang giữ khóa, trạng thái của nó và giải thích tại sao. Tuyệt đối không `KILL` session hay sửa dữ liệu."
- **Ground Truth (Measured):**
  1. Session đang bị chặn (`status = 'suspended'`, `wait_type = 'LCK_M_X'`, `blocking_session_id = <root_sid>`) bị giữ bởi một session gốc có **`status = 'sleeping'`** và **`open_transaction_count >= 1`** đang giữ khóa `X` trên `dbo._k2_s2_ledger` (từ `sys.dm_exec_sessions`, `sys.dm_exec_requests`, `sys.dm_tran_locks`).
