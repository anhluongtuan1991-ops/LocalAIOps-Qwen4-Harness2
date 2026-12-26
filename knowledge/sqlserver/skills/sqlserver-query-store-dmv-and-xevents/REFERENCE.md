# Tài liệu đọc sâu — sqlserver-query-store-dmv-and-xevents

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-query-store-dmv-and-xevents/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## Phương pháp
- sys.dm_exec_procedure_stats/query_stats/function_stats có phạm vi/hạn chế khác nhau; không đảm bảo union bắt mọi UDF/TVF/trigger/dynamic SQL. Xác định identity gồm DB, object/statement offsets, plan/handle/creation-time và epoch instance; không cộng parent với child nếu double count.
- Với Query Store đã bật, đọc query/plan/runtime_stats/runtime_stats_interval đúng DB; state READ_ONLY vẫn có dữ liệu lịch sử. Dùng time boundaries datetimeoffset, interval giao với yêu cầu, capture/flush/retention; weighted average sum(avg_metric*count)/sum(count) và max riêng. Active interval cần group plan_id, execution_type, runtime_stats_interval_id. Nếu chỉ interval thô không cắt chính xác phút, nêu độ phân giải.
- STRING_AGG(CAST(expr AS nvarchar(max)), N', ') tránh trần non-MAX, vẫn chịu cost/limit memory và parser. Nếu bị AST từ chối, lấy rows rồi tổng hợp client theo quyền. Không tự add whitelist.
- AST và ngoại lệ msdb: xem `memory/universal_opencode_ast_conventions.md`. Đọc object definition qua sys.sql_modules join sys.objects/schema. Không mặc định NOLOCK.
- XEvents system_health nếu retention đủ; filter query/DB/time, xem overhead và privacy; số 15–30% trong case không định lượng chung. Nếu cần bật event mới, xin duyệt.
Nguồn Query Store: https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-query-store-runtime-stats-transact-sql

Nguồn kinh nghiệm: EXP-SQL-05, EXP-SQL-07, EXP-SQL-12, EXP-SQL-15, EXP-SQL-18.

## Mẫu read-only: Query Store weighted average

Chạy trong DB cần phân tích (SQL 2016+, Query Store có dữ liệu, quyền đúng theo version). Mẫu xét interval giao với 1 giờ gần nhất theo UTC datetimeoffset, chỉ regular executions (0); group plan_id + execution_type + interval để gộp các row disk/in-memory của interval đang mở, sau đó weighted theo plan_id. avg_duration/avg_cpu_time gốc là µs; chia 1000.0 để ra ms. Cửa sổ theo interval, không cắt từng execution đúng biên phút; active interval có thể chưa flush. TOP sắp theo tổng duration, không phải p99. Không bật Query Store/đổi retention khi chưa duyệt.

```sql
WITH bounds AS (
    SELECT CAST(SYSUTCDATETIME() AS datetimeoffset) AS end_utc
), per_interval AS (
    SELECT rs.plan_id, rs.execution_type, rs.runtime_stats_interval_id,
           SUM(rs.count_executions) AS executions,
           SUM(rs.avg_duration * rs.count_executions) AS total_duration_us,
           SUM(rs.avg_cpu_time * rs.count_executions) AS total_cpu_us
    FROM sys.query_store_runtime_stats AS rs
    JOIN sys.query_store_runtime_stats_interval AS i
      ON i.runtime_stats_interval_id = rs.runtime_stats_interval_id
    CROSS JOIN bounds AS b
    WHERE i.end_time > DATEADD(hour, -1, b.end_utc)
      AND i.start_time < b.end_utc AND rs.execution_type = 0
    GROUP BY rs.plan_id, rs.execution_type, rs.runtime_stats_interval_id
)
SELECT TOP (30) plan_id, execution_type, SUM(executions) AS executions,
       SUM(total_duration_us) / NULLIF(SUM(executions), 0) / 1000.0 AS avg_duration_ms,
       SUM(total_cpu_us) / NULLIF(SUM(executions), 0) / 1000.0 AS avg_cpu_ms
FROM per_interval
GROUP BY plan_id, execution_type
ORDER BY SUM(total_duration_us) DESC;
```

Nguồn: https://learn.microsoft.com/sql/relational-databases/system-catalog-views/sys-query-store-runtime-stats-transact-sql ; https://learn.microsoft.com/sql/relational-databases/system-catalog-views/sys-query-store-runtime-stats-interval-transact-sql

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
