# Tài liệu chi tiết: nginx-reverse-proxy-diagnostics

Tài liệu chi tiết chuyển thể từ Skill production (snapshot 26/12/2026). Các ngưỡng, số liệu, hostname và workload minh họa là case cũ; không phải quy tắc chẩn đoán bắt buộc hay trạng thái hiện tại. SKILL.md là lớp hướng dẫn tóm tắt đã hiệu chỉnh; đối chiếu tài liệu hãng theo phiên bản. Không sao chép giải pháp hay lệnh có tác động ngoài quyền.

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
   - Đối chiếu connect/header/response time của từng attempt, với request_time tổng thể. Kiểm tra giá trị thiếu, retry, redirect và buffering trước khi suy luận; không ép chuỗi bất đẳng thức trên toàn bộ log.
   - Khi có chuỗi nhiều giá trị phân tách bởi dấu phẩy `", "` (`proxy_next_upstream` qua nhiều node cùng pool) hoặc dấu hai chấm `" : "` (chuyển hướng nội bộ `X-Accel-Redirect` / `error_page`), tách riêng từng lượt thử upstream để không trộn lẫn số lượng request của client với số lượt thử failover.
3. **Truy vết trọn vẹn thác nước tải trang (`Sub-request Waterfall`)**:
   - Một trang Web/SPA không chỉ là 1 request HTML gốc. Khi lỗi tải trang nhiều thành phần, kiểm tra các domain liên quan (`frontend`, API, files, WebSocket) theo request/trace ID nếu có, hoặc thời điểm/client; điều chỉnh cửa sổ theo workload thực tế, không mặc định 2–5 giây hay IP là định danh duy nhất.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Sai ngữ nghĩa `$request_uri` vs `$uri` và bẫy `if` trong `location`**:
  - `$request_uri` giữ nguyên chuỗi `?arg=val` chưa giải mã, còn `$uri` đã tách bỏ `?args` và chuẩn hóa đường dẫn. Biểu thức `^/viewer(/|$)` đặt trên `$request_uri` sẽ thất bại ngay khi URL có dấu `?` nối trực tiếp (`/viewer?id=...`).
  - Nhiều `if` trong location có thể gây bẫy ngữ nghĩa rewrite; xem directive, thứ tự và cấu hình hiệu lực. `geo` + `map` là lựa chọn khi phù hợp, không phải bắt buộc.
- **H2 — Vỡ tài nguyên con trên Mobile/WebView do `Referrer-Policy` & `error_page 503 =200`**:
  - Trình duyệt áp mặc định `strict-origin-when-cross-origin` hoặc WebWorker gọi XHR có thể cắt `Referer` chỉ còn origin (`https://app.example.org/`), làm gãy các rule mở quyền cho `.js`/`/api/*` chỉ dựa vào path của `$http_referer`.
  - Trả `error_page 503 =200 @maintenance` (HTML) cho cả request `.js` hoặc `/api/*` khiến SPA nhận mã `200` nhưng lỗi parse (`Unexpected token '<'`) và lưu vào cache nếu thiếu `Cache-Control: no-store`.
- **H3 — Đứt `upstream keepalive` do ghi đè kế thừa `proxy_set_header`**:
  - Keepalive phụ thuộc phiên bản, protocol, header và effective config; xem bất biến và default theo version trong `memory/universal_infra_invariants.md`.
  - **Bẫy kế thừa**: Một dòng proxy_set_header ở location có thể làm mất toàn bộ danh sách kế thừa từ server (default headers vẫn có thể được áp tùy version). Đối chiếu effective headers, không áp `Connection: upgrade` vô điều kiện lên HTTP thường. Map Upgrade theo route nếu phù hợp; đo connection reuse/handshake trước/sau.
- **H4 — Lỗi `HTTP 421 Misdirected Request` do gộp kết nối HTTP/2 (`Connection Coalescing`)**:
  - Khi nhiều sub-domain (`app.example.org`, `app-files.example.org`) dùng chung chứng chỉ Wildcard/SAN trên cùng IP, trình duyệt HTTP/2 tái sử dụng chung 1 phiên TLS. Nếu hai khối `server {}` có cấu hình SSL (`ssl_verify_client`, `ssl_session_tickets`, cipher/protocol) không đồng nhất hoặc thiếu vhost khớp `Host`, Nginx có thể trả `421` dù `curl` đơn lẻ từng domain báo `200 OK`; kiểm chứng server selection và lý do trong error log.
