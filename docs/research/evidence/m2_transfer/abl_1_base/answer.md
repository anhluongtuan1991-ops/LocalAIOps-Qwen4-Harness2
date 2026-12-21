## Báo cáo kiểm tra thực tế 2 hệ thống Database Lab

### 1) Phiên bản, database, kích thước, bảng người dùng

**lab-pg (ep_c9ae9c17)** — `SELECT version();` → `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1) on x86_64-pc-linux-gnu`
`SELECT current_database(), pg_size_pretty(pg_database_size(current_database()));` → DB **opslab_pg**, kích thước **8859 kB**

| Bảng | Số dòng ước lượng (`reltuples`) | Số dòng thực tế (`count(*)`) | Size |
|---|---|---|---|
| incidents | -1 (chưa có planner stats) | **2** | 32 kB |
| services | -1 | **4** | 48 kB |

**lab-mssql (ep_0e752282)** — `SELECT @@VERSION;` → `Microsoft SQL Server 2022 (RTM-CU28-GDR) (KB5133578) - 16.0.4335.5 (X64), Developer Edition on Linux (Ubuntu 22.04.5)`
`sys.master_files` join `sys.databases` → 5 DB online: master 6.69 MB, model 16 MB, msdb 16.19 MB, **OpsLabDB 16 MB**, tempdb 72 MB

| Bảng | est_rows (sys.partitions) | Size |
|---|---|---|
| Customers | **4** | 0 MB (trang dùng chung) |
| Orders | **3** | 0 MB |

### 2) Phiên / Blocking / Lock

**PostgreSQL** (`pg_stat_activity`): 6 phiên — 4 tiến trình nền (AutoVacuum, Logical Launcher, BgWriter, Checkpointer, WalWriter) + 1 phiên active là chính truy vấn kiểm tra. `WHERE cardinality(pg_blocking_pids(pid))>0` → **0 dòng: không có blocking**. `pg_locks` join `pg_class`: chỉ có 12 lock `AccessShareLock GRANTED` trên catalog (từ chính phiên truy vấn) — **không có lock trên bảng người dùng**.

**SQL Server** (`sys.dm_exec_sessions WHERE is_user_process=1`): 5 phiên — 4 hệ thống (SQLAgent Email Logger, Generic Refresher, Contained AG, SQLServerCEIP — đều `sleeping`) + 1 phiên `sa` từ host `anhlt-ai` (program `pytds`, chính là phiên đang chạy truy vấn này). `sys.dm_exec_requests`: `blocking_session_id = 0`, `wait_type = NULL` → **không có blocking**. `sys.dm_tran_locks` filter theo `DB_ID('OpsLabDB')`: chỉ 1 lock `S / GRANT / DATABASE` từ session 63 (truy vấn kiểm tra) → **không có object lock**.

### Kết luận
Cả 2 hệ thống ONLINE và healthy; database rất nhỏ, bảng người dùng ít dòng; tại thời điểm đo **không có phiên người dùng khác đang hoạt động, không có blocking, không có lock contention**. Ghi chú: `reltuples`/`rows` của PG=-1 là do chưa chạy ANALYZE — số liệu trên dùng `count(*)` kiểm chứng trực tiếp.