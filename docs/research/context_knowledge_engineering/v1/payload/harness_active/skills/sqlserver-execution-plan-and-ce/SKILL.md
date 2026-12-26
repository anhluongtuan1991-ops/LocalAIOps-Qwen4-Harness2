---
name: sqlserver-execution-plan-and-ce
description: "Phân tích SQL Server execution plan, cardinality estimation, statistics, SARGability, residual predicate, lookup, memory grant/spill và regression; tối ưu có kiểm chứng tương đương kết quả."
---

# SQL Server: phân tích plan và tối ưu truy vấn

## Xác định phạm vi và dữ liệu đầu vào
Tìm đúng statement, database, plan/plan_id, tham số, khoảng thời gian, schema/index/statistics và workload; phân biệt Estimated/Cached plan với Actual plan. Cached plan không tự cung cấp số liệu runtime thực của tất cả lần chạy. Không chạy thủ tục có ghi chỉ để lấy Actual Plan. Với query chậm do lock, I/O, network hoặc external call, đừng ép nguyên nhân về plan; kiểm tra waits khi cần.

## Giả thuyết tùy bằng chứng
- **Seek/scan:** xem Seek Predicates, residual, Rows Read vs Rows Returned, Logical Reads; CONVERT_IMPLICIT, data type/collation hoặc biểu thức có thể làm mất khả năng seek, nhưng không phải mọi conversion đều biến thành scan.
- **CE/statistics:** đối chiếu Estimate/Actual trên cùng đơn vị (lần thực thi/total), histogram, data skew, parameter, compat level; xem biến bảng, TVF, UDF inlining và version cụ thể. Chênh estimate không tự chứng minh nguyên nhân.
- **Join/lookup/Sort/Hash:** xem số lần chạy và lượng dòng, memory grant/used, spill warnings, thứ tự/index; scan/hash/parallel có thể là lựa chọn đúng cho workload lớn. Không quyết định dựa riêng vào % cost, tên operator hay DOP.
- **Regression:** so sánh plan, tham số, mức tải và thời gian tương đương; Query Store nếu được bật và đủ dữ liệu, DMV theo epoch. Đo cả statement con/dynamic SQL/UDF khi liên quan.
- **Tính đúng:** kiểm tra NULL, duplicate, collation, precision, soft-delete, isolation, ordering và semantics khi đổi truy vấn; `EXCEPT` hai chiều không phát hiện số bản sao trùng, cần đối chiếu multiplicity/schema theo bài toán.

## Cách điều tra và nghiệm chứng
DMV phù hợp: sys.dm_exec_query_stats (offset statement, lưu ý đơn vị), sys.dm_exec_sql_text, sys.dm_exec_query_plan có lọc/giới hạn, sys.columns/sys.indexes/sys.index_columns, sys.stats/sys.dm_db_stats_properties; đọc Query Store/plan XML hiện có. Đo thực trên SELECT/điều kiện được phép hoặc môi trường kiểm thử; SET STATISTICS IO/TIME là batch/session settings, không nhét vào db_read single statement. Không chạy replay có ghi hay thay đổi index/code trên đích khi chưa được Owner duyệt.

Đề xuất dựa trên cơ chế quan sát được, không ép tạo index, đổi MAXDOP, recompile hoặc hint. Đánh giá tương đương dữ liệu và hiệu năng cùng workload: logical reads, CPU, elapsed, grant/spill, waits, tail latency và tác dụng phụ phù hợp. Không tuyên bố tối ưu nếu chỉ có estimated cost giảm.

## Đọc sâu khi cần
`REFERENCE.md` cùng thư mục: ví dụ plan XML và DMV. Teacher candidates EXP-SQL-02/04/05/06/08/12. Đọc hồ sơ liên quan để hiểu điều kiện và sai lầm, không sao chép giải pháp của case cũ.
