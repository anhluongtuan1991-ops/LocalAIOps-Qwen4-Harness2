# V2 Learning Provenance Inventory & Dry-Run Reclassification Plan (P01 Truthful Audit)

- **Source Audit Snapshot:** `docs/qa/v2_learning_provenance_audit.json` (read-only export from `10.176.69.41` @ `f393ab7eaf8663e154dcff6c8945bb8db75b2918`)
- **Dry-Run Manifest:** `docs/qa/v2_learning_dry_run_manifest.json` (`sha256=34e4d7c2b7b89dae...`)
- **Two-Axis Rule (P01):** `provenance_scope` (`operational` / `evaluation/test` / `unknown` / `teacher_candidate`) is strictly separated from verification/admission status (`ADMITTED`, `KV=true`, `UNVERIFIED`). `ADMITTED` or `KV=true` NEVER proves `operational`; missing authoritative session-purpose metadata stays `unknown` (fail-closed for operational `INDEX.md`). Zero data deletion.

## 1. Summary Counts (Two-Axis Provenance vs. Dry-Run Operational Impact)

| Store / Asset | Total | `teacher_candidate` | `operational` | `evaluation/test` | `unknown` |
|---|---:|---:|---:|---:|---:|
| Teacher Experiences (`EXP-*.md`) | 34 | 34 | 0 | 0 | 0 |
| Local Experience Candidates (`candidates.json`) | 64 | 0 | 0 | 54 | 10 |
| Script Registry (`scripts_registry.json`) | 1 | 0 | 0 | 1 | 0 |
| Research Registry (`research_registry.json`) | 4 | 0 | 0 | 4 | 0 |

### Operational `INDEX.md` Dry-Run Impact
- **Before (`10.176.69.41`):** `33` `ADMITTED` candidates (`35` headings in `INDEX.md`), `0` entries in `watcher_state.session_scopes`.
- **After Dry-Run Reclassification:** `0` `operational` in `INDEX.md`, `31` `evaluation/test` isolated to `eval_harnesses/<evaluation_scope>/`, `2` `unknown` excluded from operational `INDEX.md` (records, verification states, and raw traces preserved).

## 2. Script & Research Registry Consistency

- Script `scr_612498a89a` (`check_strata_health_v5.py`, session `ses_d4e3dc6feffemQ7blwQr8PMi8F`, status=`VALIDATED`) -> `evaluation/test` (authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json))
- Research `res_1226637ee3` (session `ses_d4e26c58dffe2we7oRBhA5sZ3K`, verification=`UNVERIFIED`, freshness=`None`) -> `evaluation/test` (authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json))
- Research `res_029bcfe481` (session `ses_d4e13e4e6ffeM4f3DSGVzU5NqI`, verification=`UNVERIFIED`, freshness=`None`) -> `evaluation/test` (authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json))
- Research `res_881cb807dd` (session `ses_d4dfb2de0ffeKG0WgcEAE02XFS`, verification=`UNVERIFIED`, freshness=`None`) -> `evaluation/test` (authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json))
- Research `res_e1e0752b73` (session `ses_d4dd2cb4dffeVaciuFG7aAhK6y`, verification=`UNVERIFIED`, freshness=`None`) -> `evaluation/test` (authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json))

## 3. Full Local Experience Classification (`64` Candidates)

