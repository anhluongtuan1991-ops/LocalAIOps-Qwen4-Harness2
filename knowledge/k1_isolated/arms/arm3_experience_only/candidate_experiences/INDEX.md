# Candidate Experience Library Index (Teacher Provenance — Isolated K1)

> **Lưu ý:** Toàn bộ 34 mục dưới đây là `teacher_candidate` (không phải kinh nghiệm AI Local tự học qua Harness² Reflection). Đọc `EXPERIENCE` cụ thể bằng tool `read` khi cần.

## Infrastructure (`candidate_experiences/infrastructure/INDEX.md`)
# Danh Mục Kinh Nghiệm Thực Chiến Ứng Viên (`Candidate Experiences` — Khối Hạ Tầng)

> **Trạng thái kiểm duyệt**: **`TEACHER_CANDIDATE_PENDING_QA`**  
> Toàn bộ `16` hồ sơ dưới đây là kinh nghiệm xử lý sự cố thực tế (bao gồm cả các ca thành công, các ca gặp lỗi công cụ/tác dụng phụ phải rollback, và các ca dừng đúng giới hạn bằng chứng) do `IDE Infrastructure` tổng hợp và khử sạch thông tin nhạy cảm để trình **Independent QA** thẩm định.  
> **Lưu ý minh bạch**: Đây là nguồn `Candidate Experience` đầu vào; tài liệu này **không** tự giả mạo kết quả `Proposer / Selector / Reflection` của vòng lặp `Harness²`.

| Mã Hồ Sơ | Tệp Kinh Nghiệm | Miền Kỹ Thuật Chính | Loại Kết Quả Thực Tế | Độ Tin Cậy |
| :--- | :--- | :--- | :--- | :---: |
| **`EXP-INFRA-01`** | [`EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md`](./EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md) | Nginx, `$uri` vs `$request_uri`, WebView `Referer`, `real_ip` | Khắc phục thành công | `HIGH (VERIFIED)` |
| **`EXP-INFRA-02`** | [`EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md`](./EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md) | HAProxy `show errors`, HTTP/1.1 Chunked Gzip, Raw Socket | Khắc phục thành công | `HIGH (VERIFIED)` |
| **`EXP-INFRA-03`** | [`EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md`](./EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md) | Docker Blue/Green, Multi-vhost, Antivirus False IP Block | Thành công + Khắc phục tác dụng phụ chặn nhầm IP | `HIGH (VERIFIED)` |
| **`EXP-INFRA-04`** | [`EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md`](./EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md) | Split-Horizon DNS, Upstream TLS SNI, OAuth Buffers, Nginx `444` | Khắc phục thành công | `HIGH (VERIFIED)` |
| **`EXP-INFRA-05`** | [`EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md`](./EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md) | HAProxy Timers, 19.4M Log Sweep-Line, SPA `N+1` Fan-Out | Xác định gốc rễ FE + Ghi nhận giới hạn thiếu log IIS | `HIGH (VERIFIED)` |
| **`EXP-INFRA-06`** | [`EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md`](./EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md) | Linux VFS `ENOSPC`, Deleted-Open FD, `ext4` `5%` Reserve | Khắc phục `0s` downtime + Quy hoạch 3 ổ đĩa | `HIGH (VERIFIED)` |
| **`EXP-INFRA-07`** | [`EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md`](./EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md) | CentOS 7 Docker Co-tenancy, PG `:5432` Trap, Hidden DNAT | Ngăn chặn chạm nhầm DB + Sửa định tuyến bridge | `HIGH (VERIFIED)` |
| **`EXP-INFRA-08`** | [`EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md`](./EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md) | TCP `TIME_WAIT` Exhaustion, `keepalive`, DNS `+5000ms` Stall | Khắc phục `0s` downtime | `HIGH (VERIFIED)` |
| **`EXP-INFRA-09`** | [`EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md`](./EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md) | SSH `PipeTimeout` Recovery, HAProxy `timeout check 2s` Flap | Tự phục hồi sau lỗi timeout công cụ + Tìm ra 3 lỗi ẩn | `HIGH (VERIFIED)` |
| **`EXP-INFRA-10`** | [`EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md`](./EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md) | HTTP/2 Connection Coalescing, Wildcard TLS, `HTTP 421` | Khắc phục `0s` downtime | `HIGH (VERIFIED)` |
| **`EXP-INFRA-11`** | [`EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md`](./EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md) | `2-vCPU` Starvation, Stuck Shutting-Down Workers, TLS Cache | Thu hồi `~43%` CPU + Giảm độ trễ TLS WAN | `HIGH (VERIFIED)` |
| **`EXP-INFRA-12`** | [`EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md`](./EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md) | iOS/SPA Cache Freeze, `Clear-Site-Data` Backfire & Rollback | **Thất bại thử nghiệm xả cache từ xa -> Rollback & Chuẩn hóa TTL** | `HIGH (VERIFIED)` |
| **`EXP-INFRA-13`** | [`EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md`](./EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md) | `PA1 -> PA2` Loopback Hop Removal, Nginx/HAProxy CPU Pinning | Chuyển đổi kiến trúc an toàn có đường lùi tức thì | `HIGH (VERIFIED)` |
| **`EXP-INFRA-14`** | [`EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md`](./EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md) | Dedicated Batch PDF HAProxy Sidecar, IIS L7 Check, `logrotate` `su` | Nhân bản độc lập không chạm LB chính + Cô lập node IIS `500` | `HIGH (VERIFIED)` |
| **`EXP-INFRA-15`** | [`EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md`](./EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md) | Edge NTP/Chrony Clock Drift, `flock(2)` OFD Child FD Leak | Đồng bộ chuẩn NTP nội bộ + Chống kẹt khóa pipeline | `HIGH (VERIFIED)` |
| **`EXP-INFRA-16`** | [`EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md`](./EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md) | Host Capacity NO-GO Audit, MCP `404` Session, Scope Guard | **Chặn rollout thiếu tài nguyên thật + Dừng đúng phạm vi** | `HIGH (VERIFIED)` |


