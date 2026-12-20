# External Research Validation — Nginx `worker_connections` & `keepalive_timeout`

**Ngày:** 2026-12-21 | **Bối cảnh:** Đối chiếu docs chính thức với cấu hình thực tế trong container `lab-infra`.

## Nguồn chính thức (websearch + webfetch đã đọc)

1. **ngx_core_module** — https://nginx.org/en/docs/ngx_core_module.html
   - `worker_connections number;` — mặc định **512**, context `events`. Số connection đồng thời tối đa mỗi worker process; **bao gồm cả kết nối tới proxied servers**, không chỉ client. Không vượt quá giới hạn open files (`worker_rlimit_nofile`).
   - `worker_processes` — mặc định 1, `auto` từ 1.3.8/1.2.5.
2. **ngx_http_core_module** — https://nginx.org/en/docs/http/ngx_http_core_module.html
   - `keepalive_timeout timeout [header_timeout];` — mặc định **75s**, context `http, server, location`. Giá trị 0 tắt keepalive; tham số thứ 2 set header `Keep-Alive: timeout=`.

## Cấu hình thực tế trong lab-infra (đã kiểm chứng)

```bash
docker exec lab-infra nginx -v            # nginx version: nginx/1.18.0 (Ubuntu)
docker exec lab-infra nginx -T | grep -E 'worker_|keepalive'
# 4:worker_processes auto;
# 9:	worker_connections 768;
# (không có keepalive_timeout → dùng default 75s)
```

File `/etc/nginx/nginx.conf` (default của package Ubuntu):
```nginx
events {
    worker_connections 768;
    # multi_accept on;
}
```

## Đối chiếu

| Chỉ thị | Docs default | Thực tế lab-infra | Nhận xét |
|---|---|---|---|
| `worker_connections` | 512 | **768** | Explicit, cao hơn default; hợp lý nhưng cần account kết nối upstream/proxy (mỗi `proxy_pass` tốn 1 fd/conn). |
| `keepalive_timeout` | 75s | **không khai báo → 75s** | Dùng default; nếu muốn giảm giữ connection idle, đặt tường minh (VD 30s). |

## đúc kết

- `worker_connections` mặc định 512; distro (Ubuntu/Debian) thường bump lên 768. Số này là per-worker và tính cả kết nối upstream — cần nhỡ nhân với `worker_processes`.
- `keepalive_timeout` mặc định 75s (HTTP core module); lưu ý module có 3 chỉ thị khác nhau: `keepalive_timeout` (client), `keepalive_timeout` trong `upstream` (default 60s), `keepalive connections` (upstream pool) — đọc đúng context.
- Lab-infra chạy nginx 1.18.0 (cũ, default config Ubuntu) — không có deviation đáng lo cho mục đích health-check, nhưng docs mới (nginx.org hiện tại) mô tả hành vi của version 1.29.x (VD `keepalive` upstream bật default từ 1.29.7) — version-specific, không áp blur cho 1.18.
- **Bài học:** validate bằng `nginx -T` (full dump của config thực tế đã effective, gồm cả file include) thay vì chỉ đọc một file config; đối chiếu default từ docs trước khi kết luận "thiếu cấu hình".