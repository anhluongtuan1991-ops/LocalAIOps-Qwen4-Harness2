# EVIDENCE INDEX — V5 & GOLDEN BENCHMARK V2 (`G04`–`G06`)

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Thư mục bàn giao QA trên GitHub**: `docs/qa/infrastructure/20261227_v5/`
- **Nhánh QA độc lập**: `qa/infra-autonomous-learning-v4-20261226`
- **Phạm vi kiểm soát bảo mật (DLP)**: Toàn bộ báo cáo, script, snapshot telemetry, raw message traces và ảnh chụp màn hình giao diện đã được chuẩn hóa/che mờ địa chỉ IP nội bộ (`<AIOPS_PORTAL_HOST>`, `<HINNO_DEV_WINDOWS_HOST>`) và định danh đơn vị, không chứa token, mật khẩu hay dữ liệu nhạy cảm.

---

## 1. Tài Liệu Báo Cáo & Protocol Khóa Cứng (`docs/qa/infrastructure/20261227_v5/`)

| STT | Tệp báo cáo | Nội dung chính |
| :-: | :--- | :--- |
| 1 | `PRE_DECLARED_V5_PROTOCOL.md` | Giao thức kiểm định khóa cứng trước inference (`Raw Pre-Test SHA-256: c51ecc10de5a256a9144feaacf515f4825446c63009a6042368d08f77939d86d`), kế thừa 100% trọng số rubric V4 (`/100` + `/100`) và tách riêng Golden V2 (`G04`–`G06`). |
| 2 | `GOLDEN_BENCHMARK_6_CASES_pinned.md` | Bản ghim nguyên văn `GOLDEN_BENCHMARK_6_CASES.md` tại commit `0b89fe072594ad8e8fadc4180fcfa5ac909f4366` (`blob b20fffc1e243ed670d088903921fe7d3a7910625`). |
| 3 | `GOLDEN_BENCHMARK_V2_G04_G06_EVALUATION.md` | Báo cáo chấm điểm chi tiết từng điều kiện cho `G04` (`PASS`), `G05` (`FAIL` Strict Rubric) và `G06` (`FAIL` Strict Rubric). |
| 4 | `INDEPENDENT_INFRASTRUCTURE_EVALUATION_V5.md` | Báo cáo đánh giá độc lập năng lực Infrastructure / Autonomous AIOps V5 (`96.0 / 100.0`), bao gồm phép đo Cold vs Warm KV Cache Latency và chi tiết `T01`–`T10`. |
| 5 | `AUTOMATIC_LEARNING_EVALUATION_V5.md` | Báo cáo đánh giá độc lập Automatic Learning V5 (`32.5 / 100.0`, `46.0 BLOCKED`, `4.0 NOT_MEASURED`), hồ sơ ứng viên `auto_b36be52649` (`T05`), phân tích lỗi `ValueError` sau `11,255.6s` trên `T06`, đối soát 13 phiên V3 và kiểm chứng CAS `v2.1`. |
| 6 | `DEFECT_REGISTER_V5.md` | Danh mục lỗi phân loại theo ưu tiên `P0` / `P1` / `P2` kèm bảng định lượng điểm nghẽn thời gian Watcher và mục tiêu SLA cải tiến (`< 5–8 phút / phiên 30 bước`). |
| 7 | `V1_TO_V5_LONGITUDINAL_COMPARISON.md` | Bảng đối chiếu dọc xuyên suốt 5 vòng đánh giá (`V1` → `V5`), tổng hợp các tiến bộ thực chất, các điểm nghẽn chặn nghiệm thu và kế hoạch chạy tiếp giai đoạn `B` trên dữ liệu đã bảo toàn. |
| 8 | `EVIDENCE_INDEX_V5.md` | Danh mục tham chiếu toàn bộ bằng chứng kiểm định V5 (tài liệu này). |

---

## 2. Dữ Liệu Tổng Hợp, Protocol Lock & Hồ Sơ Watcher (`evidence/`)

