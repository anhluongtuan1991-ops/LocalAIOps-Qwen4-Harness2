<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-03 — Cắt Chuyển Blue/Green Container Proxy Biên Vá Lỗ Hổng HTTP/2 Và Bài Học Sự Cố Phụ Chặn Nhầm IP Nội Bộ Do Phần Mềm Antivirus

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt — bao gồm cả thành công cắt chuyển lẫn sai sót tác dụng phụ thực tế đã khắc phục)*
- **Domain**: `Docker`, `Nginx Proxy Manager`, `Blue/Green Stateful Migration`, `WAF / Scanner Blocklist Safety`

## Cue
Khi cần nâng cấp khẩn cấp container Reverse Proxy biên có trạng thái (dùng SQLite + chứng chỉ TLS + cấu hình tùy chỉnh) để vá lỗ hổng bảo mật mà không gây gián đoạn, hoặc khi triển khai bộ lọc chặn IP dò quét lỗ hổng (`.env`, `.git`, exploit URI) trên cổng biên của một tổ chức có người dùng nội bộ đi qua NAT hoặc cài phần mềm Antivirus/EDR.

## Context
1. Cổng biên Internet duy nhất chạy Nginx Proxy Manager trên Docker cần nâng cấp lên bản image mới để vá lỗ hổng HTTP/2 với yêu cầu gần như không downtime và rollback tức thì, đồng thời phải bảo toàn hàng chục vhost (bao gồm cụm 3 domain `portal-dev`, `portal-dev-apis`, `portal-dev-files` và trang tĩnh `maintenance.html`).
2. Sau đó, trong đợt cao điểm sáng phát sinh nhiều luồng bot quét lỗ hổng làm căng kết nối biên; khi áp dụng danh sách chặn IP theo mẫu hành vi quét (đã trình duyệt), một địa chỉ IP máy nội bộ bất ngờ bị dính luật chặn và mất truy cập qua cổng biên.

## Hypotheses
1. **H1 (Rủi ro nâng cấp đè trực tiếp & hỏng SQLite WAL)**: Chạy `docker compose up -d` đè lên container cũ sẽ làm mất đường lùi; còn dùng `cp -r` sao chép nóng `database.sqlite` khi đang có tệp `-wal`/`-shm` sẽ làm mất dữ liệu chưa checkpoint hoặc hỏng DB, đồng thời dễ bỏ sót thư mục ngoài chuẩn (`/data/html/*.html`, `/data/nginx/custom/*.conf`).
2. **H2 (Lỗi đồng bộ cụm đa vhost `portal-dev*`)**: Một ứng dụng SPA tách 3 sub-domain (`FE`, `APIs`, `Files`) sẽ hỏng giao diện nếu dù chỉ 1 trong 3 vhost mang directive tùy chỉnh cũ bị lỗi nạp trên bản Nginx mới.
3. **H3 (Nguyên nhân IP nội bộ bị dính bộ lọc scanner)**: Máy nội bộ bị nhiễm mã độc quét mạng **HOẶC** phần mềm bảo mật đầu cuối (Kaspersky Web Anti-Virus / Link Scanner) trên máy đó tự động gửi các truy vấn kiểm tra đường dẫn mang chữ ký giống công cụ quét, kết hợp với việc thuật toán lập danh sách chặn chưa có lớp **Hard Allowlist** miễn trừ tuyệt đối cho dải IP LAN/WAN-NAT của tổ chức.

## Lesson
- **Cho nâng cấp container biên có trạng thái**: Luôn dựng container Green song song trên thư mục dữ liệu độc lập và cặp cổng staging riêng (`8080/8443`); sao lưu SQLite bằng lệnh trực tuyến `sqlite3 src.sqlite ".backup 'dst.sqlite'"`; kiểm định đủ **5 lớp tương đương** (`missing_files`, `SHA-256` & `0-byte`, đích symlink chứng chỉ TLS trong mount namespace mới, đủ tệp `include` & trang HTML tĩnh + `nginx -t`, và `curl --resolve` đủ cả bộ 3 domain `FE + API + Files`) trước khi tráo cổng `80/443`, giữ nguyên container Blue ở trạng thái `stopped` để rollback trong `<15 giây`.
- **Bài học xương máu từ sự cố phụ chặn nhầm IP**: Không bao giờ lọc IP quét lỗ hổng chỉ dựa trên ngưỡng đếm số request chạm URI nhạy cảm! Mọi công cụ sinh danh sách chặn bắt buộc phải:
  1. Bóc lớp `::ffff:` (IPv4-mapped IPv6) và áp **Hard Allowlist cứng** loại trừ `100%` dải Loopback, RFC 1918 LAN, CGNAT, Link-Local và toàn bộ IP WAN/NAT của tổ chức cùng đối tác.
  2. Nếu một IP thuộc nhóm nội bộ phát sinh request giống scanner, chỉ xuất ra bảng **Cảnh báo Kiểm tra Antivirus/Endpoint Nội bộ**, tuyệt đối không đưa vào bảng `deny`.
  3. Với IP Internet công cộng (`is_global == True`), phải xét đồng thời cả tổng lưu lượng tối thiểu lẫn tỷ lệ `malicious_hits / total_hits >= 0.60` và chờ Owner duyệt trước khi chặn.

## Evidence
- Quá trình cắt chuyển Blue/Green sang container mới hoàn tất trong vài giây tráo cổng, bảo toàn nguyên vẹn trang bảo trì HTML tĩnh, thư viện `custom/*.conf` và khôi phục đồng bộ cả 3 vhost `portal-dev*`.
- Trích xuất toàn bộ log của IP nội bộ bị chặn cho thấy hàng loạt truy cập nghiệp vụ hợp lệ xen lẫn chùm request kiểm tra liên kết do mô-đun Kaspersky (KAS) kích hoạt; ngay sau khi bổ sung miễn trừ cứng cho dải nội bộ và tắt tác nhân quét KAS trên máy đó, truy cập phục hồi `200 OK` ổn định 100%.

## Confidence
`HIGH` — Đúc kết trực tiếp từ cả quy trình cắt chuyển thành công lẫn sự cố chặn nhầm thực tế đã được điều tra và khắc phục triệt để.

## Limitations
- Nếu máy biên đứng sau một lớp CDN hoặc Firewall SNAT xóa mất IP gốc của client mà chưa cấu hình `real_ip_header` tin cậy, biến `$remote_addr` mà Nginx nhìn thấy sẽ là IP của chính thiết bị SNAT đó — chặn `$remote_addr` trong trường hợp này sẽ cắt đứt toàn bộ lưu lượng Internet! Luôn kiểm tra phân bố `$remote_addr` trước khi bật bất kỳ luật `deny` nào.
