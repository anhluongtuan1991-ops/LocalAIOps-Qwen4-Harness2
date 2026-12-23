/*==================================================================================================
  SCRIPT ID          : 09_diag_batch_health_monitor_full.sql
  CATEGORY           : DIAGNOSTIC_READONLY_BATCH (Multi-statement Read-Only Batch for SSMS / Admin CLI)
  PURPOSE            : Phiên bản kiểm tra toàn diện sức khỏe SQL Server tức thời trả về 4 bảng kết quả:
                       (1) Chỉ số sinh tồn Instance & CPU Ring Buffer;
                       (2) Cây khóa Blocking đệ quy từ gốc Head Blocker;
                       (3) Toàn bộ Active Queries & Dormant Open Transactions với đủ 3 tầng SQL Text
                           (dm_exec_requests + most_recent_sql_handle + dm_exec_input_buffer) và TempDB MB;
                       (4) Phân bổ kết nối theo từng Database.
  COMPATIBILITY      : SQL Server 2016 SP2, 2017, 2019, 2022 (yêu cầu sys.dm_exec_input_buffer)
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - SQL_CPU_Pct / OS_CPU_Pct : Phần trăm CPU (%) lấy từ RING_BUFFER_SCHEDULER_MONITOR
    - Wait_Sec / Elapsed_Sec   : Giây (ms / 1000.0)
    - Mem_Grant_MB / TempDB_MB : Megabytes (pages * 8.0 / 1024.0)
  SIDE EFFECTS & RISK: Không làm thay đổi dữ liệu (sử dụng bảng tạm #Snap cục bộ phiên trong tempdb,
                       READ UNCOMMITTED và LOCK_TIMEOUT 1500ms). Lưu ý: là kịch bản đa câu lệnh nên không
                       chạy qua kênh đơn lệnh AST db_read; dành cho SSMS/sqlcmd hoặc tạo thành Store chẩn đoán.
  PRECONDITIONS      : Kết nối với tài khoản có VIEW SERVER STATE.
  EVIDENCE           : Đã vận hành ổn định làm lõi chẩn đoán thời gian thực trên cụm 5 máy chủ Production.
==================================================================================================*/
SET NOCOUNT ON;
SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;
SET LOCK_TIMEOUT 1500;

DECLARE @DatabaseFilter         SYSNAME = NULL; -- Gán tên DB nếu muốn lọc riêng 1 DB
DECLARE @OnlyBlockingOrOpenTran BIT     = 0;    -- 1 = Chỉ hiện các phiên dính khóa hoặc ngâm giao dịch
DECLARE @MinElapsedMs           INT     = 0;

DECLARE @SQL_CPU INT, @OS_CPU INT;

SELECT TOP (1)
    @SQL_CPU = rb.record.value('(./Record/SchedulerMonitorEvent/SystemHealth/ProcessUtilization)[1]', 'int'),
    @OS_CPU  = 100 - rb.record.value('(./Record/SchedulerMonitorEvent/SystemHealth/SystemIdle)[1]', 'int')
FROM (
    SELECT TOP (1) timestamp, CONVERT(XML, record) AS record
    FROM sys.dm_os_ring_buffers
    WHERE ring_buffer_type = N'RING_BUFFER_SCHEDULER_MONITOR'
    ORDER BY timestamp DESC
) AS rb;

DECLARE @UserSessions    INT = (SELECT COUNT(*) FROM sys.dm_exec_sessions WHERE is_user_process = 1);
DECLARE @ActiveUserReqs  INT = (SELECT COUNT(*) FROM sys.dm_exec_requests AS r INNER JOIN sys.dm_exec_sessions AS s ON r.session_id = s.session_id WHERE s.is_user_process = 1 AND r.session_id <> @@SPID);
DECLARE @BlockedReqs     INT = (SELECT COUNT(*) FROM sys.dm_exec_requests WHERE blocking_session_id > 0);
DECLARE @DormantOpenTran INT = (SELECT COUNT(*) FROM sys.dm_exec_sessions AS s WHERE s.is_user_process = 1 AND s.open_transaction_count > 0 AND NOT EXISTS (SELECT 1 FROM sys.dm_exec_requests AS r WHERE r.session_id = s.session_id));
DECLARE @RunnableQueue   INT = (SELECT SUM(runnable_tasks_count) FROM sys.dm_os_schedulers WHERE status = N'VISIBLE ONLINE');
DECLARE @ThreadPoolQueue INT = (SELECT SUM(work_queue_count) FROM sys.dm_os_schedulers WHERE status = N'VISIBLE ONLINE');
DECLARE @CurWorkers      INT = (SELECT SUM(current_workers_count) FROM sys.dm_os_schedulers WHERE status = N'VISIBLE ONLINE');
DECLARE @MaxWorkers      INT = (SELECT max_workers_count FROM sys.dm_os_sys_info);
DECLARE @MemWaiters      INT = (SELECT ISNULL(SUM(waiter_count), 0) FROM sys.dm_exec_query_resource_semaphores WHERE pool_id > 1);
DECLARE @GrantedMemMB    INT = (SELECT ISNULL(CAST(SUM(granted_memory_kb) / 1024.0 AS INT), 0) FROM sys.dm_exec_query_resource_semaphores WHERE resource_semaphore_id = 0 AND pool_id > 1);
DECLARE @AvailMemMB      INT = (SELECT ISNULL(CAST(SUM(available_memory_kb) / 1024.0 AS INT), 0) FROM sys.dm_exec_query_resource_semaphores WHERE resource_semaphore_id = 0 AND pool_id > 1);
DECLARE @UserTraces      INT = (SELECT COUNT(*) FROM sys.traces WHERE is_default = 0 AND status = 1);

