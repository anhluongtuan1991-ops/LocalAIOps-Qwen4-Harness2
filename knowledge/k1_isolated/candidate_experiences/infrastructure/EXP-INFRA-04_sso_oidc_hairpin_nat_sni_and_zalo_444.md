<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-04 — Sự Cố Đăng Nhập SSO / OAuth2 & Liên Kết Zalo WebView: Split-Horizon DNS, Thiếu TLS SNI Upstream, Tràn Header Buffer Và Mã Đóng Ngầm `444`

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `OAuth2 / OIDC`, `Split-Horizon DNS & Hairpin NAT`, `Nginx Upstream TLS SNI`, `Proxy Header Buffers`, `Zalo WebView WAF`

## Cue
Khi ứng dụng Web hoặc Mini-App vẫn mở được giao diện trang đầu nhưng bị treo timeout, nổ `502 Bad Gateway` hoặc báo lỗi mất kết nối ngay ở bước chuyển hướng/trao đổi token đăng nhập với cổng SSO (`https://sso.example.org`), hoặc khi mở đường dẫn từ trong ứng dụng nhắn tin Zalo thì bị đứt kết nối trong khi trình duyệt máy tính vào bình thường.

## Context
Ứng dụng cổng hồ sơ người dùng (`app.example.org`) xác thực qua máy chủ định danh tập trung (`sso.example.org`, chạy OAuth2/OIDC `/connect/...` và `/Account/Login`), cả hai đều đứng sau hạ tầng Reverse Proxy vùng DMZ/LAN. Người dùng phản ánh không hoàn tất được đăng nhập, đặc biệt nghiêm trọng khi mở link trực tiếp từ tin nhắn Zalo.

## Hypotheses
1. **H1 (Dịch vụ SSO gốc bị sập)**: Toàn bộ máy chủ định danh ngừng phản hồi.
2. **H2 (Split-Horizon DNS / Cấm Hairpin NAT từ vùng DMZ)**: Container Reverse Proxy phân giải `sso.example.org` qua DNS ngoài nhận về IP WAN của Firewall biên; Firewall biên không cho phép gói tin từ vùng DMZ đi ra IP WAN của chính nó rồi vòng ngược lại DMZ (`SYN_SENT` timeout).
3. **H3 (Thiếu TLS SNI ở chiều Nginx $\rightarrow$ HTTPS Upstream)**: Nginx mặc định đặt `proxy_ssl_server_name off;`, khiến bước bắt tay TLS từ proxy sang `https://sso.example.org` không gửi tên miền trong `ClientHello` và bị vhost TLS phía đích từ chối (`SSL_do_handshake() failed` $\rightarrow$ `502`).
4. **H4 (Tràn bộ đệm phản hồi Header ở bước OIDC Callback)**: Bước trả `302` callback từ SSO đính kèm nhiều cookie phân mảnh + URL chứa mã ủy quyền vượt quá `proxy_buffer_size` mặc định (`4k`), gây lỗi `upstream sent too big header` (`502`).
5. **H5 (Rule bảo vệ Nginx đóng ngầm kết nối bằng mã `444` đối với tham số/mẫu request từ Zalo WebView)**: Zalo tự động gắn thêm các tham số truy vấn (`zarsrc`, `utm_source=zalo`...) hoặc User-Agent đặc thù làm khớp nhầm một luật chặn WAF trả `return 444;`.

## Lesson
- **Luôn đo từ bên trong namespace của chính container/máy chủ Proxy** (`docker exec <proxy> getent hosts ...` và `curl -w`): đứng từ laptop bên ngoài thấy `sso` `200 OK` hoàn toàn không chứng minh được container trong DMZ gọi được `sso` nếu bị vướng Hairpin NAT!
- Khi `proxy_pass` trỏ tới một địa chỉ `https://...` qua tên miền, luôn khai báo tường minh bộ đôi SNI và bộ đệm phản hồi đủ cho OIDC:
  - `proxy_ssl_server_name on;` (tắt `proxy_ssl_verify off` không bao giờ chữa được lỗi thiếu SNI!).
  - Phân biệt rõ hai chiều tràn header: HTTP `400` là tràn chiều vào (`large_client_header_buffers 4 32k;`), còn HTTP `502 upstream sent too big header` là tràn chiều phản hồi từ IdP (`proxy_buffer_size 16k; proxy_buffers 8 16k; proxy_busy_buffers_size 32k;`).
- Khi trình duyệt/WebView báo mất kết nối mơ hồ không có mã lỗi HTTP, phải lọc ngay mã **`444`** trong `access.log` của Nginx biên — đó là dấu hiệu chắc chắn của một rule `if (...) { return 444; }` đang đánh chặn nhầm tham số link Zalo!
- **Kỷ luật DLP bắt buộc**: Trước khi lưu hoặc hiển thị bất kỳ header chẩn đoán OAuth/OIDC nào, phải che sạch `Authorization`, `Cookie`, `Set-Cookie` **và** các tham số `code=`, `id_token=`, `access_token=`, `session_state=` nằm trong dòng `Location:`.

## Evidence
- Kiểm tra `access.log` và `error.log` trên proxy biên cùng phép thử probe tài khoản không tồn tại an toàn xác nhận máy chủ SSO gốc vẫn sống khỏe (bác bỏ H1), đồng thời bắt trúng các dòng mã nội bộ `444` chặn mẫu link mở từ Zalo và các ngưỡng buffer/SNI trên chuỗi proxy. Sau khi chuẩn hóa phân giải nội bộ, bật `proxy_ssl_server_name on`, nâng `proxy_buffer_size 16k` và điều chỉnh rule chấp nhận tham số Zalo WebView (`nginx -t` PASS), luồng đăng nhập SSO từ cả trình duyệt và Zalo thông suốt `100%`.

## Confidence
`HIGH` — Đã xác minh trên chuỗi Reverse Proxy thực tế và kiểm thử tự động bộ khử nhạy cảm header OAuth > 5 KB.

## Limitations
- Khi nới rule WAF cho các tham số ngoại lai của Zalo WebView (`zarsrc`, `utm_*`), chỉ cho phép bỏ qua ở tầng khớp đường dẫn điều hướng (`$uri`), tuyệt đối không tắt bộ lọc chống SQLi/XSS/Path Traversal trên giá trị tham số.
