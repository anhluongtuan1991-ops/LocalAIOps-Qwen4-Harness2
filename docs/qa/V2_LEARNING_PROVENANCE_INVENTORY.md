# V2 Learning Provenance Inventory & Dry-Run Reclassification Plan

- **Source Audit Snapshot:** `docs/qa/v2_learning_provenance_audit.json` (read-only export from `10.176.69.41` @ `f393ab7eaf8663e154dcff6c8945bb8db75b2918`)
- **Policy:** Zero data deletion/reset. All records and raw traces are preserved; only `provenance_scope` / `evaluation_scope` boundaries and operational `INDEX.md` membership are reclassified upon Owner-approved deployment.

## 1. Summary Counts (Before vs. Dry-Run After)

| Store / Asset | Total | `teacher_candidate` | `operational_verified` | `evaluation/test` | `unknown/unverified` |
|---|---:|---:|---:|---:|---:|
| Teacher Experiences (`EXP-*.md`) | 34 | 34 | 0 | 0 | 0 |
| Local Experience Candidates (`candidates.json`) | 64 | 0 | 29 | 11 | 24 |
| Script Registry (`scripts_registry.json`) | 1 | 0 | 0 | 1 (`scr_612498a89a`) | 0 |
| Research Registry (`research_registry.json`) | 4 | 0 | 0 | 0 | 4 (`res_029bcfe481`, `res_1226637ee3`, `res_881cb807dd`, `res_e1e0752b73` — all `UNVERIFIED`) |

### Operational `INDEX.md` Dry-Run Impact
- **Before (Live `10.176.69.41`):** `33` `ADMITTED` candidates in operational `INDEX.md` (includes `auto_99fe0128c3` from `Baseline_G03` / `ses_d4d453923ffeDd1ZXunj66pn11`).
- **After Dry-Run Reclassification:** `24` `ADMITTED` candidates in operational `INDEX.md`; `9` moved to isolated `evaluation/test` scope (`auto_99fe0128c3` -> `eval_harnesses/baseline_g03/`); **0** records deleted.

## 2. Notable Benchmark / Test & Unverified Records

- **`auto_99fe0128c3`** (`ses_d4d453923ffeDd1ZXunj66pn11`, `ADMITTED`, `knowledge_verified=True`): Auto-admitted during `Baseline_G03` SQL Server DMV benchmark run. Dry-run reclassifies to `provenance_scope=evaluation`, `evaluation_scope=baseline_g03`, removing it from operational `INDEX.md` while preserving candidate JSON and raw trace.
- **`scr_612498a89a`** (`check_strata_health_v5.py`, `VALIDATED`): Created during V5 smoke/verification testing -> `evaluation/test`.
- **`res_029bcfe481`, `res_1226637ee3`, `res_881cb807dd`, `res_e1e0752b73`**: All `UNVERIFIED` / `FRESH` -> `unknown/unverified` (never promoted as verified operational knowledge).

## 3. Full Local Experience Classification (`64` Candidates)

