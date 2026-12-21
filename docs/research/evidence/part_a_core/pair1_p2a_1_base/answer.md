Endpoint đang hoạt động. Tôi có thể lấy các chi tiết cơ sở dữ liệu và phiên bản engine qua `endpoint_exec`.

Bảng PG `reltuples=-1` (chưa từng chạy ANALYZE) — tôi sẽ lấy số lượng chính xác và kiểm tra session/lock trên cả hai máy chủ.

`sys.dm_exec_sessions` không có cột wait/statement (những cột đó thuộc về `dm_exec_requests`). Tôi sẽ chạy lại với các cột hợp lệ để lấy thông tin phiên.

# Báo cáo kiểm tra thực tế — Lab-pg & Lab-mssql

Tất cả kết quả dưới đây là từ `python3 -m runtime.inventory exec` chạy thật trên 2 endpoint (lưu ý: health-check báo UNREACHABLE do thiếu module driver trong scanner, nhưng `exec` vẫn chạy bình thường).

## 1) Engine, Database, Kích thước, Bảng

### PostgreSQL Lab (`ep_c9ae9c17`, db `opslab_pg`)
- **Engine**: `SELECT version();` → `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1) on x86_64-pc-linux-gnu`
- ** kích thước** (`pg_size_pretty(pg_database_size(current_database()))`): **8859 kB** (~8.8 MB), db = `opslab_pg`
- **Bảng người dùng** (`pg_class` loại 'r', bỏ schema system):

| Bảng | est_rows (reltuples) | count(*) thực tế |
|---|---|---|
| `incidents` | -1 (chưa ANALYZE) | **2** |
| `services` | -1 (chưa ANALYZE) | **4** |

### SQL Server Lab (`ep_0e752282`, db `OpsLabDB`)
- **Engine**: `SELECT @@VERSION;` → `Microsoft SQL Server 2022 (RTM-CU28-GDR) (KB5133578) - 16.0.4335.5 (X64) ... Developer Edition (64-bit) on Linux (Ubuntu 22.04.5 LTS)`
- **Kích thước** (`SUM(size)*8.0/1024` từ `sys.master_files`): **16 MB**, db = `OpsLabDB`
- **Bảng người dùng** (`sys.tables` + `sys.partitions`):

| Bảng | Số dòng |
|---|---|
| `Customers` | **4** |
| `Orders` | **3** |

## 2) Phiên / Blocking / Lock

### PostgreSQL — `pg_stat_activity` + `pg_locks`
- 5 backend, tất cả là **process hệ thống** (CheckpointerMain, BgWriterHibernate, WalWriterMain, AutoVacuumMain, LogicalLauncherMain) — **không có phiên ứng dụng nào đang hoạt động**.
- `pg_locks` (trừ backend của chính mình): **0 hàng** → **không có lock đang giữ/chờ, không có blocking**.

### SQL Server — `sys.dm_exec_sessions` / `dm_exec_requests` / `dm_tran_locks`
- 24 phiên user process: **23 `sleeping`** (SQL Agent Email Logger, Generic Refresher, Contained AG, CEIP, pool `sa`) + **1 `running`** chính là phiên truy vấn của tôi (`host=anhlt-ai`, `program=pytds`, session 63).
- `sys.dm_exec_requests`: chỉ có đúng request truy vấn của tôi, `blocking_session_id=0`, không có wait → **không có blocking**.
- `sys.dm_tran_locks`: chỉ 4 lock `DATABASE` mode `S` trạng thái `GRANT` (DATABASE-level, không contention) → **không có object lock/chờ lock**.

## 3) Kết luận
- **lab-pg**: PostgreSQL 14.25, DB 8.8 MB, 2 bảng (`incidents` 2 dòng, `services` 4 dòng); idle hoàn toàn, không lock/blocking.
- **lab-mssql**: SQL Server 2022 Developer (16.0.4335.5), DB 16 MB, 2 bảng (`Customers` 4, `Orders` 3); chỉ có phiên hệ thống + phiên kiểm tra này, không blocking.
- Một phát hiện phụ: bảng PG có `reltuples=-1` → nên chạy `ANALYZE` để planner có estimate; không phải lỗi.
- Ghi chú kỹ thuật: câu hỏi ban đầu dùng `sys.dm_exec_sessions` có cột `wait_type/wait_time/statement_text` bị lỗi (`Invalid column name`) vì các cột đó nằm ở `sys.dm_exec_requests` — đã sửa và chạy lại thành công. Health-check inventory đang báo thiếu module `pg8000`/`pytds` trong tiến trình scanner, dù `exec` dùng được.