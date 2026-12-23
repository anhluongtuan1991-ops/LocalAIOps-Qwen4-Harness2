<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-09 — Tự Phục Hồi Sau Lỗi `PipeTimeout` Khi Quét Log Lớn Và Phát Hiện Bẫy `timeout check 2s` Mặc Định Trên HAProxy File Gateway

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt — bao gồm lỗi thực thi công cụ thực tế `PipeTimeout` và phương pháp tự điều chỉnh)*
- **Domain**: `HAProxy Healthcheck Tuning`, `SSH Tool Timeout Recovery`, `Nginx/HAProxy File Gateway`

## Cue
Khi kiểm tra sức khỏe một cổng tải tệp lưu lượng lớn (`*-files` phục vụ hàng trăm nghìn lượt tải PDF/ảnh mỗi ngày), tại thời điểm kiểm tra mọi node đều xanh `UP` và `0` lỗi `5xx`, hoặc khi lệnh từ xa quét lịch sử sự kiện `DOWN/UP` trên `/var/log/haproxy.log*` bị treo quá thời gian chờ (`TimeoutError` / `PipeTimeout`).

## Context
Owner yêu cầu kiểm tra xem máy chủ cân bằng tải nội bộ có lỗi gì liên quan đến dịch vụ `portal-files` hay không. Ở bước điều tra đầu tiên, lệnh chạy `grep ... /var/log/haproxy.log*` qua SSH bị ngắt `PipeTimeout` sau `34 giây` do quét trúng các tệp log xoay vòng nhiều ngày có dung lượng hàng nhiều GB.

## Hypotheses
1. **H1 (Sai lầm phương pháp thu thập bằng chứng ban đầu)**: Quét wildcard `*.log*` (bao gồm cả tệp lớn và tệp nén cũ) qua phiên SSH trực tiếp vừa gây timeout đường ống lệnh, vừa tiêu tốn Disk I/O trên máy chủ đang chịu tải.
2. **H2 (Hệ thống thực sự có sự cố chập chờn ẩn vào khung giờ tải I/O cao dù hiện tại đang `UP` 100%)**: Nếu chỉ nhìn trạng thái hiện tại `200 OK` rồi báo cáo "không có lỗi" sẽ bỏ lọt các đợt rớt node ngắn hạn lúc nửa đêm/cao điểm.
3. **H3 (Khiếm khuyết cấu hình `timeout check` mặc định trên HAProxy & ghi đè header trên Nginx)**: Khối backend file của HAProxy cấu hình kiểm tra HTTP tới trang `/Ui/Login` nhưng không khai báo `timeout check`, bị áp ngưỡng mặc định rất gắt (`2000ms`).

## Lesson
- **Tự phục hồi thông minh sau lỗi `PipeTimeout`**: Khi một lệnh đọc log gặp timeout, **không chạy lặp lại cùng lệnh đó với timeout dài hơn**! Phải đổi chiến thuật ngay:
  1. Đọc trạng thái tích lũy toàn cụm từ endpoint nhẹ `http://127.0.0.1:<stats_port>/haproxy?stats;csv` (`< 1 giây`, cho biết ngay tổng số lần chuyển trạng thái `chkdown`, `downtime`, `econ`, `eresp` từ lúc khởi động!).
  2. Giới hạn đọc log chỉ trên tệp `/var/log/haproxy.log` hiện hành (hoặc `tail -n 200000`) thay vì wildcard `*`.
- **Không dừng lại ở "hiện tại 0 lỗi"**: Luôn kiểm toán chéo cả tệp cấu hình `nginx.conf` và `haproxy.cfg` ngay cả khi dịch vụ đang xanh. Trên các backend lưu trữ tệp lớn (có những thời điểm bận Disk I/O đọc PDF nặng làm endpoint `/Ui/Login` phản hồi `2.1s – 4.0s`), việc thiếu `timeout check 10s` (để mặc định `2s`) sẽ làm HAProxy đánh rớt nhầm node (`shard`) trong `20–30 giây` và sinh chùm lỗi `503 SCNN (<NOSRV>)`!
- Đồng thời kiểm tra cặp lỗi kinh điển trên khối `location` Nginx đứng trước File Gateway: thiếu `proxy_set_header Host $host;` và gán cứng `proxy_set_header Connection "upgrade";` làm chết `keepalive`.

## Evidence
- Sau khi gặp `PipeTimeout` ở `34s`, kịch bản tối ưu hóa lấy CSV stats + lọc log ngày hiện tại hoàn tất trong vài giây: xác nhận hơn `108.000` requests trong sáng hiện tại sạch `0` lỗi `5xx` (`11–24ms`), nhưng chỉ ra chính xác đợt `94` lỗi `503 SCNN` hôm trước và sự kiện rớt `shard` `29 giây` lúc rạng sáng do thiếu `timeout check 10s`, cùng 2 lỗi header `Host`/`Connection` trong `nginx.conf`.

## Confidence
`HIGH` — Trực tiếp trải nghiệm lỗi timeout công cụ, tự sửa phương pháp trong cùng nhiệm vụ và kiểm chứng 3 lỗi cấu hình gốc từ tệp cấu hình thực tế.

## Limitations
- Bộ đếm `chkdown` trên trang CSV stats của HAProxy sẽ reset về `0` mỗi khi tiến trình HAProxy thực hiện `reload` hoặc `restart`; do đó cần kết hợp xem cột `uptime` của HAProxy trong `show info` để biết bộ đếm đó đại diện cho khoảng thời gian dài bao lâu.
