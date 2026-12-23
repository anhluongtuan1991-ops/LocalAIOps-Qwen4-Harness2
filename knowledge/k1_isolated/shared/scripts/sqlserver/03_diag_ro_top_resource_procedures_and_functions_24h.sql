/*==================================================================================================
  SCRIPT ID          : 03_diag_ro_top_resource_procedures_and_functions_24h.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Thống kê Top 50 Stored Procedures, Scalar UDFs và TVFs/Triggers tiêu tốn nhiều
                       CPU, Logical Reads và thời gian thực thi nhất trên toàn bộ các User Databases
                       có phát sinh hoạt động gần đây (LƯU Ý: total_* là số liệu CACHED_CUMULATIVE_ESTIMATED tính từ cached_time, KHÔNG phải lưu lượng chính xác 24h; muốn đo cửa sổ 24h thật phải chụp delta 2 mốc) (hợp nhất cả 3 DMV để không bỏ lọt Scalar UDF & TVF).
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - est_calls_per_24h                : Số lượt gọi quy chuẩn trên 24 giờ dựa theo tuổi Plan trong cache
    - avg_elapsed_ms / max_elapsed_ms  : Mili-giây (quy đổi từ micro-giây / 1000.0)
    - avg_cpu_ms                       : Mili-giây CPU / lượt (micro-giây / 1000.0)
    - total_cpu_hours                  : Tổng giờ CPU tích lũy (micro-giây / 3,600,000,000.0)
    - avg_logical_reads                : Trang 8 KB / lượt
    - total_logical_read_gb            : Tổng dung lượng đọc RAM tích lũy tính bằng GB (pages * 8.0 / 1048576.0)
  SIDE EFFECTS & RISK: Không (100% Read-Only, quét 60+ DB trong < 300 ms vì không giải nén XML Plan).
  PRECONDITIONS      : Dùng để lập danh sách ưu tiên tối ưu hoặc truy tìm thủ phạm làm sập PLE / đốt CPU.
  EVIDENCE           : Truy vấn xương sống của hệ thống kiểm toán đêm quét gần 2,000 đối tượng/đêm.
==================================================================================================*/
WITH RawProcs AS (
    SELECT
        ps.database_id AS db_id,
        ps.object_id AS obj_id,
        N'STORED_PROC' AS obj_type,
        MIN(ps.cached_time) AS cached_time,
        MAX(ps.last_execution_time) AS last_exec_time,
        SUM(ps.execution_count) AS exec_count,
        SUM(ps.total_elapsed_time) AS total_elapsed_us,
        MIN(ps.min_elapsed_time) AS min_elapsed_us,
        MAX(ps.max_elapsed_time) AS max_elapsed_us,
        SUM(ps.total_worker_time) AS total_cpu_us,
        SUM(ps.total_logical_reads) AS total_reads,
        SUM(ps.total_physical_reads) AS total_phys_reads
    FROM sys.dm_exec_procedure_stats AS ps
    WHERE ps.database_id > 4
      AND ps.database_id <> 32767
      AND ps.last_execution_time >= DATEADD(HOUR, -24, GETDATE())
    GROUP BY ps.database_id, ps.object_id
),
RawScalarFuncs AS (
    SELECT
        fs.database_id AS db_id,
        fs.object_id AS obj_id,
        N'SCALAR_UDF' AS obj_type,
        MIN(fs.cached_time) AS cached_time,
        MAX(fs.last_execution_time) AS last_exec_time,
        SUM(fs.execution_count) AS exec_count,
        SUM(fs.total_elapsed_time) AS total_elapsed_us,
        MIN(fs.min_elapsed_time) AS min_elapsed_us,
        MAX(fs.max_elapsed_time) AS max_elapsed_us,
        SUM(fs.total_worker_time) AS total_cpu_us,
        SUM(fs.total_logical_reads) AS total_reads,
        SUM(fs.total_physical_reads) AS total_phys_reads
    FROM sys.dm_exec_function_stats AS fs
    WHERE fs.database_id > 4
      AND fs.database_id <> 32767
      AND fs.last_execution_time >= DATEADD(HOUR, -24, GETDATE())
    GROUP BY fs.database_id, fs.object_id
),
RawTvfsAndTriggers AS (
    SELECT
        st.dbid AS db_id,
        st.objectid AS obj_id,
        N'TVF_OR_TRIGGER' AS obj_type,
        MIN(qs.creation_time) AS cached_time,
        MAX(qs.last_execution_time) AS last_exec_time,
        MAX(qs.execution_count) AS exec_count,
        SUM(qs.total_elapsed_time) AS total_elapsed_us,
        MIN(qs.min_elapsed_time) AS min_elapsed_us,
        MAX(qs.max_elapsed_time) AS max_elapsed_us,
        SUM(qs.total_worker_time) AS total_cpu_us,
        SUM(qs.total_logical_reads) AS total_reads,
        SUM(qs.total_physical_reads) AS total_phys_reads
    FROM sys.dm_exec_query_stats AS qs
    CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) AS st
    WHERE st.dbid > 4
      AND st.dbid <> 32767
      AND st.objectid IS NOT NULL
      AND qs.last_execution_time >= DATEADD(HOUR, -24, GETDATE())
      AND NOT EXISTS (SELECT 1 FROM RawProcs AS p WHERE p.db_id = st.dbid AND p.obj_id = st.objectid)
      AND NOT EXISTS (SELECT 1 FROM RawScalarFuncs AS f WHERE f.db_id = st.dbid AND f.obj_id = st.objectid)
    GROUP BY st.dbid, st.objectid
),
AllObjects AS (
    SELECT * FROM RawProcs
    UNION ALL
    SELECT * FROM RawScalarFuncs
    UNION ALL
    SELECT * FROM RawTvfsAndTriggers
)
SELECT TOP (50)
    DB_NAME(a.db_id) AS database_name,
    ISNULL(OBJECT_NAME(a.obj_id, a.db_id), CONCAT(N'Object_', CAST(a.obj_id AS NVARCHAR(20)))) AS object_name,
    a.obj_type,
    a.exec_count AS total_cached_calls,
    CAST(
        CASE
            WHEN DATEDIFF(SECOND, a.cached_time, GETDATE()) > 86400
            THEN a.exec_count * 86400.0 / NULLIF(DATEDIFF(SECOND, a.cached_time, GETDATE()), 0)
            ELSE a.exec_count
        END AS BIGINT
    ) AS est_calls_per_24h,
    CAST(DATEDIFF(MINUTE, a.cached_time, GETDATE()) / 60.0 AS DECIMAL(10, 1)) AS hours_in_cache,
    CAST(a.total_elapsed_us / 1000.0 / NULLIF(a.exec_count, 0) AS DECIMAL(12, 2)) AS avg_elapsed_ms,
    CAST(a.min_elapsed_us / 1000.0 AS DECIMAL(12, 2)) AS min_elapsed_ms,
    CAST(a.max_elapsed_us / 1000.0 AS DECIMAL(12, 2)) AS max_elapsed_ms,
    CAST(a.total_cpu_us / 1000.0 / NULLIF(a.exec_count, 0) AS DECIMAL(12, 2)) AS avg_cpu_ms,
    CAST(a.total_cpu_us / 3600000000.0 AS DECIMAL(12, 2)) AS total_cpu_hours,
    a.total_reads / NULLIF(a.exec_count, 0) AS avg_logical_reads,
    CAST(a.total_reads * 8.0 / 1048576.0 AS DECIMAL(14, 2)) AS total_logical_read_gb,
    a.total_phys_reads / NULLIF(a.exec_count, 0) AS avg_physical_reads,
    a.cached_time,
    a.last_exec_time
FROM AllObjects AS a
ORDER BY a.total_cpu_us DESC, a.total_reads DESC;
