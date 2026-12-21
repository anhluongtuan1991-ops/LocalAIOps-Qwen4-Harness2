---
name: sqlserver-triage-and-wait-stats
description: "Chẩn đoán nhanh sự cố nóng và phân nhánh điểm nghẽn SQL Server qua tỷ lệ Wait/Elapsed, hàng đợi Scheduler/Memory/ThreadPool và thống kê Wait Statistics — dùng khi hệ thống SQL Server bị chậm, treo, timeout hoặc CPU/RAM/I/O tăng bất thường."
---

# sqlserver-triage-and-wait-stats — Phân loại Sự cố Nóng & Chẩn đoán Wait Statistics

## 1. Nhận diện vấn đề (Problem Recognition)
Khi người dùng hoặc hệ thống giám sát báo *"Database bị treo"*, *"Ứng dụng quay vòng timeout"* hoặc *"CPU máy chủ tăng vọt"*, sai lầm phổ biến nhất là lao ngay vào đọc mã nguồn một Stored Procedure ngẫu nhiên hoặc chỉ nhìn `% CPU` mà bỏ qua hàng đợi cấp phát bộ nhớ, khóa giao dịch và cạn kiệt luồng thực thi.

Nhiệm vụ bước đầu của DBA là **xác định đúng phân lớp cơ chế gây nghẽn toàn cục trong vòng 1–2 truy vấn chỉ đọc**, trước khi khoanh vùng đối tượng cụ thể.

## 2. Xây dựng và kiểm tra giả thuyết (Hypothesis Tree)
Dựa trên tỷ lệ giữa **Thời gian thực thi (`elapsed_time`)**, **Thời gian CPU (`cpu_time` / `worker_time`)** và **Loại chờ (`wait_type`)**, đặt và kiểm tra 6 giả thuyết gốc:

1. **H1 — Bão CPU & Quét song song (`CPU / Scan Storm`)**:
   - *Dấu hiệu*: `SQL_CPU >= 80%`, `runnable_tasks_count >= 2` trên nhiều scheduler `VISIBLE ONLINE`; các phiên đang chạy có `cpu_time >= 0.7 * total_elapsed_time` (hoặc `cpu_time > total_elapsed_time` khi `dop > 1`), chờ `SOS_SCHEDULER_YIELD`, `CXPACKET`, `CXCONSUMER`.
2. **H2 — Nghẽn cấp phát bộ nhớ truy vấn (`Memory Grant Starvation`)**:
   - *Dấu hiệu*: CPU có thể chỉ ở mức `15% – 40%` nhưng hàng trăm phiên bị treo cứng cùng chờ `RESOURCE_SEMAPHORE`; trong `sys.dm_exec_query_resource_semaphores` có `waiter_count > 0`.
3. **H3 — Sập vùng đệm RAM & Bão đọc đĩa vật lý (`Buffer Pool Churn / Disk I/O Bottleneck`)**:
   - *Dấu hiệu*: Nhiều phiên chờ `PAGEIOLATCH_SH` / `PAGEIOLATCH_EX` (`wait_time > 15 ms`), đi kèm `Page Life Expectancy (PLE)` sụt giảm nghiêm trọng (`< 300 giây`, nguy kịch khi `< 60 giây`).
4. **H4 — Cây khóa dây chuyền (`Domino Lock Blocking`)**:
   - *Dấu hiệu*: Nhiều phiên chờ `LCK_M_S`, `LCK_M_U`, `LCK_M_X`, `LCK_M_IX` với `blocking_session_id > 0`; gốc cây khóa thường là một phiên đang chạy giao dịch dài hoặc một phiên **`sleeping` nhưng `open_transaction_count > 0`**.
