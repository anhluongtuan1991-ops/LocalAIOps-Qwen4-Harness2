/*==================================================================================================
  SCRIPT ID          : 02_diag_ro_blocking_tree_with_sleeping_root.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Dựng cây khóa Blocking đệ quy từ gốc Head Blocker xuống các phiên nạn nhân,
                       bắt sống cả các Root Blocker đang ở trạng thái SLEEPING ngâm giao dịch mở
                       (open_transaction_count > 0) nhờ lấy fallback most_recent_sql_handle từ
                       sys.dm_exec_connections (khắc phục điểm mù mất cảnh báo của truy vấn chỉ đọc dm_exec_requests).
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - tree_level             : Cấp khóa (0 = Gốc gây khóa Head Blocker; >= 1 = Phiên bị chặn)
    - wait_sec / elapsed_sec : Giây (quy đổi từ ms / 1000.0)
    - dormant_idle_sec       : Số giây phiên sleeping đã ngâm giao dịch kể từ lần kết thúc batch cuối
    - logical_reads          : Trang 8 KB (8-KB pages)
    - mem_grant_mb           : Megabytes (granted_query_memory * 8.0 / 1024.0)
  SIDE EFFECTS & RISK: Không (100% Read-Only, chống lặp vô hạn bằng giới hạn tree_level < 15, chống nhân bản
                       dòng song song bằng ROW_NUMBER trên sys.dm_exec_connections).
  PRECONDITIONS      : Chạy khi phát hiện blocked_requests > 0 hoặc sleeping_open_tran > 0.
  EVIDENCE           : Đã kiểm chứng thực tế khắc phục lỗi mất trắng dòng cảnh báo Sleeping Root Blocker
                       trên thủ tục giám sát hệ thống chạy mỗi 5 giây.
==================================================================================================*/
WITH TargetSpids AS (
    SELECT DISTINCT s.session_id
    FROM sys.dm_exec_sessions AS s
    LEFT JOIN sys.dm_exec_requests AS r
        ON s.session_id = r.session_id
    WHERE (s.is_user_process = 1 AND r.blocking_session_id > 0)
       OR (s.is_user_process = 1 AND s.open_transaction_count > 0)
       OR s.session_id IN (
              SELECT r2.blocking_session_id
              FROM sys.dm_exec_requests AS r2
              WHERE r2.blocking_session_id > 0
          )
),
ConnLatest AS (
    SELECT
        x.session_id,
        x.most_recent_sql_handle
    FROM (
        SELECT
            c.session_id,
            c.most_recent_sql_handle,
            ROW_NUMBER() OVER (PARTITION BY c.session_id ORDER BY c.connect_time DESC) AS rn
        FROM TargetSpids AS ts
        INNER JOIN sys.dm_exec_connections AS c
            ON ts.session_id = c.session_id
    ) AS x
    WHERE x.rn = 1
),
Snap AS (
    SELECT
        s.session_id AS spid,
        ISNULL(r.blocking_session_id, 0) AS blocked_by,
        CASE
            WHEN r.session_id IS NULL AND s.open_transaction_count > 0 THEN CONCAT(UPPER(s.status), N' [SLEEPING_OPEN_TRAN]')
            WHEN r.session_id IS NULL THEN CONCAT(UPPER(s.status), N' [IDLE_BLOCKER]')
            ELSE r.status
        END AS session_state,
        s.open_transaction_count AS open_tran,
        DB_NAME(COALESCE(r.database_id, s.database_id)) AS database_name,
        CASE WHEN r.session_id IS NULL THEN N'DORMANT_NO_ACTIVE_REQ' ELSE ISNULL(r.wait_type, N'ON_CPU') END AS wait_type,
        CAST(ISNULL(r.wait_time, 0) / 1000.0 AS DECIMAL(12, 2)) AS wait_sec,
        ISNULL(r.wait_resource, N'') AS wait_resource,
        CAST(ISNULL(r.total_elapsed_time, 0) / 1000.0 AS DECIMAL(12, 2)) AS elapsed_sec,
        CASE
            WHEN s.last_request_end_time IS NOT NULL AND r.session_id IS NULL
            THEN DATEDIFF(SECOND, s.last_request_end_time, GETDATE())
            ELSE 0
        END AS dormant_idle_sec,
        COALESCE(r.cpu_time, s.cpu_time, 0) AS cpu_ms,
        COALESCE(r.logical_reads, s.logical_reads, 0) AS logical_reads,
        CAST(ISNULL(r.granted_query_memory, 0) * 8.0 / 1024.0 AS DECIMAL(12, 2)) AS mem_grant_mb,
        ISNULL(s.host_name, N'') AS host_name,
        ISNULL(s.program_name, N'') AS program_name,
        ISNULL(s.login_name, N'') AS login_name,
        COALESCE(
            OBJECT_NAME(st_req.objectid, st_req.dbid),
            OBJECT_NAME(st_con.objectid, st_con.dbid),
            N''
        ) AS object_name,
        LEFT(
            COALESCE(
                CASE
                    WHEN r.session_id IS NOT NULL AND st_req.text IS NOT NULL AND r.statement_start_offset >= 0 THEN
                        SUBSTRING(
                            st_req.text,
                            (r.statement_start_offset / 2) + 1,
                            ((CASE
                                  WHEN r.statement_end_offset = -1 OR r.statement_end_offset < r.statement_start_offset
                                  THEN DATALENGTH(st_req.text)
                                  ELSE r.statement_end_offset
                              END - r.statement_start_offset) / 2) + 1
                        )
                    ELSE NULL
                END,
                st_req.text,
                st_con.text,
                N''
            ),
            2000
        ) AS sql_text_excerpt
    FROM TargetSpids AS ts
    INNER JOIN sys.dm_exec_sessions AS s
        ON ts.session_id = s.session_id
    LEFT JOIN sys.dm_exec_requests AS r
        ON s.session_id = r.session_id
    LEFT JOIN ConnLatest AS c
        ON s.session_id = c.session_id
    OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) AS st_req
    OUTER APPLY sys.dm_exec_sql_text(c.most_recent_sql_handle) AS st_con
),
BlockTree AS (
    SELECT
        s.spid,
        s.blocked_by,
        0 AS tree_level,
        s.spid AS root_blocker_spid,
        CAST(CAST(s.spid AS VARCHAR(20)) AS VARCHAR(400)) AS lock_path
    FROM Snap AS s
    WHERE s.blocked_by = 0

    UNION ALL

    SELECT
        c.spid,
        c.blocked_by,
        p.tree_level + 1,
        p.root_blocker_spid,
        CAST(CONCAT(p.lock_path, ' -> ', CAST(c.spid AS VARCHAR(20))) AS VARCHAR(400))
    FROM Snap AS c
    INNER JOIN BlockTree AS p
        ON c.blocked_by = p.spid
    WHERE p.tree_level < 15
)
SELECT
    bt.tree_level,
    bt.lock_path,
    bt.root_blocker_spid,
    s.spid,
    s.blocked_by,
    (SELECT COUNT(*) FROM Snap AS v WHERE v.blocked_by = s.spid) AS direct_victims_cnt,
    s.session_state,
    s.open_tran,
    s.database_name,
    s.wait_type,
    s.wait_sec,
    s.wait_resource,
    s.elapsed_sec,
    s.dormant_idle_sec,
    s.cpu_ms,
    s.logical_reads,
    s.mem_grant_mb,
    s.host_name,
    s.program_name,
    s.login_name,
    s.object_name,
    s.sql_text_excerpt
FROM BlockTree AS bt
INNER JOIN Snap AS s
    ON bt.spid = s.spid
ORDER BY
    CASE WHEN EXISTS (SELECT 1 FROM Snap AS v WHERE v.blocked_by = bt.root_blocker_spid) THEN 0 ELSE 1 END,
    bt.lock_path;
