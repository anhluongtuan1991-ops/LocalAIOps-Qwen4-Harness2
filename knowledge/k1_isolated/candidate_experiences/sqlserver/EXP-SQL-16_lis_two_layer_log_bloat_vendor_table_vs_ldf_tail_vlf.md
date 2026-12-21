<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-16 — Phân tách hai tầng phình Log trên hệ thống Xét nghiệm (LIS): Bảng `tbl_Logsystem` `126 GB` của hãng vs VLF Active ghim sát đuôi file `.ldf`

- **Experience ID**: `EXP-SQL-16`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Transaction Log VLF Ring Buffer (`sys.dm_db_log_info`) / Application vs Engine Log Boundary / Backup Threshold Trap

## 1. Cue
- Quản trị viên hỏi: *"Database trên máy chủ xét nghiệm làm sao để giảm log size?"* — một câu hỏi ngắn có thể hàm ý cả bảng nhật ký ứng dụng lẫn file Transaction Log `.ldf`.

## 2. Context
- Trên máy chủ `LIS-PRIMARY-NODE` (chứa cụm AlwaysOn các DB xét nghiệm Sinh hóa, Huyết học, Vi sinh cùng các DB lưu PDF kết quả và DB phụ độc lập), ổ đĩa chứa hàng terabyte dữ liệu chia qua nhiều Filegroups (`Primary.MDF`, `Patient.NDF`, `Result.NDF`, `Histo.NDF`, `Archive.NDF`, `Temp.NDF`) và ổ riêng chứa `.ldf`.

## 3. Hypotheses
- **H1 (Tầng dữ liệu ứng dụng)**: Kiểm tra các bảng chứa chữ `Log` $\rightarrow$ phát hiện 2 bảng `dbo.tbl_Logsystem` lưu cột `ntext` chiếm **`126.32 GB`** (nằm tách biệt trong Filegroup `Temp.NDF`) do hãng phần mềm đã viết sẵn thủ tục `sp_Cut_LogSystem` (xóa > 90 ngày) nhưng quên gọi trong Job bảo trì hằng đêm.
  - *Kiểm tra ranh giới quyền hạn với Owner*: Owner xác định rõ `tbl_Logsystem` thuộc phạm vi bên nghiệp vụ, **DBA không xen vào**, chỉ tập trung giảm dung lượng các file **`.ldf`**.
- **H2 (Tầng SQL Engine `.ldf` — Vì sao `.ldf` đang dùng chỉ `28% – 33%` nhưng không tự nhỏ lại và bấm Shrink đơn thuần sẽ không giảm?)**:
  - Truy vấn `sys.dm_db_log_info` trên tất cả DB: Phát hiện cả 3 file `.ldf` lớn nhất (`5,333 MB` `72` VLFs, `3,399 MB` `85` VLFs, và `1,544 MB` `28` VLFs) đều có **VLF Active cuối cùng nằm sát mép cuối file (`max_active_end_mb = 5,333.1 MB / 3,398.9 MB / 1,544.0 MB`)**!
  - Đồng thời phát hiện 2 nguyên nhân cấu hình: (a) Các DB phụ không thuộc AlwaysOn (`BK_DMS`, `GrafanaAgentDB`) bị để thừa chế độ `FULL` nhưng không hề có lịch Backup Log; (b) Thủ tục `master.dbo.sp_BackupLog` (chạy mỗi 30 phút) cài điều kiện cứng `WHERE LogSpaceUsed > 70`, cộng với Job `DBCC DBREINDEX` rạng sáng Chủ nhật sinh `4 – 7 GB` log/lần với `FILEGROWTH = 10%`.

## 4. Lesson
1. **Luôn phân tách rõ "Bảng Log Nghiệp vụ" và "File Transaction Log `.ldf`" rồi hỏi xác nhận ranh giới**: Tuyệt đối không tự ý xóa bảng dữ liệu mang tên `*Log*` của phần mềm nghiệp vụ khi chưa được phép; đồng thời cảnh báo rằng nếu sau này bên nghiệp vụ chạy thẳng lệnh `DELETE` 10 triệu dòng không chia batch thì sẽ làm nổ `.ldf`.
2. **Dùng `sys.dm_db_log_info` (`max_active_end_mb`) để chẩn đoán chính xác điểm ghim đuôi `.ldf`**:
   - Với DB độc lập không thuộc AlwaysOn và không cần khôi phục theo thời điểm: chuyển `RECOVERY SIMPLE` -> `CHECKPOINT` -> `DBCC SHRINKFILE`.
   - Với DB thuộc AlwaysOn AG (bắt buộc giữ `FULL`): phải thực hiện **2 nhịp `BACKUP LOG`** (nhịp 1 giải phóng các VLF đầu file, đợi giao dịch mới đẩy con trỏ ghi cuộn vòng về `VLF #1`, nhịp 2 giải phóng VLF cuối đuôi file) rồi mới chạy `DBCC SHRINKFILE`.
   - Không ép `.ldf` nhỏ hơn nhu cầu thực của Job Reindex cuối tuần (`1 – 2 GB`), đổi `FILEGROWTH` từ `10%` sang cố định `512 MB`, và hạ ngưỡng cắt trong thủ tục Backup Log định kỳ từ `70%` xuống `30%`.

## 5. Evidence (Verified & Sanitized)
- Đo lường trực tiếp qua `sys.dm_db_log_info` xác minh `100%` hiện tượng ghim VLF cuối file (`alloc_mb == max_active_end_mb` trên cả 3 DB lớn nhất: `5,333.1 MB`, `3,398.9 MB`, `1,544.0 MB`) và bóc tách chính xác lịch sử phát sinh `5.5 – 9.3 GB` raw log vào các khung giờ chạy `DBREINDEX`.

## 6. Confidence
- **High (`VERIFIED`)**: Chẩn đoán Read-Only dựa trên chứng cứ metadata và VLF vật lý chính xác tuyệt đối từ `sys.dm_db_log_info` và `msdb.dbo.backupset`.

## 7. Limitations
- Trong khoảng chờ giữa 2 nhịp `BACKUP LOG` trên DB ít giao dịch ghi, nếu chưa có bản ghi log mới làm đầy nốt VLF cuối cùng thì con trỏ ghi vẫn đứng yên ở VLF cuối; khi đó cần đợi tự nhiên tới lúc con trỏ cuộn qua VLF #1 thay vì spam `SHRINKFILE` liên tục vô ích.
