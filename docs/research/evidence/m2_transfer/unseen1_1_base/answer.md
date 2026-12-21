## Kết quả kiểm tra chuyên sâu

### 1) PostgreSQL Lab — `ep_c9ae9c17` (opslab_pg)

**Cấu hình (pg_settings)** — lệnh qua `python3 -m runtime.inventory exec ep_c9ae9c17 "SELECT name, setting, unit FROM pg_settings WHERE name IN (...)"`:

| name | setting | unit | giá trị thực tế |
|---|---|---|---|
| shared_buffers | 16384 | 8kB | **128 MB** |
| work_mem | 4096 | kB | **4 MB** |
| max_connections | 100 | — | **100** |

**pg_stat_user_tables** (`services`, `incidents`):

| relname | seq_scan | idx_scan | n_tup_ins | n_tup_upd |
|---|---|---|---|---|
| services | 35 | 8 | 4 | 0 |
| incidents | 13 | 0 | 2 | 0 |

**pg_stat_bgwriter**:

| checkpoints_timed | checkpoints_req | buffers_alloc |
|---|---|---|
| 239 | 4 | 1015 |

### 2) HAProxy Stats (`:18404/stats;csv;norefresh`)

Lệnh: `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` (URL đặt trong nháy đơn), parse theo header CSV:

| pxname | svname | status | scur | smax |
|---|---|---|---|---|
| lab_http_front | FRONTEND | OPEN | 0 | 7 |
| lab_api_back | app1 | UP | 0 | 1 |
| lab_api_back | BACKEND | UP | 0 | 1 |
| stats | FRONTEND | OPEN | 1 | 6 |
| stats | BACKEND | UP | 0 | 0 |

Backend `lab_api_back/app1` đang **UP**, health check `L4OK` (`check_status=L4OK` trong CSV).