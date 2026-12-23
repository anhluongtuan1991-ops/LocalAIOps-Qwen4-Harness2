<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-10 — Trình Duyệt Báo Lỗi `HTTP 421 Misdirected Request` Trên Tên Miền Tải File Dù `curl` Trực Tiếp Vẫn `200 OK`: Bẫy Gộp Kết Nối HTTP/2 Với Chứng Chỉ Wildcard

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Nginx HTTP/2`, `TLS Wildcard / SAN Certificate`, `RFC 9113 Connection Coalescing`, `HTTP 421 Misdirected Request`

## Cue
Khi ứng dụng Web có nhiều tên miền con cùng dùng chung một chứng chỉ TLS Wildcard/SAN trên cùng địa chỉ IP (ví dụ `emr.example.org`, `emr-apis.example.org`, `emr-files.example.org`), người dùng mở ứng dụng trên trình duyệt Chrome/Edge/Safari bị lỗi `421 Misdirected Request` khi tải tệp từ `emr-files`, nhưng quản trị viên chạy `curl -I https://emr-files.example.org/...` trên terminal lại luôn nhận được `200 OK`!

## Context
Trên máy chủ Reverse Proxy biên chạy Nginx bật `HTTP/2`, nhật ký truy cập của vhost `emr-files` xuất hiện hàng loạt mã lỗi `421` khiến chức năng xem tệp đính kèm trên giao diện bệnh án bị gãy, trong khi kiểm tra kết nối từ proxy xuống backend file hoàn toàn thông suốt và `curl` trực tiếp vào `emr-files` trả `200 OK`.

## Hypotheses
1. **H1 (Lỗi từ máy chủ ứng dụng IIS/Backend phía sau trả mã `421`)**: Nếu do upstream trả về thì `$upstream_status` trong log Nginx phải là `421`.
2. **H2 (Cơ chế Gộp Kết Nối HTTP/2 — Connection Coalescing của trình duyệt)**: Theo RFC 9113, khi trình duyệt đã mở sẵn kết nối TLS + HTTP/2 tới `emr.example.org` (sử dụng chứng chỉ `*.example.org`) và thấy `emr-files.example.org` phân giải ra cùng một IP thuộc phạm vi SAN của chứng chỉ đó, trình duyệt **không mở kết nối TLS mới với SNI `emr-files`**, mà gửi thẳng stream HTTP/2 có `:authority: emr-files.example.org` bên trong ống TLS đã mở của `emr`! Nếu cấu hình SSL/vhost giữa hai khối `server {}` trên Nginx không tương thích hoặc Nginx từ chối định tuyến chéo SNI sang vhost đó, chính Nginx tự sinh mã `421` (`$upstream_status = -`).

## Lesson
- **Tại sao `curl` thông thường bỏ lọt `100%` lỗi `421`?**: Một lệnh `curl https://emr-files.example.org/...` luôn mở kết nối TLS mới với đúng `SNI = emr-files.example.org`, nên không bao giờ đi vào đường gộp kết nối như trình duyệt thực tế!
- **Lệnh kiểm chứng tái hiện `100%` hành vi trình duyệt ngay trên terminal**:
  ```bash
  curl -ksS --http2 -H "Host: emr-files.example.org" \
    --resolve emr.example.org:443:127.0.0.1 \
    -o /dev/null -w "Coalesced HTTP=%{http_code}\n" \
    https://emr.example.org/Ui/Login
  ```
  (Bắt tay TLS/SNI vào `emr.example.org` nhưng gửi HTTP/2 authority `Host: emr-files.example.org`).
- **Phương án khắc phục `0s` Downtime**: Đồng bộ hóa hoàn toàn cấu hình TLS cấp phiên (`ssl_certificate`, `ssl_protocols`, `ssl_ciphers`, `ssl_prefer_server_ciphers`, `ssl_session_cache`, `ssl_session_tickets`, không lệch `ssl_verify_client`) trên toàn bộ cụm vhost cùng họ (`emr`, `emr-apis`, `emr-files`) trên cổng `:443`.

## Evidence
- Trước khi sửa: lệnh `curl` trực tiếp vào `emr-files` trả `200`, nhưng lệnh `curl --http2` gộp qua phiên TLS của `emr` lập tức tái hiện chính xác `HTTP=421`! Sau khi đồng bộ tham số SSL và cấu hình cụm vhost `emr*` + `nginx -s reload` (`0s` downtime), cả hai lệnh `curl` trực tiếp lẫn `curl` gộp HTTP/2 đều trả `HTTP=200/302` sạch sẽ, chấm dứt hoàn toàn mã `421` trong `access.log`.

## Confidence
`HIGH` — Đã tái hiện xác định bằng `curl --http2` chéo SNI/`Host` và xác minh hết lỗi `421` ngay lập tức trên log thực tế.

## Limitations
- Nếu một sub-domain trong cụm **bắt buộc** phải bật xác thực chứng chỉ client (`ssl_verify_client on;` — mTLS) trong khi các sub-domain còn lại không bật mTLS, Nginx **phải** trả `421` theo đúng chuẩn bảo mật RFC 9113 để buộc trình duyệt mở kết nối TLS riêng. Trong trường hợp đó, hầu hết trình duyệt hiện đại sẽ tự động thử lại trên kết nối TLS mới (trừ một số WebView/HTTP client cũ không cài cơ chế retry khi gặp `421` — với loại đó nên dùng chứng chỉ TLS riêng biệt không dùng chung Wildcard).
