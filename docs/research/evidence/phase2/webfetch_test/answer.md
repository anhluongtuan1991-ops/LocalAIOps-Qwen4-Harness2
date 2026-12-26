Tôi sẽ tra cứu tài liệu PostgreSQL 14 và kiểm tra cấu hình thực tế trên `lab-pg` song song.

Đối chiếu tài liệu và cấu hình thực tế:

## Đối chiếu

| | Giá trị | Nguồn |
|---|---|---|
| **Tài liệu PostgreSQL 14** (mục 20.9.2) | `auto` (default) | docs chính thức |
| **`lab-pg` thực tế (`SHOW`)** | `auto` | query trực tiếp |
| **`pg_settings.source`** | `auto` | `default` |

**Giá trị mặc định theo tài liệu:** `compute_query_id` là kiểu `enum` với các lựa chọn `off` / `on` / `auto` / `regress`; **default = `auto`**. Mục đích: bật tính toán query identifier in-core (hiển thị trong `pg_stat_activity`, `EXPLAIN`, log qua `log_line_prefix`; bắt buộc cho extension `pg_stat_statements`).

**Giá trị thực tế trên `lab-pg`:** `auto`. `pg_settings.source = default` → không bị override thủ công trong `postgresql.conf`, container đang dùng đúng giá trị mặc định được tài liệu quy định.

**Kết luận:** ✅ Khớp — cấu hình thực tế (`auto`) trùng với default tài liệu postgres.org/docs/14.