| Candidate ID | Session ID | Admission / KV | Provenance Class | Reason |
|---|---|---|---|---|
| `auto_eedd1a66a2` | `ses_d5bb72381ffeCIaq7yFNtV3P7h` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_33555c1227` | `ses_d5bb7fc97ffeqTiBsaz4Cvr7zf` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_0bb545b7e6` | `ses_d5bb86b1cffel9swRg21DhqaoP` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_d52463d325` | `ses_d5bba3f18ffexcXmuDch9esIZ8` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_b21ac8572d` | `ses_d5bbc8bd4ffeIm6zH7UYe4G6wV` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_3dc166f2cc` | `ses_d5bbc8bd8ffebSFurxS1fC4kl2` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_7e5797c4b3` | `ses_d5bbc8bd0ffeanXRsRTwadbpn5` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_fe7df76a81` | `ses_d5bbe3c2cffeSGVKSbfzxLr39N` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_dc7f17b506` | `ses_d5bbfab76ffefKlXsNUvoLiVvl` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_b6c3475a26` | `ses_d5bc1a870ffecik4z4ffJYfgX8` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_a9ad1c438b` | `ses_d5bc2d8f4ffe7j9r5IkmJgTfm2` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_345280d9b2` | `ses_d5bc53b9dffevFr3UKL8r36bM9` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_b495134fe2` | `ses_d5c55e926ffeBpAr7s5I4VBRTL` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_82a982aa77` | `ses_d5a724fc4ffexUr91WSbnDt2gs` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_cca14a78c7` | `ses_d5a70411cffeUh43GG5GcAiwoA` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_41f0884b5b` | `ses_d5a6fbc8cffenTBVmgmScFxEs6` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_9b3b4b048e` | `ses_d5a6fbc79ffeWkX5qXGos2keTX` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ab7b04ce66` | `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_8d33f94199` | `ses_d5a6ec54bffedGkKRX38v9Qmf8` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_e1652c41bd` | `ses_d5a6d1ef5ffearf11DaCUGMHPv` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ab4ed182be` | `ses_d5a6c5f6dffeg1RNkOZKnjM92M` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_df99ef0323` | `ses_d54ea0717ffeHHJ75yhMchCzfI` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_00515ba765` | `ses_d54ec3be4ffevjb0VFtrY0lm1r` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_5ff9b28a9f` | `ses_d59568546fferPhV9JJvQsfRNT` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_4bc93f7776` | `ses_d5957c007ffeFBL4XNXDBn5N4t` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_7b4eb15f8d` | `ses_d54f216c7ffeDe7Mv5haioXZC5` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_1ae97c0d0b` | `ses_d59ab99ecffeITmbHSnzMLQJaA` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_f9d502fa44` | `ses_d59ab99fbffeCbJyXBIg478KZb` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_d2c44fbf2c` | `ses_d59ab99f2ffe5sNWWDLh61an8V` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_3bf734bdbd` | `ses_d59ce4790ffe8mqMhPrgup3S2h` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_1c646d0de1` | `ses_d59cf68c8ffew5OrwH6Ju5Ud84` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_96ad176b91` | `ses_d5a19a407ffe5C7f0LrWn8GkLT` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_a50a56789d` | `ses_d5a21807bffewVAr0hltq0b0g3` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_899cf5434a` | `ses_d5a40c0d8ffepqyOomcaNLo6A1` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_a90e5d2b89` | `ses_d5a459470ffeTW5q5w8uqWYeRq` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_138605ef40` | `ses_d5a4ca547ffe4bPf3sM7Ih4vqb` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_e1652c41bd_r2` | `ses_d5a6d1ef5ffearf11DaCUGMHPv` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_41f0884b5b_r2` | `ses_d5a6fbc8cffenTBVmgmScFxEs6` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_9b3b4b048e_r2` | `ses_d5a6fbc79ffeWkX5qXGos2keTX` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ab7b04ce66_r2` | `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_cca14a78c7_r2` | `ses_d5a70411cffeUh43GG5GcAiwoA` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_eedd1a66a2_r2` | `ses_d5bb72381ffeCIaq7yFNtV3P7h` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ab4ed182be_r2` | `ses_d5a6c5f6dffeg1RNkOZKnjM92M` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_8d33f94199_r2` | `ses_d5a6ec54bffedGkKRX38v9Qmf8` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_e4cdd9b42e` | `ses_d595b5043ffenB1a2IZY62MCWb` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_d52463d325_r2` | `ses_d5bba3f18ffexcXmuDch9esIZ8` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_3dc166f2cc_r2` | `ses_d5bbc8bd8ffebSFurxS1fC4kl2` | `VALIDATION_FAILED` / `KV=False` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_7e5797c4b3_r2` | `ses_d5bbc8bd0ffeanXRsRTwadbpn5` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ad1b675252` | `ses_d537cf4f2ffefcsm74h7cvwF5v` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_ea8af282f0` | `ses_d537de492ffeAy5U5j5UKgYwxU` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_435eaba2df` | `ses_d4ffc9047ffeejVEYdSqpDfCU3` | `CANDIDATE_PENDING_REVIEW` / `KV=True` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_46d5766ab0` | `ses_d4faae790ffeXJRkyIbtQ86AC7` | `VALIDATION_FAILED` / `KV=False` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_fa05248025` | `ses_d4fb6c84bffeyCO6BjtZ2OELHs` | `ADMITTED` / `KV=True` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_c971043d30` | `ses_d4f1a8781ffeQoWLb1VRzc7CBv` | `ADMITTED` / `KV=True` | `unknown` | no authoritative session_scopes or operational manifest; fail-closed UNKNOWN (ADMITTED/KV!=operational) |
| `auto_d2d94278d8` | `ses_d4eac283effeO0tcsWXnSfoIRX` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_e1928bdbba` | `ses_d4e3dc6feffemQ7blwQr8PMi8F` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_919fec5e78` | `ses_d4e26c58dffe2we7oRBhA5sZ3K` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_f19002b047` | `ses_d4e13e4e6ffeM4f3DSGVzU5NqI` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_f166679577` | `ses_d4dfb2de0ffeKG0WgcEAE02XFS` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_9e6dd0375f` | `ses_d4df6ee54ffeCmsP5ONsFlGhjC` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_7d55e1f5d1` | `ses_d4dd2cb4dffeVaciuFG7aAhK6y` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_56ec1c4ca8` | `ses_d4dc3fe44ffelPHZxUTihRGbft` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_6c85e0546c` | `ses_d4e2aae61ffeo0TC333Cm4s7i7` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/automatic_learning/v5_remediation/RAW_EVIDENCE_MANIFEST.json, docs/qa/automatic_learning/v5_remediation/live_raw_evidence.json) |
| `auto_99fe0128c3` | `ses_d4d453923ffeDd1ZXunj66pn11` | `ADMITTED` / `KV=True` | `evaluation/test` | authoritative QA manifest (docs/qa/v2_native_opencode_evidence.json) |

## 4. Teacher Experience Classification (`34` Files — `teacher_candidate`)

- `infrastructure/EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md` -> `teacher_candidate`
- `infrastructure/EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-01_resource_semaphore_108gb_memory_grant.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md` -> `teacher_candidate`
- `sqlserver/EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md` -> `teacher_candidate`
