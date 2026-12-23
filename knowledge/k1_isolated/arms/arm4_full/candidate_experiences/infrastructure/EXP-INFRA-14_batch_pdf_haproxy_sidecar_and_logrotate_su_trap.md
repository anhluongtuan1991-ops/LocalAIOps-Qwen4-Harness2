<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-14 — Nhân Bản HAProxy Sidecar Riêng Cho Luồng Tổng Hợp Batch PDF Không Chạm LB Chính, Tự Cô Lập Node IIS `HTTP 500` Và Bẫy `logrotate` `su root syslog`

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `HAProxy Sidecar Architecture`, `Windows IIS Upstream Healthcheck`, `Asymmetric Batch Timeouts`, `Ubuntu Logrotate Security`

## Cue
Khi một luồng xử lý nền tải nặng (như worker tổng hợp hàng loạt hồ sơ bệnh án PDF) đang đi chung qua các máy chủ Load Balancer phục vụ người dùng trực tuyến gây nguy cơ nghẽn hoặc lỗi `504 Gateway Timeout`, và Owner yêu cầu dựng thêm một proxy nội bộ riêng trên máy chủ phụ để tách luồng batch đó ra mà **tuyệt đối không được sửa hay restart** các Load Balancer chính lẫn các dịch vụ đang chạy sẵn trên máy chủ phụ.

## Context
Hệ thống tổng hợp PDF cần gọi 3 nhóm cổng dịch vụ (`5912` sinh file EMR đồng bộ, `5915` tải PDF tĩnh đã ký số qua nhiều phân mảnh `/shard01/` & header `Sessionsiteid`, `5921` kết xuất trang chi tiết) vốn đang nằm trên hai máy chủ cân bằng tải chính. Máy chủ phụ đích đang chạy sẵn hai dịch vụ nghiệp vụ khác (`snowstorm` `:8090` và `pacs-sync-worker` PM2), có phân vùng `/var/log` nhỏ (`~9,8 GB`) với quyền Ubuntu `root:syslog 0775`.

## Hypotheses
1. **H1 (Điều kiện tiên quyết sống còn — Proxy thật hay IIS chạy trực tiếp?)**: Trước khi dựng proxy trên máy phụ, phải kiểm tra chỉ đọc trên 2 máy LB chính xem 3 cổng đó đang forward tới cụm máy chủ Windows IIS phía sau hay dịch vụ chạy trực tiếp trên chính máy LB đó. Nếu trỏ vòng từ máy phụ về máy LB chính thì hoàn toàn không giảm tải mà chỉ tạo thêm điểm lỗi!
2. **H2 (Node hỏng ngầm trong pool IIS gốc)**: Khi lấy danh sách IP:port của các node IIS thật phía sau để kết nối thẳng từ máy phụ, có thể tồn tại node IIS đang mở cổng TCP (`L4 OK`) nhưng ứng dụng bên trong trả `HTTP 500` liên tục — nếu chỉ kiểm tra TCP sẽ hút phải request lỗi!
3. **H3 (Lỗi `logrotate` ngầm trên `/var/log` `9,8 GB` của Ubuntu)**: Tạo tệp `/etc/logrotate.d/haproxy` xoay `/var/log/haproxy.log` mà quên kiểm tra quyền `/var/log` (`root:syslog 0775`) sẽ khiến `logrotate` âm thầm từ chối xoay log mỗi đêm, làm tràn đầy ổ `/var/log` `9,8 GB` sau vài ngày chạy batch!

## Lesson
- **Luôn thực hiện bước Read-Only Precheck ánh xạ thẳng tới Backend gốc**: Đọc cấu hình trên LB chính để trích xuất chính xác danh sách các node Windows IIS thật, thuật toán chia tải (`leastconn`/`roundrobin`), luật định tuyến ACL theo đường dẫn (`/shard01/`) và header (`Sessionsiteid`), rồi kiểm tra kết nối TCP + HTTP từ máy phụ tới từng node IIS gốc trước khi cài đặt.
- **Tối ưu chuyên biệt cho tải Batch PDF trên HAProxy Sidecar**:
  - Đặt timeout bất đối xứng: `timeout server 300s` (5 phút) cho các cổng kết xuất PDF nặng (`5912`, `5921`) để tránh cắt `504` sớm, và `60s` cho cổng truyền tải file tĩnh (`5915`).
  - Dùng `option httpchk` mức L7 để tự động đánh `DOWN` và cô lập ngay node IIS đang trả `HTTP 500` (trong khi TCP vẫn mở).
  - Gắn ACL cứng ở từng `frontend` chỉ cho phép đúng các địa chỉ IP máy chủ worker được phép gọi (`http-request deny unless acl_allowed_pdf_workers`), nâng `LimitNOFILE=65536` qua systemd drop-in.
- **Kiểm chứng `logrotate -d` bắt buộc trên Ubuntu**: Đọc `stat -c "%U %G" /var/log` và khai báo tường minh `su root syslog` kèm `daily`, `maxsize 200M`, `compress` để bảo vệ tuyệt đối phân vùng `/var/log` nhỏ.

## Evidence
- Kiểm tra chỉ đọc xác nhận cả 3 cổng trên LB chính đều forward tới các cụm node Windows IIS tách biệt; khi dựng HAProxy `2.4` trên máy phụ trỏ thẳng tới các node IIS gốc, cơ chế L7 `httpchk` lập tức phát hiện và tự động cô lập `1` node IIS đang trả `HTTP 500` (`DOWN L7STS/500`), đối chiếu `curl -I` trên cả 3 cổng `5912/5915/5921` khớp chuẩn với LB chính, `logrotate -d` sạch lỗi nhờ `su root syslog`, và `0` tác động tới cả 2 máy LB chính lẫn `snowstorm` (`:8090`) và `pacs-sync-worker`.

## Confidence
`HIGH` — Đã triển khai và đối chiếu song song từng cổng HTTP, trạng thái healthcheck từng node IIS và chạy thử `logrotate` thực tế.

## Limitations
- Khi nhân bản cấu hình danh sách node IIS sang một máy chủ HAProxy sidecar độc lập, nếu sau này đội hạ tầng thêm/bớt IP node IIS trên máy LB chính thì cần cập nhật đồng bộ sang tệp `/etc/haproxy/haproxy.cfg` của máy sidecar (nên ghi rõ chú thích nguồn ánh xạ ngay đầu tệp cấu hình).
