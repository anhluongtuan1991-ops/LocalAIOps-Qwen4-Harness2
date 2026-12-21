<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-15 — Kiểm toán chéo hệ thống Backup đa máy chủ phát hiện 35 Database bị bỏ sót âm thầm & Bắt lỗi người vận hành chạy nhầm tệp `Archive` thay vì tệp `Fix`

- **Experience ID**: `EXP-SQL-15`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Backup & Recovery Auditing / AlwaysOn Backup Preferences / Post-Deploy Human-Error Detection

## 1. Cue
- Yêu cầu rà soát tổng thể các SQL Agent Jobs sao lưu trên cụm nhiều máy chủ SQL Server đang vận hành lâu năm, và kiểm tra xác nhận lại vào ngày hôm sau sau khi bàn giao các tệp kịch bản `.sql` cho người vận hành chạy.

## 2. Context
- Cụm 4 máy chủ SQL Server sử dụng kết hợp các Stored Procedures tự viết trong `[master]` và các gói SSIS Maintenance Plan cũ trong `msdb`.

## 3. Hypotheses
- **H1**: Các Job Backup đang bật (`enabled = 1`) nghĩa là toàn bộ Database đã được bảo vệ đầy đủ.
  - *Kiểm định bằng truy vấn đối chiếu `sys.databases` với `msdb.dbo.backupset` và `sysjobhistory`*: Bác bỏ hoàn toàn H1! Phát hiện 4 lỗ hổng nghiêm trọng cùng tồn tại:
    1. Trên `REPLICA-EMR-NODE`: Gói SSIS Maintenance Plan đêm được tạo từ lâu chỉ tick chọn cố định 18 DB cũ $\rightarrow$ **bỏ sót hoàn toàn 35 Database mới sinh sau** (bao gồm cả DB bệnh án điện tử trọng yếu!).
    2. Trên `PRIMARY-HIS-NODE` & `REPLICA-EMR-NODE`: Thủ tục cắt Log mỗi 5 phút không loại trừ `database_id <= 4` / `SIMPLE`, cố chạy `BACKUP LOG [model]` gây spam lỗi đỏ **`288 lần/ngày`**.
    3. Trên `REPLICA-REPORT-NODE`: Toàn bộ Job Full Backup hỏng từ nhiều tháng do trỏ vào đường dẫn mạng NAS cũ đã ngưng hoạt động (`OS Error 53 - Network path not found`) và không bỏ qua 7 DB đang ở trạng thái `RESTORING`.
    4. Trên `STANDALONE-PORTAL-NODE`: Hoàn toàn có **`0` Job Backup**, khiến 4 DB ở chế độ `FULL` bị ứ Transaction Log `75% – 97.5%` (riêng DB cổng thông tin phình `30 GB` `.ldf` chờ `LOG_BACKUP`).
- **H2 (Hậu kiểm sáng hôm sau)**: Người vận hành báo đã chạy xong các file vá Backup trên máy chủ.
  - *Kiểm định trực tiếp định nghĩa sống trong `[master].sys.sql_modules`*: Phát hiện trên `PRIMARY-HIS-NODE`, lúc `08:33:55` ngày triển khai, người vận hành đã **mở và bấm F5 chạy nhầm tệp `Archive_Current_BackupProcs_BeforeFix.sql` thay vì tệp `Fix_BackupLog.sql`** nằm cạnh nhau trong cùng thư mục!

## 4. Lesson
1. **Kiểm toán Backup phải lấy `sys.databases LEFT JOIN msdb.dbo.backupset` làm chân lý duy nhất**: Không bao giờ tin một gói Maintenance Plan chọn tay danh sách DB; mọi thủ tục Backup chuẩn hóa phải quét động `sys.databases` với bộ lọc đầy đủ: `state = 0` (`ONLINE`), `source_database_id IS NULL` (bỏ Snapshot), kiểm tra `recovery_model IN (1, 2)` kèm `last_log_backup_lsn IS NOT NULL` cho Log Backup, tôn trọng `sys.fn_hadr_backup_is_preferred_replica`, tự gắn `COPY_ONLY` khi Full Backup trên AG Secondary, bật `COMPRESSION, CHECKSUM`, và có dọn dẹp theo tuổi file (`xp_delete_file`).
2. **Luôn hậu kiểm mã nguồn sống (`Live Code Fingerprint`) sau khi bàn giao triển khai thủ công**: Con người rất dễ chọn nhầm file `Archive_*` với `Fix_*` khi mở hộp thoại chọn file. Một truy vấn đọc 10 dòng đầu của `sys.sql_modules` sau triển khai mất chưa tới `1 giây` nhưng cứu cả hệ thống khỏi tưởng nhầm đã vá lỗi.

## 5. Evidence (Verified & Sanitized)
- Lập biên bản chính xác 35 DB thiếu Full Backup, 7 DB `RESTORING` gây gãy Job, lỗi `OS Error 53`, 4 DB ứ `97.5%` Log và phát hiện chính xác đến từng giây (`08:33:55`) sự cố chạy nhầm tệp `Archive` để khắc phục kịp thời.

## 6. Confidence
- **High (`VERIFIED`)**: Xác nhận trực tiếp qua bảng hệ thống `msdb.dbo.backupset`, `sysjobhistory` và `sys.sql_modules`.

## 7. Limitations
- Khi kiểm toán `msdb.dbo.backupset` trên cụm AlwaysOn Availability Group, nhớ rằng `msdb` là Database cục bộ của từng node: nếu Full Backup được cấu hình chạy offload trên `Secondary`, thì `msdb` trên `Primary` sẽ thấy `last_full_backup = NULL`! Do đó kiểm toán Backup của cụm AG bắt buộc phải hợp nhất lịch sử `backupset` từ **tất cả các node trong cụm** trước khi kết luận một DB thuộc AG bị bỏ sót.