5. **H5 — Kẹt lời gọi ngoại vi đồng bộ trong T-SQL (`In-Process External Call / Preemptive Wait`)**:
   - *Dấu hiệu*: `total_elapsed_time` rất cao (`3 – 60 giây`) nhưng `logical_reads` thấp và chờ `PREEMPTIVE_OS_*`, `CLR_*`, `OLEDB` hoặc `MSQL_XP` (điển hình khi gọi HTTP/REST qua `sp_OACreate`/SQLCLR hoặc Linked Server treo).
6. **H6 — Nghẽn ghi Transaction Log / Đồng bộ HA hoặc Cạn luồng (`Log Flush / HADR / ThreadPool`)**:
   - *Dấu hiệu*: Chờ `WRITELOG`, `LOGBUFFER`, `HADR_SYNC_COMMIT` (độ trễ ghi `.ldf` hoặc mạng/đĩa trên Synchronous Replica), hoặc `work_queue_count > 0` trong `sys.dm_os_schedulers` (`THREADPOOL` — cạn kiệt Worker Threads, thậm chí không đăng nhập thường được).

## 3. Lựa chọn DMV và công cụ đo lường phù hợp
- **Trong môi trường công cụ chỉ cho phép 1 câu `SELECT/CTE` duy nhất (AST Read-Only như `db_read` / `exec-ro`)**:
  - Tuyệt đối không ghép `USE`, `SET`, `DECLARE`, `#temp` hay `DBCC`.
  - Gộp các chỉ số sinh tồn vào 1 câu `WITH ... SELECT` đọc từ:
    - `sys.dm_os_schedulers` (`WHERE status = 'VISIBLE ONLINE'`): đo `runnable_tasks_count`, `work_queue_count`, `current_workers_count`.
    - `sys.dm_exec_query_resource_semaphores` (`WHERE pool_id > 1`): đo `granted_memory_kb`, `available_memory_kb`, `waiter_count`.
    - `sys.dm_exec_requests` nối `sys.dm_exec_sessions`: đếm `active_requests`, `blocked_requests`, `sleeping_open_tran` (`r.session_id IS NULL AND s.open_transaction_count > 0`).
    - `sys.dm_os_performance_counters`: lấy `Page life expectancy` (`Buffer Manager`).
- **Khoanh vùng truy vấn/thủ tục đang giữ tài nguyên tức thời**:
  - Truy vấn `sys.dm_exec_requests` kết hợp `sys.dm_exec_query_memory_grants` (`requested_memory_kb`, `granted_memory_kb`, `ideal_memory_kb`, `used_memory_kb`) và `OUTER APPLY sys.dm_exec_sql_text(r.sql_handle)`.
- **Đánh giá bức tranh tích lũy**:
  - `sys.dm_os_wait_stats` (loại bỏ danh sách `benign/idle waits` như `BROKER_RECEIVE_WAITFOR`, `LAZYWRITER_SLEEP`, `XE_TIMER_EVENT`, `HADR_FILESTREAM_IOMGR_IOCOMPLETION`, `DIRTY_PAGE_POLL`, `SP_SERVER_DIAGNOSTICS_SLEEP`, `WAITFOR`).
  - Lưu ý `dm_os_wait_stats` là số tích lũy từ lúc khởi động instance: muốn biết hiện tại đang nghẽn gì, phải đối chiếu với **`sys.dm_os_waiting_tasks` (tức thời)** hoặc lấy **Delta giữa 2 mốc chụp cách nhau 10–30 giây**.

## 4. Phân tích đúng ý nghĩa và đơn vị số liệu (Unit Discipline)
Sai đơn vị dẫn đến chẩn đoán sai hàng nghìn lần. Luôn kiểm tra đơn vị gốc của từng DMV:
- `sys.dm_exec_requests` & `sys.dm_os_wait_stats`: thời gian tính bằng **mili-giây (`ms`)** (`1,000 ms = 1 giây`).
- `sys.dm_exec_procedure_stats`, `sys.dm_exec_query_stats`, `sys.dm_exec_function_stats`, `sys.query_store_runtime_stats`: mọi cột `*_worker_time` và `*_elapsed_time` đều tính bằng **micro-giây (`µs`)** (`1,000,000 µs = 1 giây`; chia `1,000.0` mới ra `ms`).
- `logical_reads`, `physical_reads`, `writes`, `sys.database_files.size`, `sys.allocation_units.total_pages`: đơn vị là **trang `8 KB` (`8-KB pages`)**.
  - Đổi sang `MB`: `pages * 8.0 / 1024.0` (tức `pages / 128.0`).
  - Đổi sang `GB`: `pages * 8.0 / 1048576.0` (tức `pages / 131072.0`).
