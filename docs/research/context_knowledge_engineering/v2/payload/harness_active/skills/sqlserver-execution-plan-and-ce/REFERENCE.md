# Tài liệu chi tiết: sqlserver-execution-plan-and-ce

Tài liệu nghiên cứu chi tiết chuyển thể từ Skill production (snapshot 26/12/2026). Các ngưỡng, số liệu, hostname và workload minh họa là case cũ; không phải quy tắc chẩn đoán bắt buộc hay trạng thái hiện tại. SKILL.md là lớp hướng dẫn tóm tắt đã hiệu chỉnh; đối chiếu tài liệu hãng theo phiên bản. Không sao chép giải pháp hay lệnh có tác động ngoài quyền.

# sqlserver-execution-plan-and-ce — Phân tích Execution Plan, Statistics & Cardinality Estimation

## 1. Nhận diện vấn đề
Một truy vấn chậm có thể do plan, tài nguyên, blocking, phụ thuộc ngoài hoặc lượng công việc vốn lớn. Khi có bằng chứng nghi về plan, xem các cơ chế: không dùng được phép tìm kiếm điểm (`Index Seek`), ước lượng sai số dòng (`EstimatedRows` lệch xa `ActualRows`), thực hiện phép quét ẩn (`Residual Predicate`), gọi lặp hàm theo từng dòng, hoặc phải tràn dữ liệu sắp xếp/băm xuống `TempDB`.

## 2. Xây dựng và kiểm tra giả thuyết trên Execution Plan
Khi đọc Showplan XML (`sys.dm_exec_query_plan` / `sys.query_store_plan`) hoặc kết quả DMV cấp câu lệnh, chọn và kiểm tra các giả thuyết thích hợp:

1. **H1 — Mất khả năng Seek do `CONVERT_IMPLICIT` hoặc Biểu thức không SARGable**:
   - *Cơ chế*: Theo luật ưu tiên kiểu dữ liệu T-SQL (`Data Type Precedence`), `NVARCHAR` cao hơn `VARCHAR`, `INT`/`BIGINT` cao hơn chuỗi ký tự. Nếu tham số `@Code NVARCHAR(50)` so với cột `Code VARCHAR(20)`, SQL Server có thể chuyển kiểu cột, làm giảm khả năng seek tùy collation, kiểu và optimizer. Kiểm tra biểu thức conversion, seek predicates và số đọc thực tế; không mặc định luôn scan.
   - Tương tự với hàm bọc quanh cột: `ISNULL(Col, '') = @p`, `YEAR(CreatedAt) = 2026`, `CONVERT(DATE, CreatedAt) = @d`, `LEFT(Code, 3) = 'ABC'`.
2. **H2 — Bẫy `Scan` ngụy trang dưới tên `Index Seek` (Hidden Residual Predicate)**:
   - *Cơ chế*: Toán tử hiển thị `Index Seek`, nhưng `Seek Predicates` chỉ khớp cột đầu của Index ghép (ví dụ `Status = 0`), còn điều kiện chính nằm ở `Predicate` (Residual) phải đọc và lọc qua hàng triệu trang lá! Luôn so sánh **`Logical Reads` và `ActualRowsRead` so với `ActualRows` trả về**.
3. **H3 — Sai lệch ước lượng lực lượng (`Cardinality Estimation Skew`)**:
   - *Ước lượng thiếu (`Estimated = 1` vs `Actual = 500,000`)*: Thường do biến bảng (`@TableVar`), Multi-Statement TVF (`mTVF`), hàm phức tạp hoặc Histogram hết hạn (Ascending Key). Hậu quả: Optimizer chọn **`Nested Loops`** chạy lặp `500,000` lần vào bảng trong, hoặc xin thiếu Memory Grant dẫn đến **`Sort/Hash Warning (Spill to TempDB)`**.
   - *Ước lượng thừa (`Estimated = 2,000,000` vs `Actual = 15`)*: Thường do gộp nhiều nhánh `OR`, CTE đánh `ROW_NUMBER()` không đẩy được vị từ (`Predicate Pushdown` thất bại), hoặc nối nhiều DMV/View lớn kèm cột `NVARCHAR(MAX)`. Hậu quả: Optimizer bật song song `DOP = 8`, chọn `Hash Match` nặng nề và **xin khống hàng gigabyte `Memory Grant`**.
