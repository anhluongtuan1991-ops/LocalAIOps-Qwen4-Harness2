# V2 QA — readiness và kết quả kiểm tra (26/12/2026)

Baseline research: d78599a63633e7c0624fab674a7231b717936403. Core: 46aca771d71e98b709fe637694568f0a3fa937fc; validator Git blob 8ace1b71a4ec0400de0068288655c478a85c9dd6; SHA-256 cfc9995c6b09e949f466f94fd6f3178e80fc5f2d5a483148debc203d9dd9946d, được kiểm tra offline Python 3.12 + sqlglot==30.41.0 đúng pin. Không thay đổi runtime. Trạng thái **CONTENT_QA / CONDITIONAL; chưa production ACCEPTED**, không kích hoạt Teacher/Learning hay mở rộng quyền.

## 7 hạng mục
| Hạng mục | Kết quả |
|---|---|
| 1. Mẫu thực chiến | 7 SELECT/CTE mới PASS AST và scope; deadlock lấy ring target đã được phép rồi lọc local; VLF TVF bị chặn (full query giữ ngoài payload, có log-space/file fallback không tương đương VLF). HAProxy parser chạy fixture PASS. |
| 2. Bẫy kỹ thuật | Bổ sung local variable/Density + RECOMPILE, TVDC/metadata, maxconn/tunnel (SSE/gRPC không mặc định tunnel), Nginx response vs upload buffering/413; đối chiếu tài liệu hãng như link trong REFERENCE. |
| 3. Dedup | Chuyển định nghĩa đơn vị, AST, PARSEONLY/multiset, Nginx default và backup 2025 secondary về canonical universal Memory; 7 SKILL.md giảm câu lặp hoặc trỏ đúng module. |
| 4. Làm sạch | 22 REFERENCE và 5 Memory chuyên môn bỏ trạng thái research ở header/footer; giữ provenance, quyền và giới hạn thực tế. |
| 5. Routing | 15 hàng, 22/22 tên Skill, không trùng/mất. Source addendum + LTM candidate đều có bảng; không inject hai lần; marker reconcile hiện có không tự append khi đã tồn tại. |
| 6. SP deliverable | 4 phần trong zero-index REFERENCE: RCA/offset, patch contract, Before/After metrics, multiset. |
| 7. Benchmark | 6/6 đặc tả với synthetic input, evaluator và evidence requirements; chưa chạy model/live. Không nạp file QA vào payload. |

## Kết quả AST thực chạy
| Mẫu | AST classifier | Scope |
|---|---|---|
| Blocking chain + statement offsets (bao gồm sleeping) | READ_SELECT | PASS |
| system_health raw ring target TOP(1) | READ_SELECT | PASS |
| Memory grant + requests + SQL text | READ_SELECT | PASS |
| Log space | READ_SELECT | PASS |
| Log files by file_id | READ_SELECT | PASS |
| TempDB reserved pages/MiB | READ_SELECT | PASS |
| Weighted Query Store plan/interval | READ_SELECT | PASS |

7/7 (100%) **mẫu runnable mới** PASS cả classify_sql_statement và verify_sql_database_scope. Scope test qa_db, TempDB test tempdb là fixture tên giả định được cấp phép, không cấp quyền runtime. Negative controls 5/5 bị từ chối đúng: dm_db_log_info, XQuery XML methods, fn_xe_file_target_read_file, DML, cross DB. Direct VLF và server-side deadlock XQuery không đạt db_read, không đưa vào payload như mẫu executable. TOP chỉ giới hạn hàng output, không đảm bảo CPU. VLF fallback không thể cung cấp tỷ lệ VLF active/tail nếu thiếu dữ liệu. Chi tiết [QA_AST_RESULTS.json](./QA_AST_RESULTS.json), [QA_BLOCKED_SQL.json](./QA_BLOCKED_SQL.json), tái lập bằng `python docs/research/context_knowledge_engineering/v2/QA_VERIFY_V2.py` ở repo với dependencies đã pin. Hai fixture local cũng PASS (HAProxy 5 termination states + -1/+Ta, XML newest 5/6). Không chạy câu lệnh trên SQL Server thật, không kiểm chứng SQL binding/compat/quyền DB, không chạy Qwen4. Chỉ nghiệm thu nội dung và gate offline.

