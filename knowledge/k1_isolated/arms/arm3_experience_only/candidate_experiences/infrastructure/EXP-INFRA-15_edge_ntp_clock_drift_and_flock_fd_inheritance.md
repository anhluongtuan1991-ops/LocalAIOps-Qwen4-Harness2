<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-15 — Lệch Thời Gian Hệ Thống Trên Máy Chủ Biên Không Có Internet NTP Và Kẹt Khóa `flock(2)` Ngầm Do Tiến Trình Con Kế Thừa File Descriptor

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Linux Time Synchronization (Chrony / NTP)`, `Internal AD NTP Validation`, `Linux Kernel flock(2) OFD Lifecycle`, `ETL Pipeline Safety`

## Cue
1. Khi phát hiện đồng hồ trên máy chủ Reverse Proxy biên bị trôi lệch nhiều phút so với giờ thực tế (gây lệch timestamp log và nguy cơ lỗi token OAuth/TLS), nhưng máy chủ nằm trong vùng mạng bị tường lửa chặn cổng `UDP 123` ra các máy chủ NTP ngoài Internet hoặc chưa cài `chrony`.
2. Khi một đường ống thu thập/xử lý log tự động hằng ngày (`cron`) bỗng nhiên ngừng chạy báo "đang bận khóa `flock`" suốt nhiều ngày dù tiến trình `cron` chính của ngày hôm trước đã kết thúc từ lâu.

## Context
- Máy chủ CentOS 7 ở vùng biên bị lệch giờ hệ thống và sai múi giờ hiển thị, không có sẵn gói `chrony` trên máy và kho yum cũ đã ngừng hoạt động.
- Đường ống tự động xử lý nhật ký hằng ngày sử dụng khóa tệp để chống chạy chồng job và xuất tệp tổng hợp JSON/báo cáo lớn.

## Hypotheses
1. **H1 (Nguồn NTP tin cậy trong mạng hạn chế Internet)**: Không nên chỉnh giờ thủ công bằng `date -s` (vì đồng hồ phần cứng sẽ tiếp tục trôi lại sau vài ngày và nhảy bậc thời gian đột ngột làm rối loạn bộ định thời ứng dụng). Trong mạng doanh nghiệp, máy chủ Active Directory Domain Controller (AD DC) nội bộ thường mở sẵn `UDP 123` — nhưng **bắt buộc phải đo kiểm chứng độ lệch của chính máy AD DC đó so với giờ chuẩn quốc tế trước khi trỏ vào**!
2. **H2 (Tại sao khóa `flock` vẫn bị giữ chặt sau khi shell cha đã chết?)**: Trong nhân Linux, `flock(2)` khóa trên **Open File Description (OFD)** chứ không khóa theo PID cha. Khi script Bash mở `exec 9>/run/lock/job.lock` rồi khởi chạy lệnh con mà không đóng FD `9` (`9>&-`), bất kỳ tiến trình con/cháu nào còn chạy nền đều kế thừa FD `9` và giữ cứng khóa đó! Ngược lại, nếu ai đó thêm `rm -f "$LOCK_FILE"` để "dọn khóa", lần chạy sau tạo inode mới và phá hỏng hoàn toàn khóa loại trừ.

## Lesson
- **Quy trình chuẩn khắc phục lệch giờ cho máy chủ vùng biên hạn chế mạng**:
  1. Viết probe UDP 48-byte NTP chỉ đọc kiểm tra độ lệch của máy chủ NTP/AD DC nội bộ so với nguồn chuẩn (`|offset| <= 2s`) và kiểm tra đường đi `UDP 123` từ máy biên tới AD DC đó.
  2. Nếu cài đặt gói `chrony` ngoại tuyến qua tệp `.rpm`/`.deb`, bắt buộc kiểm chứng chữ ký số GPG của bản phân phối (`rpm -K`) trước khi cài.
  3. Đồng bộ chuẩn cả dịch vụ `chronyd` (`makestep` an toàn + `chronyc tracking`) lẫn múi giờ hệ thống (`timedatectl set-timezone Asia/Ho_Chi_Minh`) để dấu thời gian trong log khớp tuyệt đối trên mọi máy chủ.
- **Quy trình chuẩn khóa tiến trình `flock` và ghi tệp nguyên tử cho Pipeline tự động**:
  1. Đóng tường minh FD khóa khi gọi tiến trình con (`timeout --preserve-status -k 30s "$MAX_SEC" "$@" 9>&-` trong Bash; `os.set_inheritable(fd, False)` trong Python), trả mã thoát riêng `exit 75` (`EX_TEMPFAIL`) khi bận khóa để hệ thống giám sát phân biệt được với `exit 0`, và **cấm tuyệt đối** `rm -f "$LOCK_FILE"`.
  2. Kiểm tra ngưỡng dung lượng đĩa trống tối thiểu (ví dụ `MIN_FREE_GB = 40`) trước khi giải nén log lớn và luôn ghi tệp kết quả qua tệp tạm nằm trong **cùng thư mục đích** (`flush -> fsync -> close -> os.replace`).

## Evidence
- Sau khi xác minh máy chủ AD DC nội bộ lệch `< 2s` so với chuẩn NTP, kiểm tra GPG `rpm -K` và kích hoạt `chronyd` + chuẩn hóa timezone, độ lệch đồng hồ trên máy chủ biên giảm về mức mili-giây (`System clock synchronized: yes`) và timestamp log khớp tức thì.
- Cả hai kịch bản rò rỉ FD khóa sang child process và giải phóng tức thì khi bật `9>&-` / `FD_CLOEXEC` đều được kiểm chứng tự động 100% trong bộ test tái lập.

## Confidence
`HIGH` — Đã thực thi kiểm chứng thực tế trên máy chủ CentOS 7 biên và kiểm định vòng đời OFD cấp nhân Linux.

## Limitations
- Nếu đồng hồ hệ thống đang nhanh hơn giờ thực tế nhiều phút và máy chủ đang chạy cơ sở dữ liệu giao dịch hoặc bộ lập lịch nhạy với thời gian lùi (`backward clock jump`), cần cân nhắc chế độ điều chỉnh trượt dần (`slew`) thay vì bước nhảy tức thì (`makestep`) trong giờ giao dịch cao điểm.
