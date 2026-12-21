/*==================================================================================================
  SCRIPT ID          : 04_diag_ro_statement_hotspot_and_memory_grants.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Bóc tách điểm nóng cấp câu lệnh con (Statement-Level Profiling) và phát hiện
                       các câu lệnh "Bom RAM" xin khống Memory Grant hoặc tràn TempDB Spills lớn nhất
                       trong Database hiện tại (hoặc toàn máy chủ).
  COMPATIBILITY      : SQL Server 2016 SP2+, 2017, 2019, 2022 (có cột max_grant_kb & total_spills)
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - avg_elapsed_ms / avg_cpu_ms    : Mili-giây (micro-giây / 1000.0)
    - wait_ratio_pct                 : Tỷ lệ thời gian chờ ngoài CPU (%; > 75% là chờ Lock/Disk/RAM/HTTP)
    - max_grant_mb / max_used_mb     : Megabytes (quy đổi từ KB / 1024.0)
    - wasted_grant_mb                : Bộ nhớ xin khống không dùng tới (max_grant_mb - max_used_mb)
    - total_spills_pages             : Số trang 8 KB bị tràn xuống TempDB do Sort/Hash thiếu RAM
  SIDE EFFECTS & RISK: Không (100% Read-Only, giới hạn TOP 40 câu lệnh nặng nhất trong 24h).
  PRECONDITIONS      : Để lọc riêng 1 Stored Procedure cụ thể, thay điều kiện WHERE bằng:
                       st.dbid = DB_ID() AND st.objectid = OBJECT_ID(N'dbo.Ten_Store_Can_Soi')
  EVIDENCE           : Đã dùng thực tế để chứng minh fn_GetCurrentWard chỉ chiếm 0.85% thời gian trong khi
                       câu CTE dòng 159 chiếm 97.1% thời gian (319 ms, 97 MB Grant), và bắt các câu xin 23 GB RAM.
==================================================================================================*/
SELECT TOP (40)
    DB_NAME(st.dbid) AS database_name,
    ISNULL(OBJECT_NAME(st.objectid, st.dbid), N'(Adhoc_Or_Prepared)') AS parent_object_name,
    qs.execution_count,
    CAST(qs.total_elapsed_time / 1000.0 / NULLIF(qs.execution_count, 0) AS DECIMAL(12, 2)) AS avg_elapsed_ms,
    CAST(qs.max_elapsed_time / 1000.0 AS DECIMAL(12, 2)) AS max_elapsed_ms,
    CAST(qs.total_worker_time / 1000.0 / NULLIF(qs.execution_count, 0) AS DECIMAL(12, 2)) AS avg_cpu_ms,
    CAST(
        CASE
            WHEN qs.total_elapsed_time > qs.total_worker_time AND qs.total_elapsed_time > 0
            THEN (qs.total_elapsed_time - qs.total_worker_time) * 100.0 / qs.total_elapsed_time
            ELSE 0.0
        END AS DECIMAL(5, 1)
    ) AS wait_ratio_pct,
    qs.total_logical_reads / NULLIF(qs.execution_count, 0) AS avg_logical_reads,
    qs.max_logical_reads,
    CAST(qs.max_grant_kb / 1024.0 AS DECIMAL(12, 2)) AS max_grant_mb,
    CAST(qs.max_used_grant_kb / 1024.0 AS DECIMAL(12, 2)) AS max_used_mb,
    CAST((qs.max_grant_kb - qs.max_used_grant_kb) / 1024.0 AS DECIMAL(12, 2)) AS wasted_grant_mb,
    qs.max_dop,
    qs.total_spills AS total_spills_pages,
    qs.statement_start_offset / 2 AS stmt_char_offset,
    LEFT(
        LTRIM(RTRIM(
            SUBSTRING(
                st.text,
                (qs.statement_start_offset / 2) + 1,
                ((CASE
                      WHEN qs.statement_end_offset = -1 OR qs.statement_end_offset < qs.statement_start_offset
                      THEN DATALENGTH(st.text)
                      ELSE qs.statement_end_offset
                  END - qs.statement_start_offset) / 2) + 1
            )
        )),
        1500
    ) AS statement_text_excerpt,
    qs.last_execution_time
FROM sys.dm_exec_query_stats AS qs
CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) AS st
WHERE qs.last_execution_time >= DATEADD(HOUR, -24, GETDATE())
  AND (st.dbid IS NULL OR (st.dbid > 4 AND st.dbid <> 32767))
ORDER BY qs.max_grant_kb DESC, qs.total_worker_time DESC;
