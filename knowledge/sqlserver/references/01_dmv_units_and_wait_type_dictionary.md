# Reference 01 — Từ điển Đơn vị DMV & Cây Quyết định Chẩn đoán Wait Types SQL Server

## 1. Bảng Tra cứu Nhanh Đơn vị Đo của các DMV Cốt lõi
Rất nhiều sai lầm nghiêm trọng của người mới làm DBA và các LLM chưa được hiệu chỉnh bắt nguồn từ việc nhầm lẫn đơn vị giữa `micro-giây (µs)`, `mili-giây (ms)`, `trang 8 KB (8-KB pages)` và `Kilobyte (KB)`.

| DMV / Catalog View | Cột Tiêu biểu | Đơn vị Gốc | Công thức Quy đổi Chuẩn | Ghi chú Quan trọng |
| :--- | :--- | :---: | :--- | :--- |
| `sys.dm_exec_procedure_stats` | `total_worker_time`, `total_elapsed_time`, `min/max_*` | **Micro-giây (`µs`)** | `ms = val / 1000.0`<br>`sec = val / 1000000.0`<br>`hours = val / 3600000000.0` | Bao gồm cả tổng tài nguyên của các Store con gọi lồng bên trong. |
| `sys.dm_exec_query_stats` | `*_worker_time`, `*_elapsed_time` | **Micro-giây (`µs`)** | `ms = val / 1000.0` | Chỉ đo riêng từng câu lệnh (`statement_start_offset`). |
| `sys.dm_exec_query_stats` | `min/max/total_grant_kb`, `*_used_grant_kb` | **Kilobyte (`KB`)** | `MB = val / 1024.0`<br>`GB = val / 1048576.0` | Từ SQL Server 2016 SP2+. `max_grant_kb - max_used_grant_kb` = RAM xin khống. |
| `sys.dm_exec_query_stats` | `*_logical_reads`, `*_physical_reads`, `*_spills` | **Trang `8 KB`** | `MB = val * 8.0 / 1024.0`<br>`GB = val * 8.0 / 1048576.0` | `1 GB = 131,072 trang`; `1 TB = 134,217,728 trang`. |
| `sys.dm_exec_function_stats` | `*_worker_time`, `*_elapsed_time` | **Micro-giây (`µs`)** | `ms = val / 1000.0` | Chỉ thống kê **Scalar UDF** (không chứa Inline/Multi-Statement TVF). |
| `sys.query_store_runtime_stats` | `avg/min/max/last_duration`, `*_cpu_time` | **Micro-giây (`µs`)** | `ms = val / 1000.0` | Lưu bền vững trên đĩa; `start_time`/`end_time` của interval ở múi giờ **UTC**. |
| `sys.dm_exec_requests` | `cpu_time`, `total_elapsed_time`, `wait_time` | **Mili-giây (`ms`)** | `sec = val / 1000.0` | Khác với `dm_exec_query_stats` (`µs`)! |
| `sys.dm_exec_requests` | `granted_query_memory` | **Trang `8 KB`** | `MB = val * 8.0 / 1024.0` | Rất dễ nhầm là `KB` (nhầm sẽ lệch 8 lần!). |
| `sys.dm_exec_query_memory_grants` | `requested_memory_kb`, `granted_memory_kb`, `ideal_memory_kb` | **Kilobyte (`KB`)** | `MB = val / 1024.0` | `grant_time IS NULL` = phiên đang bị treo chờ ở `RESOURCE_SEMAPHORE`. |
| `sys.dm_os_wait_stats` | `wait_time_ms`, `signal_wait_time_ms`, `max_wait_time_ms` | **Mili-giây (`ms`)** | `sec = val / 1000.0` | `resource_wait_ms = wait_time_ms - signal_wait_time_ms`. |
| `sys.database_files` / `sys.master_files` | `size`, `max_size`, `growth` (khi `is_percent_growth = 0`) | **Trang `8 KB`** | `MB = val * 8.0 / 1024.0`<br>`GB = val * 8.0 / 1048576.0` | `max_size = -1` là không giới hạn; `max_size = 268435456` là trần `2 TB` của `.ldf`. |
| `sys.dm_db_log_space_usage` | `total_log_size_in_bytes`, `used_log_space_in_bytes` | **Bytes** | `GB = val / 1073741824.0` | Thay thế chuẩn AST Read-Only cho lệnh `DBCC SQLPERF(LOGSPACE)`. |
| `sys.dm_db_log_info` | `vlf_begin_offset` (**Bytes**), `vlf_size_mb` (**MB**) | **Hỗn hợp!** | `end_mb = vlf_begin_offset / 1048576.0 + vlf_size_mb` | Cực kỳ chú ý: `vlf_begin_offset` là **Bytes** còn `vlf_size_mb` là **MB**! |
| `sys.dm_hadr_database_replica_states` | `log_send_queue_size`, `redo_queue_size`, `*_rate` | **KB** / **KB/s** | `MB = val / 1024.0` | Kiểm tra kèm `low_water_mark_for_ghosts` khi thu hồi dung lượng LOB. |