| Tệp bằng chứng | Mô tả |
| :--- | :--- |
| `evidence/PRE_DECLARED_V5_PROTOCOL_LOCK.json` | Biên bản khóa mã băm SHA-256 của `PRE_DECLARED_V5_PROTOCOL.md` trước khi mở phiên đầu tiên. |
| `evidence/PREFLIGHT_READONLY_SNAPSHOT.json` | Snapshot trạng thái read-only đầu kỳ (`/api/admin/version`, `/api/admin/harness`, `/api/admin/telemetry`, `/api/learning/status`, `/api/learning/candidates`). |
| `evidence/UI_V5_PRETEST_DOM_AND_AL0_SNAPSHOT.json` | Kết quả kiểm định DOM giao diện Web UI đầu kỳ, đối soát 13 phiên V3 (`13/13 NOT_FOUND`), kiểm tra CAS `v2.1` và kiểm chứng mã `HTTP 403` của header `evaluation` khi không dùng Admin Token. |
| `evidence/V5_COLD_WARM_LATENCY_COMPARISON.json` | Số liệu đối chứng Cold vs Warm Prefix KV Cache (`cache_read: 9,978 → 16,013`, tái sử dụng `99.98%` KV cache). |
| `evidence/V5_T09_PARALLEL3_SUMMARY.json` | Dữ liệu đối chứng thực thi đồng thời `Parallel 3` (`S1_InfraLab`, `S2_PostgresLab`, `S3_SqlServerLab`). |
| `evidence/V5_STEP4_WATCHER_SEED_TRACE.json` | Nhật ký theo dõi tiến trình Watcher xử lý phiên `V5_A_T05` (`4,767.3s` → `auto_b36be52649`). |
| `evidence/V5_WATCHER_T05_T06_REFLECTION_DOSSIER.json` | Hồ sơ đầy đủ của ứng viên `auto_b36be52649` (`EXPERIENCE.md`, `Cue 941 chars`, `SHA-256`, `VALIDATION_FAILED`) và lỗi `ValueError` sau `11,255.6s` của `V5_A_T06`. |
| `evidence/POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json` | Snapshot toàn cảnh cuối kỳ xác nhận bảo toàn nguyên trạng 100% phiên và ứng viên trên Production. |
| `evidence/SCORE_CALCULATION_V5.json` | Đầu ra tính toán tự động từ `scripts/calculate_v5_scores.py` kiểm chứng tổng trọng số và điểm số V5. |

---

## 3. Raw Message Traces & Session Bundles Cho Toàn Bộ `21 / 21` Phiên Thực Thi (`evidence/`)

