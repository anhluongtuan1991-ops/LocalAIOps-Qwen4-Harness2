---
name: sqlserver-lob-storage-compression-and-shrink
description: "Phân tích dung lượng LOB (ntext/image/MAX), chụp X-quang bản đồ GAM không quét bảng, thiết kế nén GZIP COMPRESS() trong suốt qua VIEW và thu gọn file dữ liệu lớn (Stepped DBCC SHRINKFILE) an toàn trên cụm AlwaysOn — dùng khi DB phình hàng trăm GB gây cạn ổ đĩa."
---

# sqlserver-lob-storage-compression-and-shrink — Xử lý Phình Dữ liệu LOB, Nén Trong Suốt & Shrink An toàn trên AlwaysOn

## 1. Nhận diện vấn đề
Trong các hệ thống bệnh án điện tử, chữ ký số, lưu trữ FHIR/JSON và quản lý tài liệu, `90% – 99.5%` dung lượng ổ cứng thường không nằm ở các cột số/chuỗi thông thường (`IN_ROW_DATA` chỉ vài trăm MB), mà tập trung hoàn toàn ở các trang **`LOB_DATA`** (`ntext`, `image`, `nvarchar(max)`, `varbinary(max)`).

Khi ổ đĩa dữ liệu (`E:\`) chỉ còn trống `< 3% – 5%`, các cách làm ngây thơ sẽ dẫn tới thảm họa:
- Chạy một lệnh `DELETE` hàng triệu dòng LOB không chia lô $\rightarrow$ nổ tung file `.ldf` và khóa cứng bảng hàng giờ.
- Chạy một lệnh `DBCC SHRINKDATABASE` hoặc `DBCC SHRINKFILE` giảm thẳng `100 GB` trong một lần $\rightarrow$ chạy hàng chục tiếng không xong, gây Deadlock với người dùng, làm tràn hàng đợi AlwaysOn `Redo Queue` hoặc dừng đột ngột chỉ giảm được `1 MB` mà không hiểu vì sao!

## 2. Khảo sát cấu trúc vật lý nhanh không gây tải I/O
1. **Phân tách `IN_ROW_DATA` vs `LOB_DATA` qua metadata (`< 50 ms`)**:
   - Truy vấn `sys.allocation_units au` nối `sys.partitions p`, `sys.objects o`, `sys.indexes i` và `sys.filegroups fg`: tách rõ bảng nào, Filegroup nào đang chiếm hàng trăm GB ở `au.type_desc = 'LOB_DATA'` so với `'IN_ROW_DATA'`.
   - Kiểm tra kiểu cột trong `sys.columns`: phân biệt kiểu cũ `ntext`/`text`/`image` với kiểu mới `nvarchar(max)`/`varbinary(max)`.
2. **Chụp X-quang bản đồ cấp phát đuôi file bằng trang `GAM` (`< 300 KB` I/O, `0` quét bảng!)**:
   - Mỗi trang **GAM (Global Allocation Map)** trong SQL Server quản lý đúng **`64,000` Extents = `511,232` trang = `~3.90 GB`** (nằm ở `page_id = 2`, và lặp lại ở mỗi bội số `k * 511232`).
   - Đọc vài chục trang GAM ở nửa cuối file bằng `DBCC PAGE (DbName, FileId, GamPageId, 3) WITH TABLERESULTS` chỉ tốn vài trăm kilobyte đọc RAM, cho phép tính chính xác đến từng MB: **bao nhiêu GB ở vùng đuôi file đã trống sẵn (`NOT ALLOCATED`) và bao nhiêu GB là dữ liệu thực (`ALLOCATED`) sẽ phải di dời (và sinh bao nhiêu GB Transaction Log)** khi Shrink!

## 3. Hai chiến lược giải phóng dung lượng bền vững

### Chiến lược A — Nén luồng GZIP `COMPRESS()` + Filegroup `PAGE` + `VIEW` giải nén trong suốt (Giảm `75% – 85%` dung lượng JSON/XML/Text mà không sửa code đọc)
Khi dữ liệu JSON/XML/Văn bản y tế bắt buộc phải lưu giữ lâu dài không được xóa:
- *Giới hạn của `DATA_COMPRESSION = PAGE`*: Nén `PAGE` của SQL Server rất hiệu quả cho `IN_ROW_DATA`, nhưng **không nén sâu các chuỗi LOB lớn nằm ngoài trang (`off-row LOB`)**.
- *Kiến trúc chuẩn*:
  1. Tạo Filegroup mới `[FG_COMPRESSED]` (có thể đặt trên ổ đĩa còn rộng) và bảng vật lý `dbo.<TableName>_Data` giữ đúng cấu trúc khóa/cột tra cứu với `DATA_COMPRESSION = PAGE`, riêng các cột JSON/Text lớn đổi kiểu sang `VARBINARY(MAX)` để lưu giá trị nén GZIP bằng hàm chuẩn `COMPRESS(CAST(@Json AS NVARCHAR(MAX)))`.
  2. Đổi tên bảng cũ sang `dbo.<TableName>_Legacy` (metadata `< 50 ms`) và dựng ngay **`VIEW dbo.<TableName>`** mang đúng tên bảng cũ, đúng 100% tên và kiểu dữ liệu các cột gốc thông qua `CAST(DECOMPRESS(ColCompressed) AS NVARCHAR(MAX)) AS ColName` kèm `WITH (NOLOCK)` (nếu các Store đọc hiện hữu dùng cơ chế không khóa).
     - *Lưu ý kiểm định kiểu cột của View*: Không dùng `SQL_VARIANT_PROPERTY` để kiểm tra cột `NVARCHAR(MAX)` vì `sql_variant` không hỗ trợ kiểu `MAX` (sẽ báo lỗi); phải kiểm tra qua `sys.columns` hoặc `sys.dm_exec_describe_first_result_set`!
  3. Cập nhật luồng ghi/đồng bộ mới ghi thẳng dạng `COMPRESS(...)` vào bảng `_Data`, đồng thời chạy tiến trình nền di trú cuốn chiếu từng lô nhỏ (`2,000 – 5,000` dòng/lô) từ `_Legacy` sang `_Data`, có kiểm tra hàng đợi AlwaysOn `RedoQ` giữa mỗi lô. Khi `_Legacy` cạn về `0`, rút gọn View trỏ đơn bảng `_Data`, `DROP TABLE _Legacy` và thu hồi không gian file cũ.

### Chiến lược B — Xóa dữ liệu hết hạn theo lô nhỏ & `DBCC SHRINKFILE` cuốn chiếu an toàn trên cụm AlwaysOn
Khi được Owner phê duyệt dọn dữ liệu lịch sử/tạm đã hết hạn (sau khi **đã chạy Full Backup an toàn và xác minh file Backup hợp lệ**):
1. **Xóa/Làm rỗng LOB theo lô nhỏ (`Batch Delete / NULL-out`)**:
   - Thực hiện theo lô `1,000 – 5,000` dòng dựa trên khóa chính `PRIMARY KEY`, nghỉ ngắn hoặc kiểm tra `sys.dm_db_log_space_usage` và hàng đợi AlwaysOn `SendQ`/`RedoQ` sau mỗi đợt để `.ldf` không vượt trần cấp phát sẵn và không gây khóa leo thang (`Lock Escalation` xảy ra quanh ngưỡng `~5,000` khóa dòng!).
2. **Giải mã hiện tượng `DBCC SHRINKFILE` trang LOB trên AlwaysOn "chạy xong nhưng file không giảm MB nào"**:
   - *Nguyên lý cực kỳ quan trọng*:
     - Thứ nhất, trang `LOB_DATA` (`ntext`/`MAX`) không có con trỏ ngược về dòng cha, nên mỗi đợt di dời trang LOB ở cuối file đòi hỏi SQL Server quét cây để cập nhật con trỏ LOB (chậm hơn nhiều so với di dời trang dữ liệu thường và sinh khoảng `~1.3 – 1.6 GB` Transaction Log cho mỗi `1 GB` dữ liệu LOB đặc bị dời).
     - Thứ hai, trên cụm AlwaysOn có **Readable Secondary** (hoặc bật `RCSI`), các trang LOB vừa được dời khỏi đuôi file chưa bị thu hồi vật lý ngay mà trở thành **Versioned Ghost Pages**. Primary **bị chặn không cho dọn các trang Ghost này cho tới khi tất cả các Readable Secondary thực thi xong (`Redo`) đến LSN đó và nâng mốc `low_water_mark_for_ghosts` trả về Primary**!
     - Do đó, nếu kiểm tra kích thước file ngay 1 giây sau khi `DBCC SHRINKFILE` kết thúc (khi `RedoQ` trên Secondary vẫn còn vài trăm MB), file vẫn giữ nguyên kích thước cũ khiến kịch bản tưởng nhầm là "không thể shrink thêm"!
3. **Thuật toán Stepped Shrink 6 Chốt Bảo vệ (`3 – 4 GB / bước`)**:
   - **Chốt 1 (Khóa phạm vi DB)**: Kết nối thẳng vào đúng DB đích và mở đầu mọi batch bằng `IF DB_NAME() <> N'<TargetDB>' THROW 50001, 'WRONG DB SCOPE', 1;`.
   - **Chốt 2 (`SET DEADLOCK_PRIORITY LOW`)**: Đảm bảo nếu đụng bất kỳ giao dịch lâm sàng/nghiệp vụ nào, SQL Server luôn hy sinh bước di dời trang của Shrink chứ không bao giờ giết giao dịch người dùng.
   - **Chốt 3 (Kiểm tra Blocking & Bảo trì)**: Dừng nếu phát hiện có `ALTER INDEX` / `BACKUP` đang chạy hoặc có phiên người dùng đang bị block `> 5 giây`.
   - **Chốt 4 (Trần an toàn `.ldf` `0-Autogrow`)**: Kiểm tra `used_log_space` trước mỗi bước `4 GB`; nếu gần chạm ngưỡng an toàn (chừa tối thiểu `15 – 20%` `.ldf` cho giao dịch sản xuất), tạm dừng chờ Job `BACKUP LOG` định kỳ xả sạch `.ldf` rồi mới đi bước tiếp.
   - **Chốt 5 (Xả `RedoQ` cho `low_water_mark_for_ghosts` + `CHECKPOINT` + `TRUNCATEONLY`)**: Ngay sau mỗi bước `DBCC SHRINKFILE (File, @NextTargetMB)`, **chờ cho `max(redo_queue_size)` trên mọi Replica rút xuống `< 16 MB`**, sau đó chạy `CHECKPOINT; DBCC SHRINKFILE (File, TRUNCATEONLY);` để cắt đứt gọn phần đuôi vừa dời trả ngay về HĐH Windows!
   - **Chốt 6 (Giữ vùng đệm `Free Inside Cushion`)**: Không bao giờ ép `.mdf` sát khít `100%` `UsedSpace`! Luôn chừa lại `15% – 20%` không gian trống bên trong file để hệ thống tăng trưởng tự nhiên và chạy bảo trì Index ban đêm mà không phải Autogrow lại.

## 4. Tác dụng phụ và hậu kiểm bắt buộc
- `DBCC SHRINKFILE` di chuyển trang từ cuối file nhét vào các lỗ trống đầu file theo thứ tự ngược nên **chắc chắn gây phân mảnh logic trên các B-Tree `IN_ROW_DATA`**. Sau khi hoàn tất Shrink, lên lịch chạy `ALTER INDEX ... REORGANIZE` (hoặc để Job bảo trì Index đêm khuya xử lý trong vùng đệm đã chừa sẵn) cho các bảng `IN_ROW` quan trọng.
- Kiểm tra xác nhận sau cùng: `3/3` (hoặc toàn bộ) Replica ở trạng thái `SYNCHRONIZED / HEALTHY`, `RedoQ = 0 KB`, `blocked_sessions = 0` và dung lượng trống ổ đĩa tăng khớp đúng số GB đã cắt.
