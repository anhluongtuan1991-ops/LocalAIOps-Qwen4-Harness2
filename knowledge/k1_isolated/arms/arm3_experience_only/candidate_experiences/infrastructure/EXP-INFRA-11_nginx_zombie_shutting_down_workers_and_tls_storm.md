<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-11 — Độ Trễ Cổng Biên Trên Máy Chủ `2 vCPU` Do `8` Tiến Trình `nginx: worker process is shutting down` Ngốn `~43%` CPU Kết Hợp Thời Hạn Phiên TLS Ngắn

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Nginx Worker Lifecycle`, `Linux CPU Starvation`, `WebSocket / HTTP2 Graceful Shutdown`, `TLS Session Resumption`

## Cue
Khi thao tác qua cổng Reverse Proxy biên (đặc biệt trên VM có ít nhân CPU như `2 vCPU`) có cảm giác khựng/trễ rõ rệt ở bước thiết lập kết nối và tải trang đầu, kiểm tra `docker stats` hoặc `top` thấy container Nginx chiếm CPU cao bất thường dù lưu lượng RPS hiện hành không cao, và `ps aux` xuất hiện nhiều dòng `nginx: worker process is shutting down`.

## Context
Máy chủ Reverse Proxy biên chạy trên VM `2 vCPU` (`nproc = 2`). Sau nhiều đợt tinh chỉnh cấu hình và gọi `nginx -s reload` trong ngày, người dùng bên ngoài Internet vẫn cảm nhận độ trễ khi mở cổng thông tin. Kiểm tra bên trong thấy ngoài `2` worker đang hoạt động còn tồn tại `8` tiến trình cũ ở trạng thái `nginx: worker process is shutting down` chiếm tổng cộng `~43%` CPU hệ thống, đồng thời `ssl_session_timeout` đang ở mức ngắn mặc định (`5m`).

## Hypotheses
1. **H1 (Tại sao tiến trình `shutting down` không bao giờ tự thoát?)**: Hệ thống có các kết nối WebSocket mở liên tục (`SignalR` / `Socket.IO`) và kết nối `HTTP/2` dài hạn. Khi `nginx -s reload` mà không cấu hình `worker_shutdown_timeout`, Nginx chờ lịch sự cho tới khi mọi kết nối đang mở trên worker cũ tự đóng — với WebSocket có heartbeat liên tục, các worker cũ sống hàng nhiều giờ/ngày, tranh chấp trực tiếp `2` vCPU quý giá với `2` worker mới!
2. **H2 (Bão bắt tay TLS đầy đủ trên mạng di động do `ssl_session_timeout 5m`)**: Trên VM chỉ có `2 vCPU`, phép toán mật mã bất đối xứng của bắt tay TLS mới tốn CPU đáng kể và tốn thêm `1–2 RTT` mạng WAN; thời hạn phiên TLS chỉ `5 phút` khiến người dùng nghỉ đọc tài liệu vài phút rồi bấm tiếp lại phải bắt tay TLS lại từ đầu.

## Lesson
- Trên mọi Reverse Proxy có phục vụ WebSocket hoặc HTTP/2, **bắt buộc khai báo `worker_shutdown_timeout 15s;` (hoặc `30s`)** ở ngữ cảnh `main` của `nginx.conf`. Sau thời gian ân hạn này, Nginx sẽ chủ động đóng sạch các socket còn níu giữ trên worker cũ (client WebSocket/HTTP2 tự động reconnect mượt sang worker mới) và thu hồi trọn vẹn CPU/RAM!
- Với các tiến trình `worker process is shutting down` đã bị treo từ trước khi thêm directive, có thể kiểm chứng đúng PID trạng thái `shutting down` (tuyệt đối không chạm `master process` và các `worker process` hiện hành!) để giải phóng theo phê duyệt của Owner.
- Cấu hình `ssl_session_cache shared:SSL:50m;` kèm `ssl_session_timeout 4h;` (hoặc `1d`) để tăng tối đa tỷ lệ TLS Session Resumption (`0` phép tính khóa công khai nặng, giảm RTT trên mạng 4G) và đặt `worker_processes auto;` khớp đúng số `vCPU` thực của host.

## Evidence
- Ngay sau khi bổ sung `worker_shutdown_timeout`, thu hồi `8` worker `shutting down` bị treo và nâng thời hạn lưu phiên TLS (`ssl_session_cache` / `ssl_session_timeout`), mức chiếm dụng CPU nền trên VM `2 vCPU` giảm sâu (`~43%` CPU lãng phí được giải phóng), số tiến trình Nginx gọn sạch đúng `1 master + 2 active workers`, và chuỗi probe đo `time_appconnect` (TLS handshake) qua cổng biên giảm rõ rệt.

## Confidence
`HIGH` — Đã đo trực tiếp qua `ps -eo pid,pcpu,pmem,args`, `docker stats` và chuỗi probe `curl -w` `time_appconnect` trước và sau khi xử lý.

## Limitations
- Không đặt `worker_shutdown_timeout` quá ngắn (ví dụ `< 5s`) trên các proxy đang truyền tải tệp PDF/video lớn không hỗ trợ `Range` resume, vì sẽ cắt ngang lượt tải tệp đang dở của người dùng lúc thực hiện `nginx -s reload` (`15s–30s` là ngưỡng cân bằng tốt cho giao dịch Web/API thông thường; với cổng tải file lớn có thể đặt `60s`).
