# Memory SQL Server — đơn vị và cơ chế

Đối chiếu version/compat level. Dữ liệu cũ không phải kết quả live. Không thêm quyền hay bắt buộc một ngưỡng.

## Đơn vị gốc
| Nguồn | Đơn vị / lưu ý |
|---|---|
| sys.dm_exec_requests / sessions: cpu_time, total_elapsed_time; requests.wait_time | ms; CPU đa luồng có thể > elapsed |
| sys.dm_os_wait_stats / waiting_tasks; io_stall_*_ms | ms; tích lũy vs tức thời; delta cùng epoch |
| sys.dm_exec_query_stats/procedure_stats/function_stats: worker/elapsed time | µs theo docs từng cột, một số độ chính xác ms |
| Query Store runtime_stats: avg_duration/avg_cpu_time | µs; weighted by count; interval datetimeoffset |
| database_files/master_files.size; allocation_units pages; tempdb *_page_count; logical reads | 8-KB pages (check từng cột); MiB=pages/128, GiB=pages/131072 |
| requests.granted_query_memory | 8-KB pages, không phải KB |
| memory grant DMVs requested/granted/ideal/max_used; *_grant_kb | KB; hai max khác lần chạy không phải per-execution waste |
| AG log_send_queue_size/redo_queue_size | KB; log_send_rate/redo_rate KB/s |
| dm_os_volume_stats, dm_db_log_space_usage.*_in_bytes, backupset sizes | bytes; GiB=bytes/1073741824 |
| dm_db_log_info.vlf_begin_offset; vlf_size_mb | byte; MB; group theo file_id |
Kiểm tra tên cột/version thực; không suy mọi read/write cùng đơn vị.

## Cơ chế
- Data type precedence có thể ép kiểu biểu thức có ưu tiên thấp; conversion trên cột và SARGability tùy type/collation/optimizer; không mặc định CONVERT_IMPLICIT gây scan. Xem actual plan, conversion loss, semantics.
- XACT_STATE 1/0/-1: committable/no transaction/uncommittable. -1 không ghi/commit/rollback savepoint; read có thể được phép; xử lý theo owner transaction, rollback toàn bộ đúng nơi, propagate lỗi. Không tự thêm NOLOCK.
- SET PARSEONLY chỉ phân tích syntax, không compile/binding/execute; describe_first_result_set có giới hạn và chỉ tập đầu. Đối chiếu compile/test thật trong phạm vi được phép. EXCEPT distinct hai chiều + count tổng chưa đủ kiểm tra duplicate multiplicity (A=[1,1,2], B=[1,2,2] vẫn cùng set/count). So schema/toàn result sets, GROUP BY toàn bộ cột có thể so sánh + COUNT_BIG từng nhóm hoặc typed multiset client lossless với NULL, collation, precision và noncomparable types; kiểm tra ordering khi là contract, transaction/side effects. https://learn.microsoft.com/sql/t-sql/statements/set-parseonly-transact-sql
- STRING_AGG non-MAX có độ dài hữu hạn; cast input NVARCHAR(MAX) khi phù hợp, parser/cost vẫn cần kiểm tra; sql_variant không chứa MAX.
- Log truncation != shrink; inactive VLF ở cuối file mới cắt được. log_reuse_wait_desc + active epoch/backup/AG, không mặc định hai nhịp backup. NOTHING không đồng nghĩa empty. Đổi recovery model ảnh hưởng chain/RPO.
- AG send/harden/redo khác nhau; synchronous commit không đảm bảo redo instant; watermark ghost/version có thể pin dù redo queue thấp. GAM/DBCC PAGE cần quyền/version, không dùng mặc định. PLE/memory percentage/VLF count/redo queue/shrink steps case là ví dụ.
- AG secondary backup: trước SQL Server 2025, secondary đủ điều kiện hỗ trợ COPY_ONLY full và regular log (không differential; copy-only log không hỗ trợ trên secondary). Từ SQL Server 2025 (17.x), hỗ trợ thêm full và differential trên replica đủ điều kiện; không mặc định mọi replica/Distributed AG, role/preference không tự enforce. Kiểm tra loại backup, health/sync, concurrent backup restrictions, history local msdb, LSN, chain và restore proof; COPY_ONLY full không tạo differential base. https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/active-secondaries-backup-on-secondary-replicas-always-on-availability-groups
- Cache/DMV volatile: cùng identity/epoch mới đo delta chính xác; reset thì phần sau reset chỉ lower bound nếu thiếu nguồn bù. Query Store capture/interval/retention và XEvents scope phải xác minh.
Nguồn: https://learn.microsoft.com/sql/relational-databases/system-dynamic-management-objects/sys-dm-exec-query-stats-transact-sql ; https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-query-store-runtime-stats-transact-sql ; https://learn.microsoft.com/sql/relational-databases/logs/manage-the-size-of-the-transaction-log-file

---
Nguồn: [Memory production 26/12/2026](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/memory/universal_sqlserver_invariants.md). Bản gốc giữ nguyên tại Git.
