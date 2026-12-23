# Long-Term Memory — Phần 2: Quy ước Tương thích Công cụ Đọc/Ghi SQL AST của OpenCode Native (`db_read` / `sql_safety`)

> **Phân loại Memory**: **Quy ước kỹ thuật của môi trường thực thi Agent (`OpenCode Native` + `runtime.sql_safety` AST Gate)** — giúp AI Local gọi đúng cú pháp công cụ đọc chỉ đọc ngay từ lượt đầu tiên mà không bị bộ lọc AST từ chối (`fail-closed`).

## 1. Phân tách rạch ròi 2 kênh thực thi SQL trong Runtime
1. **Kênh Tự chủ Chỉ đọc (`db_read` / `exec-ro`)**:
   - Đi qua bộ phân tích cú pháp AST `sqlglot` (`dialect = "tsql"` cho SQL Server).
   - **Chỉ chấp nhận ĐÚNG MỘT câu lệnh `SELECT` / `WITH ... SELECT` / `UNION [ALL]` / `INTERSECT` / `EXCEPT` duy nhất**.
2. **Kênh Thay đổi hoặc Lệnh Quản trị Đa Câu lệnh (`exec_db_write` / Phê duyệt của Owner)**:
   - Bắt buộc xin phép Owner và tuân thủ kiểm tra độc lập phạm vi Database (`allowed_databases`). Dùng cho `ALTER PROCEDURE`, `CREATE/ALTER VIEW`, `BACKUP`, `DBCC SHRINKFILE`, hoặc các kịch bản kiểm thử dùng bảng tạm `#Temp`.

## 2. Danh sách các Cú pháp T-SQL Bị Chặn ở Kênh `db_read` (`exec-ro`) & Cách Viết Thay thế Chuẩn AST

| Thói quen viết T-SQL truyền thống (SẼ BỊ CHẶN ở `db_read`) | Lý do bị AST `sql_safety` từ chối | Cú pháp Thay thế Đúng Chuẩn Đơn Lệnh AST (`100% PASS`) |
| :--- | :--- | :--- |
| Mở đầu bằng `USE [DbName];` hoặc `SET NOCOUNT ON; SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED;` | `MULTI_STATEMENT` (`len(trees) != 1`) và `exp.Use` / `exp.Set` thuộc nhóm điều khiển phiên | Bỏ hoàn toàn `USE` và `SET`; chọn đúng endpoint của DB đó và dùng gợi ý đọc nhẹ `WITH (NOLOCK)` (chỉ trên truy vấn đọc khi cần tránh chờ khóa). |
| `DECLARE @Cutoff DATETIME = DATEADD(DAY, -7, GETDATE()); SELECT ...` | `MULTI_STATEMENT` / biến thủ tục | Đưa trực tiếp biểu thức vào `CROSS JOIN (SELECT DATEADD(DAY, -7, GETDATE()) AS Cutoff) AS p` hoặc một CTE `WITH Params AS (...)`. |
| `SELECT OBJECT_DEFINITION(OBJECT_ID(N'dbo.MyProc'))` | `OBJECT_DEFINITION` không nằm trong whitelist hàm vô danh an toàn | `SELECT m.definition FROM sys.sql_modules AS m INNER JOIN sys.objects AS o ON m.object_id = o.object_id WHERE o.name = N'MyProc'` |
| `DBCC SQLPERF(LOGSPACE)` | `exp.Command` (`EXEC_OR_ADMIN`) | `SELECT total_log_size_in_bytes, used_log_space_in_bytes, used_log_space_in_percent, log_space_in_bytes_since_last_backup FROM sys.dm_db_log_space_usage` |
| `EXEC sp_spaceused N'dbo.MyTable'` | `exp.Execute` (`EXEC_OR_ADMIN`) | Truy vấn `SELECT ... FROM sys.tables t INNER JOIN sys.partitions p ... INNER JOIN sys.allocation_units a ...` |
| `EXEC sp_who2` / `EXEC sp_WhoIsActive` | `exp.Execute` (`EXEC_OR_ADMIN`) | Truy vấn `WITH ... SELECT` nối `sys.dm_exec_sessions`, `sys.dm_exec_requests`, `sys.dm_exec_connections` và `OUTER APPLY sys.dm_exec_sql_text(...)` |
| `SELECT ... INTO #Tmp FROM ...` | Chứa nút `exp.Into` (tạo bảng) | Dùng chuỗi CTE `WITH Step1 AS (...), Step2 AS (...) SELECT ...` |
| Gọi hàm gắn tiền tố schema người dùng `dbo.fn_Something(...)` | Bị chặn do hàm user-schema có thể mang tác dụng phụ | Chỉ đọc dữ liệu bảng gốc hoặc dùng hàm chuẩn T-SQL không gắn tiền tố `dbo.` (`ISNULL`, `COALESCE`, `CAST`, `TRY_CAST`, `DATEADD`, `DATEDIFF`, `SUBSTRING`...) và hàm hệ thống `sys.dm_exec_sql_text` / `sys.dm_exec_query_plan`. |
| Tham chiếu chéo `[OtherDB].dbo.Table` hoặc `[LinkedSrv].[DB].dbo.Table` | Bị chặn bởi `CROSS_DATABASE_BLOCKED` nếu `OtherDB` ngoài `allowed_databases` (4-part bị cấm hoàn toàn) | Tra cứu danh mục endpoint bằng `inventory` trước và gửi truy vấn trực tiếp tới đúng endpoint của Database đích được cấp phép. |
| Gợi ý khóa `WITH (UPDLOCK)`, `XLOCK`, `HOLDLOCK`, `TABLOCKX`, `ROWLOCK`, `PAGLOCK` | Chặn gợi ý khóa có khả năng gây chặn giao dịch đồng thời | Không sử dụng gợi ý khóa giữ lock trong truy vấn chẩn đoán chỉ đọc. |