## Context budget
| Lớp | V2 trước (bytes) | V2 QA sau (bytes) |
|---|---:|---:|
| 4 thành phần always-on (build, systemprompt, LTM, tool guidance; LTM addendum không tính hai lần) | 7759 | 9627 |
| 22 SKILL.md | 46429 | 45900 |
| 5 Memory chuyên môn | 15432 | 16791 |
| 22 REFERENCE.md (on-demand) | 76422 | 95715 |
| Root aggregate (không nạp) | 202040 | 225899 |

tiktoken 0.14.0 / o200k_base offline, cùng 4 file: 1659 → 2141 token **proxy**, +482. Byte budget 9627 vẫn thấp hơn snapshot 15225 (36.8%). Không thể xác nhận token Qwen4 thật vì tokenizer/production request/usage không có trong môi trường QA này. Không tính toàn bộ request: tool schemas, inventory, skill descriptions, cue catalog, template và history do runtime sinh. Đo provider usage với same session config sau khi được duyệt. Tăng phần reference là chủ đích JIT; tránh load all. 

## Phạm vi thay đổi và file size (bytes, UTF-8, 0 = chưa tồn tại)
Tất cả file trong bảng thuộc `docs/research/context_knowledge_engineering/v2/` ngoại trừ `/v2_payload_full.txt` ở root. 44 file; 36 payload file thay đổi, 62 payload file tổng; 34 Teacher cases và toàn bộ Experience annotation/index giữ nguyên. Bảng đối chiếu kích thước từ nội dung Git baseline và candidate.

