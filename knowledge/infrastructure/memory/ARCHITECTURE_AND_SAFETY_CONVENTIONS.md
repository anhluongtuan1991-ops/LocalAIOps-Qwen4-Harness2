# Quy Ước Kiến Trúc Vận Hành Bền Vững & Nguyên Tắc An Toàn Hệ Thống

> **Mục đích**: Tổng hợp các nguyên tắc kiến trúc hạ tầng, quy hoạch lưu trữ, cô lập đa dự án và ranh giới an toàn đã được kiểm chứng qua thực tế vận hành. Tài liệu này hoàn toàn độc lập với địa chỉ IP cụ thể và không chứa dữ liệu nhạy cảm.

---

## 1. Quy Hoạch Tách Biệt 3 Tầng Lưu Trữ Trên Máy Chủ Ứng Dụng & CSDL

Đối với mọi máy chủ Linux vận hành đồng thời dịch vụ Backend, Worker xử lý tệp (như kết xuất PDF/báo cáo) và Cơ sở dữ liệu:
1. **Phân vùng Hệ điều hành (`Root OS /` — thường `20 GB – 40 GB`)**:
   - **Chỉ dành riêng cho OS và gói hệ thống**. Tuyệt đối không đặt thư mục mã nguồn chạy thật, thư mục bộ nhớ đệm tệp tạm (`temp_pdfs/`, `proxy_temp_path`, `client_body_temp_path`) hay để lại các tệp nén `.zip`/`.tar.gz`/`.bak` trên `/`.
   - Nếu đường dẫn quy ước nằm trong `/home/<service_user>/<app>`, bắt buộc dùng symbolic link hoặc bind-mount tường minh trỏ sang phân vùng Ứng dụng.
   - Giới hạn kích thước nhật ký hệ thống (`journald` `SystemMaxUse=1G`) và bật `logrotate` nén hằng ngày (kèm `su root syslog` nếu xoay tệp trong `/var/log` có quyền `0775`).
2. **Phân vùng Mã nguồn, Worker & Bộ đệm Tạm (`Application & Scratch Volume`)**:
   - Chứa toàn bộ runtime ứng dụng, worker xử lý nền, tệp tạm có cơ chế tự dọn định kỳ (TTL cleanup) và thư mục làm việc của pipeline giám sát.
3. **Phân vùng Cơ sở Dữ liệu & Lưu trữ Hồ sơ Lâu dài (`Database & Archival Storage Volume`)**:
   - Chứa cụm dữ liệu PostgreSQL/DB (`PGDATA`) và kho lưu trữ tệp nghiệp vụ lâu dài để biến động I/O hoặc tăng trưởng tệp tạm của ứng dụng không bao giờ làm treo WAL/commit của CSDL.

---

## 2. Quy Luật Cô Lập Trên Máy Chủ Đồng Cư Đa Hệ Thống (`Co-Tenant Host Laws`)

Khi một máy chủ vật lý/VM chạy nhiều hệ thống độc lập (ví dụ hệ thống mới chạy cạnh hệ thống quản trị cũ và cụm giám sát Prometheus/InfluxDB):
1. **Cô lập Mạng & Cổng Cơ sở Dữ liệu**:
   - Cơ sở dữ liệu riêng của từng cụm container chỉ nên lắng nghe trên mạng Docker custom bridge nội bộ của cụm đó (`5432/tcp` nội bộ, **không** publish `0.0.0.0:5432` ra host để tránh đụng cổng với hệ thống đồng cư và tránh công cụ bên ngoài kết nối nhầm).
   - Mọi container thuộc cùng một hệ thống (API, Worker, Nginx UI) phải gắn tường minh vào cùng mạng `--network <project-bridge>` và định tuyến bằng tên service DNS nội bộ.
2. **Xác minh Danh tính DB Kép (`Instance + Exact Database Name + Record Count`)**:
   - Trước khi chạy `pg_dump` hoặc migration (`database update`), luôn kiểm tra đồng thời: đúng tên container DB, đúng tên database chính xác từng ký tự (phân biệt rõ các DB gần giống tên như có/không có dấu gạch dưới `_` bằng cách kiểm tra số lượng bảng và số bản ghi cốt lõi), và chỉ tạo tệp migration mới trên máy phát triển (trên máy chủ vận hành chỉ áp dụng migration đã kiểm thử, không sinh migration mới hay chạy integration test tạo hàng loạt `test_db_*`).