-- BẢNG 1: TỔNG QUAN SỨC KHỎE INSTANCE
SELECT
    @@SERVERNAME AS [Server_Name],
    CONVERT(VARCHAR(19), GETDATE(), 120) AS [Captured_At],
    CASE
        WHEN @ThreadPoolQueue > 0 OR @MemWaiters > 0 OR @BlockedReqs >= 10 THEN N'CRITICAL'
        WHEN @BlockedReqs > 0 OR @CurWorkers >= (@MaxWorkers * 0.90) OR @SQL_CPU >= 85 OR @UserTraces > 0 THEN N'WARNING'
        ELSE N'HEALTHY'
    END AS [Overall_Verdict],
    @SQL_CPU AS [SQL_CPU_Pct],
    @OS_CPU AS [OS_CPU_Pct],
    @UserSessions AS [User_Sessions],
    @ActiveUserReqs AS [Active_Queries],
    @BlockedReqs AS [Blocked_Queries],
    @DormantOpenTran AS [Sleeping_Open_Tran],
    @RunnableQueue AS [Runnable_CPU_Queue],
    CONCAT(@CurWorkers, ' / ', @MaxWorkers) AS [Worker_Threads],
    @ThreadPoolQueue AS [ThreadPool_Waiters],
    CONCAT(@GrantedMemMB, ' / ', (@GrantedMemMB + @AvailMemMB), ' MB') AS [Query_Memory_Grant],
    @MemWaiters AS [Resource_Semaphore_Waiters],
    @UserTraces AS [Active_Profiler_Traces];

IF OBJECT_ID('tempdb..#Snap') IS NOT NULL DROP TABLE #Snap;
IF OBJECT_ID('tempdb..#TargetSpids') IS NOT NULL DROP TABLE #TargetSpids;

CREATE TABLE #Snap (
    spid              INT PRIMARY KEY,
    blk_by            INT,
    sess_status       NVARCHAR(40),
    open_tran         INT,
    db_id             INT,
    db_name           SYSNAME NULL,
    host_name         NVARCHAR(128),
    program_name      NVARCHAR(128),
    login_name        NVARCHAR(128),
    wait_type         NVARCHAR(60),
    wait_ms           BIGINT,
    wait_resource     NVARCHAR(256),
    elapsed_ms        BIGINT,
    idle_sec          BIGINT,
    cpu_ms            BIGINT,
    logical_reads     BIGINT,
    writes            BIGINT,
    grant_mb          DECIMAL(12, 2),
    tempdb_mb         DECIMAL(12, 2),
    dop               SMALLINT,
    command_type      NVARCHAR(60),
    proc_name         NVARCHAR(260),
    current_statement NVARCHAR(MAX),
    last_batch_text   NVARCHAR(MAX),
    input_buffer      NVARCHAR(MAX)
);

CREATE TABLE #TargetSpids (spid INT PRIMARY KEY);
INSERT INTO #TargetSpids (spid)
SELECT DISTINCT s.session_id
FROM sys.dm_exec_sessions AS s
LEFT JOIN sys.dm_exec_requests AS r ON s.session_id = r.session_id
WHERE s.session_id <> @@SPID
  AND (
        (s.is_user_process = 1 AND r.session_id IS NOT NULL)
        OR (s.is_user_process = 1 AND s.open_transaction_count > 0)
        OR s.session_id IN (SELECT blocking_session_id FROM sys.dm_exec_requests WHERE blocking_session_id > 0)
      );

