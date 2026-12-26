---
name: linux-storage-vfs-and-systemd
description: "Điều tra ENOSPC, VFS/df-du/inode/deleted FD, ext4 reserve/quota, logrotate, flock và giới hạn systemd."
---

# Linux: không gian lưu trữ và vòng đời tiến trình

Xác định đúng mount/filesystem, namespace và user đang lỗi. `df -hT`, `df -i`, `findmnt`, quota nếu có; chỉ dùng du/read sâu theo phạm vi và tải cho phép.

- **ENOSPC:** block, inode, deleted-open FD, mount che dữ liệu, reserved blocks, quota, metadata/storage layer. Đối chiếu df/du cùng filesystem; không mặc định chênh lệch là FD hay ext4 reserve 5%.
- **Log:** xác minh tiến trình giữ file, đường dẫn và quyền logrotate; reopen/rotate đúng dịch vụ theo phê duyệt, không rm/kill tùy tiện. Kiểm tra parent directory, rotate state và retention.
- **Lock:** flock gắn Open File Description; child kế thừa FD có thể giữ khóa. Không xóa lock file để ép job mới; xác định PID/FD và lifetime.
- **systemd:** xem effective config/drop-in, user, limits, MainPID và /proc limits; thiết kế thay đổi theo dịch vụ, không sửa package unit vô thức.

Chỉ thực hiện thay đổi đã duyệt. Tách volume/size theo capacity/retention thực, không buộc 3 ổ cố định. File trạng thái cần ghi nguyên tử, kiểm thử disk-full và lỗi giữa chừng.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-06, EXP-INFRA-14, EXP-INFRA-15, EXP-INFRA-16 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/linux_storage_and_port_auditor.py; scripts/infra/flock_safe_cron_wrapper.sh.