3. **Cấm Lệnh Dọn Rác Diện Rộng**:
   - Tuyệt đối không chạy `docker system prune --volumes`, `docker volume prune`, hoặc khởi động lại `firewalld` / container ngoài danh sách thuộc phạm vi dự án.

---

## 3. Tiêu Chuẩn Chuyển Đổi Không Gián Đoạn & Bảo Vệ Cổng Biên

1. **Nâng cấp Cổng Biên Có Trạng Thái theo Mô hình Blue/Green**:
   - Không nâng cấp đè trực tiếp (`in-place`) lên container Reverse Proxy biên duy nhất đang gánh lưu lượng sản xuất.
   - Luôn sao lưu SQLite bằng `.backup` trực tuyến (không `cp` nóng khi đang bật WAL), dựng container Green song song trên cổng staging, vượt qua **5 lớp kiểm định tương đương** (danh mục tệp, băm `SHA-256` & không có tệp `0B`, đích symlink TLS trong mount namespace mới, đủ tệp `include` + trang HTML bảo trì tĩnh + `nginx -t`, và `curl --resolve` đủ bộ domain `FE + API + Files`), giữ nguyên container Blue ở trạng thái `stopped` để sẵn sàng rollback dưới `30 giây`.
2. **Chính sách Cache Chuẩn Cho Ứng Dụng SPA Đứng Sau Reverse Proxy**:
   - **Tệp khung HTML gốc (`index.html`, `/`)**: Luôn đặt `Cache-Control: no-store, no-cache, must-revalidate` để trình duyệt (đặc biệt Safari iOS và in-app WebView) nhận ngay bản đồ mã hash mới nhất sau mỗi đợt phát hành.
   - **Tài nguyên tĩnh có mã băm phiên bản (`main.<hash>.js`, `styles.<hash>.css`, fonts)**: Đặt thời gian lưu đệm hợp lý (ví dụ `7 ngày`) để tối ưu tốc độ tải trên mạng di động mà không gây kẹt bản cũ dài hạn; tránh ép xả cache từ xa bằng header `Clear-Site-Data: "cache"` trên diện rộng vì dễ gây treo vòng lặp tải lại trên kết nối di động chậm.
3. **Kiểm Soát Danh Sách Chặn IP Tự Động (`Anti-Self-Lockout`)**:
   - Mọi quy trình lọc IP quét lỗ hổng bắt buộc có lớp **Hard Allowlist** miễn trừ tuyệt đối cho Loopback, RFC 1918 LAN, CGNAT, Link-Local và toàn bộ dải IP WAN/NAT của tổ chức cùng đối tác liên thông (phòng ngừa hiện tượng phần mềm Antivirus/EDR trên máy nội bộ quét kiểm tra URL làm khóa nhầm cả văn phòng), và phải qua bước Owner phê duyệt trước khi áp dụng.

---

## 4. Chuẩn Mực Cứng Hóa Dịch Vụ & Hậu Kiểm Sau Triển Khai

1. **Cứng hóa Tiến trình Dịch vụ (`Service Hardening`)**:
   - Chạy dịch vụ ứng dụng dưới tài khoản hệ thống non-root chuyên biệt; đặt quyền `chmod 600` cho tệp chứa chuỗi kết nối/khóa bí mật (`application.properties`, `.env`).
   - Đặt mức ghi nhật ký vận hành ở `INFO` (tắt `DEBUG` và tắt tự động sửa schema ngầm kiểu `ddl-auto=update` trên môi trường thật để ngăn ghi lộ dữ liệu nhạy cảm ra log và ngăn biến đổi bảng ngoài ý muốn).
   - Không sử dụng các cờ khởi chạy hạ cấp bảo mật mật mã đã bị thu hồi của runtime (như `--security-revert=...`).
2. **Hậu kiểm 3 Bước (`Liveness -> Deep Readiness -> Authorization/IDOR`)**:
   - Không bao giờ coi `GET /health -> 200 OK` (liveness tĩnh trong RAM) là đủ để kết luận hệ thống khỏe mạnh. Bắt buộc kiểm chứng `/health/ready` (xác nhận DB và dịch vụ phụ thuộc thông suốt), kiểm tra log khởi động sạch lỗi và kiểm chứng phân quyền không rò rỉ dữ liệu chéo giữa các tài khoản kiểm thử tổng hợp.
