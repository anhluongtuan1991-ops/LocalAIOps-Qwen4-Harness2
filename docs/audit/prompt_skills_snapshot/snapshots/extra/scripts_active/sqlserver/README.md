# SQL Server DBA Reusable Scripts Catalog

Thư mục `scripts/` cung cấp **14 kịch bản SQL tái sử dụng** đã được làm sạch `100%` thông tin nhạy cảm, phân tách nghiêm ngặt thành **3 phân nhóm an toàn thực thi**:

1. **`DIAGNOSTIC_READONLY_SINGLE_STMT` (`01` .. `08`)**: Truy vấn **đơn lệnh `SELECT / WITH ... SELECT`** tương thích `100%` với bộ kiểm duyệt AST `sqlglot` (`runtime.sql_safety` — không dùng `USE`, `SET`, `DECLARE`, `#Temp`, `DBCC`, `EXEC`). AI Local có thể gọi trực tiếp qua công cụ `db_read` (`exec-ro`).
2. **`DIAGNOSTIC_READONLY_BATCH` (`09` .. `11`)**: Kịch bản chẩn đoán sâu đa câu lệnh chỉ đọc (dùng bảng tạm `#Snap`, `sys.dm_exec_describe_first_result_set`, hoặc `DBCC PAGE` đọc trang GAM `< 300 KB` I/O) dành cho phiên quản trị SSMS / `sqlcmd` / khung kiểm thử trước triển khai.
3. **`CONTROLLED_CHANGE_TEMPLATE` (`12` .. `14`)**: Khuôn mẫu thay đổi cấu hình / bảo trì cơ sở dữ liệu có kiểm soát (**bắt buộc có phê duyệt rõ ràng của Owner trước khi áp dụng**).

| Mã Script | Phân nhóm | Phiên bản SQL | Quyền Yêu cầu | Mục đích & Giá trị Cốt lõi |
| :--- | :---: | :---: | :---: | :--- |
| `01_diag_ro_instance_vitals_and_waits.sql` | `READONLY_SINGLE_STMT` | 2016 SP2–2022 | `VIEW SERVER STATE` | Chụp tức thời hàng đợi CPU, ThreadPool, `RESOURCE_SEMAPHORE`, Active/Blocked/Sleeping-Open-Tran, `PLE` và Top 5 Wait Types. |
| `02_diag_ro_blocking_tree_with_sleeping_root.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW SERVER STATE` | Dựng cây khóa Blocking đệ quy, bắt sống cả Root Blocker đang `sleeping` giữ `open_tran > 0` qua `most_recent_sql_handle`. |
| `03_diag_ro_top_resource_procedures_and_functions_24h.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW SERVER STATE` | Xếp hạng Top 50 Stored Procs, Scalar UDFs và TVFs/Triggers nặng nhất 24h trên toàn bộ User DBs (`< 300 ms`). |
| `04_diag_ro_statement_hotspot_and_memory_grants.sql` | `READONLY_SINGLE_STMT` | 2016 SP2–2022 | `VIEW SERVER STATE` | Bóc tách điểm nóng cấp câu lệnh con, tỷ lệ `% Wait`, Memory Grant xin khống (`wasted_grant_mb`) và `TempDB Spills`. |
| `05_diag_ro_storage_files_vlf_and_log_reuse.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW DATABASE STATE` | Kiểm tra dung lượng thực dùng/trống của `.mdf/.ndf/.ldf` và `log_reuse_wait_desc` bằng DMV chuẩn AST (thay `DBCC SQLPERF`). |
| `06_diag_ro_alwayson_ag_health_and_non_ag_drift.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW SERVER STATE` | Kiểm tra sức khỏe AlwaysOn AG (`SendQ`, `RedoQ`, `low_water_mark_for_ghosts`) và liệt kê các DB Standalone ngoài AG. |
| `07_diag_ro_backup_coverage_and_gap_audit.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW ANY DATABASE` + `msdb` | Đối chiếu `sys.databases` với `msdb.dbo.backupset` phát hiện DB bị bỏ sót Full Backup hoặc thiếu cắt Transaction Log. |
| `08_diag_ro_table_lob_footprint_and_index_asymmetry.sql` | `READONLY_SINGLE_STMT` | 2016–2022 | `VIEW DEFINITION` | Bóc tách dung lượng `IN_ROW` vs `LOB_DATA` theo từng bảng/Filegroup và phát hiện bảng lớn có `0` Nonclustered Index. |
| `09_diag_batch_health_monitor_full.sql` | `READONLY_BATCH` | 2016 SP2–2022 | `VIEW SERVER STATE` | Báo cáo sức khỏe 4 bảng đầy đủ với 3 tầng SQL Text (`requests` + `connections` + `input_buffer`) và `TempDB` theo SPID. |
| `10_diag_batch_predeploy_4step_equivalence_harness.sql` | `READONLY_BATCH` | 2016–2022 | `VIEW DEFINITION` + `SELECT` | Khung kiểm định hợp đồng cột `dm_exec_describe_first_result_set` (bắt trùng cột TVF) và đối soát `EXCEPT` hai chiều. |
| `11_diag_batch_gam_extent_xray_noscan.sql` | `READONLY_BATCH` | 2016–2022 | `sysadmin` (`DBCC PAGE`) | Chụp X-quang bản đồ Extent `GAM` ở đuôi file dữ liệu trăm GB với `< 300 KB` I/O để tính trước lượng trang dời & Log khi Shrink. |
| `12_change_template_safe_hadr_backup_proc.sql` | `CONTROLLED_CHANGE` | 2016–2022 | `sysadmin` | Khuôn mẫu `usp_DBA_SafeBackup` (`FULL` & `LOG`) tự lọc `ONLINE`, `SIMPLE`, `RESTORING`, AlwaysOn Preferred Replica & `COPY_ONLY`. |
| `13_change_template_online_gzip_compress_view_migration.sql` | `CONTROLLED_CHANGE` | 2016 SP1–2022 | `db_owner` / `sysadmin` | Khuôn mẫu nén JSON/LOB bằng `COMPRESS()` trên Filegroup `PAGE` đọc trong suốt qua `VIEW WITH (NOLOCK)` + di trú lô nhỏ. |
| `14_change_template_safe_stepped_lob_shrink_and_vlf_wrap.sql` | `CONTROLLED_CHANGE` | 2016 SP2–2022 | `db_owner` / `sysadmin` | Khuôn mẫu Stepped `DBCC SHRINKFILE` 6 chốt bảo vệ trên AlwaysOn (xả `RedoQ`/Ghost) và cuộn vòng 2 nhịp VLF thu gọn `.ldf`. |
