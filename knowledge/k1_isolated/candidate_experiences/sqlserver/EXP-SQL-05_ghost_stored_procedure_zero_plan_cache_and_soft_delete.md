<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-05 — Phát hiện hội chứng "Thủ tục Bóng ma" (`0%` Plan Cache) và bóc tách lỗi lộ bản ghi xóa mềm nhờ kiểm định `EXCEPT` không đè bản gốc

- **Experience ID**: `EXP-SQL-05`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Plan Cache Stability / Recompilation / Soft-Delete Equivalence Verification

## 1. Cue
- Một Stored Procedure được ứng dụng gọi với tần suất rất lớn (`> 100,000` lượt/ngày) nhưng lại biến mất hoặc chỉ có `execution_count` rất nhỏ trong `sys.dm_exec_procedure_stats`, đồng thời khi chạy đối soát `EXCEPT` giữa bản cũ và bản tối ưu lại xuất hiện một tập dòng chênh lệch.

## 2. Context
- Thủ tục `usp_EMR_RecordDashboard` trên `REPLICA-EMR-NODE` phục vụ màn hình tổng quan hồ sơ bệnh án (`> 140,000` lượt gọi/ngày). Owner yêu cầu tối ưu nhưng đặt điều kiện nghiêm ngặt: *"Không được thay thế Store cũ trước khi đối chiếu dữ liệu giữa bản cũ và bản tối ưu"*.

## 3. Hypotheses
- **H1 (Vì sao vắng mặt trong `dm_exec_procedure_stats`?)**: Thủ tục ít được gọi. $\rightarrow$ *Bác bỏ: đo thực tế lưu lượng gọi rất cao, nhưng cấu trúc tùy chọn phiên/bảng tạm bên trong làm Plan bị hủy và biên dịch lại liên tục (`0%` Plan Reuse — "Ghost Store"), tốn `31 – 47 ms` CPU mỗi lần chạy.*
- **H2 (Vì sao đối soát `EXCEPT` giữa bản cũ và bản tối ưu không bằng `0` ở lượt kiểm thử đầu?)**: Bản tối ưu mới viết bị sót dữ liệu!
  - *Truy vết từng dòng nằm trong tập `#Old EXCEPT #New`*: Phát hiện toàn bộ các dòng mà bản cũ trả dư ra đều là **các bản ghi ghi chú đã bị người dùng xóa mềm (`IsDeleted = 1`)** do một nhánh nối phụ trong bản gốc quên lọc `IsDeleted = 0`! $\rightarrow$ *Chứng minh đây là lỗi rò rỉ dữ liệu xóa mềm của bản cũ chứ không phải lỗi thiếu dữ liệu của bản mới.*

## 4. Lesson
1. **Nhận diện "Ghost Stored Procedure"**: Khi đánh giá tải hệ thống qua `dm_exec_procedure_stats`, các thủ tục bị recompile mỗi lần gọi sẽ liên tục reset `execution_count` về `1`, khiến chúng lọt lưới nếu chỉ sắp xếp theo `total_worker_time` tích lũy trong cache! Phải kiểm tra thêm `cached_time` mới bất thường, `usecounts = 1` lặp lại trong `dm_exec_cached_plans` hoặc Query Store.
2. **Giá trị kép của kiểm định song song không ghi đè (`Side-by-Side Non-Destructive Testing`)**: Khi `EXCEPT` trả về khác `0`, không được vội vàng sửa bản mới cho "giống cái sai của bản cũ", cũng không được tự ý áp bản mới làm đổi kết quả âm thầm. Phải truy xuất chính xác bản ghi chênh lệch, chứng minh bản chất nghiệp vụ (ví dụ `IsDeleted = 1`) và báo cáo để Owner ra quyết định phê duyệt.

## 5. Evidence (Verified & Sanitized)
- **Trước tối ưu**: `0%` tái sử dụng Plan Cache ổn định, tốn `31 – 47 ms` CPU/lần, `12,474` trang đọc và `21.2 MB` Memory Grant; lộ bản ghi có `IsDeleted = 1`.
- **Sau tối ưu (kiểm chứng qua `227,146` lượt gọi thực tế trên Production)**: Toàn bộ `227,146` lượt gọi dùng chung **1 Execution Plan duy nhất (`100%` Plan Caching)**; thời gian trung bình còn **`17.08 ms`**, CPU giảm **`-86%` (`5.54 ms`)**, trang đọc giảm **`-81.2%` (`2,351` trang)**, Memory Grant giảm **`-94.8%` (`1.1 MB`)**.

## 6. Confidence
- **High (`VERIFIED`)**: Xác nhận trực tiếp qua `usecounts` / `execution_count = 227,146` trên Production sau triển khai.

## 7. Limitations
- Việc giữ chung 1 Execution Plan duy nhất rất tốt cho các Store truy vấn theo khóa hồ sơ đơn lẻ (`@EncounterId` có kích thước tập dòng đồng đều `1 – 200` dòng); ngược lại với các Store báo cáo có phạm vi ngày biến thiên từ `1 ngày` đến `5 năm`, việc ép giữ 1 Plan chung có thể gây Parameter Sniffing (cần phân biệt rõ hai bài toán).
