# SQL Server — chú giải chuyển giao theo từng hồ sơ

PROVENANCE: research_annotation trên teacher_candidate, không phải Experience local hay kết quả xác minh live. Mỗi ghi chú bổ sung điều kiện vận dụng, bằng chứng phân biệt và giới hạn tổng quát hóa. Đọc hồ sơ gốc trước khi áp dụng khi chi tiết liên quan; tuyệt đối không tự động admit vào Automated Learning.

## EXP-SQL-01

[Hồ sơ gốc](./sqlserver/EXP-SQL-01_resource_semaphore_108gb_memory_grant.md). Grant lớn nhưng CPU thấp có thể là overgrant; so requested/granted/max-used, execution count, elapsed và spill. Chỉ lọc sớm khi bảo toàn ngữ nghĩa; xác nhận instance/database và vai trò AG trước khi phân tích/thay đổi.

## EXP-SQL-02

[Hồ sơ gốc](./sqlserver/EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md). Attribution theo statement và plan thực, không chỉ tên procedure. Join elimination chỉ đúng dưới ràng buộc uniqueness, nullability và semantics tương ứng; kiểm tra ties, duplicate và kết quả; SET PARSEONLY không xác minh compile/binding.

## EXP-SQL-03

[Hồ sơ gốc](./sqlserver/EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md). Polling tần suất cao có thể làm churn cache; ưu tiên frequency × reads cùng bằng chứng I/O/cache, không dùng PLE cố định. Time filter phải giữ biên khoảng thời gian, timezone và hành vi qua nửa đêm.

## EXP-SQL-04

[Hồ sơ gốc](./sqlserver/EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md). Max latency không phải p99; tính percentile từ phân phối có đủ mẫu. Short-circuit chỉ đúng nếu hợp đồng cho phép thứ tự ưu tiên; kiểm tra duplicate/multi-match, cast và collation trước khi đổi truy vấn.

## EXP-SQL-05

[Hồ sơ gốc](./sqlserver/EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md). Procedure không có trong cache chưa chứng minh recompile; kiểm tra Query Store, eviction, restart và plan attributes. Soft-delete là ngữ nghĩa nghiệp vụ cần đồng ý; xác minh cả multiplicity, không chỉ EXCEPT hai chiều.

## EXP-SQL-06

[Hồ sơ gốc](./sqlserver/EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md). Chỉ dùng tìm kiếm theo PK làm bound thời gian khi invariant monotonic thật sự được chứng minh; kiểm tra backfill, late arrival, gap và biên. Giữ predicate ngữ nghĩa gốc và xác minh plan/index hiện có.

## EXP-SQL-07

[Hồ sơ gốc](./sqlserver/EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md). Monitor cũng có overhead; đo CPU/reads của chính truy vấn monitor. Lọc rẻ trước rồi lấy metadata/text khi cần, nhưng không bỏ qua sleeping blocker hoặc wait ngắn lặp nhiều; so grant/counter theo cùng mẫu.

## EXP-SQL-08

[Hồ sơ gốc](./sqlserver/EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md). XACT_STATE()=-1 không cho commit; xét ownership transaction, nested call, lỗi thực và version/CU trước khi sửa. Không bật XACT_ABORT hoặc NOLOCK hàng loạt; bảo toàn contract rollback/commit và tính nhất quán.

## EXP-SQL-09

[Hồ sơ gốc](./sqlserver/EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md). GZIP/LOB có trade-off CPU, storage, queryability và compatibility; kiểm tra view/read/write contract, quyền và hiệu năng trước/sau. Không mặc định FORCESEEK hoặc compression luôn tốt; query hint phải có bằng chứng.

## EXP-SQL-10

[Hồ sơ gốc](./sqlserver/EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md). Kiểm tra version/quyền của low-level allocation DMV, watermark ghost, log và replica; redo queue bằng 0 không đủ chứng minh reclaim. Không dùng cỡ 3–4 GB/16 MB cố định; shrink chỉ khi có lý do và kế hoạch dung lượng.

## EXP-SQL-11

[Hồ sơ gốc](./sqlserver/EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md). HTTP đồng bộ trong transaction có thể giữ worker/lock lâu; đo wait và duration cuối-cuối. Outbox là phương án thiết kế có điều kiện: atomicity, idempotency, delivery/retry và phối hợp ứng dụng; không tự chuyển kiến trúc.

## EXP-SQL-12

[Hồ sơ gốc](./sqlserver/EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md). Peak regression cần so interval/workload tương đồng qua statement/procedure và child execution. Cộng số liệu tránh double-counting; dùng weighted aggregate và phân biệt cache epoch, không gán toàn bộ peak cho outer proc.

## EXP-SQL-13

[Hồ sơ gốc](./sqlserver/EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md). Khi INSERT/MERGE lỗi dù target có vẻ đúng, xem trigger, synonym, view, FK và dependency cross-DB trong phạm vi được phép; xác nhận exact error/statement/DB context. Không mở rộng toàn instance theo mặc định. Xem transfer_notes.md về tunnel vision.

## EXP-SQL-14

[Hồ sơ gốc](./sqlserver/EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md). Báo cáo canonical phải giữ output contract, nhưng điều tra ad hoc có thể cần phạm vi khác do người dùng xác định. Chỉ hỏi khi mục tiêu/quyền thật sự không rõ; không dùng mẫu báo cáo cứng để từ chối một đích mới rõ ràng đã được cấp quyền.

## EXP-SQL-15

[Hồ sơ gốc](./sqlserver/EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md). Inventory backup ở replica local có thể thiếu lịch sử thực; đối chiếu msdb của nơi backup, role/preference, chain, media và restore evidence. SQL Server 2025 hỗ trợ full/diff trên secondary đủ điều kiện; kiểm tra version và loại backup, không áp COPY_ONLY cứng. Backup success không chứng minh restore được.

## EXP-SQL-16

[Hồ sơ gốc](./sqlserver/EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md). Phân biệt bảng log ứng dụng và file transaction log .ldf; xác minh log reuse wait, active tail VLF, workload, AG và chain. Chờ truncation tự nhiên khi phù hợp; không đổi SIMPLE hoặc shrink định kỳ để giải phóng dung lượng, bảo toàn RPO.

## EXP-SQL-17

[Hồ sơ gốc](./sqlserver/EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md). Giá trị số dạng text có thể chứa dấu bất đẳng thức, unit, locale hoặc censoring; <0.2 không bằng 0.2. Giữ nguyên dữ liệu, xác minh quy ước nghiệp vụ; TRY_CAST không giải quyết ngữ nghĩa, không tự đưa diễn giải lâm sàng.

## EXP-SQL-18

[Hồ sơ gốc](./sqlserver/EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md). STRING_AGG có giới hạn kiểu kết quả; cast input MAX khi thực sự cần, kiểm tra order và consumer/parser. Counter delta sau reset là lower bound hoặc không so sánh được; snapshot có thể bỏ lỡ đoạn trước reset, không coi thống kê thiếu là 0.
