# Long-Term Memory — Phần 1: Bất biến Kỹ thuật Chung của SQL Server Engine (Universal SQL Server Invariants)

> **Phân loại Memory**: **Kiến thức bất biến của SQL Server Engine** (đúng trên mọi môi trường SQL Server 2016 SP2 / 2017 / 2019 / 2022, độc lập với hạ tầng riêng của từng tổ chức).

## 1. Bảng Chuẩn Đơn vị Đo Lường của các DMV Cốt lõi (Tránh Sai Số `1,000x` hoặc `8x`)
- **Đơn vị Micro-giây (`µs` — `1,000,000 µs = 1 giây`, chia `1,000.0` ra `ms`)**:
  - Toàn bộ cột `*_worker_time` (CPU) và `*_elapsed_time` (Duration) trong: `sys.dm_exec_procedure_stats`, `sys.dm_exec_query_stats`, `sys.dm_exec_function_stats`, `sys.dm_exec_trigger_stats`, và các cột `*_duration` / `*_cpu_time` trong `sys.query_store_runtime_stats`.
- **Đơn vị Mili-giây (`ms` — `1,000 ms = 1 giây`)**:
  - `wait_time`, `total_elapsed_time`, `cpu_time` trong `sys.dm_exec_requests`; `cpu_time`, `total_elapsed_time` trong `sys.dm_exec_sessions`; `wait_time_ms`, `signal_wait_time_ms`, `max_wait_time_ms` trong `sys.dm_os_wait_stats`; `wait_duration_ms` trong `sys.dm_os_waiting_tasks`; `io_stall_*_ms` trong `sys.dm_io_virtual_file_stats`.
- **Đơn vị Trang `8 KB` (`8-KB Pages` — nhân `8.0 / 1024.0` ra `MB`; nhân `8.0 / 1048576.0` ra `GB`)**:
  - `logical_reads`, `physical_reads`, `writes` trong mọi DMV thực thi; `granted_query_memory` trong `sys.dm_exec_requests`; `size` trong `sys.database_files` & `sys.master_files`; `total_pages`, `used_pages`, `data_pages` trong `sys.allocation_units`; các cột `*_page_count` trong `sys.dm_db_file_space_usage`, `sys.dm_db_session_space_usage`, `sys.dm_db_task_space_usage`.
- **Đơn vị Kilobyte (`KB` — chia `1024.0` ra `MB`; chia `1048576.0` ra `GB`)**:
  - `*_grant_kb` trong `sys.dm_exec_query_stats`; `requested_memory_kb`, `granted_memory_kb`, `ideal_memory_kb`, `used_memory_kb`, `max_used_memory_kb` trong `sys.dm_exec_query_memory_grants` và `sys.dm_exec_query_resource_semaphores`; `log_send_queue_size`, `redo_queue_size`, `log_send_rate`, `redo_rate` trong `sys.dm_hadr_database_replica_states`.
- **Đơn vị Byte (`Bytes` — chia `1073741824.0` ra `GB`)**:
  - `total_bytes`, `available_bytes` trong `sys.dm_os_volume_stats`; các cột `*_in_bytes` trong `sys.dm_db_log_space_usage`; `backup_size`, `compressed_backup_size` trong `msdb.dbo.backupset`; `vlf_begin_offset` trong `sys.dm_db_log_info` (riêng `vlf_size_mb` trong `sys.dm_db_log_info` lại tính bằng **`MB`**!).

