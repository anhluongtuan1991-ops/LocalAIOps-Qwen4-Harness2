# Tài liệu đọc sâu — sqlserver-memory-grant-and-buffer-pool

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-memory-grant-and-buffer-pool/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## DMV và chi tiết
- sys.dm_exec_query_resource_semaphores / sys.dm_exec_query_memory_grants, grant_time NULL, requested_memory_kb/granted_memory_kb/ideal_memory_kb/max_used_memory_kb; phân biệt query/small semaphores theo version và workload. sys.dm_exec_requests granted_query_memory tính 8 KB pages.
- sys.dm_exec_query_stats max_grant_kb/max_used_grant_kb là cực trị có thể từ khác executions; không lấy hiệu hai max làm grant waste chính xác một lượt. Kiểm tra actual plan/active grant hoặc phù hợp dữ liệu từng execution.
- sys.dm_os_performance_counters PLE theo NUMA, logical reads delta, physical I/O; sys.dm_os_buffer_descriptors có thể đắt, chỉ khi cần. Không suy PLE sẽ tăng theo tỷ lệ cố định khi giảm reads.
- Narrow key sorting, late LOB materialization, top N, accurate CE; đảm bảo stable ordering, duplicate/null và output. Metadata monitoring có thể fast-exit theo hợp đồng, giữ sleeping blockers khi cần, không bắt <=1% MAX_GRANT_PERCENT. Đo spill sau mỗi thay đổi.
- max server memory không giới hạn mọi allocation, tính headroom instance/OS/other processes, Thread Stack/CLR/linked server, AG. Resource governor và MGF theo version/compatibility. Thay đổi đã duyệt, đo peak trước/sau.

Nguồn kinh nghiệm: EXP-SQL-01, EXP-SQL-03, EXP-SQL-07, EXP-SQL-09, EXP-SQL-12.

## Mẫu read-only: memory grants hiện tại

Kết nối DB đích; join session_id + request_id (tránh nhân nhầm các request MARS). Đây là ảnh active grants, không phải lịch sử tất cả executions. grant_time NULL và wait_time_ms gợi ý đang chờ grant; NULL/mất row không phải 0. Dùng quyền DMV hiện có; TOP và lọc DB giới hạn kết quả nhưng không bảo đảm overhead bằng 0. Text có thể chứa dữ liệu nhạy cảm; không công bố ngoài scope. Đơn vị đầy đủ ở memory/universal_sqlserver_invariants.md.

```sql
SELECT TOP (50) g.session_id, g.request_id, r.database_id,
       g.requested_memory_kb, g.granted_memory_kb, g.used_memory_kb,
       g.max_used_memory_kb, g.wait_time_ms, r.wait_type, g.grant_time,
       t.text AS batch_text
FROM sys.dm_exec_query_memory_grants AS g
JOIN sys.dm_exec_requests AS r
  ON r.session_id = g.session_id AND r.request_id = g.request_id
OUTER APPLY sys.dm_exec_sql_text(r.sql_handle) AS t
WHERE r.database_id = DB_ID()
ORDER BY g.wait_time_ms DESC, g.requested_memory_kb DESC;
```

Nguồn: https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-views/sys-dm-exec-query-memory-grants-transact-sql

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
