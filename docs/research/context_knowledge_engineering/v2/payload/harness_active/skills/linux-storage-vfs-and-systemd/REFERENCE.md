# Tài liệu đọc sâu — linux-storage-vfs-and-systemd

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/linux-storage-vfs-and-systemd/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Kiểm tra sâu
- `du -xhd1 <mount>` chọn phạm vi; `lsof +L1` hoặc đọc /proc/<pid>/fd khi quyền cho phép. Unlinked file còn open refs giữ block, mount che dữ liệu và filesystem accounting khác cũng có thể chênh. Bind mount thay đổi namespace không phải read-only operation, cần duyệt nếu dùng.
- ext filesystem: `tune2fs -l <device>` nếu đúng ext và được cấp quyền; reserve cấu hình thực và UID/GID, capability ảnh hưởng. Không dùng cho XFS/container overlay bừa.
- `stat -c '%a %U:%G' <log-parent>`, `logrotate -d <config>` kiểm tra dry-run và config thực; `su` user/group theo quyền thực chứ không mặc định root:syslog. Giữ audit log theo chính sách.
- flock: file descriptor kế thừa sau fork/exec; đóng fd ở child hoặc CLOEXEC nếu đúng thiết kế. Không unlink lock còn dùng, có thể tạo inode mới làm hỏng exclusion. Timeout/status mã riêng thuộc hợp đồng script.
- `systemctl cat <service>`, `systemctl show -p MainPID -p LimitNOFILE <service>`, `/proc/<pid>/limits`. Drop-in và daemon-reload cần Owner phê duyệt. Ghi file tạm cùng filesystem, flush/fsync file, replace nguyên tử; nếu cần durability qua mất điện thì fsync directory và kiểm tra lỗi.

Nguồn kinh nghiệm: EXP-INFRA-06, EXP-INFRA-14, EXP-INFRA-15, EXP-INFRA-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