---

## 2. Cây Quyết định Chẩn đoán 16 Loại Wait Types Trọng yếu

| Wait Type | Bản chất Cơ chế trong SQL Engine | Sai lầm Phổ biến Cần Tránh | Hành động Chẩn đoán & Khắc phục Chuẩn |
| :--- | :--- | :--- | :--- |
| **`RESOURCE_SEMAPHORE`** | Truy vấn chờ cấp Workspace Memory cho phép `Sort` / `Hash`. | Tưởng máy thiếu RAM vật lý hoặc tưởng nghẽn khóa bảng. | Chạy Script `04` tìm truy vấn có `max_grant_mb` hàng GB (thường do `ORDER BY` kèm `NVARCHAR(MAX)` hoặc CTE `ROW_NUMBER()` toàn bảng); sửa sang đọc ngược Index / Late Materialization. |
| **`RESOURCE_SEMAPHORE_QUERY_COMPILE`** | Chờ bộ nhớ để biên dịch câu truy vấn quá phức tạp hoặc bão Recompile. | Nhầm với `RESOURCE_SEMAPHORE` thực thi. | Tìm các câu SQL động ghép hàng nghìn tham số `IN (...)`, các Store đa nhánh quá lớn hoặc lỗi `0%` Plan Cache (`Ghost Proc`). |
| **`PAGEIOLATCH_SH` / `EX`** | Luồng chờ đọc trang dữ liệu (`8 KB`) từ ổ đĩa vật lý lên Buffer Pool RAM. | Vội đổ lỗi cho ổ cứng/SAN chậm ngay lập tức. | Đo `PLE` trước! Nếu `PLE < 300s`, tìm Top `total_logical_reads` (Script `03`) để diệt các Store quét bảng lớn làm trôi Buffer Pool. Chỉ khi `PLE` cao mà độ trễ đọc đĩa `> 20 ms` mới kiểm tra hạ tầng đĩa. |
| **`PAGELATCH_UP` / `EX`** | Tranh chấp chốt bộ nhớ RAM trên cùng trang (đặc biệt trang `PFS/GAM/SGAM` `2:1:1..3` của `TempDB` hoặc trang cuối B-Tree `Last-Page Insert`). | Nhầm với `PAGEIOLATCH` (đọc đĩa vật lý)! `PAGELATCH` hoàn toàn nằm trong RAM. | Xem `wait_resource`: nếu `db_id = 2` (`TempDB`), cân bằng nhiều file dữ liệu `TempDB` cùng kích thước và bảo toàn Temp Table Caching. |
| **`WRITELOG`** | Chờ hệ thống lưu trữ flush khối bộ đệm Transaction Log xuống file `.ldf`. | Tưởng thiếu RAM hoặc thiếu Index đọc. | Kiểm tra độ trễ ghi ổ chứa `.ldf` (`dm_io_virtual_file_stats`), kiểm tra các vòng lặp `COMMIT` từng dòng lẻ hoặc tác vụ dọn/shrink quá lớn không chia batch. |
| **`LCK_M_S` / `U` / `X` / `IX`** | Chờ khóa logic mức Dòng / Trang / Bảng do giao dịch khác đang giữ khóa xung đột. | Chỉ nhìn `dm_exec_requests` nên bỏ sót Head Blocker đang `sleeping`! | Chạy Script `02` truy tới tận `root_blocker_spid` (`tree_level = 0`), đọc `most_recent_sql_handle` để tìm chỗ ngâm giao dịch hoặc câu lệnh ghi quét Full Table gây khóa leo thang. |
| **`LCK_M_SCH_S` / `SCH_M`** | Chờ khóa Lược đồ (`Schema Stability` vs `Schema Modification` — `ALTER`, `REBUILD`, hoặc AlwaysOn Redo DDL). | Chạy `ALTER INDEX` / `ALTER PROC` giờ cao điểm khi đang có báo cáo chạy dài. | Trên Primary dùng `WAIT_AT_LOW_PRIORITY` cho Online Index; trên Readable Secondary tìm câu báo cáo dài chặn luồng Redo `Sch-M`. |
| **`SOS_SCHEDULER_YIELD`** | Tác vụ dùng hết định mức `4 ms` CPU quantum và tự nhường core để xếp hàng chạy tiếp (`Runnable Queue`). | Nghĩ là lỗi cấu hình HĐH. | Triệu chứng thuần túy của bão quét trang trong RAM (`Logical Reads` cao, Scalar UDF, Hash/Sort lớn). Tối ưu Top CPU trong Script `03`. |
| **`CXPACKET` / `CXCONSUMER`** | Đồng bộ các luồng thực thi song song (`DOP > 1`), nổi bật khi dữ liệu phân bố lệch giữa các luồng. | Hạ mù quáng `MAXDOP = 1` toàn máy chủ làm chết các báo cáo hợp lệ. | Tối ưu các câu OLTP bị mất khả năng Seek (`CONVERT_IMPLICIT`, thiếu lọc trước CTE) khiến Cost vượt `Cost Threshold for Parallelism` oan uổng. |
| **`THREADPOOL`** | Toàn bộ `max_workers_count` đã cạn kiệt; kết nối mới không có Worker Thread để chạy! | Cố tăng `max_workers_count` (càng làm nổ bộ nhớ stack và context-switch!). | Nguyên nhân luôn là hàng trăm phiên bị kẹt đồng thời (do dây chuyền Blocking, `RESOURCE_SEMAPHORE` hoặc gọi HTTP trong SQL treo). Giải phóng gốc nghẽn! |
| **`ASYNC_NETWORK_IO`** | SQL Server đã có sẵn kết quả nhưng phải chờ ứng dụng Client đọc hết dữ liệu qua socket mạng. | Tưởng lỗi card mạng máy chủ. | `99%` do ứng dụng kéo `SELECT *` hàng trăm nghìn dòng / cột LOB lớn về xử lý từng dòng (`RBAR`) phía C#/Java mà không phân trang. |
| **`PREEMPTIVE_OS_*` / `OLEDB`** | Luồng SQL chuyển sang chế độ Preemptive của Windows để gọi ra ngoài SQL Engine (COM `sp_OACreate`, Linked Server, File OS, AD Auth). | Tìm cách tối ưu Index trên câu SQL trong khi nó đang chờ HTTP API ngoài! | Tách tuyệt đối lời gọi HTTP/REST/File ra khỏi Stored Procedure (xem `EXP-SQL-11`); với Linked Server đẩy phép lọc sang máy đích bằng `sp_executesql`. |
| **`HADR_SYNC_COMMIT`** | Primary chờ Synchronous Replica xác nhận đã ghi khối Transaction Log xuống đĩa xong mới hoàn tất `COMMIT`. | Chỉ kiểm tra máy Primary mà quên kiểm tra đĩa `.ldf` và tải I/O bên Secondary. | Kiểm tra mạng giữa 2 node và độ trễ ổ đĩa `.ldf` / tải I/O cục bộ trên Synchronous Secondary Replica. |
