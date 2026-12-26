# Tài liệu đọc sâu — sqlserver-query-store-dmv-and-xevents

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-query-store-dmv-and-xevents/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Phương pháp
- sys.dm_exec_procedure_stats/query_stats/function_stats có phạm vi/hạn chế khác nhau; không đảm bảo union bắt mọi UDF/TVF/trigger/dynamic SQL. Xác định identity gồm DB, object/statement offsets, plan/handle/creation-time và epoch instance; không cộng parent với child nếu double count.
- Với Query Store đã bật, đọc query/plan/runtime_stats/runtime_stats_interval đúng DB; state READ_ONLY vẫn có dữ liệu lịch sử. Dùng time boundaries datetimeoffset, interval giao với yêu cầu, capture/flush/retention; weighted average sum(avg_metric*count)/sum(count) và max riêng. Active interval cần group plan_id, execution_type, runtime_stats_interval_id. Nếu chỉ interval thô không cắt chính xác phút, nêu độ phân giải.
- STRING_AGG(CAST(expr AS nvarchar(max)), N', ') tránh trần non-MAX, vẫn chịu cost/limit memory và parser. Nếu bị AST từ chối, lấy rows rồi tổng hợp client theo quyền. Không tự add whitelist.
- Native AST: select/CTE/UNION/INTERSECT/EXCEPT, không USE/SET/DECLARE/temp/EXEC/DBCC qua db_read. Source runtime/sql_safety.py là chân lý, có ngoại lệ đọc 3 bảng backup msdb được xác minh. Đọc object def qua sys.sql_modules join sys.objects/schema. Không mặc định NOLOCK.
- XEvents system_health nếu retention đủ; filter query/DB/time, xem overhead và privacy; số 15–30% trong case không định lượng chung. Nếu cần bật event mới, xin duyệt.
Nguồn Query Store: https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-query-store-runtime-stats-transact-sql

Nguồn kinh nghiệm: EXP-SQL-05, EXP-SQL-07, EXP-SQL-12, EXP-SQL-15, EXP-SQL-18.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
