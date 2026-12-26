Hoàn tất. Tóm tắt:

- **Docs:** `worker_connections` default 512 (https://nginx.org/en/docs/ngx_core_module.html); `keepalive_timeout` default 75s (https://nginx.org/en/docs/http/ngx_http_core_module.html)
- **Thực tế lab-infra** (`nginx -T`): nginx/1.18.0, `worker_processes auto`, `worker_connections 768`, không khai báo `keepalive_timeout` → dùng default 75s
- Đã ghi vào `external_research_lesson.md` (đối chiếu bảng + đúc kết)