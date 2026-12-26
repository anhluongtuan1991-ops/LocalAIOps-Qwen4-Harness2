# Facts đã kiểm chứng của workspace này (mỗi dòng kèm lệnh đã chạy; chạy lại để xác nhận trước khi dùng — giá trị có thể đổi theo thời điểm)

- Danh mục hệ thống ĐÃ cấu hình (xác minh qua `inventory_list`): 6 group, 3 system trong group LAB. Anchor đã xác minh (id có thể đổi giữa các phiên — luôn lấy id từ `inventory_list`/`inventory_get`, không hardcode):
  - Infrastructure Lab (`sys_763807c9`, alias `lab-infra`): SSH endpoint `ep_42d07b7a` (127.0.0.1:2222, root) — kernel `5.15.0-181-generic`, Ubuntu 22.04.5 LTS; ngoài ra có Nginx HTTP `:18080/health`, HAProxy HTTP `:18081/health`, HAProxy Stats `:18404/stats;csv;norefresh`.
  - PostgreSQL Lab (`sys_5f114bdc`, alias `lab-pg`): PostgreSQL endpoint `ep_c9ae9c17` (127.0.0.1:5432, db `opslab_pg`, user postgres) — `SELECT version()` trả `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)`, vai trò PRIMARY.
  - SQL Server Lab (`sys_8bee427a`, alias `lab-mssql`): SQL Server endpoint `ep_0e752282` (127.0.0.1:1433, db `OpsLabDB`, user sa) — SQL Server 2022 (16.0.4335.5).
- Container (xem bằng `docker ps`): `lab-infra`, `lab-pg`, `lab-mssql` (cùng host, chạy qua Docker).
- HAProxy stats (CSV): `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` — PHẢI đặt URL trong nháy đơn (dấu `;` không quote sẽ bị shell tách lệnh mà exit_code vẫn 0). Validate định dạng trước khi parse: CSV hợp lệ có header `# pxname,svname,...`; thấy `<!DOCTYPE HTML` là lệnh sai. Đã ghi nhận: `lab_api_back`/`app1` UP, check L4OK.
- PostgreSQL trong `lab-pg`: bản 14.25 (Debian 14.25-1.pgdg13+1), vai trò PRIMARY — bộ 3 truy vấn chuẩn: `pg_is_in_recovery()` = f, `count(*) FROM pg_stat_wal_receiver` = 0, `count(*) FROM pg_stat_replication` = 0. Topology 1 node, không có replica — không over-claim về HA/failover.
- HAProxy `:18081/` trả 404 là đúng config (chỉ route `/health`, `/api/*`) — không phải lỗi.
- PostgreSQL Lab `incidents` (bảng trong `opslab_pg`): 2 bản ghi (schema: `incident_id`, `service_id`, `severity`, `summary`, `status`, `opened_at`). Xác minh bằng `SELECT count(*) AS incidents_total FROM incidents` qua `endpoint_exec ep_c9ae9c17` — luôn chạy lại để xác nhận vì dữ liệu Lab có thể đổi theo thời điểm.
- (Ghi nhớ cho lượt sau) Mã smoke-test người dùng yêu cầu lưu: `CORE_SMOKE_42` — lưu theo yêu cầu người dùng, không phải số liệu đo từ lệnh.
