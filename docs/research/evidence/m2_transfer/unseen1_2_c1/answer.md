Đã xác nhận danh mục — `ep_c9ae9c17` (PostgreSQL Lab) và `ep_04510ce2` (HAProxy Stats) đều ONLINE. Thực hiện đo trực tiếp qua CLI danh mục:

## Kết quả kiểm tra chuyên sâu (đo thực tế qua danh mục, chạy lúc ~14:xx, các endpoint đều ONLINE)

### 1. PostgreSQL Lab (`ep_c9ae9c17`, db `opslab_pg`)

**pg_settings** — lệnh: `SELECT name, setting, unit FROM pg_settings WHERE name IN ('shared_buffers','work_mem','max_connections');` (exit ok, 3 rows):

| Tham số | Giá trị đo | Quy đổi |
|---|---|---|
| shared_buffers | 16384 × 8kB | **128 MB** (default, không tune) |
| work_mem | 4096 kB | **4 MB** (default) |
| max_connections | 100 | 100 |

**pg_stat_user_tables** — lệnh: `SELECT relname, seq_scan, idx_scan, n_tup_ins, n_tup_upd FROM pg_stat_user_tables WHERE relname IN ('services','incidents');` (2 rows):

| Bảng | seq_scan | idx_scan | n_tup_ins | n_tup_upd |
|---|---|---|---|---|
| services | 35 | 8 | 4 | 0 |
| incidents | 13 | **0** | 2 | 0 |

**pg_stat_bgwriter** — lệnh: `SELECT checkpoints_timed, checkpoints_req, buffers_alloc FROM pg_stat_bgwriter;` (1 row): `checkpoints_timed = 239`, `checkpoints_req = 4`, `buffers_alloc = 1015`.

### 2. HAProxy Stats (`ep_04510ce2`, HTTP 200, `http://127.0.0.1:18404/stats;csv;norefresh`)

CSV hợp lệ (header `# pxname,svname,...`), 5 dòng thực tế:

| pxname | svname | status | scur | smax |
|---|---|---|---|---|
| lab_http_front | FRONTEND | OPEN | 0 | 7 |
| lab_api_back | app1 | UP | 0 | 1 |
| lab_api_back | BACKEND | UP | 0 | 1 |
| stats | FRONTEND | OPEN | 1 | 6 |
| stats | BACKEND | UP | 0 | 0 |

Server `lab_api_back/app1` UP với check `L4OK` / "Layer4 check passed", tổng request 41 (stot=41).

### Observations
- `incidents` có **idx_scan = 0** với 13 seq_scan → mọi truy vấn bảng này đang quét tuần tự; nếu dữ liệu grows nên cân nhắc index.
- `checkpoints_req = 4 / 239 timed` (~1.7% req-checkpoint) tại thời điểm đo — hợp lệ cho lab, nhưng theo dõi thêm vì req-checkpoint thường do `max_wal_size` bị chạm.
- Các tham số cấu hình đều đang ở giá trị default — chưa qua tuning nào.