---
name: sqlserver-backup-recovery-and-operational-safety
description: "Kiểm toán lỗ hổng Backup/Recovery đa máy chủ, chẩn đoán toàn diện lỗi ghi (INSERT/UPDATE thất bại) không rơi vào tầm nhìn đường hầm, và thực thi kỷ luật an toàn vận hành Production — dùng khi rà soát an toàn dữ liệu, sửa Job Backup hoặc xử lý lỗi không ghi được DB."
---

# sqlserver-backup-recovery-and-operational-safety — Kiểm toán Backup, Chẩn đoán Lỗi Ghi & Kỷ luật Vận hành Production

## 1. Nhận diện vấn đề
Nhiều hệ thống SQL Server chạy bề ngoài rất êm ả suốt hàng tháng trời cho tới ngày xảy ra sự cố mới phát hiện:
1. **Ảo giác "Đã có Job Backup xanh"**: Maintenance Plan chạy báo `Succeeded` hoặc không ai để ý log lỗi, nhưng thực tế **35 Database mới tạo trong 2 năm qua hoàn toàn chưa bao giờ được Full Backup** vì gói SSIS cũ tick chọn tay danh sách DB cố định từ lúc cài máy!
2. **Tầm nhìn đường hầm (`Tunnel Vision`) khi điều tra lỗi `INSERT/UPDATE` thất bại**: Người dùng báo *"Bảng `USERS` trong `IdentityDB` không `INSERT` được"*, DBA chỉ chăm chăm kiểm tra bảng `USERS` và dung lượng `IdentityDB` (thấy vẫn trống nhiều GB) rồi kết luận sai, trong khi nguyên nhân thật là một Trigger hoặc thủ tục đăng nhập ghi đồng thời sang **`LogDB` nằm cùng máy chủ đã bị đầy cứng `100%`**!
3. **Sai sót thao tác con người khi triển khai (`Archive vs Fix Mix-up`)**: Trong cùng thư mục có cả file `Archive_BeforeFix_...sql` và `Fix_...sql`; người vận hành bấm chạy nhầm file `Archive`, nghĩ rằng đã vá xong nhưng mã lỗi cũ vẫn nguyên vẹn trên máy chủ.

## 2. Phương pháp chẩn đoán lỗi Ghi (`INSERT / UPDATE` thất bại) ngay từ Lượt 1
Khi nhận bất kỳ sự cố *"Bảng X / Hệ thống Y không thêm mới hoặc cập nhật được dữ liệu"*, **ngay trong câu truy vấn chỉ đọc đầu tiên**, bắt buộc quét rộng toàn diện 5 lớp thay vì chỉ nhìn bảng X:
1. **Trạng thái và dung lượng TẤT CẢ các Database & Ổ đĩa trên toàn Instance**:
   - Kiểm tra `sys.databases` (`state_desc`, `is_read_only`, `recovery_model_desc`, `log_reuse_wait_desc`), `sys.master_files` (`max_size`, `growth = 0` bị khóa tăng trưởng?), `sys.dm_os_volume_stats` (ổ cứng nào còn `0 MB` trống?) và tỷ lệ đầy Log của **mọi DB trên máy** (đặc biệt các DB phụ tên `*Log*`, `*Audit*`, `*History*`, `tempdb`).
2. **Phụ thuộc ghi chéo (`Triggers & Cross-DB Dependencies`) của bảng X**:
   - Kiểm tra `sys.triggers` trên bảng X (`is_disabled = 0`) và đọc `sys.sql_modules` của Trigger / Stored Procedure thực hiện `INSERT` để tìm mọi lệnh ghi sang bảng khác, DB khác hoặc Linked Server khác.
3. **Ràng buộc dữ liệu & Tràn kiểu (`IDENTITY` / Constraints)**:
   - Kiểm tra `sys.identity_columns` (`last_value` có chạm trần `INT = 2,147,483,647` hoặc `SMALLINT = 32,767` không!), khóa ngoại `sys.foreign_keys`, `UNIQUE` index hoặc `CHECK` constraint.
4. **Khóa chặn hoặc Giao dịch hỏng**:
   - Kiểm tra phiên đang bị block `LCK_M_IX`/`LCK_M_X` hoặc quyền `DENY/REVOKE` trên đối tượng.
5. **SQL Server Error Log gần nhất**:
   - Các lỗi đầy filegroup (`Error 1101 / 1105`), đầy Transaction Log (`Error 9002`), lỗi ổ đĩa HĐH đều để lại dấu vết rõ ràng kèm tên Database chính xác trong Error Log.

