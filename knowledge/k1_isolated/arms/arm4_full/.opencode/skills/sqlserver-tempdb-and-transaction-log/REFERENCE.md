# Tài liệu đọc sâu — sqlserver-tempdb-and-transaction-log

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-tempdb-and-transaction-log/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## Chi tiết
- Sys.dm_db_file_space_usage trong tempdb; sys.dm_db_session_space_usage/task_space_usage, chú ý task còn chạy và counters cộng khi kết thúc; phối hợp version store/active snapshot và version engine. PAGELATCH là memory latch, PAGEIOLATCH I/O wait; map resource/alloc page trước khi chỉnh tempdb files. Equal sizing/growth thường hữu ích, số file theo contention/capacity.
- sys.databases.log_reuse_wait_desc là lý do tại lần kiểm tra, LOG_BACKUP/ACTIVE_TRANSACTION/AVAILABILITY_REPLICA/REPLICATION/CHECKPOINT... cần đối chiếu bằng chứng; NOTHING không có nghĩa 0 used. dm_db_log_space_usage bytes/percent.
- Khi có dữ liệu VLF hợp lệ đã được cấp phép, nhóm file_id và so begin offsets, kích thước VLF là MB làm tròn; xem giới hạn AST bên dưới. VLF count và layout ảnh hưởng recovery, 1000 không phải magic threshold. Nếu VLF active pin đuôi file, khắc phục nguyên nhân, chờ điều kiện truncation/VLF wrap tự nhiên, không spam shrink.
- FULL/BULK_LOGGED log backup theo chain/RPO, không đổi SIMPLE để lấy chỗ; thay recovery model là quyết định khôi phục thảm họa được duyệt. Với DB SIMPLE không có nhu cầu PITR, vẫn không shrink nếu growth lặp. Checkpoint/backup không đảm bảo đuôi free khi active.
Nguồn: https://learn.microsoft.com/sql/relational-databases/logs/manage-the-size-of-the-transaction-log-file ; https://learn.microsoft.com/en-us/sql/relational-databases/logs/troubleshoot-a-full-transaction-log-sql-server-error-9002

Nguồn kinh nghiệm: EXP-SQL-07, EXP-SQL-09, EXP-SQL-10, EXP-SQL-15, EXP-SQL-16.

## Mẫu read-only: log space và file log

AST hiện tại **từ chối** sys.dm_db_log_info(DB_ID()) (unknown anonymous function), cả khi điều kiện version/quyền SQL Server phù hợp. Không chạy hàm qua db_read/exec-ro hoặc tìm cách lách. Mẫu được phép hiện tại chỉ đo tổng log và cỡ từng file:

```sql
SELECT DB_ID() AS database_id, total_log_size_in_bytes,
       used_log_space_in_bytes, used_log_space_in_percent
FROM sys.dm_db_log_space_usage;
```

```sql
SELECT file_id, name, size / 128.0 AS file_size_mib
FROM sys.database_files
WHERE type = 1
ORDER BY file_id;
```

Không suy tổng % used thành tỷ lệ VLF active hoặc vị trí VLF theo file. Khi đã có dữ liệu VLF hợp lệ do Owner cung cấp trong phạm vi được phép, nhóm theo file_id: active_count / total_count, có thể thêm tỷ lệ tổng vlf_size_mb active / total; vlf_size_mb được làm tròn nên ước lượng kích thước. Tail offset = MAX(vlf_begin_offset), last active offset = MAX(offset có vlf_active=1); nếu bằng nhau thì VLF cuối active, không có dãy VLF inactive sau nó. Nếu last active NULL thì không có VLF active quan sát được. Khoảng cách giữa begin offsets không phải chính xác dung lượng shrink. Cần thêm trạng thái log, epoch, workload và policy; không giả vờ có số liệu VLF nếu tool từ chối. SQL Server 2016 SP2+ hỗ trợ DMV (kiểm tra version và quyền).

## Mẫu read-only: TempDB space

Chỉ chạy trên endpoint được phép kết nối tới tempdb, không USE hoặc cross-database bypass; nếu không được cấp quyền, báo thiếu dữ liệu. Các cột reserved là theo file, dùng MiB (8-KB pages / 128.0). Không cộng các loại như thể tất cả đều là số used tuyệt đối.

```sql
SELECT file_id,
       user_object_reserved_page_count / 128.0 AS user_object_mib,
       internal_object_reserved_page_count / 128.0 AS internal_object_mib,
       version_store_reserved_page_count / 128.0 AS version_store_mib,
       unallocated_extent_page_count / 128.0 AS unallocated_mib
FROM sys.dm_db_file_space_usage
WHERE DB_ID() = DB_ID(N'tempdb')
ORDER BY file_id;
```

## Bẫy #temp và @TableVar
- #temp có statistics (tùy thao tác), có thể tạo index phù hợp; cost tạo/drop, ghi tempdb, recompilation và caching phụ thuộc cách dùng. Table variable cũng dùng tempdb (trừ dạng memory-optimized), không phải chỉ ở RAM; không có distribution/column statistics như #temp.
- SQL Server 2019+ compat >=150, TVDC được bật: defer compilation statement dùng @TableVar đến lần thực thi đầu, lấy row count thực khi compile thay guess cũ; cached plan có thể tái dùng sai với lần sau có volume khác. Không có histogram mới; đo CE/plan, compile cost và workload, không thay hàng loạt.
- SP tần suất cao tạo/drop #temp có thể gây metadata contention PAGELATCH_EX/SH trên system catalog (ví dụ sysschobjs). Xác minh wait_resource/tempdb page/object và concurrent creation/drop; phân biệt PFS/GAM/SGAM allocation latch với metadata latch, không mặc định tăng số file chữa metadata. Temp table caching hoặc memory-optimized tempdb metadata (SQL 2019+, điều kiện/version và cần approval cấu hình) là lựa chọn kiểm chứng, không mặc định. #temp/DECLARE/@TableVar là ngữ nghĩa thiết kế SP, không là câu lệnh db_read.

Nguồn: https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-views/sys-dm-db-log-info-transact-sql ; https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-views/sys-dm-db-file-space-usage-transact-sql ; https://learn.microsoft.com/sql/relational-databases/performance/intelligent-query-processing-details ; https://learn.microsoft.com/en-us/shows/sql-workshops/tempdb-metadata-contention-in-sql-server-table-variable-vs-temporary-table

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
