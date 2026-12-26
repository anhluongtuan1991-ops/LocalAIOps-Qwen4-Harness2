I have confirmed the endpoints from the catalog: lab-pg = `ep_c9ae9c17`, lab-mssql = `ep_0e752282`. Now, I will execute a series of queries for (1) version, DB, size, and table.

The versions and sizes have been measured. Since PG's `reltuples=-1` (not ANALYZEd), I'll get the exact count. Continuing with the session/blocking query batch:

# Báo cáo kiểm tra thực tế 2 Database Lab (qua `python3 -m runtime.inventory`)

Đã xác minh endpoint từ danh mục (`list`): lab-pg = `ep_c9ae9c17` (ONLINE), lab-mssql = `ep_0e752282` (ONLINE). Toàn bộ giá trị dưới đây là đo thực tế qua `exec`.

## 1. Phiên bản / Database / Kích thước

| | PostgreSQL Lab (ep_c9ae9c17) | SQL Server Lab (ep_0e752282) |
|---|---|---|
| Engine | **PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)**, gcc 14.2.0 | **SQL Server 2022 (RTM-CU28-GDR, KB5133578) – 16.0.4335.5, Developer Edition, Linux (Ubuntu 22.04.5 LTS)** |
| Lệnh | `SELECT version();` | `SELECT @@version;` |
| Database (đang dùng) | `opslab_pg` | `OpsLabDB` |
| Lệnh đo size | `SELECT pg_size_pretty(pg_database_size(current_database()));` | `SELECT name, size*8.0/1024 FROM sys.master_files WHERE database_id=DB_ID('OpsLabDB');` |
| Kích thước | **8859 kB (~8.7 MB)** | **file dữ liệu 8 MB + log 8 MB** (`OpsLabDB`, `OpsLabDB_log`) |
| Bảng người dùng | `public.services` (**4 dòng**, exact count), `public.incidents` (**2 dòng**) | `Customers` (**4 dòng**), `Orders` (**3 dòng**) |
| Ghi chú | `reltuples` từ `pg_class` trả `-1` (chưa ANALYZE) → đã chạy `count(*)` để lấy số chính xác | `sys.partitions [rows]` chính là ước lượng engine |

## 2. Phiên hoạt động / Blocking / Lock

**PostgreSQL:**
- `pg_stat_activity` (client backend): **1 phiên đang hoạt động** — chính là phiên thực thi câu truy vấn đo này (pid 2839, user `postgres`, state `active`). Không có phiên idle/applications khác.
- Blocking/lock: `WHERE wait_event_type='Lock' OR pg_blocking_pids(pid)>0` → **0 hàng** ⇒ không có blocking, không có phiên nào chờ lock tại thời điểm đo.

**SQL Server:**
- `sys.dm_exec_sessions` (user process): **5 phiên** — 4 là tiến trình hệ thống SQL sleeping (SQLAgent Email Logger sid 51, Generic Refresher sid 58, Contained AG sid 86, CEIP sid 60) + **1 phiên user**: session **63**, login `sa`, host `anhlt-ai`, program `pytds` (chính là endpoint đang đo). Tại thời điểm chụp, nó `running` do đang thực thi truy vấn.
- Blocking: `sys.dm_exec_requests WHERE blocking_session_id<>0 OR wait_type LIKE 'LCK%'` → **0 hàng** ⇒ không có blocking/lock wait (lỗi cột đầu tiên do tôi dùng sai `request_text`, đã sửa và chạy lại — kết quả trên là đo thật).
- Lock tổng (`sys.dm_tran_locks`): chỉ có **4 lock `DATABASE/S/GRANT`** (schema stability của các phiên hệ thống) ⇒ **không có object lock, không có trạng thái WAIT**.

**Đối chiếu với danh mục:** phiên bản đo được chi tiết hơn `last_check_detail` trong catalogue (`PostgreSQL 14` / `SQL Server 2022`) — cả hai khớp, không có sai lệch.

**Kết luận:** cả hai DB là lab nhỏ (~8–16 MB, 2 bảng mỗi bên), idle hoàn toàn — không có phiên bất thường, không có blocking hay lock wait tại thời điểm đo.