---
name: tls-dns-oauth-network-chain
description: Phương pháp chẩn đoán chuỗi kết nối liên tầng DNS, Routing/NAT, TLS/SNI, đồng bộ thời gian NTP/Chrony và xác thực SSO/OAuth2/OIDC xuyên qua Reverse Proxy & WebView mà không làm rò rỉ token xác thực.
---

# tls-dns-oauth-network-chain — Điều Tra Mạng Liên Tầng, TLS/SNI, NTP & Chuỗi SSO/OAuth2

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi gặp một trong các triệu chứng:
- Ứng dụng Web / Mini-App không gọi được cổng xác thực SSO/IdP hoặc API nội bộ (`Connection timed out`, `SSL_do_handshake() failed`, `502 Bad Gateway`, `400 Bad Request`), đặc biệt khi kiểm tra từ máy tính ngoài mạng vẫn thấy dịch vụ đích sống.
- Mọi giao dịch liên dịch vụ bị cộng thêm một khoảng trễ cố định bất thường (`~5.000ms` hoặc `1.000ms / 3.000ms`).
- Lỗi xác thực JWT/OIDC (`token expired before issued`, `invalid nonce/state`) hoặc lệch mốc thời gian giữa log các máy chủ.

## 2. Phương pháp phân tích và điều tra
1. **Quy tắc bất biến — Đo từ đúng Network Namespace của bên gọi**:
   - Không bao giờ đứng từ máy trạm quản trị viên `curl` thấy `200 OK` rồi kết luận đường mạng của máy chủ Proxy không lỗi. Nếu Nginx chạy trong Docker container ở vùng DMZ, bắt buộc đo từ bên trong namespace của container đó (`docker exec <proxy_container> ...`).
2. **Tách 4 pha giao thức trong một lệnh đo duy nhất**:
   - Dùng `curl -w` tách riêng `time_namelookup` (DNS) $\rightarrow$ `time_connect` (TCP SYN/ACK) $\rightarrow$ `time_appconnect` (TLS Handshake) $\rightarrow$ `time_starttransfer` (TTFB ứng dụng). Lớp dưới chưa thông hoặc chiếm trọn độ trễ thì không đổ lỗi cho lớp ứng dụng phía trên.
3. **Kiểm tra từ thấp lên cao khi gỡ lỗi OAuth2/OIDC**:
   - Vì lỗi lớp thấp (`DNS/NAT`) che khuất lỗi lớp kế tiếp (`TLS SNI`), và lỗi `TLS SNI` che khuất lỗi tràn `Header Buffer` ở bước `302 Callback`, sau khi xử lý xong một tầng phải kiểm chứng trọn luồng tới bước trao đổi callback cuối cùng.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Dấu vân tay `+5.000ms` của Nameserver đầu tiên bị chết trong `/etc/resolv.conf`**:
  - Thư viện `glibc`/`musl` trên Linux truy vấn tuần tự từng dòng `nameserver` với `timeout:5` giây mặc định. Khi DNS dòng 1 mất phản hồi và không có cache DNS cục bộ, `time_namelookup` vọt lên đúng `5.001s – 5.015s` rồi mới sang DNS dòng 2 (trong khi `ttfb` ứng dụng chỉ mất `20ms`).
- **H2 — Split-Horizon DNS / Thiếu Hairpin NAT trong vùng DMZ**:
  - Container trong vùng DMZ phân giải tên miền `sso.example.org` qua DNS công cộng nhận về **IP WAN của chính Firewall biên**. Firewall biên chặn gói tin từ DMZ đi ra mặt WAN vòng ngược lại DMZ (Hairpin NAT), khiến kết nối treo ở `SYN_SENT` (`Connection timed out`), trong khi người dùng 4G ngoài Internet vẫn vào bình thường.
- **H3 — Thiếu TLS SNI chiều Upstream (`proxy_ssl_server_name`) hoặc Thời hạn Phiên TLS quá ngắn**:
  - Nginx **mặc định tắt** `proxy_ssl_server_name` (`off`)! Khi `proxy_pass https://sso.example.org;` đi tới máy chủ ghép nhiều chứng chỉ TLS trên 1 IP, `ClientHello` của Nginx không gửi trường `ServerName`, khiến upstream trả sai chứng chỉ hoặc từ chối bắt tay (`SSL_do_handshake() failed` $\rightarrow$ `502`), dù chạy `openssl s_client -servername sso.example.org` bằng tay lại thành công. (Lưu ý: tắt `proxy_ssl_verify off` không sửa được lỗi thiếu SNI!).
  - Ở chiều Client $\rightarrow$ Edge Proxy: `ssl_session_timeout 5m` quá ngắn hoặc thiếu `ssl_session_cache shared:SSL:50m` buộc thiết bị di động phải bắt tay TLS đầy đủ liên tục sau vài phút nghỉ.
