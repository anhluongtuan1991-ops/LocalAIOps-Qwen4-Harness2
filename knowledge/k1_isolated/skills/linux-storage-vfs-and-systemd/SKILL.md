---
name: linux-storage-vfs-and-systemd
description: Phương pháp chẩn đoán lưu trữ Linux VFS/ext4/XFS, ma trận 4 nguyên nhân ENOSPC (block, inode, deleted-open FD, 5% reserved blocks), quy hoạch tách phân vùng OS/App/DB, sửa lỗi quyền logrotate (/var/log su root syslog), quản lý khóa flock(2) OFD không rò rỉ FD và cấu hình systemd drop-in bền vững.
---

# linux-storage-vfs-and-systemd — Quản Trị Lưu Trữ Linux VFS, Khóa Tiến Trình & Systemd

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi gặp các vấn đề vận hành máy chủ Ubuntu / Debian / CentOS / RHEL:
- Dịch vụ báo lỗi `ENOSPC: no space left on device`, không tạo được tệp tạm/log hoặc không khởi động được dù nhìn `du` hoặc `df` thấy bất thường.
- Các tác vụ xoay vòng log (`logrotate`) không chạy tạo ra tệp log đơn lẻ nặng hàng chục GB, hoặc chạy `rm` xóa log xong nhưng dung lượng ổ đĩa vẫn không giảm.
- Job định kỳ (`cron` / ETL pipeline) chạy chồng lên nhau hoặc bị kẹt khóa `flock` vĩnh viễn sau khi tiến trình cha đã kết thúc.
- Cần thiết lập/kiểm toán cấu hình bảo mật và giới hạn tài nguyên (`LimitNOFILE`, user non-root, quyền tệp bí mật) cho dịch vụ `systemd` / `PM2`.

## 2. Phương pháp phân tích và điều tra
1. **Không bao giờ chạy `du -sh /*` mù quáng trước khi chạy cặp `df -hT` & `df -i`**:
   - Nếu bảng Inode đã đầy `100%`, lệnh `du` duyệt hàng triệu tệp nhỏ sẽ treo nhiều phút trong khi `df -i` chỉ mất `10ms` để chỉ thẳng thủ phạm.
2. **Đối chiếu chênh lệch giữa Superblock (`df`) và Cây thư mục (`du -xhd1 <mount>`)**:
   - Cờ `-x` (`--one-file-system`) là bắt buộc để không cộng nhầm dung lượng của các phân vùng khác gắn bên dưới (như `/data`, `/proc`, `/sys`).
   - Nếu `df_used - du_visible` chênh lệch lớn (`>5–10%` dung lượng ổ), dung lượng đang nằm trong các inode đã bị xóa tên khỏi thư mục (`nlink == 0`) nhưng vẫn bị tiến trình dài hạn giữ File Descriptor mở (`open FD > 0`), hoặc nằm ẩn bên dưới một thư mục đã bị mount đè lên.
3. **Kiểm tra quyền sở hữu thư mục cha khi cấu hình `logrotate` và cơ chế kế thừa FD khi dùng `flock`**:
   - Luôn kiểm tra `stat -c "%a %U:%G" /var/log` trước khi viết `/etc/logrotate.d/<service>` và kiểm tra cây tiến trình con trong `/proc/<pid>/fd` khi chẩn đoán kẹt khóa.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Ma trận 4 nguyên nhân gây `ENOSPC` trên Linux/ext4**:
  1. *Cạn Block thực tế*: `df -hT` đầy và khớp với `du -xhd1`.
  2. *Cạn Inode*: `df -hT` còn trống nhiều GB nhưng `df -i` báo `IUse% = 100%` (tệp session/cache/spool nhỏ).
  3. *Rò rỉ Deleted-Open File Descriptor*: Ai đó chạy `rm /var/log/app.log` mà không báo tiến trình mở lại log; VFS chưa thu hồi block chừng nào FD còn mở (`/proc/[0-9]*/fd` trỏ tới `(deleted)`).
  4. *Chạm trần `5%` Reserved Blocks mặc định của `ext4`*: `ext4` dành riêng `5%` block cuối cho `uid 0` (`root`). Trên phân vùng Root `30 GB`, tiến trình chạy dưới user dịch vụ non-root (`www-data`, `postgres`, `admin_app`) sẽ nhận `Avail = 0` và nổ `ENOSPC` ngay khi ổ đĩa mới dùng tới `95%` (`28.5 GB`)!
