# SQL SERVER DBA KNOWLEDGE PACKAGE — MANIFEST

- **Repository**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch**: `knowledge/teacher-sqlserver`
- **Root Path**: `knowledge/sqlserver/`
- **Total Listed Artifacts (excluding this MANIFEST.md)**: `58` (`59` total files including `MANIFEST.md`)
- **Status**: `READY_FOR_INDEPENDENT_QA`

## 1. Summary by Component Category

| Directory / Component | Primary Artifacts | Index / Governance Files | Total Files |
| :--- | :---: | :---: | :---: |
| `skills/` (Native OpenCode `SKILL.md`) | 12 | 1 | 13 |
| `memory/` (Long-Term DBA & Runtime Memory) | 4 | 1 | 5 |
| `experience/` (Sanitized Real-World Candidate Experiences) | 18 | 1 | 19 |
| `scripts/` (8 AST-RO + 3 Batch-RO + 3 Controlled Change) | 14 | 1 | 15 |
| `references/` (Engine, Wait, Plan & Zero-Index Guides) | 4 | 1 | 5 |
| Root (`MANIFEST.md`, `HANDOVER_REPORT.md`) | 2 | 0 | 2 |
| **TOTAL** | **54** | **5** | **59** |

## 2. File-by-File Inventory & SHA-256 Checksums

