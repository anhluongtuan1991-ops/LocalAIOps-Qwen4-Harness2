# Tài liệu đọc sâu — sqlserver-parameter-sensitivity-and-plan-cache

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-parameter-sensitivity-and-plan-cache/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## Bằng chứng và kỹ thuật
- sys.dm_exec_query_stats/procedure_stats, sys.dm_exec_cached_plans, sys.dm_exec_query_plan (lọc đúng), Query Store q/p/rs/rsi. Plan XML ParameterCompiledValue có thể vắng hoặc nhạy cảm, không đại diện mọi lần chạy. DISTINCT plan_id>=2 chưa chắc regression; so sánh theo time/context/params/plan.
- Check SQL Re-Compilations/sec cùng Batch Requests, cache age/eviction, plan_generation_num và XE lọc theo quyền. Lazy/deferred/statement-level compilation nghĩa là không được mặc định mọi nhánh compile cùng lần đầu.
- SQL Server 2022 PSP (phụ thuộc compat 160/điều kiện); SQL Server 2025 OPPO (compat 170/điều kiện) có thể chọn biến thể plan, không thay cho kiểm chứng. https://learn.microsoft.com/sql/relational-databases/performance/optional-parameter-optimization
- OPTION(RECOMPILE) phù hợp khi lợi ích runtime vượt compile cost, không ngưỡng 20/50 calls/s cố định. Tách nhánh giữ contract; dynamic SQL tham số hóa, không nối input. Optimize for/unknown, plan forcing và clear một handle có rủi ro/invalidations, cần Owner duyệt, đo force_failure_count.
- So sánh warm/cold phù hợp, không làm cold cache nhân tạo trên production. Phân biệt dữ liệu lệch/loại tham số với lỗi lock/IO/network.

Nguồn kinh nghiệm: EXP-SQL-04, EXP-SQL-05, EXP-SQL-06, EXP-SQL-08, EXP-SQL-12.

## Local Variable Sniffing (ẩn giá trị tham số)
Mẫu trong định nghĩa SP: `DECLARE @v int = @param`, sau đó `WHERE c = @v`. Đây là ví dụ code nghiệp vụ cần đọc/phân tích, không chạy DECLARE trong db_read. Khác sniffing tham số trực tiếp (giá trị compile có thể được đối chiếu histogram), local variable thường **không sniff được giá trị lúc compile**; predicate equality có statistics thường dùng All Density/average density, không phải histogram step của giá trị cụ thể. Không phải mọi predicate/CE đều dùng density: thiếu stats hoặc predicate range/function có heuristics. OPTION(RECOMPILE) có thể biết giá trị thực cả local variable tại statement compile; không ép recompile. 
Đối chiếu kiểu biến/cột, ParameterCompiledValue/ParameterRuntimeValue nếu có, histogram/skew, estimated vs actual, plan và compile cost qua representative values. Bỏ biến trung gian hoặc giữ kiểu phù hợp chỉ khi chứng minh contract không đổi (conversion, overflow, NULL, collation, assignment). Không dùng OPTIMIZE FOR UNKNOWN như biện pháp universal.
Nguồn: https://learn.microsoft.com/sql/relational-databases/query-processing-architecture-guide

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
