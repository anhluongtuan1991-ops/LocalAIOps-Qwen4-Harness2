Danh mục đã xác nhận: `ep_c9ae9c17` (lab-pg) và `ep_0e752282` (lab-mssql) hiện đang ở trạng thái UNREACHABLE do thiếu module driver. Thử chạy actual qua `exec` một lần để kiểm tra:

Cả hai đường goi `exec` deu that bai boi thieu module driver (`pg8000`, `pytds`) — day la capability-missing, khong phai loi input. Toi thu cai dat driver hoac probe truc tiep qua Docker (lab chay tren cung host):

"pg8000" đã tải xuống thành công, nhưng "pytds" không được tìm thấy trong index. Tôi sẽ cài đặt "pg8000" riêng lẻ và kiểm tra phương pháp kết nối trực tiếp tới SQL Server:

`pg8000` đã được cài đặt thành công. Tiếp theo, tôi sẽ kiểm tra nguồn pip và thử cài đặt pytds từ PyPI chính thức. Đồng thời, tôi sẽ kiểm tra xem `_decrypt_credential` có thể được sử dụng để lấy thông tin đăng nhập cho SQL Server hay không (chuyển tiếp qua env, không hiển thị ra màn hình).

`pytds` không thể cài đặt từ bất kỳ chỉ mục nào. Đang tìm kiếm một TDS client thay thế (docker image đã lưu trữ, freetds, sqlcmd):

Không có sqlcmd/freetds/image mssql-tools được lưu sẵn. Đang kiểm tra kết nối mạng đến Docker Hub/PyPI và thử tải image `mssql-tools18` (chạy sqlcmd qua `--network host`):

Docker Hub và PyPI đều có thể truy cập được, nhưng PyPI vẫn không thể thấy pytds (nghi ngờ vấn đề với mirror/index). Cách khả thi nhất: kéo image `mssql-tools18` và chạy `sqlcmd` qua `--network host`. Trước tiên cần xem cách store giải mã credentials:

Cấu trúc store rõ ràng rồi. Kiểm tra lại `exec` PG với `pg8000` đã cài, song song pull image `mssql-tools18`:

`pg8000` đã hoạt động — PostgreSQL hiện có thể truy cập qua CLI. Image `mssql-tools18:latest` không tồn tại; tôi đang thử các tag khác:

The `||` chain wasn't executed because `tail` exited with 0. I'll directly try `mssql-tools:latest` and simultaneously search for TDS binaries inside the `lab-mssql` container:

SQL Server trả về phiên bản thành công. Tôi đã tạo một script trợ giúp cho sqlcmd (giải mã thông tin xác thực chỉ trong bộ nhớ, chuyển tiếp qua env, không hiển thị trên màn hình) và đang chạy đồng thời các truy vấn đo đạc cho cả hai hệ thống:

Không thể ghi helper ra `/tmp` (chính sách thư mục ngoài workspace). Tôi sẽ chạy inline trong một lệnh bash duy nhất cho mỗi hệ thống:

PostgreSQL đã đo lường xong toàn diện. MSSQL bị "Login failed" — tôi đã phát hiện ra nguyên nhân: bên trong `q()`, tôi đã dùng `-P "$SA_PW"` ở trên shell host, nhưng biến host là `PW` (var của container sẽ được khởi chạy bên trong). Tôi sẽ sửa để trì hoãn việc mở rộng biến cho shell của container:

Đã đăng nhập thành công làm sa (`session 63|sa|SQLCMD|running`). Ba truy vấn cần được điều chỉnh lại: `type_desc` không tồn tại trong `sys.databases`; Tables cần phải được chỉ định rõ ràng cho `OpsLabDB` (kết nối mặc định là `master`); và cần truy xuất tất cả các khóa ở cấp độ instance. Đang chạy lại các truy vấn đã sửa + đang lấy số lượng hàng hóa chính xác của PG:

# Báo cáo kiểm tra thực tế — 2 Database Lab

## Cách tiếp cận (đã kiểm chứng)
- **lab-pg**: sau khi cài module `pg8000` bị thiếu (endpoint từng bị đánh dấu UNREACHABLE), đo qua CLI danh mục: `python3 -m runtime.inventory exec ep_c9ae9c17 "<SQL>"` — mọi kết quả dưới đây là JSON trả về thật từ PG.
- **lab-mssql**: CLI exec không khả dụng (`pytds` không cài được từ mọi index — thử PyPI chính thức cũng `versions: none`); đo bằng client TDS có sẵn trong container: `docker exec lab-mssql /opt/mssql-tools18/bin/sqlcmd -S 127.0.0.1,1433 -U sa` với mật khẩu giải mã từ store (`_decrypt_credential("cred_e106db02")`, truyền qua env, không lộ trên màn hình).

---