## 3. Phương pháp kiểm toán toàn diện hệ thống Backup trên cụm SQL Server
Không bao giờ chỉ nhìn danh sách Job trong SQL Agent. Bắt buộc đối chiếu chéo **`sys.databases` (thực tế đang sống)** với **`msdb.dbo.backupset` + `backupmediafamily` (bằng chứng đã sao lưu thành công)** và **`msdb.dbo.sysjobhistory`**:
1. **Tìm các Database bị "mồ côi Backup"**:
   - Liệt kê mọi DB có `database_id > 4 AND state_desc = 'ONLINE'` nhưng `MAX(CASE WHEN type = 'D' THEN backup_finish_date END)` là `NULL` hoặc quá hạn `> 7 ngày` (lưu ý trên cụm AlwaysOn: đối chiếu tổng hợp trên cả Primary lẫn Preferred Backup Replica!).
2. **Tìm các Database ở chế độ `FULL` bị kẹt chuỗi Transaction Log**:
   - DB có `recovery_model_desc IN ('FULL', 'BULK_LOGGED')` nhưng không có `type = 'L'` trong `24 giờ` qua hoặc `log_reuse_wait_desc = 'LOG_BACKUP'`.
3. **Phát hiện 4 lỗi cấu hình Job Backup kinh điển**:
   - *Lỗi 1*: Chạy `BACKUP LOG` lên các DB hệ thống/nghiệp vụ đang ở chế độ `SIMPLE` (như `[model]`, `[master]`, DB lưu file PDF `SIMPLE`) hoặc DB chưa từng có Full Backup khởi tạo (`sys.database_recovery_status.last_log_backup_lsn IS NULL`), gây spam lỗi đỏ hàng trăm lần mỗi ngày trong Agent History.
   - *Lỗi 2*: Không lọc `d.state = 0` (`ONLINE`), cố chạy Backup lên các DB đang ở trạng thái `RESTORING` / `OFFLINE` làm gãy ngang cả Job.
   - *Lỗi 3*: Đường dẫn mạng UNC (`\\NAS\Share\`) đã ngưng hoạt động (`OS Error 53 / 64`) hoặc ổ đĩa cục bộ lưu `.bak`/`.trn` thiếu cơ chế dọn file cũ (`xp_delete_file` theo tuổi giờ).
   - *Lỗi 4*: Backup trên AlwaysOn Secondary không kiểm tra `sys.fn_hadr_backup_is_preferred_replica(d.name)` hoặc chạy Full Backup trên Secondary mà quên cờ bắt buộc **`WITH COPY_ONLY`** (SQL Server từ chối Full Backup thường trên Secondary!).

## 4. Kỷ luật an toàn vận hành và quản trị phạm vi (Operational Governance)
1. **Phân tách rạch ròi Danh mục Chuẩn (`Canonical Cluster Scope`) và Mục tiêu Điều tra Đột xuất (`Ad-hoc Target`)**:
   - Khi lập báo cáo định kỳ của một cụm hệ thống (ví dụ cụm 5 máy chủ lõi), tuyệt đối không tự động gộp các máy chủ ngoại vi từng ghé qua điều tra đột xuất ở các phiên trước vào báo cáo chung. Nếu yêu cầu người dùng có dấu hiệu thuộc phân hệ/workspace khác, phải dừng lại hỏi xác nhận phạm vi ngay.
2. **Cổng phê duyệt trước mọi hành động thay đổi Production**:
   - Mọi hành động ghi/DDL/Shrink/Dừng Job/Đổi cấu hình phải trình rõ cho Owner: **(a) Đối tượng & Máy chủ đích**, **(b) Mục đích & Cơ chế**, **(c) Rủi ro / Tác động phụ (Log, AG Queue, Lock)**, và **(d) Phương án khôi phục tức thời (`Rollback / Archive script`)**.
3. **Hậu kiểm chống nhầm lẫn con người (`Post-Deploy Live Code Verification`)**:
   - Sau khi bản vá được báo "đã chạy xong", luôn đọc kiểm tra lại `modify_date` trong `sys.objects` và vài dòng đặc trưng trong `sys.sql_modules` trên máy chủ đích để xác nhận chắc chắn **file `Fix/Optimize` đã được nạp chứ không phải file `Archive` bị bấm nhầm**!
4. **Quy tắc bảo mật Zero-Echo & Làm sạch dữ liệu**:
   - Tuyệt đối không in mật khẩu, connection string, session token, pairing proof, địa chỉ IP nội bộ nhạy cảm hoặc thông tin định danh bệnh nhân/khách hàng (PHI/PII) ra tài liệu bàn giao hoặc kho mã nguồn Git.
