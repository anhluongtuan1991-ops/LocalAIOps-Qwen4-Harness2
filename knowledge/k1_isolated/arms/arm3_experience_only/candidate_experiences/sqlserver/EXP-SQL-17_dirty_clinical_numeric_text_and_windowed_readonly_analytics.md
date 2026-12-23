<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-17 — Xử lý bẫy dữ liệu số bẩn trên cột văn bản xét nghiệm (`Conversion failed`) và tối ưu truy vấn cửa sổ trượt 7 ngày Read-Only

- **Experience ID**: `EXP-SQL-17`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Read-Only Clinical/Analytical T-SQL / Dirty Numeric Text Parsing / SARGable Window Filtering

## 1. Cue
- Yêu cầu viết hoặc hoàn thiện câu truy vấn chỉ đọc tìm giá trị nhỏ nhất/lớn nhất (`MIN`/`MAX`) của một chỉ số xét nghiệm (ví dụ Creatinin nền thấp nhất trong cửa sổ 7 ngày lùi về quá khứ) và tìm hồ sơ thực tế có cả kết quả bình thường lẫn bất thường để kiểm thử công thức cảnh báo.

## 2. Context
- Trong cơ sở dữ liệu HIS/LIS, cột lưu kết quả xét nghiệm (`ResultValue`) phải dùng kiểu `NVARCHAR` để chứa được cả kết quả định lượng lẫn định tính. Bảng chi tiết kết quả chứa hàng chục triệu dòng và danh mục dịch vụ phân cấp cây 3–4 tầng (`ParentServiceId`).

## 3. Hypotheses
- **H1**: Có thể lọc `ServiceName LIKE N'%Creatinin%'` rồi dùng `MIN(CAST(ResultValue AS FLOAT))` trực tiếp.
  - *Kiểm tra thực tế mẫu dữ liệu*: Bác bỏ ngay H1! Trong cột `ResultValue` của cùng một mã xét nghiệm định lượng luôn tồn tại các chuỗi đặc biệt do máy xét nghiệm hoặc kỹ thuật viên trả về: dấu so sánh ngưỡng phát hiện (`"< 0.2"`, `"> 1500"`), dấu phẩy thập phân kiểu châu Âu/Việt Nam (`"82,5"`), khoảng trắng ẩn, hoặc ghi chú (`"Mẫu tán huyết"`, `"Đang chạy lại"`). Dùng `CAST` hoặc `CONVERT` thường sẽ làm câu truy vấn nổ lỗi `Error 8114 / 245: Error converting data type nvarchar to float` ở một thời điểm ngẫu nhiên tùy thứ tự thực thi của Execution Plan!
  - Ngoài ra, trong T-SQL thứ tự đánh giá biểu thức ở `WHERE` **không được đảm bảo tuần tự từ trái sang phải**: ngay cả khi viết `WHERE ISNUMERIC(ResultValue) = 1 AND CAST(ResultValue AS FLOAT) > 0`, SQL Optimizer vẫn có thể đẩy phép `CAST` xuống chạy trước `ISNUMERIC` (hoặc `ISNUMERIC('1,2e3')` / `ISNUMERIC('$')` trả `1` nhưng `CAST` thất bại)!

## 4. Lesson
1. **Luôn dùng `TRY_CAST` / `TRY_CONVERT` kết hợp chuẩn hóa chuỗi cho mọi cột văn bản chứa số tự do**:
   - Biểu thức an toàn không bao giờ gãy lỗi runtime:
     `TRY_CAST(REPLACE(LTRIM(RTRIM(TRANSLATE(ResultValue, N'<>', N'  '))), N',', N'.') AS FLOAT)` (hoặc kiểm tra chặt định dạng nếu dấu `<`/`>` mang ý nghĩa cận lâm sàng cần xử lý riêng theo yêu cầu bác sĩ!).
2. **Cô lập danh sách `ServiceId` danh mục nhỏ gọn trước khi chạm bảng kết quả hàng chục triệu dòng**:
   - Duyệt cây danh mục `DM_Service` (chỉ vài nghìn dòng) lấy ra tập `ServiceId` của chỉ số cần tìm trước, kết hợp chặn SARGable theo `OrderTime >= @FromDate AND OrderTime < @ToDate` trên bảng phiếu yêu cầu rồi mới nối vào bảng chi tiết kết quả, tránh quét toàn bộ lịch sử xét nghiệm nhiều năm.

## 5. Evidence (Verified & Sanitized)
- Truy vấn Read-Only chạy sạch `100%` không tạo bảng vật lý, không văng lỗi ép kiểu trên dữ liệu thực tế nhiều tháng, trích xuất chính xác giá trị Creatinin thấp nhất trong cửa sổ 7 ngày và tìm ra tập hồ sơ đối chứng có đủ cả trạng thái bình thường (`IsAbnormal = 0`) xen kẽ bất thường (`IsAbnormal = 1`) phục vụ kiểm thử thuật toán cảnh báo.

## 6. Confidence
- **High (`VERIFIED`)**: Kiểm chứng trực tiếp trên dữ liệu xét nghiệm thực tế đa dạng định dạng.

## 7. Limitations
- Việc lược bỏ ký tự `<` hoặc `>` (ví dụ biến `"< 0.2"` thành `0.2`) là xấp xỉ cận trên của ngưỡng phát hiện máy; đối với các thuật toán y khoa/tài chính đòi hỏi phân biệt nghiêm ngặt giữa `= 0.2` và `< 0.2`, phải tách thêm cột cờ ` InequalityOperator` (`'<'`, `'>'`, `'='`) trả kèm giá trị số để tầng nghiệp vụ xử lý minh bạch.
