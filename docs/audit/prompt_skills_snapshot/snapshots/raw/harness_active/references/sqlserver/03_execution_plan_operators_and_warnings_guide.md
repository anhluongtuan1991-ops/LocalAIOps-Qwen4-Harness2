# Reference 03 — Hướng dẫn Giải phẫu Toán tử & Cảnh báo trong Execution Plan (Showplan XML Guide)

## 1. Năm Cạm bẫy Đọc Nhầm Execution Plan Phổ biến Nhất
1. **Tin vào `Estimated Subtree Cost` và `% Cost` của từng toán tử**:
   - Kể cả trong *Actual Execution Plan*, con số `% Cost` hiển thị dưới mỗi icon **vẫn là phần trăm chi phí ước lượng từ mô hình CE**, không phải phần trăm thời gian thực chạy! Một hàm Scalar UDF hoặc một vòng `Nested Loops` bị ước lượng `1 dòng` nhưng chạy thật `300,000 dòng` thường hiển thị `Cost: 0%` trong khi nuốt `99%` CPU thực tế.
2. **Thấy chữ `Index Seek` là yên tâm bỏ đi**:
   - Một toán tử `Index Seek` trên Index `(IsDeleted, CreatedAt, PatientId)` với điều kiện `WHERE IsDeleted = 0 AND PatientId = 12345` thực chất chỉ `Seek` vào `IsDeleted = 0` (`99%` bảng!) rồi quét tuần tự qua hàng triệu trang lá bằng `Residual Predicate` (`[PatientId] = 12345`). Phải kiểm tra `ActualRowsRead` (hoặc `Logical Reads`) so với `ActualRows`!
3. **Bỏ qua thuộc tính `MemoryGrantInfo` ở nút gốc (`SELECT` / `INSERT`)**:
   - Mở thuộc tính nút gốc bên trái cùng của Plan để đọc `SerialRequiredMemory`, `SerialDesiredMemory`, `GrantedMemory` và `MaxUsedMemory`. Chênh lệch hàng trăm lần giữa `GrantedMemory` và `MaxUsedMemory` là chữ ký trực tiếp của lỗi ước lượng số dòng hoặc sắp xếp cột `MAX`.
4. **Không để ý hướng quét `ScanDirection="BACKWARD"`**:
   - B-Tree danh sách liên kết hai chiều của SQL Server có thể đọc ngược `DESC` trên Index khai báo `ASC` để tránh `Sort` — **nhưng** quét ngược (`ORDERED BACKWARD`) trong SQL Server **không thể chạy song song (`Parallelism` bị vô hiệu hóa về đơn luồng)**! Với câu `TOP (1)` OLTP thì đơn luồng là hoàn hảo (`3` trang đọc), nhưng với câu báo cáo quét `20 triệu` dòng `ORDER BY Id DESC` thì quét ngược đơn luồng sẽ chậm hơn quét xuôi đa luồng.
5. **Bỏ sót chi phí ẩn của `TSQL_SCALAR_UDF_INLINING` trên SQL Server 2019 / 2022 RTM**:
   - Tính năng tự động Inline hàm Scalar UDF (giới thiệu từ Compatibility Level 150) giúp tăng tốc nhiều hàm đơn giản, nhưng với các hàm lồng sâu hoặc đặt ngay sau câu lệnh `SET` giữa thân Store trên bản RTM chưa vá CU có thể làm thời gian biên dịch (`CompileTime`) tăng lên vài giây hoặc văng lỗi nghiêm trọng (`Error 0` / Access Violation). Khi cần chẩn đoán hoặc cách ly cho 1 hàm cụ thể, có thể gắn `WITH INLINE = OFF` ở định nghĩa hàm đó (hoặc viết lại trực tiếp thành Inline TVF / biểu thức `SELECT` chuẩn).

## 2. Bảng Giải mã Nhanh Các Cảnh báo Vàng (`Plan Warnings`) trong Showplan XML

| Thẻ Cảnh báo trong Showplan XML | Nguyên nhân Gốc | Mức Nguy hiểm & Hướng Xử lý |
| :--- | :--- | :--- |
| **`PlanAffectingConvert` (`CONVERT_IMPLICIT`)** | Khác kiểu dữ liệu giữa biến/tham số và cột bảng (hoặc giữa 2 cột `JOIN`). | **Rất Cao** nếu `ConvertIssue="Seek Plan"` (mất hoàn toàn khả năng Seek!). Ép biến nội bộ về đúng kiểu cột (Mẫu `Z1`). |
| **`SpillToTempDb` (`SortWarnings` / `HashWarnings`)** | `GrantedMemory` nhỏ hơn dữ liệu thực tế đi vào phép `Sort` hoặc bảng băm `Build` của `Hash Match`. | **Cao** (đốt I/O `TempDB` và kéo dài thời gian chạy hàng chục lần). Cập nhật Statistics, thay `@TableVar` bằng `#Temp`, hoặc tách Late Materialization để không đưa cột rộng vào `Sort/Hash`. |
| **`ExcessiveGrant`** | Truy vấn xin cấp phát hàng trăm MB/GB RAM nhưng thực dùng chỉ một phần rất nhỏ. | **Rất Cao** khi chạy đồng thời nhiều luồng (gây tê liệt toàn máy ở `RESOURCE_SEMAPHORE`). Khử phép Sort tập rộng hoặc khóa trần `OPTION (MAX_GRANT_PERCENT = ...)`. |
| **`NoJoinPredicate`** | Phép nối thiếu điều kiện `ON` (tích Đề-các `CROSS JOIN` vô ý). | **Nguy cấp** (`1,000 x 1,000 = 1,000,000` dòng). Sửa ngay lỗi logic mệnh đề `JOIN`. |
| **`ColumnsWithNoStatistics`** | Cột nằm trong vị từ lọc/nối chưa có đối tượng thống kê (ví dụ Auto-Create Statistics bị tắt hoặc Read-Only Secondary chưa từng kích hoạt tạo Stats trên Primary). | **Trung bình – Cao**. Tạo hoặc cập nhật Statistics tương ứng trên Primary để đồng bộ sang Secondary. |
| **`UnmatchedIndexes`** | Truy vấn có điều kiện khớp một Filtered Index nhưng dùng tham số biến `@p` không có `OPTION (RECOMPILE)` nên Optimizer không dám chọn Filtered Index đó. | **Trung bình**. Thêm `OPTION (RECOMPILE)` (nếu tần suất gọi vừa phải) hoặc đưa cột lọc của `WHERE` vào `SELECT/WHERE` hằng số rõ ràng. |