## SQL Server (`candidate_experiences/sqlserver/INDEX.md`)
# SQL Server DBA Real-World Candidate Experiences Index

> **Lưu ý Kiểm duyệt (QA Governance Note)**: Toàn bộ **18 hồ sơ kinh nghiệm (`EXP-SQL-01` .. `EXP-SQL-18`)** trong thư mục này là **Experience ứng viên (`CANDIDATE_FOR_QA_REVIEW`)** được tổng hợp và làm sạch từ quá trình quản trị, tối ưu và xử lý sự cố SQL Server thực tế của IDE SQL Server. Tài liệu này **không tự giả mạo kết quả Selection hay Reflection của Harness²** và sẵn sàng cho quy trình kiểm duyệt QA độc lập.

| ID | Tệp Hồ sơ Experience | Lĩnh vực / Cơ chế Cốt lõi | Loại Bài học | Mức Tin cậy |
| :-: | :--- | :--- | :---: | :---: |
| `EXP-SQL-01` | `EXP-SQL-01_resource_semaphore_108gb_memory_grant.md` | Treo máy chủ Readable Secondary dù CPU thấp do Bom RAM Grant `108.4 GB` (`RESOURCE_SEMAPHORE`), vá qua Primary đồng bộ AG | Sự cố Khẩn cấp / Memory | High (`VERIFIED`) |
| `EXP-SQL-02` | `EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md` | Bác bỏ giả thuyết ban đầu bằng DMV cấp câu lệnh, mở khóa Join Elimination cho Inline TVF (50 Store gọi) & bắt lỗi trùng cột mà `PARSEONLY` bỏ lọt | Execution Plan / Verification | High (`VERIFIED`) |
| `EXP-SQL-03` | `EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md` | Khôi phục `PLE` từ `12s` lên `>28,000s` bằng tối ưu Zero-Index cụm màn hình LCD quét `1,036 TB` RAM/tuần gây đọc đĩa chéo | Buffer Pool / Zero-Index | High (`VERIFIED`) |
| `EXP-SQL-04` | `EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md` | Xử lý độ trễ đuôi `p99 = 50s` trên thủ tục tìm tài khoản qua 2 vòng tinh chỉnh (`Index-First Short-Circuit` + đối chiếu `BIN2`) | Tail Latency / Zero-Index | High (`VERIFIED`) |
| `EXP-SQL-05` | `EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md` | Chữa hội chứng `"Ghost Store"` (`0%` Plan Cache trên `227k` lượt gọi) và phát hiện lỗi lộ dữ liệu xóa mềm nhờ kiểm định `EXCEPT` | Plan Cache / Equivalence | High (`VERIFIED`) |
| `EXP-SQL-06` | `EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md` | Kiểm toán phát hiện Store báo `"Hoàn thành"` vẫn Full Scan 8 luồng do bất đối xứng Index & tối ưu Zero-Index bằng Binary Search trên Clustered PK | Acceptance Audit / Zero-Index | High (`VERIFIED`) |
| `EXP-SQL-07` | `EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md` | Sửa thủ tục giám sát Blocking tự xin `22.9 GB` RAM mỗi 5s nhưng bị mù trước `sleeping` Root Blocker (`Fast-Exit` + 3-Layer SQL Text) | Blocking / Observer Overhead | High (`VERIFIED`) |
| `EXP-SQL-08` | `EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md` | Trị dứt điểm `Severe Error 0` khi ký số do `XACT_STATE() = -1` + bug Scalar UDF Inlining trên SQL 2022 RTM & giải trình cho lãnh đạo | Transactions / Engine Bug | High (`VERIFIED`) |
| `EXP-SQL-09` | `EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md` | Giải cứu nghẽn AlwaysOn do DB đệm JSON `360 GB` bằng nén GZIP `COMPRESS()` qua `VIEW WITH (NOLOCK)` trong suốt, thu hồi `+288.7 GB` | LOB Compression / AlwaysOn | High (`VERIFIED`) |
| `EXP-SQL-10` | `EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md` | Giải mã `DBCC SHRINKFILE` trang LOB `ntext` bị ghim bởi `low_water_mark_for_ghosts` của Readable Secondary & GAM X-Ray thu hồi `+102.7 GB` | Storage Internals / AlwaysOn | High (`VERIFIED`) |
| `EXP-SQL-11` | `EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md` | Triệt tiêu độ trễ `9.2s -> 0.1ms` và bão CPU `108h` bằng tách lời gọi HTTP đồng bộ ra khỏi tiến trình SQL Server | Architecture / CPU Starvation | High (`VERIFIED`) |
| `EXP-SQL-12` | `EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md` | Phát hiện hồi quy hiệu năng vào ngày cao điểm Thứ 6 (`14ms -> 500ms`) và điểm nghẽn ẩn trong Store con gọi lồng nhau | Regression / Nested Procs | High (`VERIFIED`) |
| `EXP-SQL-13` | `EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md` | **[Case Chẩn đoán Sai Bước 1 -> Phục hồi]** Bẫy tầm nhìn đường hầm chỉ soi bảng `USERS` mà bỏ sót `LogDB` đầy trên cùng máy chủ | Failure Lesson / Diagnostics | High (`VERIFIED`) |
| `EXP-SQL-14` | `EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md` | **[Case Lỗi Quản trị Phạm vi -> Khắc phục]** Chệch ranh giới Workspace & nhiễm chéo máy chủ ngoại vi vào Báo cáo tuần cụm chính | Failure Lesson / Governance | High (`VERIFIED`) |
| `EXP-SQL-15` | `EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md` | Phát hiện 35 DB mồ côi Backup trong Maintenance Plan tĩnh & bắt lỗi con người chạy nhầm file `Archive` thay vì file `Fix` | Backup Audit / Operational Gate | High (`VERIFIED`) |
| `EXP-SQL-16` | `EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md` | Phân tách bảng log hãng `126 GB` trong `Temp.NDF` với hiện tượng VLF Active ghim sát đuôi `.ldf` (`sys.dm_db_log_info`) | Transaction Log / Boundaries | High (`VERIFIED`) |
| `EXP-SQL-17` | `EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md` | Chống lỗi `Conversion failed` trên dữ liệu số xét nghiệm lưu chuỗi bẩn (`"< 0.2"`, `"82,5"`) trong truy vấn cửa sổ trượt 7 ngày | Analytical T-SQL / Data Quality | High (`VERIFIED`) |
| `EXP-SQL-18` | `EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md` | Khắc phục tràn `STRING_AGG 8000 bytes` và sai số âm Delta 24h khi Plan Cache biên dịch lại trong bộ thu thập kiểm toán đêm | Observability / DMV Math | High (`VERIFIED`) |
