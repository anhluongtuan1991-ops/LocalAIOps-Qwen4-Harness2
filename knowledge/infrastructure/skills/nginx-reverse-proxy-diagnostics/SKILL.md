---
name: nginx-reverse-proxy-diagnostics
description: Phương pháp điều tra và xử lý sự cố Nginx / Nginx Proxy Manager (L7 HTTP/HTTPS, HTTP/2, WebSocket, L4 stream): ngữ nghĩa $uri vs $request_uri, quy tắc khai báo geo/map, phân rã thời gian upstream (uct/uht/urt), bẫy kế thừa keepalive, mã đóng ngầm 444, lỗi HTTP/2 421 Misdirected Request và kiểm soát cache SPA/WebView.
---

# nginx-reverse-proxy-diagnostics — Điều Tra & Tối Ưu Nginx Reverse Proxy

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi điều tra hoặc kiểm toán cấu hình Nginx / OpenResty / Nginx Proxy Manager với các dấu hiệu:
- Lỗi `502 Bad Gateway`, `504 Gateway Timeout`, `499 Client Closed Request`, `421 Misdirected Request`, `400 Bad Request` hoặc mất kết nối không rõ mã HTTP (nghi vấn mã nội bộ `444`).
- Rule bảo trì, whitelist hoặc rewrite chạy đúng trên một số URL nhưng chặn nhầm URL có `?query`, tài nguyên tĩnh `.js/.css` hoặc trình duyệt di động / in-app WebView (Safari, Zalo).
- Nghi ngờ mất `upstream keepalive`, cổng TCP chuyển tiếp ngầm (`stream {}`), hoặc ứng dụng SPA treo ở màn hình trắng sau khi phát hành bản dựng mới.

## 2. Phương pháp phân tích và điều tra
Không phỏng đoán từ một tệp `.conf` rời rạc. Thực hiện theo chuỗi suy luận thực chứng:
1. **Dựng bản đồ cấu hình hiệu lực (`Effective Config Topology`)**:
   - Đọc cấu hình thực tế đang nạp (`nginx -T`) để xác định cả hai mặt phẳng: `http {}` (vhost L7, `map`, `geo`, `upstream`) và `stream {}` (chuyển tiếp TCP L4 như cổng SQL/MLLP không xuất hiện trong `sites-enabled`).
   - Xác định request rơi vào đúng `server_name` mong muốn hay rơi xuống `default_server` (đặc biệt khi vhost tùy chỉnh có lỗi cú pháp làm trình quản lý proxy không xuất bản lại tệp `.conf`).
2. **Định vị pha phát sinh lỗi qua bộ biến thời gian Upstream**:
   - Đối chiếu quan hệ tích lũy trong `ngx_http_upstream.c`: `0 <= $upstream_connect_time (uct) <= $upstream_header_time (uht) <= $upstream_response_time (urt) <= $request_time (rt)`.
   - Khi có chuỗi nhiều giá trị phân tách bởi dấu phẩy `", "` (`proxy_next_upstream` qua nhiều node cùng pool) hoặc dấu hai chấm `" : "` (chuyển hướng nội bộ `X-Accel-Redirect` / `error_page`), tách riêng từng lượt thử upstream để không trộn lẫn số lượng request của client với số lượt thử failover.
3. **Truy vết trọn vẹn thác nước tải trang (`Sub-request Waterfall`)**:
   - Một trang Web/SPA không chỉ là 1 request HTML gốc. Phải kiểm tra đồng thời cụm domain liên kết (`frontend`, `*-apis`, `*-files`, WebSocket hub) của cùng một client IP trong cửa sổ `2–5 giây`.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Sai ngữ nghĩa `$request_uri` vs `$uri` và bẫy `if` trong `location`**:
  - `$request_uri` giữ nguyên chuỗi `?arg=val` chưa giải mã, còn `$uri` đã tách bỏ `?args` và chuẩn hóa đường dẫn. Biểu thức `^/viewer(/|$)` đặt trên `$request_uri` sẽ thất bại ngay khi URL có dấu `?` nối trực tiếp (`/viewer?id=...`).
  - Nhiều khối `if` liên tiếp trong `location {}` gây hành vi bất định ở pha rewrite; cần chuyển logic phân nhánh lên `geo` + `map` ở cấp `http {}`.
- **H2 — Vỡ tài nguyên con trên Mobile/WebView do `Referrer-Policy` & `error_page 503 =200`**:
  - Trình duyệt áp mặc định `strict-origin-when-cross-origin` hoặc WebWorker gọi XHR có thể cắt `Referer` chỉ còn origin (`https://app.example.org/`), làm gãy các rule mở quyền cho `.js`/`/api/*` chỉ dựa vào path của `$http_referer`.
  - Trả `error_page 503 =200 @maintenance` (HTML) cho cả request `.js` hoặc `/api/*` khiến SPA nhận mã `200` nhưng lỗi parse (`Unexpected token '<'`) và lưu vào cache nếu thiếu `Cache-Control: no-store`.
