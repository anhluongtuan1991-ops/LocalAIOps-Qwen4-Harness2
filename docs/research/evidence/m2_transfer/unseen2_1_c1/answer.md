Tất cả 4 truy vấn chạy thành công qua `endpoint_exec ep_0e752282` (exit ok, ok=true). Kết quả:

**1. sys.dm_os_sys_info**
```sql
SELECT cpu_count, physical_memory_kb FROM sys.dm_os_sys_info;
```
→ `cpu_count = 56`, `physical_memory_kb = 5033984` (~4.8 GB / 5,033,984 KB = ~4.92 GB RAM cấp cho VM).

**2. sys.master_files (OpsLabDB)**
```sql
SELECT name, CAST(size*8.0/1024 AS DECIMAL(10,2)) AS size_mb, growth, is_percent_growth
FROM sys.master_files WHERE DB_NAME(database_id)='OpsLabDB';
```
→ 2 file:
| name | size_mb | growth | is_percent_growth |
|---|---|---|---|
| OpsLabDB (data) | 8 | 8192 KB (~8 MB) | False (tăng cố định) |
| OpsLabDB_log | 8 | 8192 KB (~8 MB) | False (tăng cố định) |

**3. Foreign keys trong OpsLabDB** (sys.foreign_keys JOIN sys.foreign_key_columns) — đúng 1 FK:
- `FK__Orders__Customer__3A81B327`: `Orders.CustomerID` → `Customers.CustomerID`

**4. Top 3 wait_type** (loại trừ 11 wait ngủ/nền theo danh sách yêu cầu, `ORDER BY wait_time_ms DESC`):

| wait_type | wait_time_ms |
|---|---|
| SOS_WORK_DISPATCHER | 7,526,205,825 |
| DISPATCHER_QUEUE_SEMAPHORE | 76,763,036 |
| SQLTRACE_INCREMENTAL_FLUSH_SLEEP | 72,052,177 |

Lưu ý: `SQLTRACE_INCREMENTAL_FLUSH_SLEEP` và `DISPATCHER_QUEUE_SEMAPHORE` là wait dispatcher/tracing nền — nhưng không nằm trong danh sách loại trừ bạn chỉ định nên vẫn được báo cáo đúng theo yêu cầu; `SOS_WORK_DISPATCHER` cao là đặc trưng của scheduler SQLOS, phản ánh thời gian uptime chứ không phải contention thực sự.