| Path | Before | After | Status |
|---|---:|---:|---|
| `/v2_payload_full.txt` | 202040 | 225899 | modified |
| `GOLDEN_BENCHMARK_6_CASES.md` | 0 | 9912 | new |
| `QA_AST_RESULTS.json` | 0 | 7489 | new |
| `QA_BLOCKED_SQL.json` | 0 | 2271 | new |
| `QA_PROMOTION_REPORT.md` | 0 | 9907 | new |
| `QA_VERIFY_V2.py` | 0 | 6054 | new |
| `README.md` | 15177 | 17685 | modified |
| `SOURCE_BASELINE.json` | 25108 | 25930 | modified |
| `payload/harness_active/LongTermMEMORY.md` | 1369 | 3237 | modified |
| `payload/harness_active/memory/always_on_compact_LTM.md` | 822 | 2690 | modified |
| `payload/harness_active/memory/scoped_enterprise_ha_patterns.md` | 2502 | 2401 | modified |
| `payload/harness_active/memory/universal_infra_invariants.md` | 3379 | 3676 | modified |
| `payload/harness_active/memory/universal_opencode_ast_conventions.md` | 3017 | 3232 | modified |
| `payload/harness_active/memory/universal_safety_guardrails.md` | 2662 | 2561 | modified |
| `payload/harness_active/memory/universal_sqlserver_invariants.md` | 3872 | 4921 | modified |
| `payload/harness_active/skills/docker-bluegreen-and-cotenant-safety/REFERENCE.md` | 2666 | 2614 | modified |
| `payload/harness_active/skills/edge-security-scanner-and-dlp-governance/REFERENCE.md` | 2276 | 2224 | modified |
| `payload/harness_active/skills/ha-failover-and-double-proxy-migration/REFERENCE.md` | 2284 | 2232 | modified |
| `payload/harness_active/skills/haproxy-load-balancing-and-timers/REFERENCE.md` | 2314 | 6553 | modified |
| `payload/harness_active/skills/linux-kernel-tcp-cpu-and-capacity/REFERENCE.md` | 2469 | 2417 | modified |
| `payload/harness_active/skills/linux-storage-vfs-and-systemd/REFERENCE.md` | 2274 | 2222 | modified |
| `payload/harness_active/skills/nginx-reverse-proxy-diagnostics/REFERENCE.md` | 9431 | 10584 | modified |
| `payload/harness_active/skills/nginx-reverse-proxy-diagnostics/SKILL.md` | 3143 | 3068 | modified |
| `payload/harness_active/skills/observability-burst-and-reconciliation/REFERENCE.md` | 2424 | 2372 | modified |
| `payload/harness_active/skills/operational-change-and-scope-guardrails/REFERENCE.md` | 2291 | 2239 | modified |
| `payload/harness_active/skills/sqlserver-alwayson-ha-and-replication/REFERENCE.md` | 2295 | 2222 | modified |
| `payload/harness_active/skills/sqlserver-backup-recovery-and-operational-safety/REFERENCE.md` | 2598 | 2221 | modified |
| `payload/harness_active/skills/sqlserver-backup-recovery-and-operational-safety/SKILL.md` | 1671 | 1717 | modified |
| `payload/harness_active/skills/sqlserver-blocking-deadlock-and-transactions/REFERENCE.md` | 2520 | 7088 | modified |
| `payload/harness_active/skills/sqlserver-execution-plan-and-ce/REFERENCE.md` | 10414 | 10400 | modified |
| `payload/harness_active/skills/sqlserver-execution-plan-and-ce/SKILL.md` | 3352 | 3194 | modified |
| `payload/harness_active/skills/sqlserver-index-and-statistics-architecture/REFERENCE.md` | 2383 | 2310 | modified |
| `payload/harness_active/skills/sqlserver-lob-storage-compression-and-shrink/REFERENCE.md` | 2650 | 2577 | modified |
| `payload/harness_active/skills/sqlserver-lob-storage-compression-and-shrink/SKILL.md` | 1937 | 1948 | modified |
| `payload/harness_active/skills/sqlserver-memory-grant-and-buffer-pool/REFERENCE.md` | 2266 | 3434 | modified |
| `payload/harness_active/skills/sqlserver-parameter-sensitivity-and-plan-cache/REFERENCE.md` | 2340 | 3555 | modified |
| `payload/harness_active/skills/sqlserver-query-store-dmv-and-xevents/REFERENCE.md` | 2612 | 4455 | modified |
| `payload/harness_active/skills/sqlserver-query-store-dmv-and-xevents/SKILL.md` | 1895 | 1799 | modified |
| `payload/harness_active/skills/sqlserver-tempdb-and-transaction-log/REFERENCE.md` | 2507 | 6486 | modified |
| `payload/harness_active/skills/sqlserver-triage-and-wait-stats/REFERENCE.md` | 10031 | 10017 | modified |
| `payload/harness_active/skills/sqlserver-triage-and-wait-stats/SKILL.md` | 2988 | 2862 | modified |
| `payload/harness_active/skills/sqlserver-zero-index-query-tuning/REFERENCE.md` | 2986 | 5154 | modified |
| `payload/harness_active/skills/sqlserver-zero-index-query-tuning/SKILL.md` | 2179 | 2048 | modified |
| `payload/harness_active/skills/tls-dns-oauth-network-chain/REFERENCE.md` | 2391 | 2339 | modified |

## Điều kiện còn lại trước promote
Owner duyệt khi chấp nhận giới hạn VLF (hoặc cung cấp bằng chứng VLF bằng đường đã được phép), chạy thử 7 mẫu ở DB/Lab được cấp quyền đúng version, xác nhận kết quả/overhead và 6 Golden cases trên model thật, đo provider usage, kiểm tra exact hashes/sync và native retrieval. Reconcile LTM lossless, bảng chỉ nạp một lần, không import root aggregate/QA assets. Không mở whitelist, không yêu cầu quyền mới, không tự deploy. Nếu thiếu quyền hoặc parser từ chối, tiếp tục điều tra bằng nguồn phù hợp sẵn có hoặc báo giới hạn; không giả PASS.
