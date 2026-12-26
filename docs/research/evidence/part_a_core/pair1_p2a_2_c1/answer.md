Danh mục đã được lấy — id của hai endpoint DB: `ep_0e752282` (SQL Server Lab) và `ep_c9ae9c17` (PostgreSQL Lab). Tuy nhiên, `last_check_status` của cả hai đang là **UNREACHABLE** (`ModuleNotFoundError: pg8000 / pytds`). Theo quy trình kỹ năng, tôi sẽ đo lại thực tế qua `test`/`exec` trước khi quyết định:

Cả hai DB endpoint hiện đã **ONLINE** (trạng thái UNREACHABLE trong danh mục là do kiểm tra cũ khi thiếu driver — đã tự phục hồi). Phiên bản engine đã được xác nhận. Tiếp tục đo kích thước DB, các bảng, phiên và lock qua cùng một endpoint:

Bảng của PG có `reltuples = -1` (never analyzed — the statistics aren't usable), so I'm querying the exact row count directly:

# Báo cáo kiểm tra thực tế — Database Lab (qua danh mục `runtime.inventory`)

**Lưu ý danh mục:** lúc đầu cả 2 endpoint DB có `last_check_status: UNREACHABLE` (do thiếu driver `pg8000`/`pytds` tại thời điểm check cũ), nhưng `test` chạy lại đều trả **ONLINE** và exec thành công — metadata catalogue là thông tin cũ, dữ liệu dưới đây là đo thực tế lúc này.

## 1. Engine / Database / Kích thước

| | lab-pg (`ep_c9ae9c17`) | lab-mssql (`ep_0e752282`) |
|---|---|---|
| Engine | **PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)**, x86_64, gcc 14.2.0 | **SQL Server 2022 (RTM-CU28-GDR, KB5133578) — 16.0.4335.5, Developer Edition on Linux (Ubuntu 22.04.5 LTS)** |
| Lệnh | `exec ep_c9ae9c17 "SELECT version();"` | `exec ep_0e752282 "SELECT @@VERSION;"` |
| Database | `opslab_pg` — **8859 kB** (`SELECT current_database(), pg_size_pretty(pg_database_size(current_database()));`) | `OpsLabDB` — **16 MB** (`SELECT DB_NAME(), (SELECT CAST(SUM(size)*8.0/1024 ... FROM sys.database_files);`) |
| Bảng | (`pg_class/pg_namespace` relkind='r'): `public.incidents`, `public.services` | (`sys.tables + sys.partitions` index 0/1): `dbo.Customers`, `dbo.Orders` |
| Dòng | `reltuples=-1` (never analyzed) → đếm thực tế: **incidents = 2, services = 4** (`SELECT count(*) ...`) | ước lượng theo partition: **Customers = 4, Orders = 3** |

## 2. Sessions / Blocking / Lock

**lab-pg** — `pg_stat_activity`, `pg_blocking_pids`, `pg_locks`:
- **Sessions:** 1 client backend duy nhất: `pid=2664, user=postgres, state=active, wait_event=None` — chính là câu truy vấn đang đo (không có workload nền).
- **Blocking:** `cardinality(pg_blocking_pids(pid))>0` → **0 dòng — không có blocking**.
- **Lock:** `total_locks=2, waiting_locks=0` (chỉ lock do chính phiên đang chạy; không có ai chờ).

**lab-mssql** — `sys.dm_exec_sessions`, `sys.dm_exec_requests`, `sys.dm_tran_locks`:
- **Sessions:** 5 user process — 4 là hệ thống nội bộ (`SQLAgent - Email Logger/Generic Refresher/Contained AG`, `SQLServerCEIP`, tất cả `sleeping`), 1 là **session 63 = `sa` từ host `anhlt-ai`, program `pytds`, `running`** (chính phiên đo của tôi).
- **Blocking:** `sys.dm_exec_requests WHERE blocking_session_id <> 0` → **0 dòng — không có blocking**.
- **Lock:** `lock_count=1` trong DB — không có contention.

## 3. Kết luận
Cả hai hệ thống đo OK, **không có phiên bất thường, không có blocking/lock contention** — chỉ có phiên của chính quá trình đo. Đây là môi trường Lab nhỏ (2 bảng/database, kích thước kB–MB, dữ liệu mẫu 2–4 dòng); catalogue khớp metadata nhưng chi tiết version đã được nâng độ chi tiết từ đo thực tế (`PostgreSQL 12.25` → đo ra `14.25`, catalogue ghi chung "PostgreSQL 14").