# Teacher Candidate Experiences — tra cứu theo cơ chế

PROVENANCE: `teacher_candidate`. 34 hồ sơ do hai IDE chuyển giao; chưa phải kinh nghiệm local tự học. Các cue dưới đây là chỉ mục tìm kiếm, không phải kết luận hay quy trình bắt buộc, không thay thế hồ sơ chi tiết. Đọc hồ sơ liên quan bằng `read` rồi kiểm tra giả thuyết bằng bằng chứng hiện tại; các số liệu/địa chỉ/ngưỡng trong hồ sơ là lịch sử. `HIGH (VERIFIED)` của Teacher không đồng nghĩa xác minh độc lập tại hệ thống hiện tại.

## Infrastructure — Đường đi request, TLS, proxy và cache
- [EXP-INFRA-01](./infrastructure/EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md): URL có query / WebView lỗi: đối chiếu URI gốc, URI chuẩn hóa, nguồn Referer và trust boundary.
- [EXP-INFRA-02](./infrastructure/EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md): 502 ngắt quãng: phân biệt HTTP framing/chunked/gzip lỗi với backend timeout qua log và raw response.
- [EXP-INFRA-04](./infrastructure/EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md): SSO/OIDC qua nhiều hop: kiểm tra split DNS, hairpin NAT, TLS SNI và proxy đóng kết nối 444.
- [EXP-INFRA-08](./infrastructure/EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md): Timeout theo nhịp / nhiều TIME_WAIT: đối chiếu tái dùng kết nối, ephemeral ports và DNS.
- [EXP-INFRA-10](./infrastructure/EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md): 421 chỉ trên client dùng nhiều domain: so sánh SNI, Host, chứng chỉ và tái dùng kết nối HTTP/2.
- [EXP-INFRA-11](./infrastructure/EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md): CPU/TLS cao sau reload: xem worker thế hệ cũ, handshake, chờ đóng và tài nguyên.
- [EXP-INFRA-12](./infrastructure/EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md): SPA trắng/treo sau deploy: kiểm tra version assets/cache/client; case Clear-Site-Data gây tác dụng phụ và rollback. [Chú giải chuyển giao](./transfer_notes.md).
- [EXP-INFRA-05](./infrastructure/EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md): Chậm tải trang: tách timer proxy và fan-out tài nguyên, tránh gán chậm toàn bộ cho backend.

## Infrastructure — Tài nguyên, container, thay đổi và quan sát
- [EXP-INFRA-03](./infrastructure/EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md): Blue/green và chặn IP: xác minh mapping vhost/host, shared resources và false positive.
- [EXP-INFRA-06](./infrastructure/EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md): ENOSPC dù số liệu file không khớp: kiểm tra deleted-open FD, reserve, mount và inode.
- [EXP-INFRA-07](./infrastructure/EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md): Sai đích port/database trên host nhiều container: kiểm tra DNAT, bridge và chủ thể thực tế.
- [EXP-INFRA-09](./infrastructure/EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md): Tool timeout/flapping: tách lỗi transport với lỗi hệ thống, xem timer/check và đọc dữ liệu theo phạm vi.
- [EXP-INFRA-13](./infrastructure/EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md): Chuyển proxy nhiều hop: đo từng hop, thử thay đổi nhỏ có đường lùi, đánh giá affinity theo workload.
- [EXP-INFRA-14](./infrastructure/EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md): Batch PDF ảnh hưởng dịch vụ chung: cô lập workload, L7 health check, phân quyền logrotate.
- [EXP-INFRA-15](./infrastructure/EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md): Pipeline lock hoặc thời gian lệch: đối chiếu đồng hồ và vòng đời file descriptor/child process.
- [EXP-INFRA-16](./infrastructure/EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md): Rollout stateful: xác minh capacity, ranh giới scope và giới hạn bằng chứng, không ép triển khai.

## SQL Server — Nghẽn tài nguyên, chờ và điều tra
- [EXP-SQL-01](./sqlserver/EXP-SQL-01_resource_semaphore_108gb_memory_grant.md): CPU thấp nhưng SQL treo: kiểm tra memory grant/waiters và replica, không mặc định CPU là gốc.
- [EXP-SQL-03](./sqlserver/EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md): PLE giảm, I/O tăng: phân biệt tác nhân poll/scan làm churn buffer với lỗi lưu trữ.
- [EXP-SQL-07](./sqlserver/EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md): Query monitoring gây tải và không thấy root blocker sleeping: kiểm tra overhead và dependency của observer.
- [EXP-SQL-11](./sqlserver/EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md): CPU/độ trễ cao dù ít đọc: cân nhắc gọi HTTP đồng bộ/ngoại vi trong tiến trình SQL.
- [EXP-SQL-13](./sqlserver/EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md): INSERT lỗi ở DB A: lần theo dependency transaction/log/audit DB có liên quan, chỉ mở rộng trong scope. [Chú giải chuyển giao](./transfer_notes.md).
- [EXP-SQL-16](./sqlserver/EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md): DB tăng dung lượng: phân biệt bảng dữ liệu/log hãng, file tlog và VLF đang active.
- [EXP-SQL-18](./sqlserver/EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md): Collector DMV nhiều nguồn: kiểm tra giới hạn kiểu chuỗi, reset cache, identity mẫu và phép tính delta.

## SQL Server — Execution Plan, truy vấn và tính đúng kết quả
- [EXP-SQL-02](./sqlserver/EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md): Giả thuyết bottleneck sai: đối chiếu stats cấp statement, dependencies của inline TVF và kết quả trước/sau.
- [EXP-SQL-04](./sqlserver/EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md): Tail latency của lookup đa tiêu chí: xem truy vấn, collation và điều kiện tương đương trước khi đổi cơ chế tìm.
- [EXP-SQL-05](./sqlserver/EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md): Plan cache thiếu/không đại diện: tìm nguồn thống kê khác; kiểm tra soft-delete và tương đương kết quả.
- [EXP-SQL-06](./sqlserver/EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md): Báo tối ưu nhưng vẫn scan: so sánh plan thực, index thực tế và tính đúng khi đổi cách dò.
- [EXP-SQL-08](./sqlserver/EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md): Severe error/transaction doomed: XACT_STATE và phiên bản engine/inlining; không gán lỗi cho một nguyên nhân khi chưa đo.
- [EXP-SQL-12](./sqlserver/EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md): Regression sau deploy: so sánh cùng tải, statement con và plan/time window.
- [EXP-SQL-17](./sqlserver/EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md): Dữ liệu numeric lưu text: xác định ngữ nghĩa chuyển đổi và dữ liệu bẩn trước khi tổng hợp cửa sổ.

## SQL Server — HA, storage, backup và scope
- [EXP-SQL-09](./sqlserver/EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md): LOB/JSON cache lớn tác động AG: đo storage, log/replication và tính tương thích dữ liệu; nén chỉ là giả thuyết.
- [EXP-SQL-10](./sqlserver/EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md): Shrink LOB không tiến: xem watermark/ghost và replica, không mặc định shrink là giải pháp.
- [EXP-SQL-14](./sqlserver/EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md): Báo cáo nhiều máy: giữ đúng identity và scope, không lẫn target ngoài phạm vi.
- [EXP-SQL-15](./sqlserver/EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md): Backup thiếu DB: đối chiếu inventory với lịch sử và khả năng phục hồi; xác minh đúng artifact trước thực thi.

Hồ sơ/đánh giá gốc còn nguyên trong INDEX.original.md và các thư mục chuyên gia. Các trường hợp khác có thể tìm theo từ khóa nội dung hoặc đọc index gốc, không bắt buộc đọc toàn bộ.
