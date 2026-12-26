---
name: sqlserver-tempdb-and-transaction-log
description: "Điều tra TempDB user/internal/version store, allocation latch, transaction log reuse wait/VLF và phân biệt bảng log nghiệp vụ."
---

# TempDB và transaction log: phân biệt tài nguyên và vòng đời

Xác minh DB/file, scope, recovery model, file size/used/growth/disk và lý do không tái sử dụng log. Bảng audit/app log (.mdf/.ndf) khác file transaction log (.ldf); không tự xóa bảng nghiệp vụ.

- **TempDB:** phân biệt user objects, internal objects/spills và version store (version/ADR có khác biệt). Sys.dm_db_file_space_usage, session/task space usage, active snapshot; đối chiếu allocations/dealloc, active query và latch vs I/O. Không áp số file 4/8 cố định.
- **Log:** log_reuse_wait_desc + dm_db_log_space_usage, active transactions, AG/replication, backup chain; NOTHING không đồng nghĩa log trống. Truncation logic khác shrink vật lý.
- **VLF:** log file shrink chỉ giải phóng inactive VLF ở đuôi nếu đủ điều kiện; dm_db_log_info nếu version và quyền cho phép. Kiểm tra theo từng file, không ép 2 log backups, chờ 1–2 phút hoặc target cỡ cố định.
- **Capacity:** định cỡ theo peak generation/retention/RPO maintenance, free disk và growth impact. Đừng định kỳ shrink khi file sẽ mọc lại.

Không tự thay recovery model, phá chain, backup, shrink, bổ sung file, kill transaction. Mọi thay đổi theo Owner; kiểm chứng recovery chain, log usage, waits, AG và workload.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-07, EXP-SQL-09, EXP-SQL-10, EXP-SQL-15, EXP-SQL-16 là nguồn tham khảo, không phải dữ kiện hiện tại.