- **H2 — Lỗi từ chối xoay log của `logrotate` trên Ubuntu (`/var/log` `root:syslog 0775`)**:
  - Trên Ubuntu LTS, thư mục `/var/log` thường có quyền `0775` thuộc `root:syslog` (cho phép nhóm `syslog` ghi). Vì bảo mật chống leo thang đặc quyền qua symlink, `logrotate` **từ chối xoay mọi tệp nằm trực tiếp trong `/var/log/`** với lỗi `skipping ... because parent directory has insecure permissions (It's world writable or writable by group which is not "root") Set "su" directive in config file` nếu thiếu dòng `su root syslog` trong khối cấu hình!
- **H3 — Kẹt khóa `flock(2)` do tiến trình con kế thừa Open File Description (`OFD`)**:
  - Khóa `flock(2)` trong nhân Linux gắn với **Open File Description (OFD)**, không gắn với PID cha và không gắn với tên tệp.
  - Nếu script mở `exec 9>/run/lock/job.lock && flock -n 9` rồi gọi lệnh con mà **không đóng FD `9` (`9>&-` hoặc `FD_CLOEXEC`)**, tiến trình con chạy nền sẽ kế thừa FD `9` và giữ khóa mãi mãi kể cả khi shell cha đã thoát hoặc bị `SIGKILL`!
  - Ngược lại, nếu dùng `rm -f /run/lock/job.lock` khi đang chạy, lượt chạy sau sẽ tạo **inode mới** cùng tên và lấy được khóa song song, phá hủy hoàn toàn cơ chế chống chạy trùng!

## 4. Công cụ và phương pháp kiểm chứng
- Bộ 4 lệnh chỉ đọc chẩn đoán `ENOSPC` trong `<15 giây`:
  - `df -hT && df -i`
  - `du -xhd1 / | sort -h`
  - `find /proc/[0-9]*/fd -lname '*(deleted)*' -printf '%p -> %l\n' 2>/dev/null`
  - `tune2fs -l $(findmnt -no SOURCE /) | grep -E "Block count|Reserved block count"` (với quyền đọc thiết bị khối được cấp).
- Kiểm thử khô `logrotate` trước khi bàn giao:
  - `logrotate -d /etc/logrotate.d/<service>` (xác nhận `0` dòng lỗi `insecure permissions`).
- Kiểm chứng cấu hình `systemd` hiệu lực:
  - `systemctl cat <service>` và `cat /proc/$(systemctl show -p MainPID --value <service>)/limits | grep "Max open files"`.

## 5. Điều kiện an toàn và giới hạn
- **Chữa rò rỉ Deleted-Open FD không gây gián đoạn**: Tuyệt đối không `kill -9` bừa bãi tiến trình DB/Proxy đang chạy; ưu tiên tín hiệu mở lại log chuẩn của dịch vụ (`nginx -s reopen`, `pm2 reloadLogs`, `systemctl reload <svc>`) sau khi Owner phê duyệt.
- **Kỷ luật tách phân vùng lưu trữ**: Phân vùng Root OS (`/`) nhỏ (`20–40 GB`) chỉ dành cho hệ điều hành; mã nguồn ứng dụng, `proxy_temp_path`, tệp PDF tạm và gói `.zip` deploy phải đặt trên phân vùng ứng dụng/dữ liệu riêng; dữ liệu PostgreSQL và kho lưu trữ lâu dài đặt trên phân vùng dữ liệu chuyên dụng.
- Không sửa trực tiếp `/lib/systemd/system/*.service` (sẽ bị `apt`/`yum` ghi đè khi cập nhật gói); luôn dùng drop-in `/etc/systemd/system/<svc>.service.d/override.conf` + `systemctl daemon-reload`.
- Khi ghi tệp trạng thái/JSON quan trọng từ script, luôn tạo tệp tạm trong **cùng thư mục đích** (`same filesystem`) rồi `flush -> fsync -> close -> os.replace()` nguyên tử.

## 6. Tài liệu hoặc script liên quan
- Bộ kiểm toán lưu trữ `ENOSPC`, `flock` OFD & ghi file nguyên tử: `knowledge/infrastructure/scripts/linux_storage_and_port_auditor.py`
- Wrapper Bash chuẩn cho job định kỳ: `knowledge/infrastructure/scripts/flock_safe_cron_wrapper.sh`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-06`, `EXP-INFRA-14`, `EXP-INFRA-15`, `EXP-INFRA-16`.