4. **H4 — Hộp đen Scalar UDF & Multi-Statement TVF**:
   - *Cơ chế*: Scalar UDF (khi không được Inline hoặc bị chặn Inline bởi `GETDATE()`, bảng tạm, v.v.) bị gọi lặp theo từng dòng (`RBAR`) và ép câu lệnh cha chạy đơn luồng (`SerialZone`). Lưu ý đặc biệt: trong Plan Cache tổng của thủ tục, chi phí của Scalar UDF đôi khi tách sang `sys.dm_exec_function_stats` khiến người xem `query_plan` dễ đánh giá thấp tác hại thực.
5. **H5 — Bỏ lỡ cơ hội `Join Elimination` trên View / Inline TVF**:
   - *Cơ chế*: View hoặc Inline TVF nối `INNER JOIN` hoặc đánh `ROW_NUMBER()` qua 10 bảng danh mục trước khi lọc khiến mọi Store gọi vào (dù chỉ lấy 1 cột `DepartmentId`) vẫn phải quét đủ 10 bảng và chịu phép `Sort`.
6. **H6 — Phép `Key Lookup` / `RID Lookup` bùng nổ tại điểm gãy (Tipping Point)**:
   - *Cơ chế*: Index phụ tìm ra `50,000` dòng rồi thực hiện `50,000` lượt `Key Lookup` ngẫu nhiên về Clustered Index (tốn `150,000+` trang đọc, chậm hơn cả một lần quét tuần tự).
7. **H7 — Mất đồng bộ độ dài kiểu dữ liệu trên bảng trung gian**:
   - *Cơ chế*: Bảng tạm `#Parsed` khai báo `UniqueKey NVARCHAR(255)` đem nối với cột bảng chính `UniqueKey NVARCHAR(500)` vừa gây rủi ro cắt cụt dữ liệu ngầm, vừa làm lệch ước lượng kích thước dòng và thống kê nối.

## 3. Lựa chọn DMV & truy vấn chẩn đoán chính xác
- **Bóc tách đúng câu lệnh gây nghẽn bên trong một Stored Procedure dài hàng nghìn dòng**:
  - Không bao giờ đoán bằng mắt trên toàn bộ Store! Truy vấn `sys.dm_exec_query_stats qs` kết hợp `CROSS APPLY sys.dm_exec_sql_text(qs.sql_handle) st` lọc theo `st.objectid = OBJECT_ID(...)`, cắt chính xác đoạn lệnh bằng `statement_start_offset` và `statement_end_offset`:
    `SUBSTRING(st.text, (qs.statement_start_offset / 2) + 1, ((CASE WHEN qs.statement_end_offset = -1 THEN DATALENGTH(st.text) ELSE qs.statement_end_offset END - qs.statement_start_offset) / 2) + 1)`
  - Sắp xếp theo `total_elapsed_time DESC` và `total_logical_reads DESC`, đồng thời đọc `max_grant_kb`, `max_dop`, `total_spills`.
- **Kiểm tra cấu trúc thực tế của bảng và Index trước khi kết luận**:
  - Luôn truy vấn `sys.columns` (kiểm tra chính xác `TYPE_NAME(user_type_id)`, `max_length`, `collation_name`, `is_nullable`) và `sys.indexes` + `sys.index_columns` (kiểm tra chính xác thứ tự cột `key_ordinal`, chiều `is_descending_key` và cột `is_included_column`). Tuyệt đối không giả định hai bảng nghiệp vụ có tên gần giống nhau sẽ có cùng bộ Index!
- **Kiểm tra độ tươi của Statistics**:
  - Truy vấn `sys.stats` + `CROSS APPLY sys.dm_db_stats_properties(object_id, stats_id)` để xem `last_updated`, `rows`, `rows_sampled`, `modification_counter`.

