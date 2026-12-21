---
name: sqlserver-query-store-dmv-and-xevents
description: "Khai thác Query Store, tính toán Delta DMV chính xác khi Plan Cache bay hơi, thu thập Extended Events nhẹ và viết truy vấn chẩn đoán tương thích bộ lọc AST chỉ đọc (OpenCode db_read) — dùng cho giám sát lịch sử hiệu năng, kiểm toán nghiệm thu tuần và điều tra hồi cứu."
---

# sqlserver-query-store-dmv-and-xevents — Giám sát Lịch sử bằng Query Store, DMV Delta & Tương thích AST Read-Only

## 1. Nhận diện vấn đề
Các DMV hiệu năng trong RAM (`sys.dm_exec_procedure_stats`, `sys.dm_exec_query_stats`, `sys.dm_exec_function_stats`) cực kỳ nhanh nhưng có **3 giới hạn bản chất**:
1. **Tính bay hơi (`Volatility`)**: Khi máy chủ áp lực RAM (`PLE` thấp), khi chạy `ALTER PROCEDURE`, cập nhật Statistics hoặc khởi động lại dịch vụ, dòng thống kê của đối tượng bị xóa khỏi DMV hoặc sinh `plan_handle` mới với `cached_time` mới.
2. **Ảo giác cộng dồn dài hạn**: Một thủ tục nằm trong cache suốt `20 ngày` có `total_worker_time` lớn hơn một thủ tục nguy hiểm mới biên dịch lại `2 giờ` trước nhưng đang đốt cháy CPU hiện tại!
3. **Bẫy lỗi thực thi trên tập metadata lớn**: Ví dụ dùng `STRING_AGG(col_name, ', ')` không ép `NVARCHAR(MAX)` sẽ gãy lỗi `STRING_AGG aggregation result exceeded the limit of 8000 bytes` ngay khi gặp bảng/index rộng.

## 2. Kết hợp đúng vai trò của DMV Cache, Query Store và Kho Kiểm toán Chuỗi thời gian
- **Khi cần đo tức thời toàn bộ các Database trên máy chủ (`60+` DBs trong `< 300 ms`)**:
  - Hợp nhất 3 nguồn DMV để không bỏ sót bất kỳ loại mã thực thi nào:
    1. `sys.dm_exec_procedure_stats` (Stored Procedures).
    2. `sys.dm_exec_function_stats` (Scalar UDFs — rất hay bị bỏ quên!).
    3. `sys.dm_exec_query_stats` lọc `st.objectid IS NOT NULL` và loại trừ các `object_id` đã nằm ở 2 tập trên (bắt trọn Multi-Statement/Inline TVFs và Triggers!).
  - Chuẩn hóa tốc độ tiêu thụ theo ngày dựa trên tuổi thọ trong cache (`DATEDIFF(SECOND, cached_time, GETDATE())`) để so sánh công bằng giữa Plan cũ và Plan mới nạp.
- **Khi cần điều tra hồi cứu theo khung giờ cụ thể (ví dụ *"Giờ cao điểm 08:00–10:00 sáng hôm qua hoặc sau bản vá chiều Thứ 5, Store chạy thế nào?"*)**:
  - Nếu Database đã bật **Query Store** (`sys.database_query_store_options.actual_state_desc = 'READ_WRITE'`): Query Store lưu trữ bền vững trên đĩa theo từng khung `runtime_stats_interval` (thường `15 – 60 phút`) bất chấp Plan Cache bị xóa hay `ALTER PROCEDURE`!
  - Truy vấn chuỗi bảng trong ngữ cảnh DB đó: `sys.query_store_query q` (`q.object_id = OBJECT_ID(...)`) -> `sys.query_store_query_text qt` -> `sys.query_store_plan p` -> `sys.query_store_runtime_stats rs` -> `sys.query_store_runtime_stats_interval rsi` (chú ý: `rsi.start_time` / `end_time` trong Query Store lưu theo múi giờ **`UTC` `DATETIMEOFFSET`** — bắt buộc quy đổi đúng múi giờ địa phương `+07:00` khi lọc khung giờ cao điểm!).
- **Khi tự xây dựng bộ thu thập Delta hằng ngày (SQL Server -> Kho lịch sử độc lập)**:
  - Tuyệt đối không lấy đơn thuần `Today.total_exec - Yesterday.total_exec`!
  - Phải so sánh `Today.cached_time` với thời điểm chụp hôm qua (hoặc kiểm tra `Today.total_exec < Yesterday.total_exec`): nếu Plan đã biên dịch lại trong kỳ (`cached_time > PrevSnapshotTime`), thì **Delta của kỳ này chính bằng toàn bộ giá trị `Today.total_*`** (cộng thêm phần trước khi biên dịch nếu thu thập theo chu kỳ ngắn), tránh sinh ra số âm làm sai lệch báo cáo tuần!

