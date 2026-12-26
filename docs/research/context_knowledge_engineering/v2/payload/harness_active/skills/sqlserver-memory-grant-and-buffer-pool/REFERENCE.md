# Tài liệu đọc sâu — sqlserver-memory-grant-and-buffer-pool

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-memory-grant-and-buffer-pool/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## DMV và chi tiết
- sys.dm_exec_query_resource_semaphores / sys.dm_exec_query_memory_grants, grant_time NULL, requested_memory_kb/granted_memory_kb/ideal_memory_kb/max_used_memory_kb; phân biệt query/small semaphores theo version và workload. sys.dm_exec_requests granted_query_memory tính 8 KB pages.
- sys.dm_exec_query_stats max_grant_kb/max_used_grant_kb là cực trị có thể từ khác executions; không lấy hiệu hai max làm grant waste chính xác một lượt. Kiểm tra actual plan/active grant hoặc phù hợp dữ liệu từng execution.
- sys.dm_os_performance_counters PLE theo NUMA, logical reads delta, physical I/O; sys.dm_os_buffer_descriptors có thể đắt, chỉ khi cần. Không suy PLE sẽ tăng theo tỷ lệ cố định khi giảm reads.
- Narrow key sorting, late LOB materialization, top N, accurate CE; đảm bảo stable ordering, duplicate/null và output. Metadata monitoring có thể fast-exit theo hợp đồng, giữ sleeping blockers khi cần, không bắt <=1% MAX_GRANT_PERCENT. Đo spill sau mỗi thay đổi.
- max server memory không giới hạn mọi allocation, tính headroom instance/OS/other processes, Thread Stack/CLR/linked server, AG. Resource governor và MGF theo version/compatibility. Thay đổi đã duyệt, đo peak trước/sau.

Nguồn kinh nghiệm: EXP-SQL-01, EXP-SQL-03, EXP-SQL-07, EXP-SQL-09, EXP-SQL-12.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
