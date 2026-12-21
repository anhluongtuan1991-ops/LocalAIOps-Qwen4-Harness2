Danh mục đã xác minh. Giờ chạy kiểm tra song song trên 3 hệ thống:

## Kiểm tra chéo 3 Lab — báo cáo (tất cả đo qua `runtime.inventory exec`, các endpoint ONLINE)

### 1. lab-infra (`sys_763807c9`)
- **Nginx `/health`** (`ep_a83c711a`): HTTP 200 — `{"status":"ok","service":"lab-infra-api"}` khớp `last_check_detail` "HTTP 200".
- **HAProxy `/health`** (`ep_46130481`): HTTP 200 — cùng body `status: ok`.
- **HAProxy stats** (`ep_04510ce2`, `GET /stats;csv;norefresh`, HTTP 200, header `# pxname,...` hợp lệ): backend `lab_api_back` có **1 server Active/Up** — `app1: status=UP, act=1, bck=0, check_status=L4OK` (aggregate backend cũng UP, act=1). Downtime=0, chkfail=0.

### 2. lab-pg — opslab_pg (`ep_c9ae9c17`)
- **Index** (`SELECT tablename, indexname, indexdef FROM pg_indexes WHERE tablename IN ('services','incidents')...` → 3 rows):

| Bảng | Index | Định nghĩa |
|---|---|---|
| incidents | incidents_pkey | btree UNIQUE (incident_id) |
| services | services_pkey | btree UNIQUE (service_id) |
| services | services_service_name_key | btree UNIQUE (service_name) |

- **pg_stat_database** (`datname='opslab_pg'`): `xact_commit = 2551`, `tup_returned = 1499197`.

### 3. lab-mssql — OpsLabDB (`ep_0e752282`)
- **sys.databases**: `OpsLabDB: recovery_model_desc = FULL, log_reuse_wait_desc = NOTHING` (model cũng FULL; master/tempdb/msdb SIMPLE, log_reuse_wait NOTHING ở cả 5 db).
- **Index của dbo.Customers / dbo.Orders** (sys.indexes JOIN sys.tables → 2 rows): mỗi bảng chỉ có ** clustered PK** — `Customers: PK__Customer__A4AE64B8E329EE7C (CLUSTERED)`, `Orders: PK__Orders__C3905BAFE2E65E94 (CLUSTERED)`; không có index phụ (non-heap chỉ dấu `i.name IS NOT NULL` đã lọc cả heap có thể có, nhưng kết quả trả đúng 2 PK clustered).

**Kết luận**: Cả 3 thành phần Labhealthy/đồng bộ với danh mục; đáng chú ý: SQL Server chỉ có PK trên Customers/Orders (chưa có index phụ), PostgreSQL cũng chỉ có PK/UNIQUE constraint.