## 2. Luật Ưu tiên Kiểu Dữ liệu (`Data Type Precedence`) & `CONVERT_IMPLICIT`
- Thứ tự ưu tiên từ cao xuống thấp thường gặp: `DATETIME2` > `DATETIME` > `DATE` > `FLOAT` > `DECIMAL` > `BIGINT` > `INT` > `SMALLINT` > `TINYINT` > `BIT` > **`NVARCHAR`** > **`VARCHAR`**.
- Khi so sánh hai biểu thức khác kiểu, SQL Server **luôn ép kiểu có độ ưu tiên thấp hơn lên kiểu có độ ưu tiên cao hơn**:
  - Tham số `@p NVARCHAR(50)` so với cột `Col VARCHAR(20)` $\rightarrow$ ép kiểu phía cột `CONVERT_IMPLICIT(NVARCHAR(50), Col)` $\rightarrow$ **mất khả năng `Index Seek` trên `Col`**!
  - Cột `Col VARCHAR(20)` so với hằng số `12345` (`INT`) $\rightarrow$ ép kiểu toàn bộ cột chuỗi sang `INT` $\rightarrow$ vừa **mất `Index Seek`**, vừa **văng lỗi `Conversion failed`** ngay khi gặp 1 dòng chứa chữ cái!

## 3. Hành vi Bản chất của Giao dịch, Hàm và Tác vụ Bảo trì
- **`XACT_STATE()` trong `BEGIN CATCH`**:
  - `1`: Có giao dịch đang mở và còn khả năng `COMMIT`.
  - `0`: Không có giao dịch mở cho phiên hiện tại.
  - `-1`: Giao dịch đã rơi vào trạng thái **Uncommittable (Doomed)** — mọi thao tác ghi (kể cả `INSERT` bảng log lỗi!) hoặc `COMMIT` đều bị cấm và ném lỗi nghiêm trọng (`Error 3930` / `Severe Error 0`); hành động hợp lệ duy nhất là `ROLLBACK TRANSACTION`.
- **Giới hạn của `SET PARSEONLY ON` và `STRING_AGG` / `SQL_VARIANT_PROPERTY`**:
  - `SET PARSEONLY ON` **không phát hiện được lỗi trùng tên cột trả về** trong `CREATE/ALTER FUNCTION ... RETURNS TABLE` (Inline TVF) hoặc `VIEW`; bắt buộc dùng `sys.dm_exec_describe_first_result_set` để kiểm định tập cột.
  - `STRING_AGG(col, ', ')` trả kiểu cùng độ dài đầu vào (tối đa `8,000 bytes` cho `VARCHAR`/`NVARCHAR(n)`) và ném lỗi `8000 bytes` nếu tràn; phải bọc `STRING_AGG(CAST(col AS NVARCHAR(MAX)), N', ')` khi gom danh sách dài.
  - `SQL_VARIANT_PROPERTY` không chấp nhận kiểu `NVARCHAR(MAX)` / `VARBINARY(MAX)`; phải kiểm tra kiểu cột qua `sys.columns` hoặc `sys.dm_exec_describe_first_result_set`.
- **Cơ chế Cắt Gọn File (`.ldf` VLF & `.mdf` Versioned Ghost LOB trên AlwaysOn)**:
  - Trên `.ldf`: `DBCC SHRINKFILE` chỉ cắt được các VLF `vlf_active = 0` nằm sau `max_active_end_mb`. Nếu VLF cuối cùng đang active, cần `BACKUP LOG` để giải phóng đầu file, đợi con trỏ cuộn vòng về `VLF #1`, rồi `BACKUP LOG` lần 2 mới cắt được đuôi.
  - Trên `.mdf`/`.ndf` chứa `LOB_DATA` thuộc cụm AlwaysOn có **Readable Secondary**: các trang LOB vừa di dời bởi `DBCC SHRINKFILE` bị giữ ở trạng thái **Versioned Ghost** cho tới khi mọi Readable Secondary thực thi xong `Redo` qua LSN đó và đẩy mốc `low_water_mark_for_ghosts` lên; phải chờ `redo_queue_size` rút xuống thấp rồi chạy `CHECKPOINT` + `DBCC SHRINKFILE(..., TRUNCATEONLY)` mới thu hồi được dung lượng về HĐH.
  - Mỗi trang **GAM** quản lý đúng `511,232` trang (`~3.90 GB`), xuất hiện tại `page_id = 2` và mọi bội số `k * 511,232`.