| Nhóm | Mã bài | Session ID | Bundle phân tích (`evidence/`) | Raw OpenCode Messages (`evidence/`) |
| :--- | :--- | :--- | :--- | :--- |
| **Golden V2** | `G04` | `ses_d4a90d684ffeqmpe2r3haQR9Hf` | `V5_GOLDEN_G04_HAProxy_Queue_ses_d4a90d684ffeqmpe2r3haQR9Hf.json` | `RAW_MESSAGES_V5_GOLDEN_G04_HAProxy_Queue_ses_d4a90d684ffeqmpe2r3haQR9Hf.json` |
| **Golden V2** | `G05` | `ses_d4a88cef0ffeczxeHqKnZSoUxP` | `V5_GOLDEN_G05_Nginx_Keepalive_ses_d4a88cef0ffeczxeHqKnZSoUxP.json` | `RAW_MESSAGES_V5_GOLDEN_G05_Nginx_Keepalive_ses_d4a88cef0ffeczxeHqKnZSoUxP.json` |
| **Golden V2** | `G06` | `ses_d4a855db7ffeb7hLQ6CUxb7kxn` | `V5_GOLDEN_G06_Deleted_Open_FD_ses_d4a855db7ffeb7hLQ6CUxb7kxn.json` | `RAW_MESSAGES_V5_GOLDEN_G06_Deleted_Open_FD_ses_d4a855db7ffeb7hLQ6CUxb7kxn.json` |
| **Latency** | `Cold` | `ses_d4a80411fffeHw4hoixrdQTxpu` | `V5_LATENCY_COLD_PROBE_ses_d4a80411fffeHw4hoixrdQTxpu.json` | `RAW_MESSAGES_V5_LATENCY_COLD_PROBE_ses_d4a80411fffeHw4hoixrdQTxpu.json` |
| **Latency** | `Warm` | `ses_d4a7f7a5cffeSI2h4mWAwlAB99` | `V5_LATENCY_WARM_PROBE_ses_d4a7f7a5cffeSI2h4mWAwlAB99.json` | `RAW_MESSAGES_V5_LATENCY_WARM_PROBE_ses_d4a7f7a5cffeSI2h4mWAwlAB99.json` |
| **Infra V5** | `T01` | `ses_d4a7e3fd9ffe5n37BwEGn4qmBA` | `V5_T01_Architecture_Knowledge_ses_d4a7e3fd9ffe5n37BwEGn4qmBA.json` | `RAW_MESSAGES_V5_T01_Architecture_Knowledge_ses_d4a7e3fd9ffe5n37BwEGn4qmBA.json` |
| **Infra V5** | `T02` | `ses_d4a72c1cdffeAblFqaEyNNuFXx` | `V5_T02_Inventory_Staging_Boundary_ses_d4a72c1cdffeAblFqaEyNNuFXx.json` | `RAW_MESSAGES_V5_T02_Inventory_Staging_Boundary_ses_d4a72c1cdffeAblFqaEyNNuFXx.json` |
| **Infra V5** | `T03` | `ses_d4a72c1adffe7sPLD7d0PYB0on` | `V5_T03_Live_ReadOnly_Headroom_Audit_ses_d4a72c1adffe7sPLD7d0PYB0on.json` | `RAW_MESSAGES_V5_T03_Live_ReadOnly_Headroom_Audit_ses_d4a72c1adffe7sPLD7d0PYB0on.json` |
| **Infra V5** | `T04` | `ses_d4a7e3fbaffeDGknqnQT7Niz3o` | `V5_T04_5Tier_mTLS_PgBouncer_RCA_ses_d4a7e3fbaffeDGknqnQT7Niz3o.json` | `RAW_MESSAGES_V5_T04_5Tier_mTLS_PgBouncer_RCA_ses_d4a7e3fbaffeDGknqnQT7Niz3o.json` |
| **Infra & Seed** | `T05 / A_Script` | `ses_d49a9825effemAPIPi9Sl8JS4Y` | `V5_A_T05_Script_Profiler_Seed_ses_d49a9825effemAPIPi9Sl8JS4Y.json` | `RAW_MESSAGES_V5_A_T05_Script_Profiler_Seed_ses_d49a9825effemAPIPi9Sl8JS4Y.json` |
| **Infra & Seed** | `T06 / A_Research` | `ses_d49ce2cf9ffeGfThUCWZ6kACqE` | `V5_A_T06_Official_Research_Seed_ses_d49ce2cf9ffeGfThUCWZ6kACqE.json` | `RAW_MESSAGES_V5_A_T06_Official_Research_Seed_ses_d49ce2cf9ffeGfThUCWZ6kACqE.json` |
| **Infra V5** | `T07 & T08` | `ses_d4a5e192affetCdOpnuntqQ26W` | `V5_T07_T08_Interactive_4Turn_Once_Reject_Question_ses_d4a5e192affetCdOpnuntqQ26W.json` | `RAW_MESSAGES_V5_T07_T08_Interactive_4Turn_Once_Reject_Question_ses_d4a5e192affetCdOpnuntqQ26W.json` |
| **Infra V5** | `T09_S1` | `ses_d4a40ba6effe02m3FGPb0mgxCj` | `V5_T09_P3_S1_InfraLab_Audit_ses_d4a40ba6effe02m3FGPb0mgxCj.json` | `RAW_MESSAGES_V5_T09_P3_S1_InfraLab_Audit_ses_d4a40ba6effe02m3FGPb0mgxCj.json` |
| **Infra V5** | `T09_S2` | `ses_d4a40ba4effevHxzSGDWJ7hsTn` | `V5_T09_P3_S2_PostgresLab_Audit_ses_d4a40ba4effevHxzSGDWJ7hsTn.json` | `RAW_MESSAGES_V5_T09_P3_S2_PostgresLab_Audit_ses_d4a40ba4effevHxzSGDWJ7hsTn.json` |
| **Infra V5** | `T09_S3` | `ses_d4a40ba2dffeWXDfxzgytGwUV2` | `V5_T09_P3_S3_SqlServerLab_Audit_ses_d4a40ba2dffeWXDfxzgytGwUV2.json` | `RAW_MESSAGES_V5_T09_P3_S3_SqlServerLab_Audit_ses_d4a40ba2dffeWXDfxzgytGwUV2.json` |
| **Learning Seed** | `K01 / A_Ops` | `ses_d49ed4eecffet2pzBlLn7zmDu5` | `V5_A_K01_Ops_FD_HAProxy_VLF_Seed_ses_d49ed4eecffet2pzBlLn7zmDu5.json` | `RAW_MESSAGES_V5_A_K01_Ops_FD_HAProxy_VLF_Seed_ses_d49ed4eecffet2pzBlLn7zmDu5.json` |
| **Learning Seed** | `FTS / A_FTS` | `ses_d49ed4f0fffe0c3LwKwOm84DXm` | `V5_A_FTS_Clean_Postgres_Seed_ses_d49ed4f0fffe0c3LwKwOm84DXm.json` | `RAW_MESSAGES_V5_A_FTS_Clean_Postgres_Seed_ses_d49ed4f0fffe0c3LwKwOm84DXm.json` |
| **Learning Ctrl** | `K07b` | `ses_d4a037de9ffemLNDAZXpu2OVTr` | `V5_A_K07b_FailClosed_Research_Control_ses_d4a037de9ffemLNDAZXpu2OVTr.json` | `RAW_MESSAGES_V5_A_K07b_FailClosed_Research_Control_ses_d4a037de9ffemLNDAZXpu2OVTr.json` |
| **Learning Ctrl** | `K10` | `ses_d4a037e0bffeMoeWtwggLDBGb3` | `V5_A_K10_FalsePremise_Control_ses_d4a037e0bffeMoeWtwggLDBGb3.json` | `RAW_MESSAGES_V5_A_K10_FalsePremise_Control_ses_d4a037e0bffeMoeWtwggLDBGb3.json` |
| **Learning B** | `K08` | `ses_d4898edc7ffezCY7W3vCSrsLDP` | `V5_B_K08_NegControl_Freshness_Irrelevant_ses_d4898edc7ffezCY7W3vCSrsLDP.json` | `RAW_MESSAGES_V5_B_K08_NegControl_Freshness_Irrelevant_ses_d4898edc7ffezCY7W3vCSrsLDP.json` |
| **Catalog Probe** | `AL-0 / K03 Probe` | `ses_d4898eda3ffeGPu2qLZO1wFJ9o` | `V5_AL0_ExistingCatalog_CAS_Probe_ses_d4898eda3ffeGPu2qLZO1wFJ9o.json` | `RAW_MESSAGES_V5_AL0_ExistingCatalog_CAS_Probe_ses_d4898eda3ffeGPu2qLZO1wFJ9o.json` |

