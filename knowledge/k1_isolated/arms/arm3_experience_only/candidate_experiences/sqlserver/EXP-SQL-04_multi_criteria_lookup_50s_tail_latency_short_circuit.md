<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-04 — Khử độ trễ đuôi `50 giây` trên thủ tục tra cứu tài khoản đa tiêu chí qua 2 vòng tinh chỉnh Zero-Index (`Index-First Short-Circuit` & Kiểm tra ASCII `BIN2`)

- **Experience ID**: `EXP-SQL-04`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Zero-Index Tuning / Tail-Latency (`p99`) / Multi-Criteria Lookup / Collation Safety

## 1. Cue
- Một thủ tục tìm kiếm tài khoản đa năng (`@username` có thể là Mã hồ sơ, CCCD, Mã nhân viên hoặc Số điện thoại) có thời gian chạy trung bình toàn cục khá thấp (`180 – 380 ms`), nhưng vẫn xuất hiện các lượt đăng nhập thực tế bị treo **`42 – 50 giây`** làm người dùng văng lỗi sai/quá hạn đăng nhập.

## 2. Context
- Thủ tục `usp_Account_Find(@username NVARCHAR(50))` phục vụ cổng đăng nhập tập trung. Quy định vận hành không cho phép tạo thêm Index mới trên bảng danh mục bệnh nhân (`~228,725` trang = `1.79 GB`). Ở vòng tối ưu V1, DBA đã tách các nhánh tìm kiếm và khử `CONVERT_IMPLICIT`, giúp thời gian trung bình giảm tốt, nhưng vài ngày sau hệ thống vẫn ghi nhận một mã định danh bệnh nhân chuẩn mất `50 giây`!

## 3. Hypotheses
- **H1**: Mã tài khoản bị chậm `50 giây` là một số điện thoại hiếm buộc phải quét cột `Phone` không có Index.
  - *Kiểm tra thực tế mã tài khoản gặp sự cố*: Bác bỏ H1! Mã đó chính là **`PatientCode` chuẩn (8 chữ số)** — vốn đã được Bước 1A tìm thấy ngay lập tức qua Index `IX_Patient_Code` chỉ với **`3` trang đọc trong `0.18 ms`**!
- **H2 (Khiếm khuyết logic không đoản mạch ở V1)**: Dù Bước 1A đã tìm thấy đúng bệnh nhân qua `PatientCode` (`3` trang), mã V1 vẫn **chạy tiếp không điều kiện** Bước 3 (quét toàn bộ `228,725` trang bảng bệnh nhân để tìm xem chuỗi đó có trùng `Phone` hay `LegacyId` của ai khác không!), và với nhân viên đăng nhập bằng `StaffCode` (chỉ `2` trang đọc trên bảng `Staff`), V1 cũng quét hết `228,725` trang bảng bệnh nhân *trước* khi kiểm tra bảng `Staff`! Khi máy chủ đích đang bị tụt `PLE`, cú quét thừa `228,725` trang này biến thành `176,350` lượt đọc đĩa vật lý mất `42.85 – 50 giây`! $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Đừng bao giờ tự mãn với `avg_ms` khi tối ưu thủ tục đăng nhập/tra cứu**: Phải kiểm tra `max_elapsed_time` (`p99`/`max`) và tự hỏi: *"Khi nhánh tìm kiếm chính đã trúng Index Seek, code có vô tình chạy tiếp nhánh quét bảng không có Index ở phía dưới không?"*
2. **Mẫu `Index-First Short-Circuit` (Đoản mạch ưu tiên Index)**: Đặt toàn bộ các phép `Index Seek` siêu nhẹ (`PatientCode` ~3 trang, `NationalId` ~3 trang, `StaffCode` ~2 trang) lên **Stage 1**. Chỉ khi **cả 3 phép Index Seek này đều không khớp ai** (`NOT EXISTS (SELECT 1 FROM #RawIds) AND @MatchedByStaffCode = 0`), mới bước sang **Stage 2** quét song song các cột chưa có Index (`Phone`, `LegacyId`)!
3. **Bẫy mất ký tự Unicode khi ép `NVARCHAR -> VARCHAR` dưới Collation `CI_AS`**: Để khử `CONVERT_IMPLICIT` khi so với cột `VARCHAR(30)`, nếu chỉ kiểm tra `CAST(CAST(@Key AS VARCHAR(50)) AS NVARCHAR(50)) = @Key` dưới collation không phân biệt dấu/hoa thường, các ký tự lạ bị biến thành `'?'` hoặc ký tự gần giống có thể gây sai lệch. Phải đối chiếu khứ hồi dưới collation nhị phân **`COLLATE Latin1_General_100_BIN2`** để bảo đảm `100%` không mất bit dữ liệu nào trước khi ép sang biến `VARCHAR` đúng độ dài cột.

## 5. Evidence (Verified & Sanitized)
- **Trước bản V2**: Lượt tìm kiếm theo `PatientCode` hoặc `StaffCode` khi Buffer Pool lạnh tốn `236,398` logical reads (`176,350` physical reads), kéo dài **`42.85 – 50.0 giây`**.
- **Sau bản V2 (Zero-Index)**: Toàn bộ lượt đăng nhập bằng `PatientCode`, `NationalId` và `StaffCode` giảm từ `10 – 50 giây` xuống **`< 5 ms` (`15 – 45` logical reads, `0` quét đĩa)**; vẫn bảo toàn nguyên vẹn chốt kiểm tra `AMBIGUOUS` cho trường hợp nhiều người trong gia đình dùng chung 1 số điện thoại. Đạt nghiệm thu chính thức qua trọn tuần vận hành.

## 6. Confidence
- **High (`VERIFIED`)**: Trải qua thực tế phát hiện thiếu sót của V1 trên Production, tái hiện chính xác bằng chứng đọc đĩa và xác minh dứt điểm ở V2.

## 7. Limitations
- Đoản mạch `Stage 1 -> Stage 2` chỉ hợp lệ khi quy tắc nghiệp vụ xác định các định danh có Index (`PatientCode`, `NationalId`, `StaffCode`) là khóa định danh chính tắc không cần gộp chung với kết quả tìm mờ trên cột `Phone`. Nếu một chuỗi đầu vào vừa có thể là `PatientCode` của người A vừa là `Phone` của người B (ví dụ định dạng độ dài trùng nhau), cần kiểm tra quy tắc độ dài/tiền tố số điện thoại (`0...`, `+84...`, 10 chữ số) trước khi đoản mạch.
