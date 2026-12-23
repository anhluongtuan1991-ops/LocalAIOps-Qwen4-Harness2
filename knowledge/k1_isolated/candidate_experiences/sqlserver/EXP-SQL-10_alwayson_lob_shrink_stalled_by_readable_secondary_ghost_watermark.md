<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-10 — Giải mã hiện tượng `DBCC SHRINKFILE` trang LOB `ntext` trên AlwaysOn "đứng yên 1 MB" nhờ GAM X-Ray & Cơ chế xả `low_water_mark_for_ghosts`

- **Experience ID**: `EXP-SQL-10`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: LOB (`ntext`) Storage Reclamation / GAM Page X-Ray / AlwaysOn Readable Secondary Ghost Watermark / Safe Stepped Shrink

## 1. Cue
- Sau khi đã dọn sạch hơn `140 GB` dữ liệu `LOB_DATA` (`ntext`) cũ trong một Database `348 GB` trên AlwaysOn Primary (ổ `E:\` chỉ còn trống `< 3%`), lệnh `DBCC SHRINKFILE` theo bước `4 – 5 GB` chạy suốt `23 phút`, tiêu tốn `~8 GB` Transaction Log nhưng khi kết thúc kiểm tra kích thước file `.mdf` chỉ thấy giảm đúng **`1 MB`** (khiến kịch bản tự động tưởng đã chạm ranh giới không thể thu gọn và dừng lại)!

## 2. Context
- Database lưu trữ bệnh án điện tử `[Clinical_EMR_DB]` trên `PRIMARY-HIS-NODE` có `99.5%` dung lượng thực dùng (`~199 GB` / `338 GB` cấp phát) nằm ở `LOB_DATA` kiểu `ntext` của 2 bảng trang bệnh án và chữ ký số; Database đồng bộ sang 2 Readable Secondaries (`REPLICA-EMR-NODE` và `REPLICA-REPORT-NODE`). Yêu cầu bắt buộc: chỉ được thao tác duy nhất trong phạm vi DB này, an toàn tuyệt đối không gây Deadlock lâm sàng, không làm nổ `.ldf` và không làm sập đồng bộ AlwaysOn.

## 3. Hypotheses
- **H1**: Ở cuối file `.mdf` có trang hệ thống hoặc trang không thể di chuyển (`Unmovable Page`) chặn `DBCC SHRINKFILE`.
  - *Kiểm định bằng chụp X-quang trang `GAM` cuối cùng (`DBCC PAGE(..., 1, 43965952, 3)`) và `DBCC SHRINKFILE(..., TRUNCATEONLY)`*: Chỉ đọc đúng **1 trang GAM (`8 KB` I/O!)**, phát hiện toàn bộ dải `300,376` trang cuối file đã ở trạng thái **`NOT ALLOCATED`**, `EstimatedPages` báo có thể thu gọn hết `138 GB` trống, và khi gọi lại `TRUNCATEONLY` sáng hôm sau thì **cả `5.00 GB` của bước đêm qua lập tức rụng thẳng ra trả về ổ `E:\` trong `0.3 giây`**! $\rightarrow$ *Bác bỏ hoàn toàn H1!*
- **H2 (Cơ chế `low_water_mark_for_ghosts` của AlwaysOn Readable Secondary)**:
  - Trên cụm AlwaysOn có **Readable Secondary**, khi `DBCC SHRINKFILE` di dời `4 GB` trang LOB khỏi đuôi file trên Primary, các trang cũ ở đuôi file bị đánh dấu là **Versioned Ghost Pages**. Primary **bị khóa cứng không được phép thu hồi vật lý các trang Ghost này cho đến khi mọi Readable Secondary phát lại xong (`Redo`) qua LSN của đợt di dời đó và báo cáo mốc `low_water_mark_for_ghosts` mới về Primary**!
  - Đo trực tiếp ngay thời điểm một bước `4 GB` vừa chạy xong (`4.5 phút`): trên `REPLICA-REPORT-NODE`, `redo_queue_size` đang tồn **`865,996 KB` (`~845 MB`)** và `low_water_mark_for_ghosts` tụt sau Primary; chỉ **90 giây sau** khi `redo_queue_size` rút xuống thấp, `low_water_mark_for_ghosts` đuổi kịp Primary, Ghost Cleanup quét sạch đuôi file và `TRUNCATEONLY` lập tức cắt gọn `4.00 GB` trả về Windows! $\rightarrow$ **XÁC NHẬN 100% H2**.

## 4. Lesson
1. **Dùng bản đồ `GAM` (`248 KB` I/O cho `100 GB` file!) thay vì đoán mò mật độ dữ liệu trước khi Shrink**: Đọc 25–30 trang GAM ở các bội số `k * 511,232` cho biết chính xác có bao nhiêu GB dữ liệu thực cần di dời (ví dụ `58.24 GB` Allocated vs `40.45 GB` Free), từ đó dự tính chính xác lượng Transaction Log phát sinh (`~1.3 – 1.6 GB` Log cho mỗi `1 GB` `.mdf` thu gọn) để đặt trần bảo vệ `.ldf` `0-Autogrow`.
2. **Quy trình chuẩn Shrink dữ liệu LOB trên AlwaysOn có Readable Secondary**:
   - Chia thành từng nấc nhỏ **`3 – 4 GB/bước`** với **`SET DEADLOCK_PRIORITY LOW`** và khóa cứng phạm vi `IF DB_NAME() <> N'<TargetDB>' THROW...`.
   - Ngay sau khi `DBCC SHRINKFILE (File, @NextTargetMB)` hoàn tất việc dời trang: **BẮT BUỘC đặt vòng chờ cho `MAX(redo_queue_size)` trên tất cả Replicas rút xuống `<= 16 MB`** trước, rồi mới gọi **`CHECKPOINT; DBCC SHRINKFILE (File, TRUNCATEONLY);`**!
   - Luôn chừa vùng đệm trống `~15% – 18%` (`35 – 38 GB`) bên trong `.mdf` để Job bảo trì Index đêm khuya khử phân mảnh `IN_ROW` mà không kích hoạt Autogrow ngược trở lại.

## 5. Evidence (Verified & Sanitized)
- Thực thi liên hoàn **23 bước `4 GB`** an toàn tuyệt đối trên Production:
  - File `.mdf` giảm chính xác về đích từ **`337.73 GB` (gốc `347.77 GB`) xuống `235.00 GB`** (`Used = 196.91 GB`, giữ đệm trong `38.09 GB`).
  - Dung lượng trống ổ **`E:\`** trên Primary **tăng gấp hơn 3 lần từ `49.95 GB` (`2.81%`) lên `152.67 GB` (`8.58%`)** (`+102.72 GB` trả về Windows trong ca).
  - File `.ldf` giữ nguyên **`67.13 GB` (`0 MB` Autogrow)**; cả `3/3` AlwaysOn Replicas kết thúc ở trạng thái `SYNCHRONIZED / HEALTHY`, `RedoQ = 0 KB`, `blocked_sessions = 0`, `0` Deadlock lâm sàng.

## 6. Confidence
- **High (`VERIFIED`)**: Được chứng minh trực tiếp qua phép đo `redo_queue_size` + `low_water_mark_for_ghosts` và hoàn thành trọn vẹn 23/23 bước liên tiếp trên Production.

## 7. Limitations
- Nếu trên một Readable Secondary đang có một truy vấn báo cáo treo giữ giao dịch Snapshot hàng giờ, `low_water_mark_for_ghosts` sẽ bị ghim cố định dù `RedoQ = 0 KB`; khi đó vòng lặp chờ Ghost Cleanup sau `6–8` nhịp (`90–120 giây`) phải biết dừng an toàn và kiểm tra `sys.dm_tran_active_snapshot_database_transactions` trên các Replica thay vì lặp vô tận.
