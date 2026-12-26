---
name: nginx-reverse-proxy-diagnostics
description: "Điều tra Nginx/OpenResty/NPM, upstream/proxy L7-L4, HTTP 502/504/499/421/444, rewrite, TLS/SNI, keepalive và cache SPA/WebView; định vị hop và cơ chế từ log, cấu hình hiệu lực."
---

# Nginx: điều tra theo đường đi request

## Căn cứ và hướng điều tra
Tự chọn phép đo phù hợp với triệu chứng và phiên bản; không coi 502/504 là chẩn đoán. Xác định đúng hop phát lỗi, vhost, SNI/Host, upstream, request ID và khoảng thời gian; phân biệt config trên đĩa với config đang chạy. `nginx -T`, `nginx -v`, access/error log có chọn lọc và probe mục tiêu được phép. Không xuất bí mật trong config/log.

- **Timeout, chậm, retry:** so sánh request time, connect/header/response time theo từng upstream attempt; không cộng/trộn các attempt khi có nhiều giá trị. Đối chiếu với backend và tải; bỏ qua giá trị thiếu/không hợp lệ, không ép quan hệ thời gian tuyệt đối.
- **URL/WebView/maintenance:** kiểm tra `$request_uri` (URI gốc có args), `$uri` (URI chuẩn hóa, có thể đổi do internal redirect), rewrite, Referer, status/content-type/cache thực tế của HTML, JS, CSS, API. Tránh nhầm lỗi parse do HTML trả cho tài nguyên với lỗi ứng dụng.
- **421/TLS/DNS:** so sánh SNI, Host/:authority, vhost, certificate, HTTP/2 coalescing; probe một domain riêng không loại trừ lỗi đa domain. `curl --resolve` kiểm tra đích có chủ đích; probe Host khác tên TLS chỉ là một phần, không chứng minh browser tái dùng connection thật.
- **Keepalive/socket:** xem phiên bản, effective config, inheritance `proxy_set_header`, upstream reuse, `Connection`/Upgrade và socket. Từ Nginx 1.29.7 mặc định upstream HTTP/1.1 + keepalive đã thay đổi. Không áp quy tắc cấu hình phiên bản cũ cho mọi máy.
- **SPA/cache:** xem HTML/asset version, hashed filenames, response headers, CDN/service worker/client và hành vi sau deploy. Không dùng TTL 7 ngày hay Clear-Site-Data như quyết định phổ quát; cần kiểm tra cache policy và rollback phù hợp.

## Kiểm chứng và hành động
Chọn phép thử phân biệt giả thuyết (cùng host, cùng request, thay đổi một biến khi khả thi); kiểm tra waterfall/trace thay vì chỉ trang HTML. Giải thích bằng chứng đối chứng và kiểm tra lại triệu chứng ban đầu. Không tự sửa/reload, chặn WAF hoặc chạm hệ thống ngoài quyền; chuẩn bị kiểm tra syntax, ảnh hưởng, backup/rollback khi cần Owner duyệt.

## Đọc sâu khi cần
`REFERENCE.md` cùng thư mục có các ví dụ và bẫy cụ thể (đọc bằng read dựa trên đường dẫn Skill). Script gốc: `scripts/infra/haproxy_nginx_log_forensics.py`, `scripts/infra/safe_scanner_blocklist_and_dlp.py`; tự đọc, kiểm tra scope và lựa chọn nếu hữu ích. Teacher candidates: EXP-INFRA-01/04/08/10/12. Cả ví dụ và bài học cũ cần xác minh lại.