- **H3 — Đứt `upstream keepalive` do ghi đè kế thừa `proxy_set_header`**:
  - Nginx chỉ giữ kết nối bền vững tới upstream khi có đủ 4 tầng: `worker_rlimit_nofile` (`main`), `worker_connections` (`events`), `keepalive <N>` (`upstream`), và `proxy_http_version 1.1; proxy_set_header Connection "";` (`location`).
  - **Bẫy kế thừa**: Chỉ cần khai báo **một** dòng `proxy_set_header` bất kỳ trong `location {}`, toàn bộ `proxy_set_header` ở cấp `server {}` bị xóa sạch; hoặc viết `proxy_set_header Connection "upgrade";` vô điều kiện cho mọi route HTTP thường sẽ biến toàn bộ kết nối upstream thành đóng mới sau mỗi request! Dùng `map $http_upgrade $connection_upgrade` (`'' -> ''`, `default -> upgrade`).
- **H4 — Lỗi `HTTP 421 Misdirected Request` do gộp kết nối HTTP/2 (`Connection Coalescing`)**:
  - Khi nhiều sub-domain (`app.example.org`, `app-files.example.org`) dùng chung chứng chỉ Wildcard/SAN trên cùng IP, trình duyệt HTTP/2 tái sử dụng chung 1 phiên TLS. Nếu hai khối `server {}` có cấu hình SSL (`ssl_verify_client`, `ssl_session_tickets`, cipher/protocol) không đồng nhất hoặc thiếu vhost khớp `Host`, Nginx trả `421` dù `curl` đơn lẻ từng domain vẫn báo `200 OK`!
- **H5 — Đóng ngầm `HTTP 444` hoặc Cache Poisoning trên SPA HTML**:
  - Mã `444` đóng thẳng socket TCP không trả HTTP header, làm client tưởng lỗi mạng/sập backend; chỉ phát hiện được khi lọc mã `444` trong `access.log` của proxy biên.
  - Cache dài ngày trên `index.html` làm thiết bị iOS/WebView gọi mã hash chunk `.js` cũ đã xóa sau khi deploy; ngược lại, tuyệt đối thận trọng với header `Clear-Site-Data: "cache"` từ xa vì có thể gây vòng lặp treo trình duyệt di động trên mạng yếu (chuẩn bền vững: `Cache-Control: no-store` cho HTML gốc + TTL hợp lý `7 ngày` cho tệp `.js/.css` có mã hash phiên bản).

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm tra cấu hình hiệu lực & kiểm thử cú pháp chỉ đọc:
  - `nginx -T 2>/dev/null` (đọc toàn bộ `http` & `stream`), `nginx -t` (kiểm tra cú pháp trước mọi đề xuất reload).
- Kiểm thử cục bộ chính xác từng vhost và gộp kết nối HTTP/2 mà không phụ thuộc DNS ngoài:
  - `curl -ksS --resolve <vhost>:443:127.0.0.1 -w "http=%{http_code} ver=%{http_version} tls=%{time_appconnect}s ttfb=%{time_starttransfer}s\n" -o /dev/null https://<vhost>/...`
  - Kiểm thử HTTP/2 coalescing: kết nối TLS vào `<domain_A>` nhưng gửi `-H "Host: <domain_B>"` qua `--http2` để tái hiện chính xác lỗi `421`.
- Kiểm tra trạng thái socket tới upstream:
  - `ss -tan | awk 'NR>1 {print $1, $5}' | sort | uniq -c | sort -nr | head -n 15` (xác nhận tỷ lệ `ESTAB` tái sử dụng cao thay vì hàng vạn `TIME-WAIT`).

## 5. Điều kiện an toàn và giới hạn
- Mọi thao tác đọc `nginx -T`, `access.log`, `error.log` và probe `curl` GET/HEAD an toàn được tự chủ thực hiện chỉ đọc.
- **Bắt buộc xin Owner phê duyệt** trước khi sửa tệp `.conf`, thêm luật chặn IP/WAF hoặc chạy `nginx -s reload` / `systemctl reload nginx`.
- Luôn sao lưu tệp cấu hình kèm dấu thời gian trước khi sửa; kiểm tra `nginx -t` sạch lỗi và chuẩn bị lệnh khôi phục tức thì (`cp backup.conf target.conf && nginx -s reload`) nếu hậu kiểm thất bại.
- Không tin cậy `$http_x_forwarded_for` từ Internet nếu chưa khóa `set_real_ip_from <trusted_proxy_cidr>; real_ip_recursive on;`.

## 6. Tài liệu hoặc script liên quan
- Script phân tích thời gian upstream & phân vị chuẩn: `knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py`
- Script phân loại IP an toàn cho `geo`/`map`: `knowledge/infrastructure/scripts/safe_scanner_blocklist_and_dlp.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-01`, `EXP-INFRA-04`, `EXP-INFRA-08`, `EXP-INFRA-10`, `EXP-INFRA-12`.
