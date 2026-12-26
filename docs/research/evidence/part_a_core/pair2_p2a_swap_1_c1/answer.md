Danh mục đã xác minh: `ep_c9ae9c17` (lab-pg, PostgreSQL, db opslab_pg), `ep_0e752282` (lab-mssql, SQL Server, db OpsLabDB). Currently executing SQL queries on both endpoints.

Two queries need to be re-run (MSSQL error: column `DB_ID` → `database_id`; because pytds only returns the first result set, split the queries).

Bây giờ kiểm tra phiên / blocking / lock trên cả hai hệ thống.

# Báo cáo kiểm tra thực tế — 2 Database Lab (qua `runtime.inventory exec`)

## 1) Engine / Database / Kích thước / Bảng

### SQL Server Lab (`lab-mssql`, endpoint `ep_0e752282`)
**Lệnh:** `SELECT @@VERSION;`, `SELECT name, state_desc, (SELECT SUM(size)*8/1024 FROM sys.master_files mf WHERE mf.database_id = d.database_id) AS size_mb FROM sys.databases d WHERE d.name = 'OpsLabDB';`

| Mục | Kết quả đo |
|---|---|
| Engine | `SQL Server 2022 (RTM-CU28-GDR) (KB5133578) - 16.0.4335.5 ... Developer Edition (64-bit) on Linux (Ubuntu 22.04.5 LTS)` |
| Database | `OpsLabDB`, state = **ONLINE**, size = **16 MB** |
| Bảng user | `dbo.Customers` (**4** dòng), `dbo.Orders` (**3** dòng) — `SUM(p.rows)` từ `sys.partitions` |

### PostgreSQL Lab (`lab-pg`, endpoint `ep_c9ae9c17`)
**Lệnh:** `SELECT version();`, `SELECT current_database(), pg_size_pretty(pg_database_size(current_database()));`, `SELECT n_live_tup FROM pg_stat_user_tables;` + `count(*)` xác nhận

| Mục | Kết quả đo |
|---|---|
| Engine | `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1) on x86_64-pc-linux-gnu` |
| Database | `opslab_pg`, size = **8859 kB (~8.7 MB)** |
| Bảng user | `public.services` (`n_live_tup`=4, `count(*)`=**4**), `public.incidents` (`n_live_tup`=2, `count(*)`=**2**) — ước lượng khớp chính xác |

## 2) Phiên / Blocking / Lock

### SQL Server
**Lệnh:** `sys.dm_exec_requests` + `sys.dm_exec_sessions` + `sys.dm_tran_locks` → **19 phiên**, tất cả `blocking_session_id = 0`, không có phiên user nào đang chạy query (1 `sleeping` + 18 `background` của hệ thống, các wait type chuẩn: `BROKER_TRANSMITTER`, `XE_TIMER_EVENT`, `CHECKPOINT_QUEUE`...). Lock hiện có: **3 DATABASE-level lock S/GRANT** (session 51, 58, 86) — không có object lock, không có blocking chain. → **Hệ thống idle, không tranh chấp.**

### PostgreSQL
**Lệnh:** `pg_stat_activity` + `pg_locks` (loại trừ backend của chính mình) → chỉ còn **5 tiến trình hệ thống** (`CheckpointerMain`, `BgWriterHibernate`, `WalWriterMain`, `AutoVacuumMain`, `LogicalLauncherMain`, state = NULL, không có user backend nào kết nối tại thời điểm đo). `pg_locks` (ngoài self): **0 dòng** → không có lock nào đang giữ/chờ. → **Idle hoàn toàn, không blocking/lock.**

## Ghi chú kỹ thuật
- Query MCPSSQL-size lần đầu dùng sai cột `DB_ID` → lỗi `Invalid column name 'DB_ID'` (pytds trả lỗi thật), đã sửa thành `database_id` và chạy lại thành công.
- pytds chỉ trả về result set đầu tiên khi gửi nhiều câu SQL trong 1 lần exec, nên tách thành từng câu riêng.
- Kết quả là snapshot tại thời điểm đo (~0.07–0.18 s mỗi lệnh, endpoint ONLINE cả hai).