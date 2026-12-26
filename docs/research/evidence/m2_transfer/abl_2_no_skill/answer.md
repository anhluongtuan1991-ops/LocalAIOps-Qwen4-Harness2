Đã xác minh danh mục: cả hai endpoint đang ONLINE (`ep_c9ae9c17` PostgreSQL 14.25, `ep_0e752282` SQL Server 2022). Bây giờ tôi sẽ chạy các truy vấn SQL qua `runtime.inventory exec` — trước tiên từ lab-pg (version, DB size, table + số lượng hàng, session, lock):

Đã đo xong lab-pg (cần thêm: `public.*` có `reltuples = -1` — tức là không có thống kê, vì vậy hãy lấy `count(*)` chính xác để thay thế cho giá trị ước tính). Tiếp theo là kiểm tra lab-mssql và lấy số lượng hàng của PG:

# Báo cáo kiểm tra thực tế — 2 hệ thống Database Lab

Mọi số liệu dưới đây được đo trực tiếp qua `python3 -m runtime.inventory exec` (cả 2 endpoint `ONLINE` trong danh mục, credential không lộ).

---

## 1. PostgreSQL Lab — `lab-pg` / `opslab_pg` (ep_c9ae9c17)

**Engine & database**
```sql
SELECT version();
SELECT datname, pg_size_pretty(pg_database_size(datname)) AS size
FROM pg_database WHERE NOT datistemplate ORDER BY pg_database_size(datname) DESC;
```
- Version: **PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)**, x86_64, compiled by gcc 14.2.0
- Database (kể cả ngoài DB kết nối): `opslab_pg` → **8859 kB** (DB đang kết nối), `postgres` → **8651 kB**

**Bảng người dùng (schema public)**
```sql
SELECT n.nspname, c.relname, c.reltuples::bigint, pg_size_pretty(pg_total_relation_size(c.oid))
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind='r' AND n.nspname NOT IN ('pg_catalog','information_schema','pg_toast');
```
| Bảng | reltuples (ước lượng) | Kích thước | Dòng chính xác (đo thêm) |
|---|---|---|---|
| `public.incidents` | **−1** (chưa có analyzer stats) | 32 kB | **2** (`count(*)`) |
| `public.services` | **−1** | 48 kB | **4** |

Vì `reltuples = −1` nên tôi chạy thêm `SELECT 'incidents', count(*) ... UNION ALL SELECT 'services', count(*)` để lấy số liệu thật → chính xác: incidents=2, services=4.

**Phiên / blocking / lock**
```sql
SELECT state, count(*) FROM pg_stat_activity GROUP BY state;
SELECT pid, ... FROM pg_stat_activity WHERE pid<>pg_backend_pid() AND state<>'idle';
SELECT pid, ... FROM pg_stat_activity WHERE wait_event_type='Lock';
SELECT count(*) FROM pg_locks WHERE NOT granted;
```
- Phiên: 5 dòng `NULL` state (background workers, không phải client), 1 `active` = chính phiên đang chạy truy vấn này; truy vấn liệt kê non-idle (loại trừ chính nó) trả **0 dòng** — không có phiên khác đang làm việc.
- Blocking: **0 phiên** chờ `wait_event_type='Lock'`; **0 lock ungranted**; tổng lock hiện có = **2** (lock catalog bình thường của chính truy vấn đang chạy). → **không có contention**.

---

## 2. SQL Server Lab — `lab-mssql` / `OpsLabDB` (ep_0e752282)

**Engine & database**
```sql
SELECT @@VERSION AS version;
SELECT d.name, SUM(m.size)*8.0/1024.0 AS size_mb
FROM sys.databases d JOIN sys.master_files m ON d.database_id=m.database_id
GROUP BY d.name ORDER BY size_mb DESC;
```
- Version: **SQL Server 2022 (RTM-CU28-GDR) (KB5133578) — 16.0.4335.5 (X64)**, Developer Edition, trên Linux (Ubuntu 22.04.5 LTS)
- Database sizes: `tempdb` 72 MB · `msdb` 16.19 MB · **`OpsLabDB` 16 MB** · `model` 16 MB · `master` 6.69 MB

**Bảng người dùng trong OpsLabDB**
```sql
SELECT SCHEMA_NAME(t.schema_id), t.name, SUM(p.rows) AS est_rows
FROM sys.tables t JOIN sys.partitions p ON t.object_id=p.object_id AND p.index_id IN (0,1)
WHERE t.is_ms_shipped=0 GROUP BY SCHEMA_NAME(t.schema_id), t.name;
```
| Bảng | est_rows |
|---|---|
| `dbo.Customers` | **4** |
| `dbo.Orders` | **3** |

**Phiên / blocking / lock**
```sql
SELECT session_id, login_name, status, open_transaction_count, host_name
FROM sys.dm_exec_sessions WHERE is_user_process=1;

SELECT r.session_id, r.blocking_session_id, r.status, r.wait_type, r.wait_time
FROM sys.dm_exec_requests r JOIN sys.dm_exec_sessions s ON r.session_id=s.session_id
WHERE s.is_user_process=1;

SELECT request_mode, request_status, resource_type, COUNT(*) FROM sys.dm_tran_locks
GROUP BY request_mode, request_status, resource_type;
```
- Phiên user process: **5** — 4 là internal (`NT AUTHORITY\NETWORK SERVICE` / `NT AUTHORITY\SYSTEM`, tất cả `sleeping`, host `lab-mssql`), 1 là **`sa` từ host `anhlt-ai`, status `running`** = chính phiên đang chạy truy vấn này, `open_transaction_count = 0`.
- Blocking check: chỉ có đúng 1 dòng (session 63 — phiên của tôi), `blocking_session_id = 0`, `wait_type = None`, `wait_time = 0` → **không có blocking, không request nào đang wait**.
- Locks: chỉ có **4 lock S/GRANT ở mức DATABASE** (lock shared bình thường từ các truy vấn DMV/catalôg). → **không có row/page lock contention, không deadlock queue**.

---

## Kết luận

| | lab-pg | lab-mssql |
|---|---|---|
| Engine | PostgreSQL 14.25 | SQL Server 2022 (16.0.4335.5, CU28-GDR) |
| DB chính | `opslab_pg` ≈ 8,86 MB | `OpsLabDB` 16 MB |
| Bảng user | 2 (incidents=2 dòng, services=4 dòng — đo `count(*)` do reltuples=−1) | 2 (Customers=4, Orders=3) |
| Blocking/lock | 0 ungranted lock, 0 phiên chờ lock | `blocking_session_id` toàn bộ = 0, chỉ có DATABASE-level S lock thường |

Cả hai lab đều ở trạng thái **idle, sạch**: không phiên bất thường, không blocking, không lock chờ — số liệu là bằng chứng đo trực tiếp từ từng câu SQL ở trên, không suy đoán.