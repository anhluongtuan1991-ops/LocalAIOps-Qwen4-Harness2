---
name: sqlserver-backup-recovery-and-operational-safety
description: "Kiểm toán backup/restore, RPO/RTO, chuỗi log và AG replica; điều tra lỗi INSERT/UPDATE theo dependency, xác minh triển khai."
---

# DBA: khả năng phục hồi và nguyên nhân lỗi ghi

**Backup:** đối chiếu danh mục DB được phép, trạng thái/recovery model, lịch sử msdb, job/run status, media, retention và RPO/RTO Owner xác định. Backup success/verifyonly không chứng minh restore thành công; xem restore drill và chuỗi full/diff/log, LSN, encryption keys. AG backup history là local msdb; gộp đúng replica theo phạm vi, version tại `memory/universal_sqlserver_invariants.md`, không mặc định 7 ngày/24 giờ.

**Lỗi ghi:** lấy error gốc, thời điểm, DB/object và transaction, xác nhận quyền; tìm trigger/procedure/audit dependency, log/filegroup/constraints/identity/blocking phù hợp. Không quét mọi database mặc định; mở rộng sang thành phần liên quan khi có bằng chứng và được cấp phép. Không kết luận DB khỏe nếu dependency chưa kiểm tra.

**Triển khai:** xác minh file/script đúng mục tiêu (Fix khác Archive), live definition/hash và hậu kiểm. Lệnh backup/restore/ghi/shrink/đổi job cần quyền, kế hoạch, ảnh hưởng, recovery theo quy định. Không ghi đè backup, chạy job, sửa recovery hoặc xóa lịch sử khi chưa duyệt.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-13, EXP-SQL-14, EXP-SQL-15, EXP-SQL-16 là nguồn tham khảo, không phải dữ kiện hiện tại.
