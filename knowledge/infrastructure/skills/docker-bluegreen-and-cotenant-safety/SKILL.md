---
name: docker-bluegreen-and-cotenant-safety
description: Phương pháp vận hành Docker an toàn trên máy chủ đồng cư nhiều hệ thống và quy trình nâng cấp container biên không gián đoạn (Blue/Green Swap): phân giải mạng custom bridge, phát hiện cổng DNAT ẩn khi tắt userland-proxy, tránh bẫy trùng cổng/tên DB PostgreSQL, bảo vệ SQLite WAL và kiểm định tương đương 5 lớp.
---

# docker-bluegreen-and-cotenant-safety — Vận Hành Docker Đồng Cư & Cắt Chuyển Blue/Green 5 Lớp

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi làm việc trên máy chủ Linux chạy Docker trong các bối cảnh:
- Máy chủ chạy đồng cư nhiều dự án/hệ thống khác nhau (ví dụ hệ thống giám sát Prometheus/InfluxDB, hệ thống MDM cũ và cụm ứng dụng mới cùng chia sẻ một host CentOS/Ubuntu).
- Container giao diện Nginx báo `502`/`504` khi gọi container API nội bộ, hoặc công cụ quản trị DB kết nối vào `127.0.0.1:5432` gặp sai schema/trống dữ liệu.
- Cần nâng cấp phiên bản image hoặc vá lỗ hổng CVE cho container cổng biên có trạng thái (như Nginx Proxy Manager dùng SQLite + chứng chỉ TLS + tệp cấu hình tùy chỉnh) với thời gian gián đoạn tối thiểu và khả năng rollback tức thì.

## 2. Phương pháp phân tích và điều tra
1. **Luôn lập bản đồ 4 chiều (`Container <-> Network Bridge <-> Volume <-> Host Port/NAT`) trước khi chạm bất kỳ dịch vụ nào**:
   - Xác định rõ container nào thuộc phạm vi nhiệm vụ, container nào là hệ thống đồng cư bất khả xâm phạm.
2. **Không bao giờ tin riêng `ss -tulpn` trên máy chủ có chạy Docker**:
   - Khi Docker daemon bật `"userland-proxy": false` (rất phổ biến trên CentOS/RHEL để giảm tải CPU), cổng publish của container được chuyển tiếp trực tiếp trong nhân qua chuỗi `iptables -t nat -L DOCKER` mà không sinh tiến trình `docker-proxy` trong `ss -tulpn`!
3. **Xác minh danh tính cơ sở dữ liệu trước mọi thao tác sao lưu hoặc migration**:
   - Kiểm tra cổng host `5432` thực sự thuộc container nào (`docker ps`), và liệt kê toàn bộ `pg_database` kèm kích thước vật lý (`pg_database_size`) bên trong đúng container mục tiêu trước khi kết luận "mất dữ liệu".

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Bẫy Cổng Host Đồng Cư (`0.0.0.0:5432`) & Bẫy Hai Tên Database Tương Tự**:
  - Trên host đồng cư, cổng `0.0.0.0:5432->5432/tcp` thường đã bị hệ thống cũ chiếm giữ, trong khi PostgreSQL của hệ thống mới chỉ mở nội bộ `5432/tcp` trên mạng bridge riêng (`app-net`, không publish ra host). Kết nối vào `127.0.0.1:5432` trên host sẽ đâm thẳng vào DB của hệ thống khác!
  - Bên trong cùng một container PostgreSQL có thể tồn tại song song một DB rỗng sinh ra từ biến môi trường mặc định lúc khởi tạo (`app_manager` có dấu `_`) và DB sản xuất thật (`appmanager` không dấu `_`).
- **H2 — Lỗi Mạng `default bridge` vs `user-defined bridge` & Bẫy Gán Cứng IP Container**:
  - Mạng `bridge` mặc định (`docker0`) **không hỗ trợ** phân giải DNS tự động theo tên container. Container Nginx mới khởi chạy nếu quên gắn `--network <app-custom-net>` sẽ không nhìn thấy `http://<api-container>:8080`.
  - Gán cứng địa chỉ IP nội bộ tạm thời của container (`<ephemeral_container_ip>`) vào `proxy_pass` sẽ vỡ ngay ở lần `docker compose up -d` kế tiếp khi IP container cấp phát lại; hoặc vòng qua IP vật lý của host sẽ bị `firewalld` / thiếu hairpin NAT chặn. Luôn gắn cùng custom bridge và dùng tên DNS service (`http://<service-name>:<port>/`).
