# SQL Server DBA Native OpenCode Skills Index

Thư mục này chứa **12 Skills chuẩn Native OpenCode (`skills/<skill-name>/SKILL.md`)** truyền đạt phương pháp suy luận, kiểm định giả thuyết, đo lường DMV/Execution Plan và quy trình can thiệp an toàn của DBA SQL Server thực chiến.

| STT | Skill Name (Thư mục) | Trọng tâm Phương pháp & Tình huống Kích hoạt |
| :-: | :--- | :--- |
| 1 | `sqlserver-triage-and-wait-stats` | Chẩn đoán nhanh sự cố nóng, phân nhánh 6 cơ chế nghẽn qua tỷ lệ `Wait/Elapsed`, hàng đợi Scheduler/Memory/ThreadPool và kỷ luật đơn vị đo DMV. |
| 2 | `sqlserver-execution-plan-and-ce` | Phân tích Showplan XML, bóc tách câu lệnh con trong Store, chẩn đoán `CONVERT_IMPLICIT`, Residual Predicate, sai lệch Cardinality Estimation và Join Elimination. |
| 3 | `sqlserver-zero-index-query-tuning` | 7 mẫu biến đổi cấu trúc T-SQL không cần tạo Index mới (`Zero-Index Tuning`) kèm quy trình kiểm định tương đương 4 bước (`Archive` -> `PARSEONLY` -> `describe_first_result_set` -> `EXCEPT`). |
| 4 | `sqlserver-index-and-statistics-architecture` | Kiểm toán bất đối xứng Index, đánh giá tỷ lệ Đọc/Ghi xuyên các AlwaysOn Replicas, thiết kế Index phủ/gộp và bảo trì Statistics/Index không làm nổ Transaction Log. |
| 5 | `sqlserver-parameter-sensitivity-and-plan-cache` | Chẩn đoán Parameter Sniffing, lệch dữ liệu (`Data Skew`), độ trễ đuôi `p99` và hội chứng mất Plan Cache (`Ghost Stored Procedure`). |
| 6 | `sqlserver-blocking-deadlock-and-transactions` | Truy vết cây khóa Domino (bắt sống cả Root Blocker đang `sleeping` giữ giao dịch mở), giải mã đồ thị XML Deadlock từ `system_health` và gia cố `TRY...CATCH` / `XACT_STATE() = -1`. |
| 7 | `sqlserver-memory-grant-and-buffer-pool` | Xử lý nghẽn `RESOURCE_SEMAPHORE` (Bom RAM Grant hàng chục GB), tối ưu truy vấn giám sát tự gây bệnh và khôi phục `Page Life Expectancy (PLE)` sụt giảm. |
| 8 | `sqlserver-tempdb-and-transaction-log` | Chẩn đoán đầy/nghẽn `TempDB` (User/Internal/Version Store, `PAGELATCH`) và giải phẫu vòng tròn VLF `.ldf` (`sys.dm_db_log_info`, cuộn vòng 2 nhịp `BACKUP LOG` trước khi Shrink). |
| 9 | `sqlserver-lob-storage-compression-and-shrink` | Phân tích dung lượng `LOB_DATA`, chụp X-quang bản đồ GAM `< 300 KB` I/O, nén luồng GZIP `COMPRESS()` qua `VIEW` trong suốt và `DBCC SHRINKFILE` cuốn chiếu xả `low_water_mark_for_ghosts` trên AlwaysOn. |
| 10 | `sqlserver-query-store-dmv-and-xevents` | Khai thác Query Store, tính Delta DMV chống sai số âm khi reset Plan Cache, quy tắc viết truy vấn đơn lệnh tương thích AST `db_read` (`exec-ro`) và kiểm toán nghiệm thu độc lập. |
| 11 | `sqlserver-alwayson-ha-and-replication` | Quản trị AlwaysOn Availability Groups, chẩn đoán `SendQ` vs `RedoQ`, ngăn chặn `SUSPENDED` do đầy đĩa và kiểm soát lệch phiên bản các Database độc lập ngoài cụm AG. |
| 12 | `sqlserver-backup-recovery-and-operational-safety` | Kiểm toán lỗ hổng Backup/Recovery đa máy chủ, checklist bước 1 chống tầm nhìn đường hầm khi lỗi `INSERT/UPDATE`, hậu kiểm chống chạy nhầm file `Archive` và kỷ luật bảo mật. |