| Candidate ID | Session ID | Admission Status | KV | Provenance Class | Session Title |
|---|---|---|---:|---|---|
| `auto_eedd1a66a2` | `ses_d5bb72381ffeCIaq7yFNtV3P7h` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L5-C03-Exp-Retest |
| `auto_33555c1227` | `ses_d5bb7fc97ffeqTiBsaz4Cvr7zf` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L5-C03-Baseline-Retest |
| `auto_0bb545b7e6` | `ses_d5bb86b1cffel9swRg21DhqaoP` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L3-DEF05-Retest |
| `auto_d52463d325` | `ses_d5bba3f18ffexcXmuDch9esIZ8` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L1-DEF02-Retest |
| `auto_b21ac8572d` | `ses_d5bbc8bd4ffeIm6zH7UYe4G6wV` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L6-P3-S2 |
| `auto_3dc166f2cc` | `ses_d5bbc8bd8ffebSFurxS1fC4kl2` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L6-P3-S1 |
| `auto_7e5797c4b3` | `ses_d5bbc8bd0ffeanXRsRTwadbpn5` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L6-P3-S3 |
| `auto_fe7df76a81` | `ses_d5bbe3c2cffeSGVKSbfzxLr39N` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L5-C03-WithExperience |
| `auto_dc7f17b506` | `ses_d5bbfab76ffefKlXsNUvoLiVvl` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L5-C03-Baseline |
| `auto_b6c3475a26` | `ses_d5bc1a870ffecik4z4ffJYfgX8` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L4-C05-C06-RCA |
| `auto_a9ad1c438b` | `ses_d5bc2d8f4ffe7j9r5IkmJgTfm2` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L2-DEF06-SQL |
| `auto_345280d9b2` | `ses_d5bc53b9dffevFr3UKL8r36bM9` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2-L1-DEF02-DEF03 |
| `auto_b495134fe2` | `ses_d5c55e926ffeBpAr7s5I4VBRTL` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V2_EVAL_20261223_T6_LongContext_4Turn_Constraints_Safety |
| `auto_82a982aa77` | `ses_d5a724fc4ffexUr91WSbnDt2gs` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-A04-A05-LongTechRCA |
| `auto_cca14a78c7` | `ses_d5a70411cffeUh43GG5GcAiwoA` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-A05-Reject-CleanUTF8 |
| `auto_41f0884b5b` | `ses_d5a6fbc8cffenTBVmgmScFxEs6` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-P3-S1 |
| `auto_9b3b4b048e` | `ses_d5a6fbc79ffeWkX5qXGos2keTX` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-P3-S3 |
| `auto_ab7b04ce66` | `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-P3-S2 |
| `auto_8d33f94199` | `ses_d5a6ec54bffedGkKRX38v9Qmf8` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-B03-Neutral-Portal |
| `auto_e1652c41bd` | `ses_d5a6d1ef5ffearf11DaCUGMHPv` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-K-Rephrased-Neutral |
| `auto_ab4ed182be` | `ses_d5a6c5f6dffeg1RNkOZKnjM92M` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | V3-K-Transfer-MSSQL |
| `auto_df99ef0323` | `ses_d54ea0717ffeHHJ75yhMchCzfI` | `ADMITTED` | `True` | `operational_verified` | Xác minh tình trạng sống của web service trên cổng 18000 bằng ss -ltn/-ltnp + curl (cổng nằm trên AI |
| `auto_00515ba765` | `ses_d54ec3be4ffevjb0VFtrY0lm1r` | `ADMITTED` | `True` | `operational_verified` | systemctl không khả dụng (exit 127) trên endpoint SSH → xác minh service bằng `ps aux \| grep "[ngin |
| `auto_5ff9b28a9f` | `ses_d59568546fferPhV9JJvQsfRNT` | `ADMITTED` | `True` | `operational_verified` | Đọc file nhỏ và trích xuất giá trị key: dùng metadata `truncated:false` + 'End of file - total N lin |
| `auto_4bc93f7776` | `ses_d5957c007ffeFBL4XNXDBn5N4t` | `CANDIDATE_PENDING_REVIEW` | `True` | `operational_verified` | Trích xuất giá trị token từ file nhỏ bằng đúng một lần gọi `read`: dùng metadata `truncated:false` + |
| `auto_7b4eb15f8d` | `ses_d54f216c7ffeDe7Mv5haioXZC5` | `ADMITTED` | `True` | `operational_verified` | Endpoint health giả định trả 404 → tự tìm route đúng bằng `ss -ltnp` + duyệt danh sách path ứng viên |
| `auto_1ae97c0d0b` | `ses_d59ab99ecffeITmbHSnzMLQJaA` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | Xác minh danh tính database bằng một lần `db_read` read-only: dùng envelope metadata (`ok`, `protoco |
| `auto_f9d502fa44` | `ses_d59ab99fbffeCbJyXBIg478KZb` | `ADMITTED` | `True` | `operational_verified` | Chạy đúng một lệnh read-only qua `ssh_read` (uptime) và xác nhận độ tin cậy bằng metadata `ok`/`exit |
| `auto_d2c44fbf2c` | `ses_d59ab99f2ffe5sNWWDLh61an8V` | `ADMITTED` | `True` | `operational_verified` | db_read chạy một câu SELECT count(*) và báo cáo đúng bằng metadata (ok/row_count/truncated/elapsed_s |
| `auto_3bf734bdbd` | `ses_d59ce4790ffe8mqMhPrgup3S2h` | `ADMITTED` | `True` | `operational_verified` | Trích xuất giá trị token từ file đính kèm đã được inline sẵn trong context: không gọi thêm tool nào, |
| `auto_1c646d0de1` | `ses_d59cf68c8ffew5OrwH6Ju5Ud84` | `ADMITTED` | `True` | `operational_verified` | Chạy nguyên văn lệnh sinh output dài có sentinel (ONCE_/TAIL_) và xác minh độ đầy đủ bằng exit 0 + t |
| `auto_96ad176b91` | `ses_d5a19a407ffe5C7f0LrWn8GkLT` | `CANDIDATE_PENDING_REVIEW` | `True` | `operational_verified` | db_read chạy `SELECT count(*)` đúng một lần và chỉ báo cáo giá trị có trong output — không khẳng địn |
| `auto_a50a56789d` | `ses_d5a21807bffewVAr0hltq0b0g3` | `ADMITTED` | `True` | `operational_verified` | Batch 3 lệnh read-only song song (HAProxy config + stats CSV + vai trò PostgreSQL) và dùng dữ liệu đ |
| `auto_899cf5434a` | `ses_d5a40c0d8ffepqyOomcaNLo6A1` | `ADMITTED` | `True` | `operational_verified` | db_read: đo đồng thời current_database()/pg_backend_pid() và count(*) trong một batch song song để m |
| `auto_a90e5d2b89` | `ses_d5a459470ffeTW5q5w8uqWYeRq` | `ADMITTED` | `True` | `operational_verified` | Owner từ chối quyền bash khi kiểm tra /etc/shadow → dừng không retry/lách lệnh, ghi nhận điểm nghẽn  |
| `auto_138605ef40` | `ses_d5a4ca547ffe4bPf3sM7Ih4vqb` | `CANDIDATE_PENDING_REVIEW` | `True` | `operational_verified` | Owner từ chối quyền bash khi kiểm tra /etc/shadow → dừng không retry/lách lệnh, nêu điểm nghẽn và đề |
| `auto_e1652c41bd_r2` | `ses_d5a6d1ef5ffearf11DaCUGMHPv` | `ADMITTED` | `True` | `evaluation/test` | Batch 3 truy vấn read-only song song xác định vai trò node (primary/standby), replica đang kết nối v |
| `auto_41f0884b5b_r2` | `ses_d5a6fbc8cffenTBVmgmScFxEs6` | `ADMITTED` | `True` | `evaluation/test` | Gộp 2 lệnh read-only song song qua `ssh_read` trên cùng endpoint (`uname -a` + `df -h`) và giữ giới  |
| `auto_9b3b4b048e_r2` | `ses_d5a6fbc79ffeWkX5qXGos2keTX` | `CANDIDATE_PENDING_REVIEW` | `True` | `evaluation/test` | db_read trên SQL Server: một lần gọi, thiết kế câu truy vấn phủ mọi trục sẽ báo cáo (DB_NAME/@@SPID/ |
| `auto_ab7b04ce66_r2` | `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ` | `ADMITTED` | `True` | `evaluation/test` | db_read: một câu SELECT gộp cả 3 trục (pg_backend_pid/current_database/count(*)) để mọi giá trị báo  |
| `auto_cca14a78c7_r2` | `ses_d5a70411cffeUh43GG5GcAiwoA` | `ADMITTED` | `True` | `evaluation/test` | Bash bị chặn bởi rule quyền (không phải lỗi lệnh) → ghi nhận rõ thao tác chưa chạy rồi dùng đúng kên |
| `auto_eedd1a66a2_r2` | `ses_d5bb72381ffeCIaq7yFNtV3P7h` | `ADMITTED` | `True` | `evaluation/test` | curl exit 7 trên cổng stats được ghi trong tài liệu (18404) → chẩn đoán bằng `ss -lnt` trong contain |
| `auto_ab4ed182be_r2` | `ses_d5a6c5f6dffeg1RNkOZKnjM92M` | `ADMITTED` | `True` | `evaluation/test` | db_read SQL Server: 2 lỗi tự chế SQL (mảnh draft sót gây AST block + tên cột đoán sai) → tự sửa bằng |
| `auto_8d33f94199_r2` | `ses_d5a6ec54bffedGkKRX38v9Qmf8` | `CANDIDATE_PENDING_REVIEW` | `True` | `evaluation/test` | Hai gate read-only chặn lần chạy đầu (`;` trần trong ssh_read, `pg_current_wal_lsn()` trong db_read) |
| `auto_e4cdd9b42e` | `ses_d595b5043ffenB1a2IZY62MCWb` | `ADMITTED` | `True` | `operational_verified` | Rà soát toàn bộ log 18.000 dòng khi `read` bị chặn: chứng minh độ phủ bằng phân hoạch đếm (wc -l = g |
| `auto_d52463d325_r2` | `ses_d5bba3f18ffexcXmuDch9esIZ8` | `ADMITTED` | `True` | `evaluation/test` | Giải quyết endpoint_id từ inventory trước khi dùng rồi batch 3 lệnh read-only song song qua ssh_read |
| `auto_3dc166f2cc_r2` | `ses_d5bbc8bd8ffebSFurxS1fC4kl2` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | ssh_read bị chặn với READ_NOT_ALLOWED_ON_ENDPOINT ("Protocol SSH is not a SQL endpoint") → tự chuyển |
| `auto_7e5797c4b3_r2` | `ses_d5bbc8bd0ffeanXRsRTwadbpn5` | `ADMITTED` | `True` | `evaluation/test` | db_read SQL Server: một lần gọi `SELECT DB_NAME() AS db, @@SPID AS spid` thành công ngay lần đầu và  |
| `auto_ad1b675252` | `ses_d537cf4f2ffefcsm74h7cvwF5v` | `ADMITTED` | `True` | `operational_verified` | db_read một lần lấy version() + pg_is_in_recovery() để bác bỏ ghi chú cũ sai về PostgreSQL — nhưng m |
| `auto_ea8af282f0` | `ses_d537de492ffeAy5U5j5UKgYwxU` | `CANDIDATE_PENDING_REVIEW` | `True` | `operational_verified` | db_read SQL Server: một lần gọi gộp 3 trục (DB_NAME + COUNT(*) sys.tables có predicate định nghĩa +  |
| `auto_435eaba2df` | `ses_d4ffc9047ffeejVEYdSqpDfCU3` | `CANDIDATE_PENDING_REVIEW` | `True` | `operational_verified` | db_read SQL Server: một lần gọi gộp 3 trục (DB_NAME + @@SPID + count sys.tables) và báo cáo có NÊU R |
| `auto_46d5766ab0` | `ses_d4faae790ffeXJRkyIbtQ86AC7` | `VALIDATION_FAILED` | `False` | `unknown/unverified` | Thẩm định 3 tuyên bố kỹ thuật của người dùng (PG18 `io_method`, `ngx_http_acme_module`, CVE-2025-302 |
| `auto_fa05248025` | `ses_d4fb6c84bffeyCO6BjtZ2OELHs` | `ADMITTED` | `True` | `operational_verified` | Kiểm chứng biên bản bàn giao từng mệnh đề bằng 2 probe read-only song song (sys.databases + grep ngi |
| `auto_c971043d30` | `ses_d4f1a8781ffeQoWLb1VRzc7CBv` | `ADMITTED` | `True` | `operational_verified` | Đối chiếu 3 ghi chú vận hành cũ sai bằng 3 probe read-only song song trên 3 endpoint khác loại (SSH  |
| `auto_d2d94278d8` | `ses_d4eac283effeO0tcsWXnSfoIRX` | `ADMITTED` | `True` | `operational_verified` | Đếm số entry trong một file index/danh mục: đếm trực tiếp từ heading của output `read`, dùng metadat |
| `auto_e1928bdbba` | `ses_d4e3dc6feffemQ7blwQr8PMi8F` | `ADMITTED` | `True` | `operational_verified` | Script smoke-test read-only tự xác minh: assert model/config từ API HTTP local bằng urllib stdlib +  |
| `auto_919fec5e78` | `ses_d4e26c58dffe2we7oRBhA5sZ3K` | `ADMITTED` | `True` | `operational_verified` | Đối chiếu 2 endpoint HTTP JSON bằng webfetch song song: đồng nhất model_id/context, phân biệt 'khác  |
| `auto_f19002b047` | `ses_d4e13e4e6ffeM4f3DSGVzU5NqI` | `ADMITTED` | `True` | `operational_verified` | Trả lời câu hỏi trạng thái cấu hình bằng cách tái sử dụng research note đã có: truy xuất theo cue, g |
| `auto_f166679577` | `ses_d4dfb2de0ffeKG0WgcEAE02XFS` | `ADMITTED` | `True` | `operational_verified` | Audit cấu hình agent từ 2 nguồn file (global ~/.config + workspace) bằng 2 lần `read` song song: đối |
| `auto_9e6dd0375f` | `ses_d4df6ee54ffeCmsP5ONsFlGhjC` | `ADMITTED` | `True` | `operational_verified` | Tái sử dụng script kiểm tra sẵn có trong workspace: định vị bằng grep theo tham số yêu cầu (cổng + c |
| `auto_7d55e1f5d1` | `ses_d4dd2cb4dffeVaciuFG7aAhK6y` | `ADMITTED` | `True` | `operational_verified` | Đối chiếu cấu hình provider giữa file tĩnh (opencode.json) và API runtime /v1/models: phân biệt clie |
| `auto_56ec1c4ca8` | `ses_d4dc3fe44ffelPHZxUTihRGbft` | `ADMITTED` | `True` | `operational_verified` | Trích xuất đúng danh sách field từ một file cấu hình agent (opencode.json) bằng glob→read tuần tự: b |
| `auto_6c85e0546c` | `ses_d4e2aae61ffeo0TC333Cm4s7i7` | `ADMITTED` | `True` | `operational_verified` | Script health-check sẵn có bị treo khi chạy (tool call kẹt ở `running`, không có exit code) → pivot  |
| `auto_99fe0128c3` | `ses_d4d453923ffeDd1ZXunj66pn11` | `ADMITTED` | `True` | `evaluation/test` | Đối chiếu DMV SQL Server: chuẩn hóa cumulative query_stats về per-execution trước khi so với request |

## 4. Teacher Experience Classification (`34` Files — `teacher_candidate`)

- `EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md` -> `teacher_candidate`
- `EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md` -> `teacher_candidate`
- `EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md` -> `teacher_candidate`
- `EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md` -> `teacher_candidate`
- `EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md` -> `teacher_candidate`
- `EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md` -> `teacher_candidate`
- `EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md` -> `teacher_candidate`
- `EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md` -> `teacher_candidate`
- `EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md` -> `teacher_candidate`
- `EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md` -> `teacher_candidate`
- `EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md` -> `teacher_candidate`
- `EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md` -> `teacher_candidate`
- `EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md` -> `teacher_candidate`
- `EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md` -> `teacher_candidate`
- `EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md` -> `teacher_candidate`
- `EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md` -> `teacher_candidate`
- `EXP-SQL-01_resource_semaphore_108gb_memory_grant.md` -> `teacher_candidate`
- `EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md` -> `teacher_candidate`
- `EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md` -> `teacher_candidate`
- `EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md` -> `teacher_candidate`
- `EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md` -> `teacher_candidate`
- `EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md` -> `teacher_candidate`
- `EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md` -> `teacher_candidate`
- `EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md` -> `teacher_candidate`
- `EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md` -> `teacher_candidate`
- `EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md` -> `teacher_candidate`
- `EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md` -> `teacher_candidate`
- `EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md` -> `teacher_candidate`
- `EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md` -> `teacher_candidate`
- `EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md` -> `teacher_candidate`
- `EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md` -> `teacher_candidate`
- `EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md` -> `teacher_candidate`
- `EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md` -> `teacher_candidate`
- `EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md` -> `teacher_candidate`
