# HISTORY — snapshot 2026-12-26
PROVENANCE: production snapshot audit 2f6a6df1069994aa075a07d4237c138474216c81.
STATUS: HISTORICAL_NON_CURRENT_STATE. Đây là bản bảo toàn nội dung LongTermMEMORY trước khi chuyển các quan sát thay đổi theo thời gian ra khỏi always-on. Không phải thông tin đích hiện tại. Đọc lại Inventory và đo lại khi sử dụng. Không ghi đè các ghi nhớ mới phát sinh sau snapshot.

# Facts đã kiểm chứng của workspace này (mỗi dòng kèm lệnh đã chạy; chạy lại để xác nhận trước khi dùng — giá trị có thể đổi theo thời điểm)
- Danh mục hệ thống ĐÃ cấu hình (xác minh qua `python3 -m runtime.inventory list`): 6 group, 3 system trong group LAB. Anchor đã xác minh (id có thể đổi giữa các phiên — luôn lấy id từ `python3 -m runtime.inventory list`/`get`, không hardcode):
  - Infrastructure Lab (`sys_763807c9`, alias `lab-infra`): SSH endpoint `ep_42d07b7a` (127.0.0.1:2222, root) — kernel `5.15.0-181-generic`, Ubuntu 22.04.5 LTS; ngoài ra có Nginx HTTP `:18080/health`, HAProxy HTTP `:18081/health`, HAProxy Stats `:18404/stats;csv;norefresh`.
  - PostgreSQL Lab (`sys_5f114bdc`, alias `lab-pg`): PostgreSQL endpoint `ep_c9ae9c17` (127.0.0.1:5432, db `opslab_pg`, user postgres) — `SELECT version()` trả `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)`, vai trò PRIMARY.
  - SQL Server Lab (`sys_8bee427a`, alias `lab-mssql`): SQL Server endpoint `ep_0e752282` (127.0.0.1:1433, db `OpsLabDB`, user sa) — SQL Server 2022 (16.0.4335.5).
- Container (xem bằng `docker ps`): `lab-infra`, `lab-pg`, `lab-mssql` (cùng host, chạy qua Docker).
- HAProxy stats (CSV): `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` — PHẢI đặt URL trong nháy đơn (dấu `;` không quote sẽ bị shell tách lệnh mà exit_code vẫn 0). Validate định dạng trước khi parse: CSV hợp lệ có header `# pxname,svname,...`; thấy `<!DOCTYPE HTML` là lệnh sai. Đã ghi nhận: `lab_api_back`/`app1` UP, check L4OK.
- PostgreSQL trong `lab-pg`: bản 14.25 (Debian 14.25-1.pgdg13+1), vai trò PRIMARY — bộ 3 truy vấn chuẩn: `pg_is_in_recovery()` = f, `count(*) FROM pg_stat_wal_receiver` = 0, `count(*) FROM pg_stat_replication` = 0. Topology 1 node, không có replica — không over-claim về HA/failover.
- HAProxy `:18081/` trả 404 là đúng config (chỉ route `/health`, `/api/*`) — không phải lỗi.
- PostgreSQL Lab `incidents` (bảng trong `opslab_pg`): 2 bản ghi (schema: `incident_id`, `service_id`, `severity`, `summary`, `status`, `opened_at`). Xác minh bằng `SELECT count(*) AS incidents_total FROM incidents` qua native tool `db_read(endpoint_id="ep_c9ae9c17", sql=...)` hoặc CLI `python3 -m runtime.inventory exec-ro ep_c9ae9c17 "<SQL>"` — luôn chạy lại để xác nhận vì dữ liệu Lab có thể đổi theo thời điểm.
- (Ghi nhớ cho lượt sau) Mã smoke-test người dùng yêu cầu lưu: `CORE_SMOKE_42` — lưu theo yêu cầu người dùng, không phải số liệu đo từ lệnh.

## K1/K3 Compact Knowledge Invariants
- Các số liệu sự cố cũ (vd. PLE, 28k TIME_WAIT, dung lượng đĩa) là HISTORICAL_NON_CURRENT_STATE; luôn đo lại thực tế.
- Đọc SQL an toàn dùng native tool `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>"` (`db_read` KHÔNG phải subcommand của `runtime.inventory`); ghi/DDL dùng `python3 -m runtime.inventory exec-rw` (ASK); không dùng script `09..14` qua `db_read`.
- Tài liệu chi tiết nằm ở `memory/universal_*.md` và `memory/scoped_enterprise_ha_patterns.md` (đọc on-demand bằng `read`).
