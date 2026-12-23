/*==================================================================================================
  SCRIPT ID          : 06_diag_ro_alwayson_ag_health_and_non_ag_drift.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Kiểm tra toàn diện trạng thái từng Database trên Instance đối với AlwaysOn AG:
                       phân biệt rõ Database nào thuộc AG (kèm vai trò PRIMARY/SECONDARY, Send Queue KB,
                       Redo Queue KB và mốc low_water_mark_for_ghosts) với Database nào là STANDALONE
                       nằm ngoài AG (có nguy cơ lệch phiên bản Store và thiếu Job Backup riêng).
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - log_send_queue_kb / redo_queue_kb  : Kilobytes (KB; chia 1024 ra MB; > 32,768 KB cần chú ý tiết lưu)
    - log_send_rate_kb_s / redo_rate_kb_s: Tốc độ gửi/phát lại tính bằng KB/giây
    - low_water_mark_for_ghosts          : Số thứ tự chặn dọn trang Ghost bởi Readable Secondary
  SIDE EFFECTS & RISK: Không (100% Read-Only).
  PRECONDITIONS      : Chạy trước mọi đợt triển khai DDL đa máy chủ, kiểm tra nghẽn đồng bộ hoặc trước
                       khi chạy DBCC SHRINKFILE dữ liệu LOB trên cụm AlwaysOn.
  EVIDENCE           : Đã dùng thực tế để phát hiện RedoQ 865 MB trên Readable Secondary ghim mốc
                       low_water_mark_for_ghosts và phát hiện các DB ngoài AG bị lệch phiên bản Store.
==================================================================================================*/
SELECT
    d.name AS database_name,
    d.state_desc AS db_state,
    d.recovery_model_desc,
    d.log_reuse_wait_desc,
    CASE WHEN d.replica_id IS NULL THEN N'STANDALONE_NON_AG' ELSE N'IN_ALWAYSON_AG' END AS ha_membership,
    ISNULL(ag.name, N'(None)') AS ag_name,
    ISNULL(ar.replica_server_name, CAST(SERVERPROPERTY('ServerName') AS NVARCHAR(128))) AS replica_server,
    ISNULL(ars.role_desc, N'STANDALONE') AS replica_role,
    ISNULL(ar.availability_mode_desc, N'N/A') AS commit_mode,
    ISNULL(drs.synchronization_state_desc, N'N/A') AS sync_state,
    ISNULL(drs.synchronization_health_desc, N'N/A') AS sync_health,
    ISNULL(drs.is_suspended, 0) AS is_suspended,
    ISNULL(drs.suspend_reason_desc, N'') AS suspend_reason,
    ISNULL(drs.log_send_queue_size, 0) AS log_send_queue_kb,
    ISNULL(drs.log_send_rate, 0) AS log_send_rate_kb_s,
    ISNULL(drs.redo_queue_size, 0) AS redo_queue_kb,
    ISNULL(drs.redo_rate, 0) AS redo_rate_kb_s,
    drs.low_water_mark_for_ghosts,
    drs.last_commit_time
FROM sys.databases AS d
LEFT JOIN sys.dm_hadr_database_replica_states AS drs
    ON d.database_id = drs.database_id
LEFT JOIN sys.availability_groups AS ag
    ON drs.group_id = ag.group_id
LEFT JOIN sys.availability_replicas AS ar
    ON drs.replica_id = ar.replica_id
LEFT JOIN sys.dm_hadr_availability_replica_states AS ars
    ON drs.replica_id = ars.replica_id
WHERE d.database_id > 4
ORDER BY
    CASE WHEN drs.is_suspended = 1 THEN 0 WHEN d.replica_id IS NOT NULL THEN 1 ELSE 2 END,
    ISNULL(drs.redo_queue_size, 0) DESC,
    d.name,
    ar.replica_server_name;
