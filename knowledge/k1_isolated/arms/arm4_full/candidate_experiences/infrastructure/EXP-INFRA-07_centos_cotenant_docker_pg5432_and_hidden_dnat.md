<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-07 — Bẫy Đồng Cư Đa Dự Án Trên CentOS 7 + Docker: Kết Nối Nhầm Cổng PostgreSQL `5432`, Bẫy Hai Tên Database Gần Giống Và Cổng DNAT Ẩn Khỏi `ss -tulpn`

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `CentOS / RHEL Linux`, `Docker Custom Bridge & iptables DNAT`, `Co-located PostgreSQL Safety`

## Cue
Khi thao tác hoặc điều tra trên một máy chủ Linux lâu năm chạy đồng cư nhiều cụm Docker container của các dự án khác nhau, gặp hiện tượng: kết nối DB vào `127.0.0.1:5432` bị sai mật khẩu/sai bảng, hoặc kết nối vào đúng container DB nhưng thấy bảng gần như trống rỗng nghi "mất dữ liệu", hoặc container giao diện Nginx báo `502`/`504` khi gọi sang container API nội bộ.

## Context
Máy chủ CentOS 7 vận hành đồng thời cụm giám sát hạ tầng (Prometheus, InfluxDB), hệ thống quản trị thiết bị cũ (Headwind MDM) và hệ thống mới gồm 4 container (`app-postgres`, `app-api`, `app-gateway`, `app-viewlive`) trên mạng riêng `app-net`. Khi kiểm tra dữ liệu và dựng lại container màn hình trực tuyến `app-viewlive`, phát sinh nguy cơ trỏ nhầm DB và lỗi `502`/`504` từ `app-viewlive` về `app-api`.

## Hypotheses
1. **H1 (Mất dữ liệu Docker Volume PostgreSQL)**: Volume dữ liệu bị khởi tạo lại làm mất danh sách thiết bị và đơn vị.
2. **H2 (Cổng `0.0.0.0:5432` trên Host thuộc về container PostgreSQL của hệ thống đồng cư khác)**: Container `app-postgres` không hề publish cổng `5432` ra host, còn cổng `5432` trên host đang do `legacy-mdm-postgres` nắm giữ.
3. **H3 (Tồn tại hai cơ sở dữ liệu tên gần giống nhau trong cùng một container `app-postgres`)**: DB khởi tạo mặc định ban đầu có dấu gạch dưới (`app_manager` — chỉ có 1 bản ghi mẫu) nằm cạnh DB sản xuất thật viết liền không gạch dưới (`appmanager` — chứa toàn bộ 57+ thiết bị và 77+ đơn vị sống).
4. **H4 (Container `app-viewlive` thiếu gắn mạng `--network app-net` hoặc gán cứng IP container + ẩn cổng DNAT khi `userland-proxy=false`)**: Trên CentOS 7 tắt `userland-proxy`, `ss -tulpn` không hiển thị cổng container publish qua `iptables` DNAT; còn `app-viewlive` nằm ở mạng `bridge` mặc định hoặc trỏ IP cứng/IP host bị `firewalld` chặn.

## Lesson
- **Khi thấy DB "trống", tuyệt đối cấm chạy migration khởi tạo lại hay restore đè ngay!** Phải chạy kiểm toán danh tính 3 bước: (1) `docker ps` xem ai giữ cổng `5432` của host; (2) liệt kê toàn bộ `SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database` bên trong đúng container DB; (3) đối soát số lượng bảng và bản ghi cốt lõi trước mọi thao tác.
- Mọi lệnh `pg_dump` và `database update` bắt buộc đi qua `docker exec <project-pg-container> ... -d <exact_db_name>` hoặc trên mạng `--network <project-bridge>` với `Host=<project-pg-container>` (không bao giờ trỏ `127.0.0.1:5432` trên host đồng cư!).
- Trên máy chủ có Docker, luôn kiểm tra cổng bằng tổ hợp `ss -tulpn` **cộng với** `docker ps` và `iptables -t nat -S DOCKER`.
- Gắn tường minh mọi container trong cụm vào cùng mạng `--network <project-bridge>` và dùng DNS service (`proxy_pass http://app-api:8080/api/;`), không bao giờ gán cứng IP `172.x.x.x` của container và cấm tuyệt đối `docker volume prune` trên host đồng cư.

## Evidence
- Đối chiếu `docker ps` và `pg_database_size` xác nhận 100% dữ liệu sản xuất trong `appmanager` nguyên vẹn trên volume riêng (bác bỏ H1, xác nhận H2 và H3), đồng thời phát hiện `app-viewlive` cần gắn vào `app-net` qua tên DNS nội bộ. Sau khi chuẩn hóa kết nối và mạng bridge, cả `/health/live`, `/health/ready` và màn hình trực tuyến đều `200 OK` mà không chạm tới bất kỳ container đồng cư nào.

## Confidence
`HIGH` — Đã xác minh thực tế trên máy chủ CentOS 7 đa hệ thống và mã hóa thành luật kiểm toán tự động trong `linux_storage_and_port_auditor.py`.

## Limitations
- Trên CentOS 7 sử dụng `firewalld` song song với Docker, việc chạy `systemctl restart firewalld` có thể xóa chuỗi `DOCKER` động trong `iptables`; nếu buộc phải thay đổi tường lửa host, cần kiểm tra lại chuỗi `iptables -t nat -L DOCKER` ngay sau đó.
