/*==================================================================================================
  SCRIPT ID          : 05_diag_ro_storage_files_vlf_and_log_reuse.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Kiểm tra dung lượng các file dữ liệu (.mdf/.ndf) và Transaction Log (.ldf) của
                       Database hiện tại, tỷ lệ sử dụng Log thực tế (thay thế DBCC SQLPERF(LOGSPACE) bị
                       AST chặn) và nguyên nhân giữ Log (log_reuse_wait_desc).
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW SERVER STATE / VIEW SERVER PERFORMANCE STATE (SQL 2019/2022), VIEW DATABASE STATE, VIEW ANY DEFINITION
  RETURNED UNITS     :
    - allocated_gb                       : Dung lượng file đang chiếm trên đĩa (size * 8.0 / 1048576.0)
    - log_total_gb / log_used_gb         : Dung lượng tổng và thực dùng của Transaction Log (GB)
    - log_used_pct                       : Phần trăm Log đang bận (%)
    - log_since_last_backup_gb           : Lượng Log phát sinh kể từ lần BACKUP LOG gần nhất (GB)
  SIDE EFFECTS & RISK: Không (100% Read-Only, chỉ đọc catalog & DMV sys.dm_db_log_space_usage của DB hiện tại).
  PRECONDITIONS      : Gửi tới endpoint của Database cần kiểm tra dung lượng / kẹt Log.
  EVIDENCE           : Tương thích 100% với bộ kiểm duyệt AST sqlglot (không dùng DBCC hay FILEPROPERTY).
==================================================================================================*/
WITH DataSpace AS (
    SELECT
        SUM(reserved_page_count) AS total_reserved_pages,
        SUM(allocated_extent_page_count) AS total_alloc_extent_pages,
        SUM(unallocated_extent_page_count) AS total_unalloc_pages
    FROM sys.dm_db_file_space_usage
),
LogSpace AS (
    SELECT
        CAST(total_log_size_in_bytes / 1073741824.0 AS DECIMAL(12, 2)) AS log_total_gb,
        CAST(used_log_space_in_bytes / 1073741824.0 AS DECIMAL(12, 2)) AS log_used_gb,
        CAST(used_log_space_in_percent AS DECIMAL(5, 2)) AS log_used_pct,
        CAST(log_space_in_bytes_since_last_backup / 1073741824.0 AS DECIMAL(12, 2)) AS log_since_last_backup_gb
    FROM sys.dm_db_log_space_usage
)
SELECT
    d.name AS database_name,
    d.recovery_model_desc,
    d.log_reuse_wait_desc,
    df.file_id,
    df.name AS logical_file_name,
    df.type_desc AS file_type,
    fg.name AS filegroup_name,
    CAST(df.size * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS allocated_gb,
    CASE
        WHEN df.type = 0 THEN CAST(ds.total_reserved_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2))
        WHEN df.type = 1 THEN ls.log_used_gb
        ELSE NULL
    END AS db_used_gb,
    CASE
        WHEN df.type = 0 THEN CAST(ds.total_unalloc_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2))
        WHEN df.type = 1 THEN CAST(ls.log_total_gb - ls.log_used_gb AS DECIMAL(12, 2))
        ELSE NULL
    END AS db_free_inside_gb,
    CASE WHEN df.type = 1 THEN ls.log_used_pct ELSE NULL END AS log_used_pct,
    CASE WHEN df.type = 1 THEN ls.log_since_last_backup_gb ELSE NULL END AS log_since_last_backup_gb,
    CASE
        WHEN df.is_percent_growth = 1 THEN CONCAT(CAST(df.growth AS VARCHAR(10)), '%')
        ELSE CONCAT(CAST(df.growth * 8 / 1024 AS VARCHAR(20)), ' MB')
    END AS autogrowth_setting,
    df.physical_name
FROM sys.database_files AS df
INNER JOIN sys.databases AS d
    ON d.database_id = DB_ID()
LEFT JOIN sys.filegroups AS fg
    ON df.data_space_id = fg.data_space_id
CROSS JOIN DataSpace AS ds
CROSS JOIN LogSpace AS ls
ORDER BY df.file_id;
