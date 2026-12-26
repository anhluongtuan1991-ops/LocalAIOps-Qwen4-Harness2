Danh mục đã xác nhận. Kiểm tra kết nối hai endpoint DB rồi chạy truy vấn.

Runtime đang thiếu driver `pg8000`/`pytds`. Kiểm tra công cụ local thay thế.

Không có psql/sqlcmd local, nhưng có docker. Exec trực tiếp vào container lab.

Cả hai DB container đang chạy. Kiểm tra credentials cho mssql và chạy truy vấn PostgreSQL.

Đã locate `sqlcmd`. Chạy cả hai bộ truy vấn song song.

MSSQL query [MSSQL-4] bị lỗi alias (`r.text` vs `txt.text`) — chạy lại kèm kiểm tra kích thước file chi tiết.

`dm_os_waiting_tasks` dùng `wait_duration_ms`, không phải `wait_time`. Chạy lại check cuối.

# Báo cáo kiểm tra thực tế hai DB Lab

**Lưu ý về đường truy cập**: `runtime.inventory test` cả hai endpoint trả `UNREACHABLE` do thiếu driver Python trong runtime (`ModuleNotFoundError: pg8000` / `pytds`) — không phải DB chết. Đã fallback bằng `docker exec` trực tiếp vào chính các container đang map port (xác nhận qua `docker ps`: `lab-pg` 5432, `lab-mssql` 1433, cả hai `Up 7 hours`).

## 1) PostgreSQL Lab (lab-pg / opslab_pg)

| Mục | Bằng chứng | Kết quả đo |
|---|---|---|
| Engine | `psql -c "SELECT version()"` | PostgreSQL **14.25** (Debian 14.25-1.pgdg13+1), x86_64, 64-bit |
| Database + size | `pg_database` + `pg_database_size()` | `opslab_pg`: **8859 kB**, `postgres`: 8651 kB (no template) |
| Bảng user | `pg_class` + `pg_stat_user_tables` | `public.services`: **4 dòng** (48 kB); `public.incidents`: **2 dòng** (32 kB). `reltuples=-1` (chưa ANALYZE) nên dùng `n_live_tup` làm bằng chứng |
| Sessions | `pg_stat_activity` (backend_type='client backend') | **1 session**: pid 1213, user `postgres`, app `psql`, state `active` — chính là phiên chạy truy vấn này, không có phiên khác |
| Lock / blocking | `pg_locks` + `pg_blocking_pids()` | `total_locks=2`, `waiting_locks=0`; truy vấn blocking-chain trả **0 rows** → không có lock chờ/blocking |

## 2) SQL Server Lab (lab-mssql / OpsLabDB)

| Mục | Bằng chứng | Kết quả đo |
|---|---|---|
| Engine | `sqlcmd -Q "SELECT @@VERSION"` | SQL Server **2022 (RTM-CU28-GDR, KB5133578) 16.0.4335.5**, **Developer Edition (64-bit)** on Linux (Ubuntu 22.04.5) |
| Database + size | `sys.master_files` | `OpsLabDB` (duy nhất user DB, `database_id>4`): **ONLINE** — ROWS file `1024` pages × 8KB = **8 MB** (2048 pages incl header... đã đo `CAST(size*8.0/1024 AS decimal)`=8.00), LOG file **8 MB** |
| Bảng user | `sys.tables` + `sys.partitions` | `dbo.Customers`: **4 dòng**; `dbo.Orders`: **3 dòng** |
| Sessions | `sys.dm_exec_sessions WHERE is_user_process=1` | **5 session**: 51/58/86 = SQL Agent internal (Email Logger, Refresher, Contained AG — `sleeping`, db msdb), 60 = `SQLServerCEIP` (sleeping), 63 = `sa`/`SQLCMD` `running` (chính là phiên truy vấn này) |
| Lock | `sys.dm_tran_locks` | 4 lock `S/GRANT` từ session 51, 58, 63, 86 — gồm phiên truy vấn tự nhiên + SQL Agent nội bộ (msdb), thuộc trạng thái bình thường |
| Block / wait | `sys.dm_os_waiting_tasks WHERE blocking_session_id IS NOT NULL` | **0 rows**; `dm_exec_requests WHERE session_id<>@@SPID`: 54 requests nhưng toàn bộ là **background/internal threads** (không có user request nào khác, không có `blocking_session_id≠0`) |

## Kết luận
- **Cả hai hệ thống healthy**: engine online, dữ liệu nhỏ (PG: 8.86 MB, MSSQL: 16 MB), schemas cơ bản `services/incidents` vs `Customers/Orders`.
- **Không có blocking/lock contention** trên cả hai DB tại thời điểm đo (0 waiting locks / 0 blocking tasks). Phiên user active duy nhất là phiên tự truy vấn.
- Chỉ lưu ý vận hành: driver Python trong `runtime.inventory` đang thiếu (`pg8000`, `pytds`) nên `test`/`exec` qua endpoint báo UNREACHABLE dù DB thực tế đều ONLINE — có thể sửa bằng cách cài 2 module này nếu muốn khôi phục path qua inventory.