- **H3 — Tương tác `firewalld`, `SELinux` và `XFS ftype` trên CentOS/RHEL**:
  - Chạy `systemctl restart firewalld` trên host đang chạy Docker có thể xóa sạch các rule `DOCKER` động trong `iptables`, làm đứt mạng toàn bộ container cho tới khi restart Docker!
  - Nếu tiến trình Nginx trên host CentOS (`SELinux=enforcing`) gọi cổng container cục bộ bị `13: Permission denied`, kiểm tra `ausearch -m avc -ts recent` và boolean `httpd_can_network_connect` (tuyệt đối không tắt `setenforce 0`). Kiểm tra `xfs_info` có `ftype=1` cho `overlay2`.
- **H4 — Hỏng SQLite WAL & Thiếu Tài Sản Phụ Trợ khi Cắt Chuyển Container Blue/Green**:
  - Dùng `cp -r` sao chép nóng tệp `database.sqlite` khi container cũ đang mở `-wal` và `-shm` sẽ làm mất trang dữ liệu chưa checkpoint hoặc hỏng DB (`database disk image is malformed`); bắt buộc dùng `sqlite3 <src> ".backup '<dst>'"`.
  - Chỉ copy DB và vhost `.conf` mà quên `/data/html/*.html` (trang bảo trì tĩnh), `/data/nginx/custom/*.conf` hoặc làm đứt đích trỏ tương đối của symlink chứng chỉ `/etc/letsencrypt/live/<domain>/fullchain.pem` sẽ làm vỡ dịch vụ ngay sau khi chuyển cổng.

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm toán cấu trúc đồng cư & cổng thực tế (chỉ đọc):
  - `docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}"`
  - `docker network inspect <net_name>`
  - `ss -tulpn` kết hợp `iptables -t nat -S DOCKER` (khi có quyền đọc).
- **Quy trình Kiểm định Tương đương 5 Lớp (`5-Layer Parity`) trên Cổng Staging trước khi Cutover Blue/Green**:
  1. *Đủ danh mục tệp* (`missing_files == 0`).
  2. *Toàn vẹn nội dung* (khớp `SHA-256`, `0` tệp bị cắt cụt `0 bytes`).
  3. *Symlink chứng chỉ TLS* phân giải tới tệp thật bên trong không gian mount của container Green.
  4. *Toàn bộ tệp `include` và trang HTML tĩnh* tồn tại, vượt qua `docker exec <green> nginx -t`.
  5. *Kiểm thử HTTP thực tế* (`curl --resolve <domain>:<staging_port>:127.0.0.1`) cho trọn bộ cụm domain (`FE + API + Files`) trước khi xin phép Owner tráo cổng `80/443`, và giữ nguyên container Blue ở trạng thái `Exited` để rollback trong `<15–30 giây`.

## 5. Điều kiện an toàn và giới hạn
- **CẤM TUYỆT ĐỐI** chạy `docker system prune --volumes` hoặc `docker volume prune` trên bất kỳ máy chủ nào có dịch vụ sản xuất hoặc dịch vụ đồng cư.
- Không dừng, restart hoặc tháo mạng của bất kỳ container đồng cư nào nằm ngoài phạm vi dự án được giao.
- Trước mọi thao tác cập nhật schema/API có DB đi kèm, bắt buộc sao lưu `pg_dump` đúng tên database thật qua `docker exec <db_container>` và xác nhận tệp sao lưu `> 0 bytes` hợp lệ.

## 6. Tài liệu hoặc script liên quan
- Bộ kiểm toán 5 lớp Blue/Green & cổng đồng cư: `knowledge/infrastructure/scripts/docker_bluegreen_parity_checker.py`, `knowledge/infrastructure/scripts/linux_storage_and_port_auditor.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-03`, `EXP-INFRA-07`.