;WITH TempDBUsage AS (
    SELECT
        u.session_id,
        CAST((
            ISNULL(u.user_objects_alloc_page_count, 0) - ISNULL(u.user_objects_dealloc_page_count, 0) +
            ISNULL(u.internal_objects_alloc_page_count, 0) - ISNULL(u.internal_objects_dealloc_page_count, 0)
        ) * 8.0 / 1024.0 AS DECIMAL(12, 2)) AS sess_tempdb_mb
    FROM #TargetSpids AS ts
    INNER JOIN sys.dm_db_session_space_usage AS u ON ts.spid = u.session_id
),
ConnLatest AS (
    SELECT session_id, most_recent_sql_handle
    FROM (
        SELECT c.session_id, c.most_recent_sql_handle,
               ROW_NUMBER() OVER (PARTITION BY c.session_id ORDER BY c.connect_time DESC) AS rn
        FROM #TargetSpids AS ts
        INNER JOIN sys.dm_exec_connections AS c ON ts.spid = c.session_id
    ) AS x
    WHERE rn = 1
)
INSERT INTO #Snap
SELECT
    s.session_id,
    ISNULL(r.blocking_session_id, 0),
    CASE
        WHEN r.session_id IS NULL AND s.open_transaction_count > 0 THEN UPPER(s.status) + N' (OPEN_TRAN!)'
        WHEN r.session_id IS NULL THEN UPPER(s.status) + N' (IDLE_BLOCKER)'
        ELSE r.status
    END,
    s.open_transaction_count,
    COALESCE(r.database_id, s.database_id),
    DB_NAME(COALESCE(r.database_id, s.database_id)),
    ISNULL(s.host_name, N''),
    ISNULL(s.program_name, N''),
    ISNULL(s.login_name, N''),
    CASE WHEN r.session_id IS NULL THEN N'DORMANT / SLEEPING' ELSE ISNULL(r.wait_type, N'ON_CPU') END,
    ISNULL(r.wait_time, 0),
    ISNULL(r.wait_resource, N''),
    ISNULL(r.total_elapsed_time, 0),
    CASE WHEN s.last_request_end_time > '2020-01-01' THEN DATEDIFF(SECOND, s.last_request_end_time, GETDATE()) ELSE 0 END,
    COALESCE(r.cpu_time, s.cpu_time, 0),
    COALESCE(r.logical_reads, s.logical_reads, 0),
    COALESCE(r.writes, s.writes, 0),
    CAST(ISNULL(r.granted_query_memory, 0) * 8.0 / 1024.0 AS DECIMAL(12, 2)),
    ISNULL(tdb.sess_tempdb_mb, 0),
    ISNULL(r.dop, 1),
    ISNULL(r.command, N'AWAITING COMMAND'),
    COALESCE(
        QUOTENAME(DB_NAME(st_req.dbid)) + N'.' + QUOTENAME(OBJECT_SCHEMA_NAME(st_req.objectid, st_req.dbid)) + N'.' + QUOTENAME(OBJECT_NAME(st_req.objectid, st_req.dbid)),
        QUOTENAME(DB_NAME(st_con.dbid)) + N'.' + QUOTENAME(OBJECT_SCHEMA_NAME(st_con.objectid, st_con.dbid)) + N'.' + QUOTENAME(OBJECT_NAME(st_con.objectid, st_con.dbid)),
        N''
    ),
    CASE
        WHEN r.session_id IS NOT NULL AND st_req.text IS NOT NULL AND r.statement_start_offset >= 0 THEN
            SUBSTRING(
                st_req.text,
                (r.statement_start_offset / 2) + 1,
                ((CASE WHEN r.statement_end_offset = -1 OR r.statement_end_offset < r.statement_start_offset
                       THEN DATALENGTH(st_req.text)
                       ELSE r.statement_end_offset END - r.statement_start_offset) / 2) + 1
            )
        ELSE NULL
    END,
    COALESCE(st_req.text, st_con.text),
    ib.event_info
FROM #TargetSpids AS ts
INNER JOIN sys.dm_exec_sessions AS s ON ts.spid = s.session_id
LEFT JOIN sys.dm_exec_requests AS r ON s.session_id = r.session_id
LEFT JOIN ConnLatest AS c ON s.session_id = c.session_id
LEFT JOIN TempDBUsage AS tdb ON s.session_id = tdb.session_id
OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) AS st_req
OUTER APPLY sys.dm_exec_sql_text(c.most_recent_sql_handle) AS st_con
OUTER APPLY sys.dm_exec_input_buffer(s.session_id, NULL) AS ib;

