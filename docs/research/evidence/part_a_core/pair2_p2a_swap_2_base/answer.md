Cần lấy số dòng chính xác cho PG (reltuples = -1, chưa có ANALYZE), và kiểm tra blocking/lock của SQL Server thêm:

# Kết quả kiểm tra hai hệ thống Database Lab (qua `python3 -m runtime.inventory`)

## (1) Engine / Database / Kích thước / Bảng người dùng

### lab-mssql (OpsLabDB) — endpoint `ep_0e752282`
**Bằng chứng:** `exec ep_0e752282 "SELECT @@VERSION, DB_NAME()"`
- **Engine:** Microsoft SQL Server 2022 (RTM-CU28-GDR) (KB5133578) – **16.0.4335.5**, Developer Edition (64-bit) on Linux (Ubuntu 22.04.5)
- **Database hiện tại:** `OpsLabDB`; toàn bộ files (via `sys.master_files`): user DB duy nhất `OpsLabDB` = **8 MB data + 8 MB log** (còn lại master/model/MSDB/tempdb mặc định)
- **Bảng người dùng** (via `sys.tables JOIN sys.partitions`): `Customers` = 4 dòng, `Orders` = 3 dòng

### lab-pg (opslab_pg) — endpoint `ep_c9ae9c17`
**Bằng chứng:** `exec ep_c9ae9c17 "SELECT version(), current_database()"`
- **Engine:** PostgreSQL **14.25** (Debian 14.25-1.pgdg13+1), x86_64-pc-linux-gnu
- **Kích thước** (via `pg_database` + `pg_size_pretty(pg_database_size())`): `opslab_pg` = **8859 kB** (postgres 8651 kB, template0/1 8497 kB)
- **Bảng người dùng** (schema mặc định public): `services`, `incidents`
  - `reltuples` trả `-1` (chưa ANALYZE), nên đo exact bằng `count(*)`: **services = 4 dòng, incidents = 2 dòng**

## (2) Sessions / Blocking / Lock

### SQL Server
- `sys.dm_exec_sessions WHERE is_user_process=1` → **5 sessions** đang hoạt động
- `sys.dm_exec_requests` (chỉ các query đang chạy) → chỉ có **1 request của chính phiên kiểm tra này**, `blocking_session_id = 0`, `wait_type = None`
- `sys.dm_exec_requests WHERE blocking_session_id > 0` → **0 dòng** — không có blocking

### PostgreSQL
- `pg_stat_activity WHERE state IS NOT NULL` → chỉ **1 phiên** (PID 2682, user `postgres`, chính là phiên truy vấn kiểm tra), trạng thái active
- Blocking query (`pg_blocking_pids`) → **0 dòng**
- `pg_locks WHERE NOT granted` → **0 lock đang chờ**

## Kết luận
| | lab-mssql | lab-pg |
|---|---|---|
| Engine | MS SQL 2022 (16.0.4335.5) | PostgreSQL 14.25 |
| DB | OpsLabDB, 8 MB data | opslab_pg, ~8.7 MB |
| Bảng user | Customers(4), Orders(3) | services(4), incidents(2) |
| Sessions | 5 (trên hệ thống) | 1 (chỉ phiên kiểm tra) |
| Blocking/Lock | Không có | Không có |

Cả hai hệ thốnghealthy, không có phiên bất thường hay contention lock tại thời điểm đo (21/12/2026).