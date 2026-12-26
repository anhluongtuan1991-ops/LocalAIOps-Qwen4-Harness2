Danh mục đã xác nhận các endpoint. Đang chạy 3 phần kiểm tra song song:

## Báo cáo kiểm tra chéo Lab (qua `python3 -m runtime.inventory`)

### 1) lab-infra — HTTP health & HAProxy stats
| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Nginx :18080/health | `runtime.inventory test ep_a83c711a` | **ONLINE — HTTP 200** |
| HAProxy :18081/health | `runtime.inventory test ep_46130481` | **ONLINE — HTTP 200** |
| HAProxy stats | `runtime.inventory exec ep_04510ce2 "/stats;csv;norefresh"` | HTTP 200, CSV/header hợp lệ |

Trích HAProxy stats (`act`/`status`): `lab_api_back/app1` → **status=UP, act=1, check_status=L4OK** ("Layer4 check passed"); `lab_api_back,BACKEND` → UP, act=1; `stats` FRONTEND/BACKEND cũng UP. Tổng: **1 backend server active/UP**.

### 2) lab-pg — opslab_pg
- **Index** (`pg_indexes`, 3 dòng): `services` có `services_pkey` (btree unique on service_id) + `services_service_name_key` (unique on service_name); `incidents` chỉ có `incidents_pkey` (btree unique on incident_id) — không có index phụ trên cột thường.
- **pg_stat_database**: `opslab_pg` → `xact_commit=2545`, `tup_returned=1,496,980`.

### 3) lab-mssql — OpsLabDB
- **sys.databases**: `recovery_model_desc=FULL`, `log_reuse_wait_desc=NOTHING` (log không bị chặn giải phóng).
- **Index dbo.Customers / dbo.Orders**: mỗi bảng chỉ có 1 **CLUSTERED PK** (`PK__Customer__A4AE64B8E329EE7C`, `PK__Orders__C3905BAFE2E65E94`) — không có nonclustered index bổ sung.

**Tóm tắt**: Cả 3 thành phần ONLINE vàhealthy; điểm đáng lưu ý: cả hai DB chỉ có PK/unique index cơ bản, và OpsLabDB dùng recovery FULL nhưng `log_reuse_wait_desc=NOTHING` (không có barrier chặn log truncate).