## 3. Quy tắc viết SQL chẩn đoán tương thích hoàn toàn với cổng AST `db_read` (`exec-ro`)
Trong kiến trúc Agent hiện đại có lớp kiểm duyệt cú pháp AST (`sqlglot` fail-closed cho công cụ đọc tự động `db_read` / `exec-ro`), một truy vấn chỉ được chấp nhận là *Safe Read-Only* khi thỏa mãn đồng thời các quy tắc sau:
1. **Đúng `1` câu lệnh `SELECT` / `WITH ... SELECT` / `UNION ALL` duy nhất**:
   - **KHÔNG** viết `USE [DbName];`, `GO`, `SET NOCOUNT ON;`, `SET TRANSACTION ISOLATION LEVEL ...;`, `SET LOCK_TIMEOUT ...;`, `DECLARE @v ...;`, `CREATE TABLE #t`, `SELECT ... INTO #t`, `EXEC ...` hay `DBCC ...`!
2. **Thay thế các hàm/lệnh quản trị bị AST chặn bằng Catalog Views & DMVs tương đương**:
   - Thay `OBJECT_DEFINITION(OBJECT_ID('dbo.Proc'))` bằng: `SELECT m.definition FROM sys.sql_modules AS m INNER JOIN sys.objects AS o ON m.object_id = o.object_id WHERE o.name = N'Proc'`.
   - Thay `DBCC SQLPERF(LOGSPACE)` bằng: `SELECT * FROM sys.dm_db_log_space_usage`.
   - Thay `EXEC sp_spaceused 'Table'` bằng: truy vấn `sys.partitions` nối `sys.allocation_units` và `sys.tables`.
   - Thay `EXEC sp_helptext` / `sp_helpindex` bằng: truy vấn `sys.sql_modules`, `sys.indexes`, `sys.index_columns`, `sys.columns`.
   - Không viết hàm có tiền tố schema người dùng (như `dbo.fn_...`); chỉ dùng các hàm chuẩn T-SQL nằm trong danh mục an toàn (`DB_NAME`, `DB_ID`, `OBJECT_NAME`, `OBJECT_ID`, `SCHEMA_NAME`, `TYPE_NAME`, `SERVERPROPERTY`, `CAST`, `CONVERT`, `TRY_CAST`, `ISNULL`, `COALESCE`, `DATEADD`, `DATEDIFF`, `SUBSTRING`, `STRING_AGG` — nếu dùng `STRING_AGG` kiểm tra parser hỗ trợ hoặc trả dòng chi tiết để xử lý ở tầng client) và các TVF hệ thống `sys.dm_exec_sql_text`, `sys.dm_exec_query_plan`.
3. **Tuân thủ phạm vi Database (`allowed_databases`) và gợi ý khóa**:
   - Không tham chiếu tên bảng 3 thành phần (`OtherDB.dbo.Table`) vượt ra ngoài danh sách `allowed_databases` của endpoint, và không dùng table hints khóa ghi (`UPDLOCK`, `XLOCK`, `HOLDLOCK`, `TABLOCKX`).

## 4. Phương pháp kiểm toán nghiệm thu độc lập (Independent Acceptance Auditing)
Khi đội phát triển báo cáo một danh sách Stored Procedure *"Đã tối ưu hoàn thành"*:
- **Không bao giờ nghiệm thu chỉ dựa trên trạng thái báo cáo bằng lời hoặc kết quả chạy thử 1 ngày vắng tải!**
- Quy trình nghiệm thu dựa trên bằng chứng:
  1. Kiểm tra `o.modify_date` và nội dung thực tế trong `sys.sql_modules` trên máy chủ sống để xác nhận bản sửa đã thực sự được áp lên Production (và có trên mọi node nếu DB ngoài AlwaysOn AG).
  2. Đối chiếu số liệu vận hành thực tế qua **trọn tuần làm việc (`Thứ 2 -> Thứ 6`, bao gồm khung giờ cao điểm sáng và ngày cuối tuần tải nặng)** trên cả 5 chỉ số: `Lượt gọi`, `Avg Elapsed (ms)`, `Max Elapsed (ms)`, `Avg Logical Reads` và `Max Memory Grant (MB)`.
  3. Kiểm tra cả các **Stored Procedure con được gọi bên trong**: có nhiều trường hợp Store cha giảm `-80%` trang đọc của riêng nó nhưng tổng thời gian `Elapsed` vẫn vượt KPI vì bị nghẽn ở 2 Store cảnh báo con gọi lồng bên trong.

## 5. Giới hạn và an toàn
- Luôn ưu tiên Extended Events (`system_health` hoặc phiên XEvent có bộ lọc chặt `duration > 5000000` µs ghi ra `event_file` giới hạn dung lượng xoay vòng) thay cho SQL Trace / Profiler cổ điển. Không bật thu thập `query_post_execution_showplan` (Actual Plan XEvent) toàn cục trên Production tải cao vì sự kiện này gây sụt giảm `15% – 30%` thông lượng CPU toàn máy chủ!