- **H4 — Nhầm lẫn 2 chiều tràn bộ đệm Header của OAuth2/OIDC & Tham số ngoại lai của WebView**:
  - **HTTP `400` (`Request Header Or Cookie Too Large`)**: Tràn ở chiều *Trình duyệt $\rightarrow$ Nginx* do nhiều cookie/JWT lớn $\rightarrow$ chỉnh `large_client_header_buffers 4 32k;` ở `server {}`.
  - **HTTP `502` (`upstream sent too big header while reading response header from upstream`)**: Tràn ở chiều *IdP Upstream $\rightarrow$ Nginx* khi bước callback OIDC trả `302` kèm nhiều `Set-Cookie` phân mảnh vượt `4k` mặc định $\rightarrow$ chỉnh `proxy_buffer_size 16k; proxy_buffers 8 16k; proxy_busy_buffers_size 32k;`.
  - Ứng dụng nhắn tin (Zalo WebView) tự gắn thêm query (`zarsrc=...`, `utm_source=zalo`) vào URL mở link; các rule WAF/redirect viết khớp cứng toàn chuỗi `$request_uri` sẽ đánh chặn nhầm (`403`/`444`).
- **H5 — Lệch đồng hồ hệ thống (`NTP / Chrony Clock Drift`)**:
  - Máy chủ biên không chạy daemon `chronyd`/`systemd-timesyncd` hoặc bị tường lửa chặn cổng `UDP 123` ra Internet sẽ trôi thời gian nhiều phút/giờ, làm hỏng kiểm tra `exp`/`nbf`/`iat` của OAuth2 JWT và làm lệch hoàn toàn đối chiếu log liên máy chủ. Cần ưu tiên kiểm tra độ chính xác của máy chủ NTP nội bộ (như Active Directory Domain Controller nội bộ qua `UDP 123`) trước khi cấu hình nguồn đồng bộ.

## 4. Công cụ và phương pháp kiểm chứng
- Đo tách 4 pha (bật `set -o pipefail` nếu nối ống để không làm mất mã thoát `curl` `28`/`35`/`60`):
  - `curl -sS -o /dev/null -w "http=%{http_code} dns=%{time_namelookup}s tcp=%{time_connect}s tls=%{time_appconnect}s ttfb=%{time_starttransfer}s total=%{time_total}s\n" https://<target>/health/ready`
- Kiểm chứng chứng chỉ, TLSv1.3, SAN và SNI:
  - `openssl s_client -connect <host>:443 -servername <sni_domain> </dev/null 2>&1 | openssl x509 -noout -subject -issuer -dates -ext subjectAltName`
- Kiểm tra đồng bộ thời gian & lệch NTP chỉ đọc:
  - `timedatectl status`, `chronyc tracking`, `chronyc sources -v`.

## 5. Điều kiện an toàn và giới hạn
- **Khử nhạy cảm bắt buộc 100%**: Khi chụp header hoặc log OAuth2/OIDC để phân tích/báo cáo, phải che sạch không chỉ `Authorization`, `Cookie`, `Set-Cookie` mà **cả các tham số trên header `Location:` và URL** (`code=`, `id_token=`, `access_token=`, `refresh_token=`, `session_state=`, `signature=`).
- Khi cần thử nghiệm phản hồi của endpoint đăng nhập, chỉ gửi probe tài khoản giả định không tồn tại ở tần suất thấp (1–2 request), tuyệt đối không dùng tài khoản người dùng thật và không kích hoạt cơ chế khóa tài khoản hàng loạt.

## 6. Tài liệu hoặc script liên quan
- Bộ khử token OAuth/Header tự động: `knowledge/infrastructure/scripts/safe_scanner_blocklist_and_dlp.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-04`, `EXP-INFRA-08`, `EXP-INFRA-11`, `EXP-INFRA-15`.
