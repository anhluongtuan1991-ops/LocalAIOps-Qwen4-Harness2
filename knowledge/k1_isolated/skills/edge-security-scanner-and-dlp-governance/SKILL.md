---
name: edge-security-scanner-and-dlp-governance
description: Phương pháp kiểm toán lỗ hổng bảo mật chỉ đọc trên cổng biên, xây dựng bộ lọc chặn IP dò quét chuẩn IANA/RFC chống khóa nhầm IP nội bộ/NAT/Antivirus, và quy trình kiểm soát chống thất thoát dữ liệu nhạy cảm (DLP) trước khi xuất báo cáo hoặc commit Git.
---

# edge-security-scanner-and-dlp-governance — Kiểm Toán An Toàn Cổng Biên, Chống Chặn Nhầm IP & Kỷ Luật DLP

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi:
- Nhận yêu cầu rà soát lỗ hổng CVE mới (ví dụ lỗ hổng Nginx HTTP/2, OpenSSL, OpenSSH) trên máy chủ biên đối mặt Internet.
- Phân tích log phát hiện làn sóng bot dò quét lỗ hổng (`.env`, `.git/config`, `/wp-admin`, `/actuator`, RCE payloads) và cần lập danh sách IP đề xuất chặn (`deny` / WAF / firewall).
- Xử lý sự cố người dùng nội bộ hoặc máy chủ đối tác đột ngột bị cổng biên từ chối kết nối sau khi bật luật bảo vệ tự động.
- Chuẩn bị xuất báo cáo kỹ thuật, lưu hồ sơ kinh nghiệm hoặc commit tài liệu/script lên kho Git chia sẻ.

## 2. Phương pháp phân tích và điều tra
1. **Kiểm toán CVE 100% Chỉ Đọc (`Zero-Exploit / Zero-Mutation Audit`)**:
   - Xác minh phiên bản thực tế của binary đang chạy trong tiến trình/container (`nginx -V`, `openssl version -a`, phiên bản gói distro `dpkg -l` / `rpm -qa`) — không bao giờ chỉ nhìn tag Docker `:latest`!
   - Thống kê danh sách vhost/cổng thực sự phơi nhiễm tính năng liên quan (ví dụ bao nhiêu vhost đang bật `http2` ra mặt WAN), đối chiếu bản phát hành chính thức đã vá lỗi và lập phương án nâng cấp kèm ước tính downtime + kế hoạch rollback trung thực.
2. **Phân lớp Địa chỉ IP Chuẩn IANA/RFC kết hợp Phân tích Tỷ lệ Hành vi (`Behavioral Ratio`)**:
   - Không bao giờ lập danh sách chặn IP chỉ bằng một câu `grep "\.env" access.log | awk '{print $1}' | uniq -c` đơn giản! Phải đặt số hit nghi vấn trên mẫu số **tổng lưu lượng hợp lệ** của chính IP đó và phân lớp không gian địa chỉ chặt chẽ.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Chặn nhầm IP Nội bộ / Cổng NAT của Tổ chức do Phần mềm Bảo mật Đầu cuối (`Endpoint Antivirus False Positive`)**:
  - Các phần mềm bảo mật trên máy trạm/máy chủ nội bộ (như mô-đun Web Anti-Virus / Link Scanner của Kaspersky, EDR, hoặc trình quét lỗ hổng định kỳ nội bộ) đôi khi tự động gửi các truy vấn kiểm tra liên kết mang hình thái giống trình quét.
  - Nếu máy đó đi qua IP LAN hoặc đi vòng qua cổng WAN NAT của chính tổ chức và bộ lọc chỉ đếm `malicious_hits >= N` mà thiếu **Danh sách Miễn trừ Cứng (`Hard Allowlist`)**, cổng biên sẽ tự khóa toàn bộ người dùng ngồi sau IP NAT đó!
  - Dấu hiệu nhận diện trong log: IP bị chặn có hàng nghìn request nghiệp vụ `200 OK` xen lẫn một chùm ngắn request lạ (`malicious_ratio` rất thấp) và thuộc dải LAN / WAN NAT của đơn vị.
- **H2 — Bẫy phân loại `ipaddress.is_private` và IPv4-mapped IPv6 (`::ffff:...`)**:
  - Socket dual-stack thường ghi địa chỉ dạng `::ffff:127.0.0.1` hoặc `::ffff:198.51.100.10`; nếu không bóc lớp bọc `ipv4_mapped` trước khi so khớp CIDR IPv4 sẽ bỏ lọt luật bảo vệ.
  - Trong Python 3.11+, các dải RFC 5737 (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), CGNAT (`100.64.0.0/10`) và Benchmarking (`198.18.0.0/15`) đều có `is_global == False`. Chỉ những IP có `is_global == True` **và** nằm ngoài dải WAN/Đối tác của tổ chức, đồng thời vượt cả hai ngưỡng `total_requests >= min_requests` VÀ `malicious_ratio >= 0.60` mới được đưa vào danh sách **ứng viên trình Owner phê duyệt**; các IP nội bộ có dấu hiệu lạ phải tách sang bảng **Cảnh báo Kiểm tra Endpoint Nội bộ** (không bao giờ tự động `deny`).
- **H3 — Rò rỉ Thông tin Nhạy cảm qua Truy vấn Tìm kiếm, Header Chẩn đoán hoặc Git**:
  - Dữ liệu nhạy cảm dễ lọt ra ngoài qua: IP nội bộ thật (`RFC 1918` / IP máy chủ nội bộ của tổ chức), chuỗi kết nối DB, Bearer JWT, OAuth `code=`/`id_token=` trên dòng `Location:`, khóa Fernet/admin token hoặc thông tin định danh bệnh nhân/khách hàng (PHI/PII) nằm lẫn trong URL query hay thân lỗi JSON.

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm định danh sách ứng viên chặn IP qua `safe_scanner_blocklist_and_dlp.py`:
  - Xác nhận `0` IP thuộc nhóm `PROTECTED_*` hoặc `NON_ROUTABLE_*` lọt vào danh sách chặn.
- Quét DLP tự động trên toàn bộ tệp dự kiến xuất bản / `git diff --cached`:
  - Kiểm tra biểu thức chính quy đối với các dải IP nội bộ của tổ chức, chuỗi `password=`, `secret`, `Bearer `, `PRIVATE KEY`, OAuth `code=`/`access_token=`/`id_token=`, và kiểm tra thủ công ngữ cảnh từng tệp mới trước khi commit.

## 5. Điều kiện an toàn và giới hạn
- **Cấm gửi payload khai thác (exploit PoC)** lên hệ thống sản xuất để "thử xem có sập không".
- **Cấm tự động áp dụng danh sách chặn IP trên cổng biên** khi chưa trình bảng thống kê (`IP`, `Phân loại`, `Tổng request`, `Số hit độc hại`, `Tỷ lệ %`, `Mẫu URI`) và nhận phê duyệt tường minh từ Owner.
- Không đưa IP nội bộ, tên máy chủ nhạy cảm hoặc đoạn log thô chưa làm sạch vào câu truy vấn gửi lên công cụ tìm kiếm Web bên ngoài.

## 6. Tài liệu hoặc script liên quan
- Bộ lọc phân loại IP chuẩn IANA & trình quét khử nhạy cảm DLP: `knowledge/infrastructure/scripts/safe_scanner_blocklist_and_dlp.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-01`, `EXP-INFRA-03`, `EXP-INFRA-04`.