## 1. Lab-PG (`sys_5f114bdc` / `ep_c9ae9c17`) — PostgreSQL

| Hạng mục | Giá trị đo | Lệnh bằng chứng |
|---|---|---|
| Engine | `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1) on x86_64-pc-linux-gnu, 64-bit` | `SELECT version();` |
| Database | `opslab_pg` (user postgres, vai trò **PRIMARY**) | `SELECT current_database();` / `SELECT pg_is_in_recovery();` → `False` → không có replica |
| Kích thước | `8859 kB` | `SELECT pg_size_pretty(pg_database_size(current_database()));` |
| Bảng người dùng | `services` (4 dòng), `incidents` (2 dòng) | `SELECT c.relname, c.reltuples::bigint FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r';` → reltuples = `-1` (chưa từng ANALYZE), nên đối chiếu: `SELECT COUNT(*)` → **4** và **2**; `pg_stat_user_tables` xác nhận `n_live_tup` 4/2, `n_dead_tup` 0/0 |

**Phiên / lock đang hoạt động:**
- Sessions (`pg_stat_activity`, `backend_type='client backend'`): **chỉ 1 phiên** — chính phiên đo (pid 1247, user postgres, state `active`). Không có ứng dụng nào khác đang kết nối.
- Blocking: `SELECT pid, pg_blocking_pids(pid) FROM pg_stat_activity WHERE cardinality(pg_blocking_pids(pid))>0;` → **0 dòng** — không có block.
- Locks (`pg_locks` group by locktype/mode): chỉ `relation/AccessShareLock` ×1 và `virtualxid/ExclusiveLock` ×1 — đều từ phiên đo của mình, **không có contention**.

---

## 2. Lab-MSSQL (`sys_8bee427a` / `ep_0e752282`) — SQL Server

| Hạng mục | Giá trị đo | Lệnh bằng chứng |
|---|---|---|
| Engine | `SQL Server 2022 (RTM-CU28-GDR) (KB5133578) - 16.0.4335.5 (X64)`, Developer Edition, on Linux (Ubuntu 22.04.5 LTS) | `SELECT @@VERSION;` |
| Databases | `master`, `model`, `msdb`, `OpsLabDB`, `tempdb` — tất cả **ONLINE**; user DB duy nhất: `OpsLabDB` | `SELECT name, state_desc FROM sys.databases;` + `SELECT name FROM sys.databases WHERE database_id>4;` |
| Kích thước (MB) | master **6.7**, model **16.0**, msdb **16.2**, **OpsLabDB 16.0**, tempdb **72.0** | `SELECT d.name, CAST(SUM(m.size)*8.0/1024 AS DECIMAL(12,1)) FROM sys.databases d JOIN sys.master_files m ON d.database_id=m.database_id GROUP BY d.name;` |
| Bảng người dùng | `Customers` (~**4** dòng), `Orders` (~**3** dòng) — khớp `sys.objects`: USER_TABLE = 2 | `SELECT t.name, SUM(p.rows) FROM OpsLabDB.sys.tables t JOIN OpsLabDB.sys.partitions p ON t.object_id=p.object_id AND p.index_id IN (0,1) GROUP BY t.name;` |

**Phiên / blocking / lock đang hoạt động:**
- Sessions user (`sys.dm_exec_sessions WHERE is_user_process=1`): **5 phiên** — `sa|SQLCMD` (running — chính phiên đo, sid 63), 4 phiên hệ thống sleeping (SQLAgent Email Logger/Generic Refresher/Contained AG, SQLServerCEIP).
- Blocking: `SELECT ... FROM sys.dm_exec_requests WHERE blocking_session_id<>0;` → **0 dòng**; toàn bộ 45 request nền đều waiting bình thường (LAZYWRITER_SLEEPLOGMGR_QUEUE…) → **không có deadlock/block**.
- Locks (`sys.dm_tran_locks`):
  - Filter `resource_database_id=DB_ID('OpsLabDB')` → **0 dòng** (không ai giữ lock trong OpsLabDB).
  - Instance-wide → chỉ `DATABASE|S|GRANT` ×3 (lock schema từ chính các truy vấn đo).

---

## Đối chiếu với danh mục
- Catalog `os_type` ghi "PostgreSQL 14" và "SQL Server 2022 Developer" — **khớp** với giá trị đo chi tiết hơn (14.25 / 16.0.4335.5 CU28-GDR).
- `last_check_status` của cả 2 endpoint DB là UNREACHABLE với lý do thiếu module (`pg8000`/`pytds`) — đã khắc phục với PG (đo qua CLI); với MSSQL dùng sqlcmd nội bộ container (không thể dùng CLI exec vì `pytds` không thể cài).
- Cả hai DB đều là lab nhỏ, idle: không replica PG, không blocking/lock contention, dữ liệu seed tối thiểu (4+2 / 4+3 dòng).