| # | Relative Path (`knowledge/sqlserver/...`) | Type | Status | Bytes | SHA-256 |
| :-: | :--- | :--- | :---: | ---: | :--- |
| 1 | `experience/EXP-SQL-01_resource_semaphore_108gb_memory_grant.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4836 | `2b79ad94ec6635772218e59244592f791ad3e73bdb52f4b4376a176ce3e62ae2` |
| 2 | `experience/EXP-SQL-02_inline_tvf_join_elimination_and_false_bottleneck.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5160 | `1d9eb8e1f02d0c8475249a153ab217df5826584f68ef88afa04376f695703cf3` |
| 3 | `experience/EXP-SQL-03_buffer_pool_ple_collapse_from_high_freq_lcd_polls.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4490 | `1eb0e3218e3ce6a24a446726c0c24c180524cdf430338ed6535749b43d263823` |
| 4 | `experience/EXP-SQL-04_multi_criteria_lookup_50s_tail_latency_short_circuit.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5351 | `2f4abed845d34a85b0e9f3c25506ee6b6fe6d9f88d3ff0d89012c6a875877b20` |
| 5 | `experience/EXP-SQL-05_ghost_stored_procedure_zero_plan_cache_and_soft_delete.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4260 | `eaf8ee0339329ee4a550aebdf0b85bd3bffe6a0a0d4710c1eb4efb78574ebd63` |
| 6 | `experience/EXP-SQL-06_clustered_pk_monotonic_binary_search_without_index.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5091 | `f522f17f164371e6cb5b9fdaaa56f3f6dd940b6773599b07f5ae4262f8a697d0` |
| 7 | `experience/EXP-SQL-07_monitoring_query_self_inflicted_23gb_grant_and_sleeping_blocker_blindness.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5205 | `7cd82a1760264686efa07d179dd56476273f248d62b06dabcab70664aee05e70` |
| 8 | `experience/EXP-SQL-08_severe_error_0_doomed_transaction_and_udf_inlining_rtm.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5469 | `8547250192933aee999379b678ae43216d9b58ed61d6fcdaf41c32f42ffba4ef` |
| 9 | `experience/EXP-SQL-09_fhir_cache_360gb_bloat_and_transparent_gzip_view_migration.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5639 | `5e8e5cf705bae56c1eab59387229e43c6bed467c25cd94db0af4341ca2f8c86c` |
| 10 | `experience/EXP-SQL-10_alwayson_lob_shrink_stalled_by_readable_secondary_ghost_watermark.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5862 | `45e25e35d4949dc252294803f9f5fa166b7643184e980d4c851cb6a433d6bdb6` |
| 11 | `experience/EXP-SQL-11_in_process_synchronous_http_inside_tsql_cpu_starvation.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4640 | `56cb4e448c0f25a7a4b81f1cb56a82dc745d508c2ff4023f638dc4e63e2ed55f` |
| 12 | `experience/EXP-SQL-12_post_deploy_peak_regression_and_nested_child_proc_bottleneck.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4643 | `9b59c5ae6137d5fabcda8f430a1c9ef68d2104a49ba7f6857e4a54e2aa5e2338` |
| 13 | `experience/EXP-SQL-13_misdiagnosis_tunnel_vision_on_cross_db_insert_failure.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 3935 | `a15b8c279bbcc28aff9816fdc77f1c71df3c0938eb03d52287fbc07472ba96d7` |
| 14 | `experience/EXP-SQL-14_scope_drift_and_ephemeral_host_pollution_in_periodic_reports.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4129 | `35bc0c0652964ade1b90d0283f2dcaa3024a600ac9b583fb290ddee12c83eb97` |
| 15 | `experience/EXP-SQL-15_backup_audit_silent_gaps_and_human_archive_file_execution.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4682 | `c03c2c23025eaf97753e1b3ce37dd9f862656d84e044aa205fd9e68d12bfed91` |
| 16 | `experience/EXP-SQL-16_lis_two_layer_log_bloat_vendor_table_vs_ldf_tail_vlf.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4725 | `550fbe589158fc32dd0df516849866a0ee2437e52f16a99f999cfadf0730177f` |
| 17 | `experience/EXP-SQL-17_dirty_clinical_numeric_text_and_windowed_readonly_analytics.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 4358 | `939ef1788f3e7416a45adf7529f57bb1376dd8c041a7f61d23460a9ea3707645` |
| 18 | `experience/EXP-SQL-18_cross_platform_dmv_collector_string_agg_overflow_and_cache_reset_deltas.md` | Candidate Experience | `CANDIDATE_VERIFIED` | 5491 | `5d93ac741027a9a9280256541bf6ce1144a7770828e6cc4db2e7eb5afac5e407` |
| 19 | `experience/INDEX.md` | Index | `CANDIDATE_VERIFIED` | 6055 | `a074318d804d04c40b1870eece0169d5df7cc8673822d07b829d59f2352b3460` |
| 20 | `HANDOVER_REPORT.md` | Handover Report | `VERIFIED` | 14269 | `ebb6734ef38c73b3bcd18a20f9d9745a2b673df2fec13e88620f6d51483c5e78` |
| 21 | `memory/01_sqlserver_engine_invariants.md` | Long-Term Memory | `VERIFIED` | 5819 | `b69f42ede07f6d379e09301b38da17ddf17092325a50b7d119d94f4a2482df04` |
| 22 | `memory/02_opencode_ast_readonly_conventions.md` | Long-Term Memory | `VERIFIED` | 4251 | `4a940deaa96c450583444d655629b26484d048c656e952ee5d210c05c829078e` |
| 23 | `memory/03_enterprise_ha_architecture_patterns.md` | Long-Term Memory | `VERIFIED` | 6025 | `1261c40505377303d0d9511b7fba3da230566a5956f8ccb66ea544eaa0cabedc` |
| 24 | `memory/04_safety_and_verification_guardrails.md` | Long-Term Memory | `VERIFIED` | 4216 | `7648017d935e66091bbb4556b18ea38111cf4647f4d5a819cb44ae31604e43bc` |
| 25 | `memory/README.md` | Index | `VERIFIED` | 1784 | `e7650c8424bc519637c862b52fbf4948c84a82bc62d593e07a095a79910c62c6` |
| 26 | `references/01_dmv_units_and_wait_type_dictionary.md` | Technical Reference | `VERIFIED` | 8998 | `b1e7255f0a5acc48c6827b83302abab16e17fbc44e289090afcbec5eadf370be` |
| 27 | `references/02_zero_index_tsql_transformation_catalog.md` | Technical Reference | `VERIFIED` | 6900 | `a3be971de4719b25c6f23c8e6301b5ea08efcea400e0b08808b0d8e7187c2f67` |
| 28 | `references/03_execution_plan_operators_and_warnings_guide.md` | Technical Reference | `VERIFIED` | 5091 | `1b208edd4c0fc1e9841a248314f0f55bdd90d481797c15ddfa7fbad58c783018` |
| 29 | `references/04_sqlserver_ha_storage_and_recovery_internals.md` | Technical Reference | `VERIFIED` | 4698 | `5afae0ecb81c92de2650fe9ed38686e21cc02b3db39d2ca0d7ec00145aab82eb` |
| 30 | `references/README.md` | Index | `VERIFIED` | 1519 | `dd90a9e6418abca6beb96ed1d43663674e9cdce275fd93362573d1a3fa4c96a6` |
| 31 | `scripts/01_diag_ro_instance_vitals_and_waits.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 7522 | `b3793306c5018e1e99dbd5f8a32b0ab9dc9edd1ae84c9b12b1602c4ad71a468a` |
| 32 | `scripts/02_diag_ro_blocking_tree_with_sleeping_root.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 6977 | `9bd9c6f3db8124470734a4e025eaccdee20ee517370a9b939e31010e5e9a56c5` |
| 33 | `scripts/03_diag_ro_top_resource_procedures_and_functions_24h.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 6021 | `1632e6778a67358fd6a95f62b716355c3f1d757594c5c6abc1634f23347973aa` |
| 34 | `scripts/04_diag_ro_statement_hotspot_and_memory_grants.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 3902 | `d595b460a8331599f1c200a9562052a7cfeb7733e6b4dd58e17548adca9f47dd` |
| 35 | `scripts/05_diag_ro_storage_files_vlf_and_log_reuse.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 3625 | `bcda70aa6ecafc99c9ecee7812a7f5eb0e9c1527bb44352fefcdf609b2717b76` |
| 36 | `scripts/06_diag_ro_alwayson_ag_health_and_non_ag_drift.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 3356 | `9bfedfb78376ac10a4d40c2eadde0337c587de5a69b15b29ff486c61d9143350` |
| 37 | `scripts/07_diag_ro_backup_coverage_and_gap_audit.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 3813 | `9a054cf8051805b76a08460a3814a3d1b3c3b0c35f3b897c16b80459d2acc0d3` |
| 38 | `scripts/08_diag_ro_table_lob_footprint_and_index_asymmetry.sql` | SQL Script (AST Read-Only) | `VERIFIED_AST_PASS` | 4055 | `cf6f7df8338bcf5d6b8339b0a643a033fb43fa1e35f927d8b0d696214b001fd0` |
| 39 | `scripts/09_diag_batch_health_monitor_full.sql` | SQL Script (Batch Read-Only) | `VERIFIED` | 13663 | `69a3667909c26967af49c8fa2901dd04c2eaab33a8ff935a73993f39b24a9454` |
| 40 | `scripts/10_diag_batch_predeploy_4step_equivalence_harness.sql` | SQL Script (Batch Read-Only) | `VERIFIED` | 5476 | `b05a6e22d814a5b7cc56d99085717d8f78eb08a2f8af53b541c27710fe471b30` |
| 41 | `scripts/11_diag_batch_gam_extent_xray_noscan.sql` | SQL Script (Batch Read-Only) | `VERIFIED` | 6172 | `819e6575ea0a5a80519aac67fb474186ac971875e9c304298c20ffc088874def` |
| 42 | `scripts/12_change_template_safe_hadr_backup_proc.sql` | SQL Script (Controlled Change) | `VERIFIED_TEMPLATE` | 9102 | `6c827e43ee24f86d2b264fe6e66d84c8ec7c7c8586b3c285cf62ed6543322cc2` |
| 43 | `scripts/13_change_template_online_gzip_compress_view_migration.sql` | SQL Script (Controlled Change) | `VERIFIED_TEMPLATE` | 6797 | `c4bf5c779d2d32fc32f21fa25d7de88f647f6433c44224a3c360098c5f81f05d` |
| 44 | `scripts/14_change_template_safe_stepped_lob_shrink_and_vlf_wrap.sql` | SQL Script (Controlled Change) | `VERIFIED_TEMPLATE` | 7087 | `2d56bdd0ca385f1e0e15e0dc263510746988d6b6908771861e78c3eb2eae82c1` |
| 45 | `scripts/README.md` | Index | `VERIFIED` | 4886 | `b838daa501e65f70fdd75c242585136131503e34a0dcc0ccc2eb964aa7d41a17` |
| 46 | `skills/README.md` | Index | `VERIFIED` | 3440 | `448bf8dfc843f60278d12794782825019b8470806c855b4234473168f5f5d122` |
| 47 | `skills/sqlserver-alwayson-ha-and-replication/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 7063 | `a0a0865c797574114e2a434e874a4cf0f869120e98ad4969be4b1c23bb942693` |
| 48 | `skills/sqlserver-backup-recovery-and-operational-safety/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 7497 | `4deffbdab0f5592063368993182ccb9bebe33002767487c4090fda63e577c91e` |
| 49 | `skills/sqlserver-blocking-deadlock-and-transactions/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 8246 | `4a5fda507963579979ffe333cc24b53d998480e3a70a42aa1cdfd8466d7f5d38` |
| 50 | `skills/sqlserver-execution-plan-and-ce/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 9462 | `569717ca99fcce613ad47313cd8f7395377063d6053eb47f6e1a5073950cf4b3` |
| 51 | `skills/sqlserver-index-and-statistics-architecture/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 7726 | `5a9ccf9a674c0b4d091bdabbd50effab677dd846b276a460ee3c435288b69ae4` |
| 52 | `skills/sqlserver-lob-storage-compression-and-shrink/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 9330 | `553d5b5c80707d9c9285b0c0131c9135d76dad8a151770235f28a95ed477de3c` |
| 53 | `skills/sqlserver-memory-grant-and-buffer-pool/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 7602 | `e82980c799d187b0158d57659f0205a9af3bde1bdb8cec9ec42963cec39404ca` |
| 54 | `skills/sqlserver-parameter-sensitivity-and-plan-cache/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 8182 | `750ae17dfc6813a8301c9bcc326641ec084e454c3be3431176c9a130794282c2` |
| 55 | `skills/sqlserver-query-store-dmv-and-xevents/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 7859 | `e4cf591bf0646c6f6a974185ac271c3daa55f1165de6c8e4e30001362d966dad` |
| 56 | `skills/sqlserver-tempdb-and-transaction-log/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 8585 | `d5267cc3fbd3dde1511c89bc24661dd461acea52c3a39e8314201e421fadd352` |
| 57 | `skills/sqlserver-triage-and-wait-stats/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 8829 | `71277e81e281ef1e53ad99f4bd0c63a193a5155e6a6cd15cdd43fdf5654e77b5` |
| 58 | `skills/sqlserver-zero-index-query-tuning/SKILL.md` | Skill (Native OpenCode) | `VERIFIED` | 11941 | `3ef89b636fc5de490f083408c00e3bec4b3b52acd8bfc287c0915f4a9aa3e64e` |