- `r.granted_query_memory` trong `sys.dm_exec_requests`: đơn vị là **trang `8 KB`**, KHÔNG phải `KB`! Trong khi `requested_memory_kb` / `granted_memory_kb` trong `sys.dm_exec_query_memory_grants` lại tính bằng **`KB`**.
- `sys.traces` (`WHERE is_default = 0 AND status = 1`): nếu `> 0`, có người đang bật SQL Server Profiler trực tiếp lên Production (gây observer overhead nặng trên mọi sự kiện RPC/Batch).

## 5. Phân biệt triệu chứng với nguyên nhân gốc (Symptom vs Root Cause)
- **Triệu chứng `PAGEIOLATCH_SH` tăng vọt + ổ đĩa đọc `100%`** chưa chắc do hỏng SAN/SSD: kiểm tra `PLE` và Top `total_logical_reads` trước — rất thường xuyên do **một nhóm thủ tục màn hình Dashboard/LCD chạy lặp vài giây/lần quét bảng lớn**, đẩy toàn bộ dữ liệu nóng khỏi Buffer Pool khiến các giao dịch OLTP bình thường bị văng xuống đọc đĩa vật lý.
- **Triệu chứng `CXPACKET` đứng số 1 Wait Stats**: `CXPACKET` chỉ cho biết có thực thi song song bị lệch luồng hoặc quét lớn; tuyệt đối không mù quáng hạ `MAXDOP = 1` toàn máy chủ trước khi tìm thủ tục đang quét Full Scan hàng trăm nghìn trang do thiếu điều kiện SARGable hoặc `CONVERT_IMPLICIT`.
- **Triệu chứng hàng trăm phiên treo ở Store A**: nếu tất cả đang chờ `RESOURCE_SEMAPHORE` hoặc `LCK_M_*`, Store A có thể chỉ là **nạn nhân** đứng sau một Store B đang ôm `80 GB` Memory Grant hoặc một phiên `sleeping` quên `COMMIT`.

## 6. Đề xuất giải pháp và kiểm chứng trước/sau
- Chỉ đề xuất can thiệp sau khi đã chỉ ra **bằng chứng định lượng khớp nhân quả** (SPID/Object -> Cơ chế tiêu thụ -> Loại Wait tương ứng).
- **Kiểm chứng sau xử lý**: đối chiếu cùng bộ chỉ số sinh tồn (`Active/Blocked = 0`, `waiter_count = 0`, `runnable_tasks_count` hạ về `< 2`, `PLE` tăng ổn định trở lại theo phút).

## 7. Điều kiện an toàn, tác dụng phụ và giới hạn
- Mọi truy vấn chẩn đoán nóng trên hệ thống đang nghẽn phải gọn nhẹ, ưu tiên đọc DMV trong bộ nhớ; tránh gọi đồng loạt `sys.dm_db_index_physical_stats(..., 'DETAILED')` hoặc quét toàn bộ Plan Cache XML không lọc `TOP` vì chính câu lệnh chẩn đoán sẽ làm trầm trọng thêm nghẽn CPU/Latch.
- Không tự ý chạy `KILL <spid>`, `DBCC FREEPROCCACHE`, hoặc khởi động lại dịch vụ SQL Server khi chưa đánh giá thời gian `ROLLBACK` của giao dịch đó và chưa được Owner phê duyệt.
