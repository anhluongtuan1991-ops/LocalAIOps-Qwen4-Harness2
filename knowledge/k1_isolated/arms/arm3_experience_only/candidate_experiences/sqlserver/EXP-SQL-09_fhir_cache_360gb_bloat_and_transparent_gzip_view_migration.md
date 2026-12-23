<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-09 — Xử lý DB đệm JSON phình `360 GB` làm nghẽn AlwaysOn Redo & Kiến trúc di trú nén GZIP `COMPRESS()` qua `VIEW` trong suốt thu hồi `+288.7 GB`

- **Experience ID**: `EXP-SQL-09`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: AlwaysOn I/O Contention / LOB JSON Compression (`COMPRESS`/`DECOMPRESS`) / Transparent View Online Migration

## 1. Cue
- Tốc độ đồng bộ AlwaysOn trên một Secondary Replica bị suy giảm dù mạng thông suốt; kiểm tra phát hiện một Database đệm cục bộ lưu chuỗi JSON đồng bộ định kỳ 5 phút/lần mới chạy thời gian ngắn đã phình vọt lên **`360 GB`** và mỗi chu kỳ Job 5 phút chạy mất **`12 – 25 phút`** (`> 2 triệu` lượt đọc đĩa vật lý).

## 2. Context
- Trên `REPLICA-REPORT-NODE`, Database đệm cục bộ `[FHIR_CACHE]` lưu `~24 triệu` phiếu kết quả cận lâm sàng (gồm 2 cột `MasterJson` và `DetailJson` kiểu `NVARCHAR(MAX)`) trên cùng ổ đĩa `E:\` chứa 39 Database AlwaysOn Secondary. Owner yêu cầu: (1) dừng Job đang kẹt và tối ưu Store đồng bộ để đảm bảo chạy xong dưới 5 phút (Zero-Index trên DB nguồn); (2) giải quyết bài toán đầy ổ cứng theo năm bằng nén `COMPRESS()` nhưng **không cần tách 2 cột, chỉ cần các Store/ứng dụng đọc qua `VIEW` thấy nguyên vẹn như cũ là được**.

## 3. Hypotheses
- **H1 (Vì sao DB phình `360 GB`? Có phải do lỗi đồng bộ nhân bản trùng dòng?)**:
  - Kiểm tra `COUNT(*)` so với `COUNT(DISTINCT YeuCauId)` và `sys.allocation_units`: `YeuCauId` là Clustered PK nên **`0` dòng trùng**! Lý do phình `360 GB` là vì `23.9 triệu` dòng lưu JSON văn bản thô Unicode `NVARCHAR(MAX)` không nén (`~12.96 KB/dòng` + 6 Index + phân mảnh trang LOB off-row khi cập nhật).
- **H2 (Vì sao Job 5 phút mất `12 – 25 phút` và đốt `2.1 triệu` trang đĩa vật lý?)**:
  - Trong 7 cảm biến quét thay đổi của `usp_CLS_Sync_Delta5Min`, Cảm biến 6b quét đối chiếu trạng thái hủy khiến SQL Server thực hiện **Full Clustered Scan `20.85 GB` (`2.70 triệu` trang vật lý, mất `464.5 giây`)** mỗi 5 phút, cộng thêm lệch kiểu biến `BIGINT` so với khóa chính `INT` của bảng nguồn!

## 4. Lesson
1. **Tách 2 pha `Covering Index Seek -> #Temp -> LOOP JOIN + FORCESEEK` cho đồng bộ Delta**: Thay vì nối trực tiếp bảng đệm `360 GB` với bảng nguồn trên khoảng 14 ngày, Pha 1 chỉ Seek Index phủ gọn theo `NgayChiDinh` ra `#ActiveCache` (`~160 ms`), Pha 2 đối chiếu bảng nguồn bằng `LOOP JOIN` + `FORCESEEK` với biến khóa chuẩn kiểu `INT` và `OPTION (RECOMPILE)` (`~460 ms`) $\rightarrow$ xóa sổ hoàn toàn cú quét `20.85 GB`!
2. **Kiến trúc Nén GZIP `COMPRESS()` + Filegroup `PAGE` + `VIEW` Đọc Trong Suốt Không Downtime**:
   - `DATA_COMPRESSION = PAGE` không nén sâu được chuỗi JSON `NVARCHAR(MAX)` nằm off-row; phải kết hợp hàm chuẩn **`COMPRESS(CAST(JsonText AS NVARCHAR(MAX)))`** lưu vào cột `VARBINARY(MAX)` trên Filegroup mới `[FG_COMPRESSED]`.
   - Đổi tên bảng cũ sang `*_Legacy` (`< 50 ms`), tạo bảng mới `*_Data` nén, và tạo **`VIEW` mang đúng tên bảng cũ, trả đúng 23 cột nguyên bản** qua `CAST(DECOMPRESS(MasterJson) AS NVARCHAR(MAX))` (hợp nhất `UNION ALL` giữa `_Data` và các dòng chưa di trú ở `_Legacy` trong suốt thời gian chuyển đổi!).
