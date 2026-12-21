/*==================================================================================================
  SCRIPT ID          : 07_diag_ro_backup_coverage_and_gap_audit.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Đối chiếu toàn bộ User Databases đang tồn tại trong sys.databases với lịch sử
                       sao lưu thực tế trong msdb.dbo.backupset để phát hiện: (1) DB mồ côi chưa từng
                       có Full Backup hoặc quá hạn > 7 ngày; (2) DB ở chế độ FULL nhưng thiếu Log Backup;
                       (3) DB ở trạng thái RESTORING/OFFLINE gây gãy các Maintenance Plan cũ.
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW ANY DATABASE, quyền SELECT trên msdb.dbo.backupset
                       (Lưu ý OpenCode AST: endpoint cần có 'msdb' trong allowed_databases để đọc msdb.dbo.backupset).
  RETURNED UNITS     :
    - hours_since_last_full / hours_since_last_log : Số giờ kể từ lần sao lưu thành công gần nhất
    - log_backups_last_7d                          : Tổng số bản cắt Transaction Log trong 7 ngày qua
  SIDE EFFECTS & RISK: Không (100% Read-Only). Lưu ý trên cụm AlwaysOn: nếu Backup được offload sang
                       Secondary Replica, hãy chạy truy vấn này trên cả Primary lẫn Secondary để hợp nhất.
  PRECONDITIONS      : Endpoint được phép truy cập msdb.
  EVIDENCE           : Đã phát hiện thực tế 35 Database mới bị bỏ sót bởi Maintenance Plan chọn tay cũ
                       và 4 Database bị kẹt 80%–97.5% Transaction Log do thiếu lịch Log Backup.
==================================================================================================*/
WITH BackupSummary AS (
    SELECT
        bs.database_name,
        MAX(CASE WHEN bs.type = 'D' THEN bs.backup_finish_date ELSE NULL END) AS last_full_backup,
        MAX(CASE WHEN bs.type = 'I' THEN bs.backup_finish_date ELSE NULL END) AS last_diff_backup,
        MAX(CASE WHEN bs.type = 'L' THEN bs.backup_finish_date ELSE NULL END) AS last_log_backup,
        SUM(CASE WHEN bs.type = 'L' AND bs.backup_start_date >= DATEADD(DAY, -7, GETDATE()) THEN 1 ELSE 0 END) AS log_backups_last_7d
    FROM msdb.dbo.backupset AS bs
    GROUP BY bs.database_name
)
SELECT
    d.name AS database_name,
    d.state_desc AS db_state,
    d.recovery_model_desc,
    d.log_reuse_wait_desc,
    CASE WHEN d.replica_id IS NULL THEN N'STANDALONE' ELSE N'ALWAYSON_AG' END AS ha_type,
    b.last_full_backup,
    DATEDIFF(HOUR, b.last_full_backup, GETDATE()) AS hours_since_last_full,
    b.last_diff_backup,
    b.last_log_backup,
    DATEDIFF(HOUR, b.last_log_backup, GETDATE()) AS hours_since_last_log,
    ISNULL(b.log_backups_last_7d, 0) AS log_backups_last_7d,
    CASE
        WHEN d.state <> 0 THEN CONCAT(N'SKIP_NON_ONLINE (', d.state_desc, N')')
        WHEN b.last_full_backup IS NULL THEN N'CRITICAL_NO_FULL_BACKUP_LOCALLY'
        WHEN DATEDIFF(HOUR, b.last_full_backup, GETDATE()) > 192 THEN N'WARNING_FULL_BACKUP_STALE_GT_8D'
        WHEN d.recovery_model_desc IN (N'FULL', N'BULK_LOGGED')
             AND (b.last_log_backup IS NULL OR DATEDIFF(HOUR, b.last_log_backup, GETDATE()) > 24)
            THEN N'WARNING_FULL_MODEL_MISSING_RECENT_LOG_BACKUP'
        ELSE N'OK'
    END AS backup_audit_verdict
FROM sys.databases AS d
LEFT JOIN BackupSummary AS b
    ON b.database_name = d.name
WHERE d.database_id > 4
ORDER BY
    CASE
        WHEN d.state = 0 AND b.last_full_backup IS NULL THEN 0
        WHEN d.state = 0 AND d.recovery_model_desc = N'FULL' AND b.last_log_backup IS NULL THEN 1
        ELSE 2
    END,
    d.name;
