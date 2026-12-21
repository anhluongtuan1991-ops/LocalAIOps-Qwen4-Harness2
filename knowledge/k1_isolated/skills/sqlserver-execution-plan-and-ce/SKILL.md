---
name: sqlserver-execution-plan-and-ce
description: "Phân tích Execution Plan (Estimated/Actual), Statistics và sai lệch Cardinality Estimation — dùng khi cần xác định nguyên nhân gốc khiến một câu SQL hoặc Stored Procedure quét bảng lớn, chọn sai phép Join, xin thừa RAM hoặc tràn TempDB."
---

# sqlserver-execution-plan-and-ce — Phân tích Execution Plan, Statistics & Cardinality Estimation

## 1. Nhận diện vấn đề
Một truy vấn chạy chậm không bao giờ do "bảng có nhiều dòng" chung chung, mà luôn quy về một hoặc nhiều khuyết tật cụ thể trong Execution Plan: không dùng được phép tìm kiếm điểm (`Index Seek`), ước lượng sai số dòng (`EstimatedRows` lệch xa `ActualRows`), thực hiện phép quét ẩn (`Residual Predicate`), gọi lặp hàm theo từng dòng, hoặc phải tràn dữ liệu sắp xếp/băm xuống `TempDB`.

## 2. Xây dựng và kiểm tra giả thuyết trên Execution Plan
Khi đọc Showplan XML (`sys.dm_exec_query_plan` / `sys.query_store_plan`) hoặc kết quả DMV cấp câu lệnh, kiểm tra tuần tự 7 giả thuyết:

1. **H1 — Mất khả năng Seek do `CONVERT_IMPLICIT` hoặc Biểu thức không SARGable**:
   - *Cơ chế*: Theo luật ưu tiên kiểu dữ liệu T-SQL (`Data Type Precedence`), `NVARCHAR` cao hơn `VARCHAR`, `INT`/`BIGINT` cao hơn chuỗi ký tự. Nếu tham số `@Code NVARCHAR(50)` so với cột `Code VARCHAR(20)`, SQL Server buộc phải ép kiểu **`CONVERT_IMPLICIT(NVARCHAR(50), [Table].[Code], 0)` trên từng dòng của cột bảng**, biến `Index Seek` thành `Index Scan` / `Clustered Index Scan` toàn bảng!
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
- `MemoryGrantInfo`: so sánh `GrantedMemory` (KB) với `MaxUsedMemory` (KB). Nếu `GrantedMemory = 15,000,000 KB` (`~14.3 GB`) mà `MaxUsedMemory = 2,048 KB` (`2 MB`), đây là **cấp phát RAM khống do sai ước lượng kiểu/số dòng**, không phải truy vấn thực sự cần 14 GB RAM.
- `WaitStats` và `QueryTimeStats` (trong Actual Plan): phân tách `CpuTime` so với `ElapsedTime`.
- `RelOp` có `Parallel="1"`: kiểm tra xem việc chạy đa luồng là cần thiết cho báo cáo lớn hay là triệu chứng quét oan bảng OLTP chỉ để trả về 5 dòng.
- `ScanDirection="BACKWARD"` kèm `Top` trên B-Tree Index đã sắp sẵn: xác nhận Optimizer đã triệt tiêu hoàn toàn toán tử `Sort` (`0 KB` Memory Grant).

## 5. Phân biệt triệu chứng với nguyên nhân gốc
- **Triệu chứng**: Toán tử `Sort` chiếm `75%` chi phí ước lượng (Estimated Cost %).
  - *Cảnh báo*: `Estimated Operator Cost %` trong Execution Plan **luôn là con số ước lượng của mô hình chi phí cũ**, kể cả khi mở *Actual Execution Plan*! Một toán tử hiển thị `2%` Cost vẫn có thể là nơi đọc `98%` số trang thực tế nếu ước lượng `1 dòng` nhưng chạy thật `500,000 dòng`. Luôn tin vào **`Actual Logical Reads`, `Actual Elapsed Time`, `Actual Rows` / `Actual Rows Read` và `Grant KB`**, không quyết định chỉ dựa trên `% Cost`.
- **Triệu chứng**: Owner nghi ngờ hàm/đoạn code ở đầu Store gây chậm.
  - *Phương pháp*: Trích xuất bảng `dm_exec_query_stats` của toàn bộ các câu lệnh con trong Store để tính tỷ trọng `% elapsed_time` và `% logical_reads` của từng đoạn trước khi tối ưu, tránh tối ưu nhầm đoạn chỉ chiếm `< 1%` tổng thời gian.

## 6. Kiểm chứng trước và sau
- Đo bằng `SET STATISTICS IO, TIME ON` (trong phiên kiểm thử Read-Only) hoặc đối chiếu `dm_exec_query_stats` / Query Store trước và sau:
  - `Logical Reads` (số trang 8 KB đọc từ RAM).
  - `CPU time` & `Elapsed time` (`ms`).
  - `Memory Grant` (`KB/MB`) và `TempDB Worktable/Workfile reads` (`= 0` khi hết Spill).
  - Toán tử mục tiêu chuyển từ `Scan` sang `Seek` (với `ActualRowsRead` tiệm cận `ActualRows`).

## 7. Điều kiện an toàn, tác dụng phụ và giới hạn
- Lấy `Actual Execution Plan` bằng cách chạy thật một Stored Procedure có chứa `INSERT/UPDATE/DELETE` trên Production sẽ **làm thay đổi dữ liệu thật**! Với các Store có ghi dữ liệu, chỉ đọc **Cached Plan** từ `sys.dm_exec_query_plan` / `sys.query_store_plan` hoặc tách riêng phần câu lệnh `SELECT` ra kiểm thử độc lập ở chế độ chỉ đọc.
- Truy vấn trực tiếp `sys.dm_exec_query_plan(plan_handle)` trên toàn bộ hàng chục nghìn Plan không có `TOP` và điều kiện lọc `objectid` có thể gây tải CPU cao do giải nén XML hàng loạt. Luôn lọc hẹp theo `object_id` hoặc `TOP (20)` trước khi `OUTER APPLY sys.dm_exec_query_plan`.