3. **Hai bẫy thực tế phát hiện ngay khi vừa bật di trú nền và cách sửa tức thời**:
   - *Bẫy 1*: Nếu bên trong `VIEW` quên gắn **`WITH (NOLOCK)`** trên bảng `_Data` và `_Legacy`, các câu `SELECT` của ứng dụng đọc qua View sẽ bị khựng chờ khóa khi đụng đúng lô `INSERT/DELETE` của Job di trú nền!
   - *Bẫy 2*: Không dùng `SQL_VARIANT_PROPERTY` để kiểm chứng kiểu dữ liệu cột giải nén của View vì `sql_variant` báo lỗi trên kiểu `NVARCHAR(MAX)`; phải kiểm tra qua `sys.columns` hoặc `sys.dm_exec_describe_first_result_set`.

## 5. Evidence (Verified & Sanitized)
- **Tốc độ Job đồng bộ 5 phút**: Giảm từ **`12 – 25 phút` (`2.1M` physical reads) xuống còn `2.0 – 5.0 giây/chu kỳ`** (`~177` physical reads).
- **Hiệu quả nén GZIP + `PAGE` (`24.02 triệu` phiếu CLS)**: Dung lượng trung bình mỗi dòng giảm từ `12.96 KB` xuống **`2.97 KB`**; tổng dung lượng DB giảm từ **`360 GB` xuống `63.41 GB` (tiết kiệm `-82.4%`)**, trả lại **`+232.6 GB` đến `+288.7 GB`** không gian trống cho ổ đĩa AlwaysOn; truy vấn đọc qua `VIEW` 23 cột chạy chỉ **`1 ms`**, `Redo Queue` toàn cụm AlwaysOn giữ dưới `50 KB` (`39/39 HEALTHY`).

## 6. Confidence
- **High (`VERIFIED`)**: Đã triển khai hoàn chỉnh, di trú xong hơn `24 triệu` bản ghi thực tế và vận hành ổn định qua trọn tuần làm việc.

## 7. Limitations
- Cột đã nén bằng `COMPRESS()` (`VARBINARY(MAX)`) **không thể tìm kiếm chuỗi trực tiếp bên trong nội dung JSON mà không giải nén** (ví dụ `WHERE DetailJson LIKE '%abc%'` qua View sẽ phải giải nén từng dòng thuộc tập lọc). Kiến trúc này chỉ lý tưởng khi mọi truy vấn đều lọc qua các cột khóa/thuộc tính quan hệ bên ngoài (`EncounterId`, `PatientId`, `OrderId`, `OrderDate`, `SyncSeq`) rồi mới giải nén JSON cho vài chục dòng kết quả cuối.
