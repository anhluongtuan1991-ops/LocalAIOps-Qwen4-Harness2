---
name: sqlserver-index-and-statistics-architecture
description: "Khảo sát bất đối xứng Index, đánh giá hiệu quả sử dụng Index (Reads vs Writes), thiết kế chỉ mục phủ/lọc và quản trị bảo trì Index/Statistics an toàn — dùng khi được phép quy hoạch Index hoặc kiểm toán lỗi bảo trì Index/Statistics."
---

# sqlserver-index-and-statistics-architecture — Kiến trúc Index, Statistics & Bảo trì An toàn

## 1. Nhận diện vấn đề
Hai sai lầm đối lập thường gặp nhất về Index trong vận hành thực tế là:
1. **Giả định mù quáng về sự tồn tại của Index**: lập trình viên thấy bảng `CarePlan_Diagnosis` có Index trên `IdentityId` nên viết truy vấn y hệt trên bảng anh em `CarePlan_Assessment` mà không kiểm tra `sys.indexes`, dẫn tới bảng sau bị quét `Full Clustered Scan` 8 luồng mỗi lần gọi.
2. **Làm theo mù quáng gợi ý `Missing Index` của SQL Server**: tạo hàng chục Index trùng lặp kèm `INCLUDE` 25 cột rộng, làm phình gấp 3 dung lượng DB, nhân bội thời gian ghi `INSERT/UPDATE/DELETE` và làm nghẽn hàng đợi đồng bộ AlwaysOn AG.

## 2. Xây dựng và kiểm tra giả thuyết
- **H1 — Bất đối xứng Index giữa các bảng cùng phân hệ**: bảng đích thiếu hoàn toàn Index phụ (chỉ có Clustered PK `ID` hoặc là `HEAP` `index_id = 0`).
- **H2 — Thứ tự cột khóa Index sai nguyên tắc `Equality -> Inequality -> Sort`**: Index `(CreatedAt, DeptId)` không thể Seek hiệu quả cho truy vấn `WHERE DeptId = @d AND CreatedAt >= @t` (phải là `(DeptId, CreatedAt)`).
- **H3 — Gánh nặng ghi thừa (`Over-Indexing / Dead Indexes`)**: bảng giao dịch có 12 Index nhưng 7 Index có `user_seeks = 0, user_scans = 0, user_lookups = 0` suốt nhiều tuần trong khi `user_updates` lên tới hàng chục triệu lượt.
- **H4 — Bão Transaction Log do Job bảo trì Index cũ (`DBCC DBREINDEX` / Full `REBUILD` cứng nhắc)**: Job cuối tuần rebuild toàn bộ bảng bất kể mức độ phân mảnh, sinh hàng chục GB Transaction Log trong 1 giao dịch nguyên tử làm phình `.ldf` và dồn hàng đợi AlwaysOn `RedoQ`.
- **H5 — Histogram lỗi thời trên cột khóa tăng dần (`Ascending Key Problem`)**: các dòng vừa chèn trong ngày nằm ngoài bước cuối cùng (`RANGE_HI_KEY`) của Histogram, khiến CE ước lượng thấp số dòng mới.

## 3. Lựa chọn DMV và kiểm chứng dữ liệu
- **Kiểm tra cấu trúc Index thực tế trên bảng**:
  - Kết hợp `sys.indexes`, `sys.index_columns`, `sys.columns`, `sys.partitions` và `sys.allocation_units` để lấy đầy đủ: loại Index (`HEAP`, `CLUSTERED`, `NONCLUSTERED`), danh sách cột khóa (`key_ordinal` + `ASC/DESC`), danh sách cột `INCLUDE`, `filter_definition`, `data_compression_desc`, số dòng và dung lượng `MB/GB`.
- **Đánh giá tỷ lệ Đọc / Ghi của Index**:
  - `sys.dm_db_index_usage_stats` (`user_seeks`, `user_scans`, `user_lookups`, `user_updates`, `last_user_seek`).
  - *Bẫy bắt buộc phải kiểm tra*: Số liệu `dm_db_index_usage_stats` **bị xóa trắng mỗi khi SQL Server khởi động lại** (kiểm tra `sqlserver_start_time` trong `sys.dm_os_sys_info`!) và trên cụm AlwaysOn AG, một Index có `0` lượt đọc trên `Primary` có thể lại đang phục vụ hàng triệu lượt đọc báo cáo trên **Readable Secondary**! Tuyệt đối không đề xuất xóa Index nếu chưa đối chiếu `dm_db_index_usage_stats` trên **tất cả các Readable Replicas** qua ít nhất một chu kỳ nghiệp vụ đầy đủ (tuần/tháng/quý).
