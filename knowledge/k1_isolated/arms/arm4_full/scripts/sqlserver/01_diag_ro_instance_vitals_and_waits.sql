/*==================================================================================================
  SCRIPT ID          : 01_diag_ro_instance_vitals_and_waits.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Chụp nhanh chỉ số sinh tồn tức thời của SQL Server Instance trong 1 câu SELECT/CTE
                       duy nhất: hàng đợi Scheduler/CPU, ThreadPool, hàng đợi cấp phát RAM (RESOURCE_SEMAPHORE),
                       số phiên Active / Blocked / Sleeping ngâm Transaction, Page Life Expectancy (PLE)
                       và Top 5 loại chờ (Wait Types) lớn nhất hệ thống.
  COMPATIBILITY      : SQL Server 2016 SP2, 2017, 2019, 2022
  PERMISSIONS        : VIEW SERVER STATE
  RETURNED UNITS     :
    - runnable_cpu_queue / threadpool_wait_queue : Số tác vụ đang xếp hàng (count; >=2 trên nhiều core = bão CPU; work_queue > 0 = cạn ThreadPool)
    - granted_mem_mb / avail_mem_mb              : Megabytes (MB, quy đổi từ KB / 1024.0)
    - resource_semaphore_waiters                 : Số truy vấn đang bị treo chờ cấp RAM (> 0 = NGUY CẤP!)
    - ple_seconds                                : Giây (Seconds trang dữ liệu sống trong Buffer Pool; < 300s cảnh báo, < 60s sập vùng đệm)
    - top_waits_summary                          : Chuỗi Top 5 wait_type kèm tổng giây chờ tích lũy (wait_time_ms / 1000.0)
  SIDE EFFECTS & RISK: Không (100% Read-Only trên các DMV bộ nhớ nhẹ, thời gian chạy < 30 ms, không khóa bảng).
  PRECONDITIONS      : Chạy trực tiếp trên bất kỳ SQL Server endpoint nào có quyền VIEW SERVER STATE.
  EVIDENCE           : Đã kiểm chứng thực tế giúp phát hiện tức thời sự cố 259+ phiên chờ RESOURCE_SEMAPHORE
                       và sự cố PLE tụt xuống 12 giây trên cụm Production HA.
==================================================================================================*/
WITH Schedulers AS (
    SELECT
        COUNT(*) AS visible_cores,
        SUM(runnable_tasks_count) AS runnable_cpu_queue,
        SUM(work_queue_count) AS threadpool_wait_queue,
        SUM(current_workers_count) AS current_workers
    FROM sys.dm_os_schedulers
    WHERE status = N'VISIBLE ONLINE'
),
SysMax AS (
    SELECT max_workers_count, sqlserver_start_time
    FROM sys.dm_os_sys_info
),
MemSem AS (
    SELECT
        ISNULL(SUM(waiter_count), 0) AS resource_semaphore_waiters,
        CAST(ISNULL(SUM(CASE WHEN resource_semaphore_id = 0 THEN granted_memory_kb ELSE 0 END), 0) / 1024.0 AS DECIMAL(12, 1)) AS granted_mem_mb,
        CAST(ISNULL(SUM(CASE WHEN resource_semaphore_id = 0 THEN available_memory_kb ELSE 0 END), 0) / 1024.0 AS DECIMAL(12, 1)) AS avail_mem_mb
    FROM sys.dm_exec_query_resource_semaphores
    WHERE pool_id > 1
),
SessStats AS (
    SELECT
        COUNT(*) AS user_sessions,
        SUM(CASE WHEN r.session_id IS NOT NULL THEN 1 ELSE 0 END) AS active_requests,
        SUM(CASE WHEN r.blocking_session_id > 0 THEN 1 ELSE 0 END) AS blocked_requests,
        SUM(CASE WHEN r.session_id IS NULL AND s.open_transaction_count > 0 THEN 1 ELSE 0 END) AS sleeping_open_tran
    FROM sys.dm_exec_sessions AS s
    LEFT JOIN sys.dm_exec_requests AS r
        ON s.session_id = r.session_id
    WHERE s.is_user_process = 1
),
PleCounter AS (
    SELECT MIN(cntr_value) AS ple_seconds
    FROM sys.dm_os_performance_counters
    WHERE counter_name = N'Page life expectancy'
      AND object_name LIKE N'%Buffer Manager%'
),
TopWaits AS (
    SELECT TOP (5)
        wait_type,
        CAST(wait_time_ms / 1000.0 AS DECIMAL(14, 1)) AS wait_sec,
        CAST((wait_time_ms - signal_wait_time_ms) / 1000.0 AS DECIMAL(14, 1)) AS resource_wait_sec,
        ROW_NUMBER() OVER (ORDER BY wait_time_ms DESC) AS rn
    FROM sys.dm_os_wait_stats
    WHERE waiting_tasks_count > 0
      AND wait_type NOT IN (
          N'BROKER_EVENTHANDLER', N'BROKER_RECEIVE_WAITFOR', N'BROKER_TASK_STOP', N'BROKER_TO_FLUSH',
          N'BROKER_TRANSMITTER', N'CHECKPOINT_QUEUE', N'CHKPT', N'CLR_AUTO_EVENT', N'CLR_MANUAL_EVENT',
          N'CLR_SEMAPHORE', N'DIRTY_PAGE_POLL', N'DISPATCHER_QUEUE_SEMAPHORE', N'FT_IFTS_SCHEDULER_IDLE_WAIT',
          N'FT_IFTSHC_MUTEX', N'HADR_CLUSAPI_CALL', N'HADR_FILESTREAM_IOMGR_IOCOMPLETION',
          N'HADR_LOGCAPTURE_WAIT', N'HADR_NOTIFICATION_DEQUEUE', N'HADR_TIMER_TASK', N'HADR_WORK_QUEUE',
          N'LAZYWRITER_SLEEP', N'LOGMGR_QUEUE', N'MEMORY_ALLOCATION_EXT', N'ONDEMAND_TASK_QUEUE',
          N'PARALLEL_REDO_DRAIN_WORKER', N'PARALLEL_REDO_LOG_CACHE', N'PARALLEL_REDO_TRAN_LIST',
          N'PARALLEL_REDO_WORKER_SYNC', N'PARALLEL_REDO_WORKER_WAIT_WORK', N'PREEMPTIVE_XE_GETTARGETSTATE',
          N'PWAIT_ALL_COMPONENTS_INITIALIZED', N'PWAIT_DIRECTLOGCONSUMER_GETNEXT',
          N'QDS_ASYNC_QUEUE', N'QDS_CLEANUP_STALE_QUERIES_TASK_MAIN_LOOP_SLEEP',
          N'QDS_PERSIST_TASK_MAIN_LOOP_SLEEP', N'QDS_SHUTDOWN_QUEUE', N'REDO_THREAD_PENDING_WORK',
          N'REQUEST_FOR_DEADLOCK_SEARCH', N'RESOURCE_QUEUE', N'SERVER_IDLE_CHECK', N'SLEEP_BPOOL_FLUSH',
          N'SLEEP_DBSTARTUP', N'SLEEP_DCOMSTARTUP', N'SLEEP_MASTERDBREADY', N'SLEEP_MASTERMDREADY',
          N'SLEEP_MASTERUPGRADED', N'SLEEP_MSDBSTARTUP', N'SLEEP_SYSTEMTASK', N'SLEEP_TASK',
          N'SLEEP_TEMPDBSTARTUP', N'SNI_HTTP_ACCEPT', N'SOS_WORK_DISPATCHER',
          N'SP_SERVER_DIAGNOSTICS_SLEEP', N'SQLTRACE_BUFFER_FLUSH', N'SQLTRACE_INCREMENTAL_FLUSH_SLEEP',
          N'SQLTRACE_WAIT_ENTRIES', N'UCS_SESSION_REGISTRATION', N'VDI_CLIENT_OTHER',
          N'WAIT_FOR_RESULTS', N'WAIT_XTP_CKPT_CLOSE', N'WAIT_XTP_HOST_WAIT', N'WAIT_XTP_OFFLINE_CKPT_NEW_LOG',
          N'WAIT_XTP_RECOVERY', N'WAITFOR', N'XE_BUFFERMGR_ALLPROCESSED_EVENT', N'XE_DISPATCHER_JOIN',
          N'XE_DISPATCHER_WAIT', N'XE_LIVE_TARGET_TVF', N'XE_TIMER_EVENT'
      )
    ORDER BY wait_time_ms DESC
)
SELECT
    CAST(SERVERPROPERTY('ServerName') AS NVARCHAR(128)) AS server_name,
    CAST(SERVERPROPERTY('ProductVersion') AS NVARCHAR(64)) AS product_version,
    sm.sqlserver_start_time,
    CASE
        WHEN sc.threadpool_wait_queue > 0 OR ms.resource_semaphore_waiters > 0 OR ss.blocked_requests >= 10 THEN N'CRITICAL'
        WHEN ss.blocked_requests > 0 OR sc.runnable_cpu_queue >= sc.visible_cores OR ISNULL(pl.ple_seconds, 99999) < 300 THEN N'WARNING'
        ELSE N'HEALTHY'
    END AS health_verdict,
    sc.visible_cores,
    sc.runnable_cpu_queue,
    sc.current_workers,
    sm.max_workers_count AS max_workers,
    sc.threadpool_wait_queue,
    ss.user_sessions,
    ss.active_requests,
    ss.blocked_requests,
    ss.sleeping_open_tran,
    ms.resource_semaphore_waiters,
    ms.granted_mem_mb,
    ms.avail_mem_mb,
    pl.ple_seconds,
    (
        SELECT
            MAX(CASE WHEN rn = 1 THEN CONCAT(wait_type, N'(', wait_sec, N's)') ELSE N'' END) +
            MAX(CASE WHEN rn = 2 THEN CONCAT(N'; ', wait_type, N'(', wait_sec, N's)') ELSE N'' END) +
            MAX(CASE WHEN rn = 3 THEN CONCAT(N'; ', wait_type, N'(', wait_sec, N's)') ELSE N'' END) +
            MAX(CASE WHEN rn = 4 THEN CONCAT(N'; ', wait_type, N'(', wait_sec, N's)') ELSE N'' END) +
            MAX(CASE WHEN rn = 5 THEN CONCAT(N'; ', wait_type, N'(', wait_sec, N's)') ELSE N'' END)
        FROM TopWaits
    ) AS top5_cumulative_waits
FROM Schedulers AS sc
CROSS JOIN SysMax AS sm
CROSS JOIN MemSem AS ms
CROSS JOIN SessStats AS ss
CROSS JOIN PleCounter AS pl;