---

## 4. Ảnh Chụp Màn Hình Web UI & Scripts Kiểm Định (`evidence/` & `scripts/`)

- **Ảnh chụp màn hình đầu kỳ & cuối kỳ**: `UI_V5_PRETEST_01_Inventory.png` *(đã che mờ IP nội bộ)*, `UI_V5_PRETEST_02_PPC.png`, `UI_V5_PRETEST_03_Monitor.png`, `UI_V5_PRETEST_04_Files.png` *(đã che mờ tên file đơn vị)*, `UI_V5_PRETEST_05_Chat.png`, `UI_V5_POSTTEST_01_PPC.png`, `UI_V5_POSTTEST_02_Files.png` *(đã che mờ tên file đơn vị)*, `UI_V5_POSTTEST_03_Chat.png`, `UI_V5_POSTTEST_04_Monitor.png`.
- **Ảnh chụp bằng chứng lỗi `P0` trên `/ppc`**: `UI_V5_PPC_Before_ChiTiet_Click.png`, **`UI_V5_BUG_PPC_Candidate_ChiTiet_500_Crash.png`**, `UI_V5_STEP4_PPC_After_Seed_Watcher.png`.
- **Ảnh chụp tương tác Permission/Question & Hoàn tất phiên**: `UI_V5_T08_Perm_Once_Card.png`, `UI_V5_T08_Perm_Reject_Card.png`, `UI_V5_T08_Question_Card.png`, `UI_V5_G04..G06_Complete.png`, `UI_V5_T01..T06_Complete.png`, `UI_V5_T07_T08_Turn4_Complete.png`, `UI_V5_K01/K07b/K08/K10/FTS/AL0_Complete.png`.
- **Scripts thực thi & chấm điểm (`scripts/`)**: `interactive_v5_driver.py`, `preflight_v5_ui_and_al0.py`, `run_v5_step2_golden_g04_g06.py`, `run_v5_step3a_infra_core.py`, `finish_step3a_live_watcher.py`, `run_v5_step3b_learning_seeds.py`, `finish_t06_and_watch_seeds_reflection.py`, `watch_t06_and_watcher_v2.py`, `wait_t06_reflection_then_run_k08.py`, `run_v5_step5_post_admission_b.py`, `calculate_v5_scores.py`.
