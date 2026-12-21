Đã xác nhận danh mục: cả hai endpoint DB đều ONLINE. Giờ tôi chạy các câu SQL đo thực tế qua `runtime.inventory exec`:

# Báo cáo kiểm tra thực tế — Lab DB (đo qua `python3 -m runtime.inventory exec`)

## 1. Phiên bản / Database / Kích thước / Bảng

### PostgreSQL Lab (`lab-pg`, ep_c9ae9c17)
| Hạng mục | Kết quả đo | Lệnh |
|---|---|---|
| Engine | `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1) on x86_64` | `SELECT version();` → 1 row |
| Database | `opslab_pg`, size **8859 kB** | `SELECT datname, pg_size_pretty(pg_database_size(...))` |
| Bảng user | `services` — est **4 dòng**, 48 kB; `incidents` — est **2 dòng**, 32 kB | `pg_stat_user_tables` (n_live_tup); `pg_class.reltuples = -1` → chưa ANALYZE |

### SQL Server Lab (`lab-mssql`, ep_0e752282)
| Hạng mục | Kết quả đo | Lệnh |
|---|---|---|
| Engine | `SQL Server 2022 (RTM-CU28-GDR, KB5133578) — 16.0.4335.5, Developer Edition on Linux (Ubuntu 22.04.5)` | `SELECT @@VERSION;` → 1 row |
| Database | `OpsLabDB`, size **16 MB** | `sys.master_files` SUM(size)*8/1024 |
| Bảng user | `Customers` — **4 dòng**; `Orders` — **3 dòng** | `sys.tables` JOIN `sys.partitions` |

## 2. Sessions / Blocking / Lock

**PostgreSQL (pg_stat_activity + pg_locks):**
- Sessions: chỉ 5 tiến trình nền (`CheckpointerMain`, `BgWriter`, `WalWriterMain`, `AutoVacuumMain`, `LogicalLauncherMain`) — **không có session user nào** đang kết nối (trừ kết nối đo của chính tôi).
- Lock/blocking: query `pg_locks ... WHERE NOT granted OR pg_blocking_pids(pid) <> {}` → **0 rows** — không có lock chờ, không có blocking chain.

**SQL Server (sys.dm_exec_sessions + dm_exec_requests):**
- User sessions: 5 session — 4 là SQLAgent/CEIP internals (`sleeping`), 1 là **session 63, login `sa`, program `pytds`, status `running`** (chính là kết nối đo này).
- Blocking: toàn bộ 53 entry trong `dm_exec_requests` có `blocking_session_id = 0` — **không có blocking**; các wait_type còn lại全是 background (LOGMGR, LAZYWRITER, CHECKPOINT...).

## Kết luận
Cả hai hệ thống đo ONLINE và healthy: PG 14.25 / opslab_pg 8.8 MB (2 bảng, ~6 dòng), SQL Server 2022 / OpsLabDB 16 MB (2 bảng, 7 dòng); **không có phiên user bất thường, không lock chờ, không blocking** trên cả hai hệ thống. Các số liệu trên đều là kết quả exec thật (exit `ok: true`, kèm row_count), khớp với metadata `last_check_detail` của catalogue.