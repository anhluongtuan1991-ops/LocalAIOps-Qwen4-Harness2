# Tài liệu đọc sâu — sqlserver-backup-recovery-and-operational-safety

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-backup-recovery-and-operational-safety/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Đối chiếu cụ thể
- sys.databases (state, source_database_id, recovery_model, is_read_only); msdb.dbo.backupset/backupmediafamily/backupmediaset trong phạm vi thực tế; sysjobhistory cần quyền/đường kết nối phù hợp. So sánh backup type/finish date/LSN/is_copy_only với policy, file media và khả năng restore; snapshot/RESTORING có quy tắc riêng.
- FULL/BULK_LOGGED cần log backup theo RPO; last_log_backup_lsn NULL riêng lẻ không chứng minh không có full khởi tạo. Kiểm tra lịch sử và recovery state. Không mặc định model/msdb là SIMPLE.
- AG: preferred replica là preference, không tự enforce; xác minh backup chạy đúng nơi. Trước SQL Server 2025, secondary chỉ hỗ trợ copy-only full và log theo hạn chế tương ứng; từ SQL Server 2025 hỗ trợ thêm full/differential trên secondary đủ điều kiện. Đối chiếu version, distributed AG và tài liệu: https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/active-secondaries-backup-on-secondary-replicas-always-on-availability-groups
- Lỗi 1101/1105, 9002: kiểm tra sys.database_files/sys.dm_db_log_space_usage/log_reuse_wait_desc, disk/autogrowth, active transaction; metadata dependencies có thể thiếu dynamic SQL. Chỉ mở rộng endpoint phù hợp.
- Restore test khi được phê duyệt, ở phạm vi không đè production; kiểm tra chain, recovery point, keys, kết quả ứng dụng, thời gian. Bảo toàn audit và DLP. Source live phải đúng version; modify_date vài dòng không đủ nếu cần hash toàn definition.

Nguồn kinh nghiệm: EXP-SQL-13, EXP-SQL-14, EXP-SQL-15, EXP-SQL-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
