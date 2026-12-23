<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-02 — Bác bỏ giả thuyết ban đầu bằng DMV cấp câu lệnh, kích hoạt Join Elimination trên Inline TVF và bắt lỗi trùng cột mà `PARSEONLY` bỏ lọt

- **Experience ID**: `EXP-SQL-02`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Execution Plan / Inline TVF Join Elimination / Statement-Level Profiling / Schema Contract Gate

## 1. Cue
- Người dùng/lập trình viên chỉ đích danh một hàm (Inline TVF) nằm ở đầu Stored Procedure là *"thủ phạm đang làm tắc Store"*, yêu cầu tối ưu hàm đó trên hệ thống có **50 Stored Procedures khác cùng phụ thuộc vào hàm này**.

## 2. Context
- Một Stored Procedure lấy cây lịch sử điều dưỡng (`Proc_CareHistory_Nav`) trên `PRIMARY-HIS-NODE` đứng Top 2 toàn máy chủ về chờ đa luồng `CXPACKET` (`avg = 371.5 ms`, đỉnh `22,971 ms`, `30,567` trang đọc, `97.26 MB` Memory Grant). Ở dòng đầu tiên, Store gọi hàm Inline TVF `dbo.fn_GetCurrentWard(@EncounterId)` (hàm trả về 32 cột thông tin khoa/phòng/giường và được 50 Store khác gọi).

## 3. Hypotheses
- **H1 (Giả thuyết của người báo sự cố)**: Hàm `fn_GetCurrentWard` gây ra phần lớn độ trễ `371 ms` (đỉnh `23 giây`) của `Proc_CareHistory_Nav`.
  - *Kiểm định bằng `sys.dm_exec_query_stats` bóc theo `statement_start_offset`*: Hàm `fn_GetCurrentWard` tốn `562` trang đọc và `1.56 MB` Sort Grant (do 3 hàm `ROW_NUMBER()` và quét View đơn vị), đáng để tối ưu cho 50 Store dùng chung — **NHƯNG trong `Proc_CareHistory_Nav`, câu lệnh gọi hàm này chỉ tốn `2.81 ms` (`0.85%` tổng thời gian)**!
- **H2 (Thủ phạm thật ẩn ở nửa dưới Store)**: Bảng thống kê câu lệnh con chỉ ra **`97.1%` độ trễ (`319.97 ms`, `30,515` trang đọc, `97.26 MB` RAM Grant)** nằm ở dòng `159–188`: một CTE đánh `ROW_NUMBER()` trên toàn bộ bảng chi tiết giường bệnh toàn viện và được tham chiếu lặp 2 lần, cộng thêm một lời gọi Multi-Statement TVF đã chết (biến nhận kết quả đã bị comment không dùng!). $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Luôn đo tỷ trọng cấp câu lệnh (`Statement-Level Attribution`) trước khi kết luận**: Không bao giờ tin giả thuyết ban đầu khi chưa trích xuất `dm_exec_query_stats` của toàn bộ các câu lệnh con bên trong Store; nếu chỉ sửa hàm ở đầu Store thì Store chính vẫn chậm y nguyên `99%`!
2. **Kỹ thuật mở khóa `Join Elimination` cho Inline TVF dùng chung**: Thay phép đánh `ROW_NUMBER()` sau khi nối 10 bảng danh mục bằng `CROSS APPLY (SELECT TOP (1) ... ORDER BY TimeIn DESC, StayId DESC)` đọc ngược Index sẵn có, rồi nối 10 bảng danh mục phía sau bằng `LEFT JOIN` theo khóa duy nhất / `OUTER APPLY TOP (1)`. Khi Store cha chỉ lấy 1 cột `WardId`, SQL Optimizer tự động cắt bỏ hoàn toàn 10 bảng danh mục (giảm từ `562` trang xuống **đúng `9` trang đọc, `0` Sort, `0 MB` Grant**)!
3. **`SET PARSEONLY ON` bị mù trước lỗi trùng tên cột trả về trong Inline TVF**: Trong quá trình viết lại 32 cột của TVF, một cột thứ 9 bị gõ nhầm thành tên trùng với cột thứ 3 (`WardCode` thay vì `RoomCode`). `SET PARSEONLY ON` báo thành công `0` lỗi, nhưng nếu áp lên Production sẽ làm gãy mọi Store gọi `SELECT * FROM fn_GetCurrentWard(...)`! Chỉ có bước đối soát metadata qua **`sys.dm_exec_describe_first_result_set`** (hoặc `sys.columns` của TVF) mới bắt sống và chặn đứng lỗi này trước khi triển khai.

## 5. Evidence (Verified & Sanitized)
- **Hàm Inline TVF `fn_GetCurrentWard`**: Giảm từ `562` trang đọc (`1.56 MB` Grant) xuống **`9` trang đọc (`0 MB` Grant, giảm `62 lần`)** khi chỉ lấy mã khoa, và **`81` trang (`0 MB` Grant)** khi lấy đủ `32/32` cột; đối soát `500/500` hồ sơ khớp `100%` (`0` dòng lệch).
- **Store `Proc_CareHistory_Nav`**: Đối soát tự động trên toàn bộ `53/53` khoa nội trú (`2,825` bệnh nhân đang điều trị) đạt `0` dòng lệch. Khi chạy thực tế trên Production: thời gian trung bình giảm từ **`371.5 ms` (đỉnh `22,971 ms`) xuống `15.95 ms` (đỉnh `60.2 ms`)**, CPU giảm **69 lần** (`631.8 ms -> 8.9 ms`), trang đọc giảm **94.5%** (`30,567 -> 1,599` trang), RAM Grant giảm **96.3%** (`97.26 MB -> 3.63 MB`), `MAXDOP = 1` (`0` chờ `CXPACKET`).

## 6. Confidence
- **High (`VERIFIED`)**: Được kiểm định hai chiều trên `100%` tập khoa phòng đang hoạt động và xác nhận qua telemetry thực chạy trên Production.

## 7. Limitations
- Kỹ thuật `Join Elimination` trên `LEFT JOIN` chỉ có hiệu lực khi cột phía bảng phải có ràng buộc duy nhất (`PRIMARY KEY` / `UNIQUE`) hoặc bọc trong `OUTER APPLY (SELECT TOP (1) ...)` để Optimizer chứng minh được phép nối không làm nhân bản số dòng của bảng trái.