- **Đo phân mảnh và mật độ trang có kiểm soát**:
  - Dùng `sys.dm_db_index_physical_stats(DB_ID(), @ObjectId, NULL, NULL, 'LIMITED')` (chế độ `'LIMITED'` chỉ quét tầng cha trên mức lá của B-Tree nên nhanh hơn hàng trăm lần và ít tốn I/O hơn `'SAMPLED'` / `'DETAILED'`). Lưu ý: với dữ liệu `LOB_DATA` (`ntext`, `image`, `MAX`), `ALTER INDEX ... REBUILD` thông thường không thu gọn không gian LOB rỗng như nhiều người lầm tưởng; cần hiểu rõ phân bổ `sys.allocation_units`.

## 4. Nguyên tắc thiết kế & đề xuất Index dựa trên bằng chứng
1. **Kiểm tra chính sách môi trường trước tiên**: nếu database thuộc phạm vi đóng băng schema (`Zero-Index Policy`), dừng ngay hướng tạo Index và chuyển sang kỹ năng `sqlserver-zero-index-query-tuning`.
2. **Gộp Index (`Index Consolidation`) thay vì chồng thêm Index lẻ**: trước khi đề xuất Index mới `(A, B) INCLUDE (C)`, kiểm tra xem đã có Index `(A, B, D)` hoặc Index `(A)` ít dùng nào có thể mở rộng an toàn hay chưa.
3. **Thứ tự cột chuẩn**:
   - Đưa các cột lọc bằng (`=`) có độ chọn lọc phối hợp tốt lên trước, tiếp theo là cột khoảng (`>`, `<`, `BETWEEN`) hoặc cột `ORDER BY` / `GROUP BY` để triệt tiêu cả phép quét lẫn toán tử `Sort`.
   - Tuyệt đối không đưa cột rộng `NVARCHAR(MAX)` / `VARBINARY(MAX)` vào `INCLUDE` trừ trường hợp đặc biệt có tính toán kỹ dung lượng.
4. **Filtered Index có tham số**: cẩn trọng khi tạo Filtered Index `WHERE IsActive = 1` nếu các Stored Procedure truy vấn bằng biến `WHERE IsActive = @IsActive` — không có `OPTION (RECOMPILE)`, SQL Optimizer sẽ **từ chối dùng Filtered Index** vì Plan Cache phải đúng cho cả `@IsActive = 0`!

## 5. Bảo trì Index & Statistics an toàn trên hệ thống 24/7
- **Ưu tiên `UPDATE STATISTICS` trước khi nghĩ tới `REBUILD`**:
  - Trên ổ SSD/NVMe hiện đại, phân mảnh vật lý `20% – 40%` hiếm khi là nguyên nhân làm một truy vấn OLTP chậm từ `5 ms` lên `10 giây`; `95%` trường hợp đột biến hiệu năng sau tăng trưởng dữ liệu là do **Statistics cũ làm đổi Execution Plan**, chỉ cần `UPDATE STATISTICS Schema.Table (IndexOrStatName) WITH FULLSCAN` (hoặc tỷ lệ mẫu phù hợp) — nhẹ hơn, không khóa bảng và gần như không tốn Transaction Log!
- **Ngưỡng bảo trì thông minh (theo chuẩn Ola Hallengren)**:
  - Chỉ bảo trì các bảng có `page_count >= 1000` (bảng nhỏ `< 8 MB` rebuild là vô nghĩa).
  - Phân mảnh `10% – 30%`: `ALTER INDEX ... REORGANIZE` (chạy online tự nhiên, dừng giữa chừng không mất công đã làm, chia nhỏ giao dịch không làm nổ `.ldf`).
  - Phân mảnh `> 30%` (khi thực sự cần tăng mật độ trang `avg_page_space_used_in_percent` để tiết kiệm Buffer Pool): dùng `ALTER INDEX ... REBUILD WITH (ONLINE = ON (WAIT_AT_LOW_PRIORITY (MAX_DURATION = 1 MINUTES, ABORT_AFTER_WAIT = SELF)), SORT_IN_TEMPDB = ON, MAXDOP = 2)` trên bản Enterprise, kiểm tra trước dung lượng trống trong `.mdf`, `TempDB`, `.ldf` và hàng đợi AlwaysOn `RedoQ`. Tuyệt đối loại bỏ lệnh cổ điển `DBCC DBREINDEX` (luôn khóa cứng bảng offline!).

## 6. Kiểm chứng trước và sau
- Trước khi tạo/sửa Index: kiểm tra dung lượng bảng, số dòng, chế độ Edition (`SERVERPROPERTY('EngineEdition')` để biết có hỗ trợ `ONLINE = ON` hay không), dung lượng trống filegroup đích và `.ldf`.
- Sau khi tạo Index hoặc cập nhật Statistics: kiểm tra lại Execution Plan mới (`Seek` đúng Index, giảm `Logical Reads`, không làm thoái hóa các câu lệnh ghi hoặc truy vấn lân cận).
