# Tài liệu đọc sâu — sqlserver-tempdb-and-transaction-log

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-tempdb-and-transaction-log/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Chi tiết
- Sys.dm_db_file_space_usage trong tempdb; sys.dm_db_session_space_usage/task_space_usage, chú ý task còn chạy và counters cộng khi kết thúc; phối hợp version store/active snapshot và version engine. PAGELATCH là memory latch, PAGEIOLATCH I/O wait; map resource/alloc page trước khi chỉnh tempdb files. Equal sizing/growth thường hữu ích, số file theo contention/capacity.
- sys.databases.log_reuse_wait_desc là lý do tại lần kiểm tra, LOG_BACKUP/ACTIVE_TRANSACTION/AVAILABILITY_REPLICA/REPLICATION/CHECKPOINT... cần đối chiếu bằng chứng; NOTHING không có nghĩa 0 used. dm_db_log_space_usage bytes/percent.
- sys.dm_db_log_info(DB_ID()) nếu sẵn có; group file_id, vlf_begin_offset bytes + vlf_size_mb*1048576, max active end theo file. VLF count và layout ảnh hưởng recovery, 1000 không phải magic threshold. Nếu active pinned tail, khắc phục nguyên nhân, chờ điều kiện truncation/VLF wrap tự nhiên, không spam shrink.
- FULL/BULK_LOGGED log backup theo chain/RPO, không đổi SIMPLE để lấy chỗ; thay recovery model là quyết định khôi phục thảm họa được duyệt. Với DB SIMPLE không có nhu cầu PITR, vẫn không shrink nếu growth lặp. Checkpoint/backup không đảm bảo đuôi free khi active.
Nguồn: https://learn.microsoft.com/sql/relational-databases/logs/manage-the-size-of-the-transaction-log-file ; https://learn.microsoft.com/en-us/sql/relational-databases/logs/troubleshoot-a-full-transaction-log-sql-server-error-9002

Nguồn kinh nghiệm: EXP-SQL-07, EXP-SQL-09, EXP-SQL-10, EXP-SQL-15, EXP-SQL-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
