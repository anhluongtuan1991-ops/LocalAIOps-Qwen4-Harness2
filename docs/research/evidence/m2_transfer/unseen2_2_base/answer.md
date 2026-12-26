Lỗi cú pháp do dấu `;` thừa. Chạy lại:

## Kết quả kiểm tra DMV — SQL Server Lab (ep_0e752282 / OpsLabDB)

### 1. Tài nguyên hệ thống (`sys.dm_os_sys_info`)
```sql
SELECT cpu_count, physical_memory_kb/1024 AS physical_memory_mb FROM sys.dm_os_sys_info;
```
| cpu_count | physical_memory_mb |
|---|---|
| 56 | 4916 |

### 2. File của OpsLabDB (`sys.master_files`)
```sql
SELECT name, physical_name, size*8/1024 AS size_mb, growth, is_percent_growth
FROM sys.master_files WHERE DB_NAME(database_id)='OpsLabDB';
```
| name | physical_name | size_mb | growth | is_percent_growth |
|---|---|---|---|---|
| OpsLabDB | /var/opt/mssql/data/OpsLabDB.mdf | 8 | 8192 | False |
| OpsLabDB_log | /var/opt/mssql/data/OpsLabDB_log.ldf | 8 | 8192 | False |

→ Cả 2 file dùng **fixed growth = 8192 MB** (64GB步 mỗi lần), không phải percent growth — file rất nhỏ (8 MB) nên lần tự động mở rộng đầu tiên sẽ rất lớn; nên đặt lại growth hợp lý.

### 3. Khóa ngoại (`sys.foreign_keys`, join `sys.foreign_key_columns` + `sys.columns`)
| Constraint | Child | Parent |
|---|---|---|
| FK__Orders__Customer__3A81B327 | Orders.CustomerID | Customers.CustomerID |

→ 1 khóa ngoại duy nhất: `Orders` → `Customers` qua `CustomerID`.

### 4. Top 3 wait_type (đã loại 11 wait ngủ/nền)
```sql
SELECT TOP 3 wait_type, wait_time_ms FROM sys.dm_os_wait_stats
WHERE wait_type NOT IN (...) ORDER BY wait_time_ms DESC;
```
| wait_type | wait_time_ms |
|---|---|
| SOS_WORK_DISPATCHER | 7,559,191,480 |
| DISPATCHER_QUEUE_SEMAPHORE | 76,823,040 |
| SQLTRACE_INCREMENTAL_FLUSH_SLEEP | 72,100,178 |

Lưu ý: cả 3 đều là wait mang tính nền/scheduler (SOS_WORK_DISPATCHER và DISPATCHER_QUEUE_SEMAPHORE thuộc nhóm dispatcher nội bộ, SQLTRACE_INCREMENTAL_FLUSH_SLEEP vẫn là sleep của trace) — không có dấu hiệu contention thực sự từ workload; `sys.dm_os_wait_stats` là counter tích lũy từ thời điểm server start nên cần kết hợp `DBCC SQLPERF(LOGSPACE)`/checkpoint và DELTA nếu phân tích có thời gian.

(Lần chạy query wait đầu tiên lỗi cú pháp do dấu `;` thừa trong NOT IN list, đã chạy lại thành công — kết quả trên là từ lệnh thực tế exit OK.)