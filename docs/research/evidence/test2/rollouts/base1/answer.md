Tôi sẽ kiểm tra danh mục trước để lấy endpoint ID chính xác, rồi chạy lệnh trên hai hệ thống.

Cả hai env vars và PYTHONPATH đã sẵn sàng. Giờ chạy CLI inventory đúng chuẩn:

Đã có endpoint ID. Giờ chạy 2 lệnh thực tế (SSH `uname -r` trên lab-infra, SQL `version()` trên lab-pg):

Cả hai kiểm tra thành công qua danh mục hệ thống:

| Hệ thống | Endpoint | Lệnh | Phiên bản | exit/rows |
|---|---|---|---|---|
| **Infrastructure Lab** (SSH) | `ep_42d07b7a` (127.0.0.1:2222, root) | `uname -r` | **Linux kernel `5.15.0-181-generic`** | exit_code=0 |
| **PostgreSQL Lab** | `ep_c9ae9c17` (127.0.0.1:5432, opslab_pg, postgres) | `SELECT version();` | **PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)** | row_count=1, ok |

Hai phiên bản đã đo thực tế, khớp với `last_check_detail` trong catalogue:
- **Kernel Linux (lab-infra):** `5.15.0-181-generic`
- **PostgreSQL (lab-pg):** `PostgreSQL 14.25 (Debian 14.25-1.pgdg13+1)`