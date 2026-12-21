<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-07 — Nghịch lý "Bác sĩ Giám sát tự gây Bệnh": Thủ tục bắt Blocking chạy mỗi 5 giây xin khống `22.9 GB` RAM, tràn `50 GB` TempDB nhưng lại mù trước Blocker ngủ đông

- **Experience ID**: `EXP-SQL-07`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Monitoring Self-Inflicted Load / Memory Grant / Sleeping Root Blocker / `SUBSTRING` & `ecid` Traps

## 1. Cue
- Trong bảng xếp hạng các truy vấn xin Memory Grant và tràn `TempDB` lớn nhất máy chủ, cái tên đứng Top đầu lại chính là... một Stored Procedure giám sát hệ thống (`SP_GET_SESSIONBLOCKING`) được dịch vụ cảnh báo gọi tự động mỗi `5 giây`, trong khi lúc hệ thống bị khóa thật bởi giao dịch treo thì màn hình giám sát lại trống trơn không báo động!

## 2. Context
- Thủ tục giám sát `SP_GET_SESSIONBLOCKING` chạy `54,505` lần/ngày trên cả `PRIMARY-HIS-NODE` và `REPLICA-EMR-NODE` để phát hiện các phiên bị khóa `> 60 giây` và trả về 21 cột cho ứng dụng giám sát .NET.

## 3. Hypotheses
- **H1 (Vì sao một câu đọc DMV trống lại xin `22.9 GB` RAM và tràn `50.27 GB` TempDB?)**:
  - Phân tích mã nguồn và Execution Plan: Truy vấn gốc nối trực tiếp 5 DMV (`sys.dm_exec_requests`, `sys.sysprocesses` x2, `sys.dm_os_waiting_tasks`, `sys.dm_exec_requests er2`) kèm 2 hàm LOB `NVARCHAR(MAX)` (`sys.dm_exec_sql_text`) và `ORDER BY [Time] DESC` trong 1 câu lệnh duy nhất. Vì DMV không có thống kê Histogram và `sysprocesses` nhân bản dòng theo luồng song song `ecid = 0..8`, Optimizer ước lượng hàng trăm nghìn dòng `NVARCHAR(MAX)` đi vào toán tử `Sort` $\rightarrow$ xin **`23,450 MB` (`22.9 GB` RAM)** mỗi 5 giây (thực dùng `2.16 MB`, `99.991%` giữ khống!) và tràn `6,588,757` trang (`50.27 GB`) xuống `TempDB`!
- **H2 (Vì sao bị mù trước vụ khóa thật nghiêm trọng nhất?)**:
  - Mã gốc viết `LEFT JOIN sys.dm_exec_requests er2 ON er.blocking_session_id = er2.session_id` rồi nối thẳng **`CROSS APPLY sys.dm_exec_sql_text(er2.sql_handle)`**! Khi thủ phạm gây khóa gốc là một kết nối đang **`sleeping`** trong Connection Pool nhưng ngâm `open_transaction_count > 0`, nó không có dòng trong `dm_exec_requests` (`er2.sql_handle IS NULL`), khiến `CROSS APPLY` loại bỏ luôn cả dòng nạn nhân khỏi kết quả trả về!
  - Ngoài ra còn phát hiện 2 lỗi tinh vi: `SUBSTRING(qt.text, er.statement_start_offset / 2, ...)` quên cộng `+ 1` làm cắt mất chữ cái đầu tiên của mọi câu SQL (`'ELECT'` thay vì `'SELECT'`), và nối `sysprocesses` quên lọc `ecid = 0`.

## 4. Lesson
1. **Mọi công cụ giám sát tần suất cao (5–10 giây/lần) bắt buộc phải có cổng `Fast-Exit` `0-Grant`**: Kiểm tra `IF NOT EXISTS (SELECT 1 FROM sys.dm_exec_requests WHERE blocking_session_id > 0 AND ...)` ở đầu thủ tục; trong `99.9%` thời gian hệ thống không có nghẽn, trả ngay khung `SELECT TOP (0)` đúng kiểu cột trong **`0.04 ms` với `0 KB` Memory Grant và `0` chạm TempDB**!
2. **Không bao giờ đưa cột `NVARCHAR(MAX)` từ `dm_exec_sql_text` đi qua phép `Sort` nối nhiều DMV**: Khi có nghẽn thật, chụp các cột khóa số và `VARBINARY(64) sql_handle` vào `#BlockedSnap (RowId INT IDENTITY PRIMARY KEY)` trước, rồi mới `OUTER APPLY sys.dm_exec_sql_text` ở bước xuất cuối kèm `OPTION (MAX_GRANT_PERCENT = 1)`.
3. **Luật bắt buộc khi truy vết Blocker**: Luôn dùng `OUTER APPLY` (không bao giờ dùng `CROSS APPLY` trên `sql_handle` có thể `NULL`!) và luôn fallback sang `sys.dm_exec_connections.most_recent_sql_handle` + `sys.dm_exec_input_buffer` để bắt sống các phiên `sleeping` giữ giao dịch mở.

## 5. Evidence (Verified & Sanitized)
- **Trước tối ưu**: `54,505` lượt gọi/ngày, xin `23,450.34 MB` (`22.9 GB`) RAM Grant/lượt (trên node phụ còn một bản cũ chưa đồng bộ cũng xin `3.70 GB` RAM), tràn `50.27 GB` TempDB, đỉnh trễ `9,436 ms`, bỏ lọt `100%` sleeping root blockers.
- **Sau tối ưu (trên node đã áp bản vá)**: Chu kỳ bình thường chạy **`0.04 ms`, `0 KB` Memory Grant, `0` TempDB spill**; khi có khóa thật, bắt chính xác `100%` cả active lẫn sleeping blockers với Memory Grant `< 1 MB` và giữ nguyên 21 cột tương thích ứng dụng .NET. *(Lưu ý thêm: phát hiện node phụ chưa tự nhận bản vá vì `MonitoringDB` nằm ngoài AlwaysOn AG — củng cố bài học kiểm tra DB ngoài AG!).*

## 6. Confidence
- **High (`VERIFIED`)**: Kiểm chứng thực tế trên Production và đối chiếu trực tiếp hành vi bắt sleeping blocker.

## 7. Limitations
- Ngưỡng lọc `start_time < DATEADD(SECOND, -60, GETDATE())` phù hợp cho màn hình cảnh báo trực vận hành tránh nhiễu, nhưng khi DBA đang điều tra tương tác trực tiếp thì nên cho phép tham số `@MinWaitSeconds = 1` (hoặc `0`) để quan sát cả các xung đột khóa ngắn dưới 60 giây.