## 4. Phân tích đúng ý nghĩa các thuộc tính trong Showplan XML
- `MemoryGrantInfo`: so sánh `GrantedMemory` (KB) với `MaxUsedMemory` (KB). Nếu `GrantedMemory = 15,000,000 KB` (`~14.3 GB`) mà `MaxUsedMemory = 2,048 KB` (`2 MB`), đây là dấu hiệu overgrant cho execution quan sát được; đối chiếu estimate, tham số, concurrency/feedback và các lần chạy khác trước khi kết luận nguyên nhân.
- `WaitStats` và `QueryTimeStats` (trong Actual Plan): phân tách `CpuTime` so với `ElapsedTime`.
- `RelOp` có `Parallel="1"`: kiểm tra xem việc chạy đa luồng là cần thiết cho báo cáo lớn hay là triệu chứng quét oan bảng OLTP chỉ để trả về 5 dòng.
- `ScanDirection="BACKWARD"` kèm `Top` trên B-Tree Index đã sắp sẵn: có thể cho thấy nhánh đó tránh sort; xem toàn plan để xác định các sort/hash và grant còn lại.

## 5. Phân biệt triệu chứng với nguyên nhân gốc
- **Triệu chứng**: Toán tử `Sort` chiếm `75%` chi phí ước lượng (Estimated Cost %).
  - *Cảnh báo*: `Estimated Operator Cost %` trong Execution Plan **luôn là con số ước lượng của mô hình chi phí cũ**, kể cả khi mở *Actual Execution Plan*! Một toán tử hiển thị `2%` Cost vẫn có thể là nơi đọc `98%` số trang thực tế nếu ước lượng `1 dòng` nhưng chạy thật `500,000 dòng`. Luôn tin vào **`Actual Logical Reads`, `Actual Elapsed Time`, `Actual Rows` / `Actual Rows Read` và `Grant KB`**, không quyết định chỉ dựa trên `% Cost`.
- **Triệu chứng**: Owner nghi ngờ hàm/đoạn code ở đầu Store gây chậm.
  - *Phương pháp*: Trích xuất bảng `dm_exec_query_stats` của toàn bộ các câu lệnh con trong Store để tính tỷ trọng `% elapsed_time` và `% logical_reads` của từng đoạn trước khi tối ưu, tránh tối ưu nhầm đoạn chỉ chiếm `< 1%` tổng thời gian.

## 6. Kiểm chứng trước và sau
- Đo bằng `SET STATISTICS IO, TIME ON` trong phiên kiểm thử được phép hỗ trợ session settings (không phải batch qua db_read single statement), hoặc đối chiếu `dm_exec_query_stats` / Query Store trước và sau:
  - `Logical Reads` (số trang 8 KB đọc từ RAM).
  - `CPU time` & `Elapsed time` (`ms`).
  - `Memory Grant` (`KB/MB`) và `TempDB Worktable/Workfile reads` (`= 0` khi hết Spill).
  - Toán tử mục tiêu thay đổi phù hợp hoặc giữ nguyên khi tốt hơn; nghiệm chứng actual rows/reads, semantics và workload, không ép Scan → Seek.

## 7. Điều kiện an toàn, tác dụng phụ và giới hạn
- Lấy `Actual Execution Plan` bằng cách chạy thật một Stored Procedure có chứa `INSERT/UPDATE/DELETE` trên Production sẽ **làm thay đổi dữ liệu thật**! Với các Store có ghi dữ liệu, chỉ đọc **Cached Plan** từ `sys.dm_exec_query_plan` / `sys.query_store_plan` hoặc tách riêng phần câu lệnh `SELECT` ra kiểm thử độc lập ở chế độ chỉ đọc.
- Truy vấn trực tiếp `sys.dm_exec_query_plan(plan_handle)` trên toàn bộ hàng chục nghìn Plan không có `TOP` và điều kiện lọc `objectid` có thể gây tải CPU cao do giải nén XML hàng loạt. Luôn lọc hẹp theo `object_id` hoặc `TOP (20)` trước khi `OUTER APPLY sys.dm_exec_query_plan`.

Nguồn kiểm tra: https://learn.microsoft.com/en-us/sql/relational-databases/performance/display-and-save-execution-plans ; https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-objects/sys-dm-exec-query-stats-transact-sql

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
