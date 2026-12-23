<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-06 — Phân Vùng Root OS `30 GB` Báo Đầy `ENOSPC` Dù `du -xhd1 /` Chỉ Thấy `14 GB`: Rò Rỉ Deleted-Open FD, Trần `5%` Reserved Blocks `ext4` Và Kỷ Luật 3 Ổ Đĩa

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Ubuntu Linux VFS`, `ext4 Filesystem`, `Unlinked Open File Descriptors`, `Storage Partition Governance`

## Cue
Khi dịch vụ ứng dụng hoặc worker kết xuất tệp chạy dưới tài khoản non-root (`PM2`, `systemd`, `PostgreSQL`, `Nginx`) đột ngột báo lỗi `ENOSPC: no space left on device`, hoặc khi `df -h /` báo ổ đĩa đầy `95%–100%` (`Avail = 0`) nhưng chạy `du -xhd1 /` cộng toàn bộ thư mục trên phân vùng đó chỉ thấy chiếm chưa tới một nửa dung lượng.

## Context
Trên máy chủ Ubuntu chạy dịch vụ Backend API và Worker tổng hợp PDF bệnh án, phân vùng hệ điều hành `/` (`30 GB` `ext4`) báo `Avail = 0` làm các yêu cầu xuất PDF tạm và ghi nhật ký ứng dụng thất bại, trong khi tổng dung lượng tệp nhìn thấy qua `du -xhd1 /` chỉ khoảng `14,2 GB`. Máy chủ có gắn sẵn ổ đĩa ứng dụng `500 GB` và ổ cơ sở dữ liệu/kho lưu trữ `2 TB` riêng.

## Hypotheses
1. **H1 (Cạn kiệt bảng Inode)**: Hàng triệu tệp nhỏ làm `df -i` chạm `100%` dù dung lượng block còn trống.
2. **H2 (Rò rỉ dung lượng do tệp đã bị `rm`/`unlink` nhưng tiến trình dài hạn vẫn giữ File Descriptor mở)**: Khi xóa trực tiếp tệp log/PDF lớn bằng `rm` mà không reload tiến trình đang ghi, `du` không còn thấy tên tệp trong cây thư mục nhưng Linux VFS vẫn giữ nguyên data blocks cho tới khi FD được đóng.
3. **H3 (Chạm ngưỡng `5%` Reserved Blocks mặc định của `ext4` đối với user non-root + tệp tạm/bản nén đặt nhầm trên `/`)**: `ext4` giữ lại `5%` dung lượng cuối (`~1,5 GB` trên ổ `30 GB`) chỉ cho `uid 0` (`root`), nên ngay khi tổng block chạm `28,5 GB` (`95%`), dịch vụ chạy dưới user `admin_app` lập tức bị chặn `ENOSPC`!

## Lesson
- **Quy trình 4 lệnh chỉ đọc bắt trúng mọi ca `ENOSPC` trong `<15 giây`**:
  1. `df -hT / && df -i /` (kiểm tra đồng thời cả Block lẫn Inode).
  2. `du -xhd1 / | sort -h` (cờ `-x` để không tính lấn sang ổ `500 GB` và `2 TB`).
  3. `find /proc/[0-9]*/fd -lname '*(deleted)*'` (bắt chính xác PID và FD đang ngậm các tệp lớn đã bị xóa).
  4. `tune2fs -l <dev>` (xác nhận tỷ lệ `Reserved block count`).
- **Giải phóng dung lượng không gián đoạn dịch vụ**: Không chạy `rm` nóng lên tệp log đang mở và không `kill -9` tiến trình giao dịch; dùng lệnh mở lại log chính thức (`pm2 reloadLogs`, `nginx -s reopen`, `systemctl reload ...`) để tiến trình đóng FD cũ và giải phóng hàng chục GB tức thì.
- **Quy tắc kiến trúc 3 ổ đĩa bất di bất dịch**: Cấm tuyệt đối triển khai ứng dụng, lưu `temp_pdfs/` hoặc để lại tệp `deploy.zip` trên ổ Root OS `30 GB`. Mọi thư mục ứng dụng/worker trong `/home/<user>/` bắt buộc là symlink trỏ sang phân vùng ứng dụng `500 GB` (kịch bản deploy tự xóa `deploy.zip` ngay sau khi giải nén và bật job dọn `temp_pdfs` sau `24h`), còn dữ liệu PostgreSQL và kho PDF vĩnh viễn nằm trên ổ `2 TB`.

## Evidence
- `df -i /` báo `IUse% = 15%` (bác bỏ H1); phần chênh lệch `~14,6 GB` giữa `df` và `du -xhd1 /` khớp với các FD `(deleted)` trong `/proc/<pid>/fd`, kết hợp vùng `5%` reserved blocks của `ext4` khóa quyền ghi của user non-root ở mốc `95%`. Sau khi reopen FD log, di chuyển toàn bộ symlink ứng dụng/worker sang ổ `500 GB` và chuẩn hóa script xóa `deploy.zip`, mức sử dụng ổ Root `/` ổn định bền vững dưới `45%`.

## Confidence
`HIGH` — Đã xác minh trực tiếp trên hệ thống thực tế và tái lập đầy đủ 4 nhánh phân loại trong `linux_storage_and_port_auditor.py`.

## Limitations
- Nếu độ lệch `df >> du -xhd1 /` xảy ra nhưng `/proc/[0-9]*/fd` hoàn toàn **không** có tệp `(deleted)` nào, nguyên nhân còn lại cần kiểm tra là dữ liệu cũ bị ghi vào thư mục đích (ví dụ `/data`) *trước khi* gắn phân vùng ngoài đè lên `/data` (có thể kiểm chứng chỉ đọc bằng cách `mount --bind / /mnt/root_view` rồi kiểm tra `/mnt/root_view/data` mà không cần unmount ổ đang chạy!).