- **H5 — Đóng ngầm `HTTP 444` hoặc Cache Poisoning trên SPA HTML**:
  - Mã `444` đóng thẳng socket TCP không trả HTTP header, làm client tưởng lỗi mạng/sập backend; chỉ phát hiện được khi lọc mã `444` trong `access.log` của proxy biên.
  - Cache dài ngày trên `index.html` làm thiết bị iOS/WebView gọi mã hash chunk `.js` cũ đã xóa sau khi deploy; ngược lại, tuyệt đối thận trọng với header `Clear-Site-Data: "cache"` từ xa vì có thể gây vòng lặp treo trình duyệt di động trên mạng yếu (cân nhắc revalidation/no-store cho HTML và cache dài hơn cho assets có fingerprint khi thiết kế phát hành phù hợp; 7 ngày là giá trị lịch sử, không mặc định).

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm tra cấu hình hiệu lực & kiểm thử cú pháp chỉ đọc:
  - `nginx -T` (đọc toàn bộ `http` & `stream`), `nginx -t` (kiểm tra cú pháp trước mọi đề xuất reload).
- Kiểm thử cục bộ chính xác từng vhost và gộp kết nối HTTP/2 mà không phụ thuộc DNS ngoài:
  - `curl -sS --resolve <vhost>:443:127.0.0.1 -w "http=%{http_code} ver=%{http_version} tls=%{time_appconnect}s ttfb=%{time_starttransfer}s\n" -o /dev/null https://<vhost>/...`
  - Kiểm thử HTTP/2 coalescing: kết nối TLS vào `<domain_A>` nhưng gửi `-H "Host: <domain_B>"` qua `--http2` để kiểm tra lệch Host/SNI; muốn chứng minh coalescing phải tái hiện hoặc quan sát connection được client dùng lại.
- Kiểm tra trạng thái socket tới upstream:
  - `ss -tan | awk 'NR>1 {print $1, $5}' | sort | uniq -c | sort -nr | head -n 15` (đối chiếu trạng thái socket, lưu lượng và reuse; TIME_WAIT là trạng thái hợp lệ, số lượng riêng lẻ không kết luận cạn port).

## 5. Điều kiện an toàn và giới hạn
- Đọc `nginx -T`, `access.log`, `error.log` và probe GET/HEAD chỉ trong phạm vi quyền đã cấp, đích/route không side effect; bảo vệ secrets, dùng CA tin cậy khi kiểm tra TLS.
- **Bắt buộc xin Owner phê duyệt** trước khi sửa tệp `.conf`, thêm luật chặn IP/WAF hoặc chạy `nginx -s reload` / `systemctl reload nginx`.
- Luôn sao lưu tệp cấu hình kèm dấu thời gian trước khi sửa; kiểm tra `nginx -t` sạch lỗi và chuẩn bị lệnh khôi phục tức thì (`cp backup.conf target.conf && nginx -s reload`) nếu hậu kiểm thất bại.
- Không tin cậy `$http_x_forwarded_for` từ Internet nếu chưa khóa `set_real_ip_from <trusted_proxy_cidr>; real_ip_recursive on;`.

## 6. Tài liệu hoặc script liên quan
- Script phân tích thời gian upstream & phân vị chuẩn: `scripts/infra/haproxy_nginx_log_forensics.py`
- Script phân loại IP an toàn cho `geo`/`map`: `scripts/infra/safe_scanner_blocklist_and_dlp.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-01`, `EXP-INFRA-04`, `EXP-INFRA-08`, `EXP-INFRA-10`, `EXP-INFRA-12`.

Nguồn kiểm tra: https://nginx.org/en/docs/http/ngx_http_upstream_module.html ; https://blog.nginx.org/blog/keep-alive-to-upstreams-is-now-default-in-nginx-1-29-7

## Buffering/temporary file và 413
- Response JSON lớn: proxy_buffering on đọc upstream vào proxy_buffer_size/proxy_buffers; vượt buffer có thể ghi proxy_temp_path (nếu không bị giới hạn bởi proxy_max_temp_file_size; proxy_temp_file_write_size giới hạn lượng ghi từng lần, không phải giới hạn kích thước response). Xem effective config, X-Accel-Buffering, error log temporary file, tốc độ disk/latency, free/inode và client chậm. Buffering off giảm việc spool nhưng giữ upstream gắn với client chậm; không mặc định tắt.
- Upload: client_max_body_size kiểm soát request body, vượt giới hạn có thể 413 tại Nginx; upstream hoặc gateway khác cũng có thể 413, xem hop phát mã. client_body_buffer_size/client_body_temp_path và proxy_request_buffering mới liên quan dữ liệu upload tạm; khác proxy_buffering response. Xác minh scope server/location, mức concurrent upload và disk/IO trước khi đề xuất tăng limit. Không đặt 0 hay tăng GB tùy ý.
- Bẫy inheritance: chi tiết version/default Nginx đặt tại memory/universal_infra_invariants.md. Đo socket reuse/handshakes ở route bị lỗi; không kết luận mất keepalive chỉ vì 1 header.
Nguồn: https://nginx.org/en/docs/http/ngx_http_proxy_module.html ; https://nginx.org/en/docs/http/ngx_http_core_module.html

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