-- BẢNG 2: CÂY KHÓA BLOCKING
;WITH BlockChain AS (
    SELECT s.spid, s.blk_by, 0 AS [Level],
           CAST(RIGHT('    ' + CAST(s.spid AS VARCHAR(10)), 5) AS VARCHAR(400)) AS [Lock_Path],
           s.spid AS root_blocker
    FROM #Snap AS s
    WHERE s.blk_by = 0 AND EXISTS (SELECT 1 FROM #Snap AS v WHERE v.blk_by = s.spid)
    UNION ALL
    SELECT c.spid, c.blk_by, p.[Level] + 1,
           CAST(p.[Lock_Path] + ' -> ' + CAST(c.spid AS VARCHAR(10)) AS VARCHAR(400)),
           p.root_blocker
    FROM #Snap AS c
    INNER JOIN BlockChain AS p ON c.blk_by = p.spid
    WHERE p.[Level] < 15
)
SELECT
    REPLICATE(N'   |--> ', bc.[Level]) + CASE WHEN bc.[Level] = 0 THEN N'[HEAD BLOCKER] SPID ' ELSE N'SPID ' END + CAST(s.spid AS NVARCHAR(10)) AS [Blocking_Tree],
    bc.root_blocker AS [Head_Blocker],
    (SELECT COUNT(*) FROM #Snap AS v WHERE v.blk_by = s.spid) AS [Direct_Victims],
    s.sess_status AS [State],
    s.open_tran AS [Open_Tran],
    s.wait_type AS [Wait_Type],
    CAST(s.wait_ms / 1000.0 AS DECIMAL(12, 1)) AS [Wait_Sec],
    s.wait_resource AS [Wait_Resource],
    s.db_name AS [Database],
    s.host_name AS [Host],
    s.program_name AS [Program],
    s.login_name AS [Login],
    s.proc_name AS [Object_Name],
    COALESCE(NULLIF(LTRIM(RTRIM(s.current_statement)), N''), NULLIF(LTRIM(RTRIM(s.input_buffer)), N''), LEFT(s.last_batch_text, 4000)) AS [Full_SQL_Text]
FROM BlockChain AS bc
INNER JOIN #Snap AS s ON bc.spid = s.spid
ORDER BY bc.[Lock_Path];

-- BẢNG 3: CHI TIẾT ACTIVE QUERIES & DORMANT OPEN TRANSACTIONS
SELECT
    s.spid AS [SPID], s.blk_by AS [Blocked_By], s.sess_status AS [Status], s.open_tran AS [Open_Tran],
    s.db_name AS [Database], s.wait_type AS [Wait_Type],
    CAST(s.wait_ms / 1000.0 AS DECIMAL(12, 2)) AS [Wait_Sec],
    CAST(s.elapsed_ms / 1000.0 AS DECIMAL(12, 2)) AS [Elapsed_Sec],
    s.idle_sec AS [Dormant_Idle_Sec], s.cpu_ms AS [CPU_ms], s.logical_reads AS [Logical_Reads],
    s.grant_mb AS [Mem_Grant_MB], s.tempdb_mb AS [TempDB_MB], s.dop AS [DOP],
    s.host_name AS [Host_Name], s.program_name AS [Program_Name], s.login_name AS [Login_Name],
    s.proc_name AS [Object_Name],
    COALESCE(NULLIF(LTRIM(RTRIM(s.current_statement)), N''), NULLIF(LTRIM(RTRIM(s.input_buffer)), N''), LEFT(s.last_batch_text, 4000)) AS [Current_SQL_Text]
FROM #Snap AS s
WHERE (@DatabaseFilter IS NULL OR s.db_name = @DatabaseFilter)
  AND (@MinElapsedMs <= 0 OR s.elapsed_ms >= @MinElapsedMs OR s.open_tran > 0 OR s.blk_by > 0)
  AND (@OnlyBlockingOrOpenTran = 0 OR s.blk_by > 0 OR s.open_tran > 0 OR EXISTS (SELECT 1 FROM #Snap AS v WHERE v.blk_by = s.spid))
ORDER BY s.elapsed_ms DESC, s.cpu_ms DESC;

-- BẢNG 4: PHÂN BỔ KẾT NỐI THEO DATABASE
SELECT
    ISNULL(DB_NAME(s.database_id), N'(Unassigned)') AS [Database_Name],
    COUNT(*) AS [Total_Sessions],
    SUM(CASE WHEN r.session_id IS NOT NULL THEN 1 ELSE 0 END) AS [Active_Queries],
    SUM(CASE WHEN r.blocking_session_id > 0 THEN 1 ELSE 0 END) AS [Blocked_Queries],
    SUM(CASE WHEN s.open_transaction_count > 0 AND r.session_id IS NULL THEN 1 ELSE 0 END) AS [Sleeping_Open_Tran]
FROM sys.dm_exec_sessions AS s
LEFT JOIN sys.dm_exec_requests AS r ON s.session_id = r.session_id
WHERE s.is_user_process = 1
GROUP BY DB_NAME(s.database_id)
ORDER BY [Total_Sessions] DESC;

DROP TABLE #Snap;
DROP TABLE #TargetSpids;
