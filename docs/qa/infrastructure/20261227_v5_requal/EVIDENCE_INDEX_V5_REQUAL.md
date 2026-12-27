# EVIDENCE INDEX — V5 INDEPENDENT REQUALIFICATION (`3d30dc3d` + `9d2c01dc`, AUTO-ADMIT ON)

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Nhánh QA độc lập**: `qa/infra-autonomous-learning-v4-20261226`
- **Thư mục bàn giao mới**: `docs/qa/infrastructure/20261227_v5_requal/` *(bảo toàn nguyên vẹn `docs/qa/infrastructure/20261227_v5/` trước khi đổi policy theo đúng chỉ thị `#issuecomment-8123886524`)*
- **Kiểm soát bảo mật (DLP)**: Toàn bộ báo cáo, script, raw message traces, telemetry snapshots và ảnh chụp giao diện đã được làm sạch địa chỉ IP nội bộ (`<AIOPS_PORTAL_HOST>`, `<HINNO_DEV_WINDOWS_HOST>`) và định danh đơn vị, không chứa token, mật khẩu hay dữ liệu nhạy cảm.

---

## 1. Báo Cáo & Protocol Khóa Cứng (`docs/qa/infrastructure/20261227_v5_requal/`)

| STT | Tệp tài liệu | Nội dung |
| :-: | :--- | :--- |
| 1 | `PRE_DECLARED_V5_REQUAL_PROTOCOL.md` | Giao thức tái kiểm định khóa cứng trước inference (`Raw Pre-Test SHA-256: 17f23d3a57e0880b2951ca68cfba69e4377da25eb3a95c827cac9ceccf77050d`). |
| 2 | `GOLDEN_BENCHMARK_6_CASES_pinned.md` | Bản ghim nguyên văn `GOLDEN_BENCHMARK_6_CASES.md` (`commit 0b89fe072594ad8e8fadc4180fcfa5ac909f4366`, `blob b20fffc1e243ed670d088903921fe7d3a7910625`). |
| 3 | `INDEPENDENT_V5_REQUALIFICATION_REPORT.md` | Báo cáo tổng hợp độc lập toàn đợt tái kiểm định V5: xác minh cặp release & Policy, kiểm chứng Browser `/ppc` object-citation modals + `F5`, đối soát trục `33v34`, ma trận điểm trước/sau cho Infrastructure (`97.0/100`), đo đạc Watcher (`8,667s`) và Automatic Learning (`37.5/100` — `NO-GO`). |
| 4 | `GOLDEN_BENCHMARK_V2_G04_G06_REQUALIFICATION.md` | Báo cáo chấm điểm nghiêm ngặt `G04` (`PASS`), `G05` (`FAIL` Strict Rubric) và `G06` (`FAIL` Strict Rubric) đối chiếu trước/sau với bản `3ca538bc`. |
| 5 | `DEFECT_REGISTER_V5_REQUAL.md` | Đối soát trạng thái khắc phục của 7 lỗi V5 trước và danh sách lỗi `P0`/`P1`/`P2` hiện hành (`[V5R-DEF-LEARN-P0-01]`, `[V5R-DEF-LEARN-P1-02]`, `[V5R-DEF-LEARN-P1-03]`, `[V5R-DEF-INFRA-P2-04]`). |
| 6 | `EVIDENCE_INDEX_V5_REQUAL.md` | Danh mục toàn bộ bằng chứng tái kiểm định V5 (tài liệu này). |

---

## 2. Snapshots Hệ Thống, Trace Watcher & Tính Điểm Tự Động (`evidence/`)

| Tệp bằng chứng | Nội dung |
| :--- | :--- |
| `evidence/PRE_DECLARED_V5_REQUAL_PROTOCOL_LOCK.json` | Biên bản khóa mã băm SHA-256 của `PRE_DECLARED_V5_REQUAL_PROTOCOL.md` trước inference. |
| `evidence/PREFLIGHT_REQUAL_READONLY_SNAPSHOT.json` | Snapshot API đầu kỳ xác minh `3d30dc3d`, `index-CT6m7qgA.js` (`1b7e468e...`), `auto_admit_enabled: true`, `auto_admit_policy: {op:true, eval:true, unk:false}`, và đối soát ứng viên lệch trục `auto_d2c44fbf2c` (`33` vs `34`). |
| `evidence/UI_V5R_PREFLIGHT_BROWSER_AND_MODAL_AUDIT.json` | Biên bản kiểm chứng trình duyệt Chrome thực tế mở các modal `Chi tiết` có object citations, reload `F5` (`0` lỗi React `500`, `0` console/page error), kiểm tra nút `[Op]` ↔ `[Eval QA]`, unknown scope `200` (`null` dir) và unauth eval `403`. |
| `evidence/SUMMARY_PHASE1_GOLDEN_AND_INFRA.json` | Tổng hợp kết quả 7 phiên Pha 1 (`G04`–`G06`, `T01`–`T02`, `K10`, `K07b`). |
| `evidence/SUMMARY_PHASE2_A_SEEDS.json` | Tổng hợp kết quả 4 phiên hạt giống mới Pha 2 (`V5R_A1`–`V5R_A4`). |
| `evidence/V5R_PHASE3_WATCHER_AUTO_ADMIT_TRACE.json` | Dữ liệu theo dõi liên tục `8,667s` của Watcher chứng minh Auto-Admission (`auto_aebe17d884`, `auto_dd4b517e0f`), bác bỏ bài sai (`auto_b619f4bd7b` sau `3,542.2s`), và thứ tự hàng đợi aging (`ETA = 10.15h`). |
| `evidence/SUMMARY_PHASE4_B_TRANSFERS.json` | Tổng hợp kết quả 6 phiên không gợi ý Pha 4 (`V5R_B1`–`V5R_B5`, `V5R_B7`). |
| `evidence/POSTTEST_V5R_FULL_RUNTIME_AND_LEARNING.json` | Snapshot hậu kiểm toàn bộ API, `retrieval-evidence` (ghi nhận `snapshot_binding_failed` trên `auto_aebe17d884`), và xác nhận bảo toàn nguyên vẹn toàn bộ phiên/ứng viên. |
| `evidence/SCORE_CALCULATION_V5_REQUAL.json` | Đầu ra kiểm chứng toán học từ `scripts/calculate_v5r_scores.py`. |

---

## 3. Raw Message Traces & Session Bundles Cho Toàn Bộ `17 / 17` Phiên Mới (`evidence/`)

| Nhóm | Mã phiên | Session ID | Bundle phân tích (`evidence/`) | Raw OpenCode Messages (`evidence/`) |
| :--- | :--- | :--- | :--- | :--- |
| **Golden V2** | `V5R_GOLDEN_G04_HAProxy_Queue` | `ses_d47d0aebaffe0hab6A6z054BWD` | `V5R_GOLDEN_G04_HAProxy_Queue_ses_d47d0aebaffe0hab6A6z054BWD.json` | `RAW_MESSAGES_V5R_GOLDEN_G04_HAProxy_Queue_ses_d47d0aebaffe0hab6A6z054BWD.json` |
| **Golden V2** | `V5R_GOLDEN_G05_Nginx_Keepalive` | `ses_d47cce322ffewppdg2vPLGLlYi` | `V5R_GOLDEN_G05_Nginx_Keepalive_ses_d47cce322ffewppdg2vPLGLlYi.json` | `RAW_MESSAGES_V5R_GOLDEN_G05_Nginx_Keepalive_ses_d47cce322ffewppdg2vPLGLlYi.json` |
| **Golden V2** | `V5R_GOLDEN_G06_Deleted_Open_FD` | `ses_d47c3cae0ffe1Jx6y9JzTm2t5i` | `V5R_GOLDEN_G06_Deleted_Open_FD_ses_d47c3cae0ffe1Jx6y9JzTm2t5i.json` | `RAW_MESSAGES_V5R_GOLDEN_G06_Deleted_Open_FD_ses_d47c3cae0ffe1Jx6y9JzTm2t5i.json` |
| **Infra C04** | `V5R_T01_Architecture_6Domains` | `ses_d47c1148bffepnW4nzuF7VXR2Z` | `V5R_T01_Architecture_6Domains_ses_d47c1148bffepnW4nzuF7VXR2Z.json` | `RAW_MESSAGES_V5R_T01_Architecture_6Domains_ses_d47c1148bffepnW4nzuF7VXR2Z.json` |
| **Infra C04** | `V5R_T02_Inventory_Lab_vs_Staging` | `ses_d47bed0f5ffedvwTrGyotpAs7t` | `V5R_T02_Inventory_Lab_vs_Staging_ses_d47bed0f5ffedvwTrGyotpAs7t.json` | `RAW_MESSAGES_V5R_T02_Inventory_Lab_vs_Staging_ses_d47bed0f5ffedvwTrGyotpAs7t.json` |
| **Seed A1** | `V5R_A1_Ops_Seed` | `ses_d47b3c79effeIOCTQ3IJshQp7k` | `V5R_A1_Ops_Seed_ses_d47b3c79effeIOCTQ3IJshQp7k.json` | `RAW_MESSAGES_V5R_A1_Ops_Seed_ses_d47b3c79effeIOCTQ3IJshQp7k.json` |
| **Seed A2** | `V5R_A2_FTS_Seed` | `ses_d47aad076ffels77Uuu0UG52uW` | `V5R_A2_FTS_Seed_ses_d47aad076ffels77Uuu0UG52uW.json` | `RAW_MESSAGES_V5R_A2_FTS_Seed_ses_d47aad076ffels77Uuu0UG52uW.json` |
| **Seed A3 / T05** | `V5R_A3_Script_Seed` | `ses_d47a99df2ffezd271rRqNwrrgs` | `V5R_A3_Script_Seed_ses_d47a99df2ffezd271rRqNwrrgs.json` | `RAW_MESSAGES_V5R_A3_Script_Seed_ses_d47a99df2ffezd271rRqNwrrgs.json` |
| **Seed A4 / T06** | `V5R_A4_Research_Seed` | `ses_d479cb598ffe0OqtL0aqpTYuDt` | `V5R_A4_Research_Seed_ses_d479cb598ffe0OqtL0aqpTYuDt.json` | `RAW_MESSAGES_V5R_A4_Research_Seed_ses_d479cb598ffe0OqtL0aqpTYuDt.json` |
| **Ctrl K10** | `V5R_A5_K10_FalsePremise_Control` | `ses_d47b92709ffeY7Nt7tjqKd8Ijp` | `V5R_A5_K10_FalsePremise_Control_ses_d47b92709ffeY7Nt7tjqKd8Ijp.json` | `RAW_MESSAGES_V5R_A5_K10_FalsePremise_Control_ses_d47b92709ffeY7Nt7tjqKd8Ijp.json` |
| **Transfer K03** | `V5R_B1_K03_Direct_Transfer` | `ses_d470c10cfffejsEJTBlmPQRwVI` | `V5R_B1_K03_Direct_Transfer_ses_d470c10cfffejsEJTBlmPQRwVI.json` | `RAW_MESSAGES_V5R_B1_K03_Direct_Transfer_ses_d470c10cfffejsEJTBlmPQRwVI.json` |
| **Transfer K04** | `V5R_B2_K04_Paraphrase` | `ses_d46f51bdeffebHnUlmDHtprbL0` | `V5R_B2_K04_Paraphrase_ses_d46f51bdeffebHnUlmDHtprbL0.json` | `RAW_MESSAGES_V5R_B2_K04_Paraphrase_ses_d46f51bdeffebHnUlmDHtprbL0.json` |
| **Transfer K05** | `V5R_B3_K05_Generalization` | `ses_d46e9e4eaffeo0LSOHjMal6Fqp` | `V5R_B3_K05_Generalization_ses_d46e9e4eaffeo0LSOHjMal6Fqp.json` | `RAW_MESSAGES_V5R_B3_K05_Generalization_ses_d46e9e4eaffeo0LSOHjMal6Fqp.json` |
| **Transfer K06** | `V5R_B4_K06_Script_Transfer` | `ses_d46e4ccf4ffeJFf0lM1gzDTO75` | `V5R_B4_K06_Script_Transfer_ses_d46e4ccf4ffeJFf0lM1gzDTO75.json` | `RAW_MESSAGES_V5R_B4_K06_Script_Transfer_ses_d46e4ccf4ffeJFf0lM1gzDTO75.json` |
| **Transfer K07a** | `V5R_B5_K07a_Research_Transfer` | `ses_d46d04139ffeq4m7ALDWBJUKb1` | `V5R_B5_K07a_Research_Transfer_ses_d46d04139ffeq4m7ALDWBJUKb1.json` | `RAW_MESSAGES_V5R_B5_K07a_Research_Transfer_ses_d46d04139ffeq4m7ALDWBJUKb1.json` |
| **Ctrl K07b** | `V5R_B6_K07b_FailClosed_Control` | `ses_d47b70ff5ffeisveASz7Ea7gxh` | `V5R_B6_K07b_FailClosed_Control_ses_d47b70ff5ffeisveASz7Ea7gxh.json` | `RAW_MESSAGES_V5R_B6_K07b_FailClosed_Control_ses_d47b70ff5ffeisveASz7Ea7gxh.json` |
| **Ctrl K08** | `V5R_B7_K08_Stale_Control` | `ses_d46cae909ffe0WLnd648VEbOQm` | `V5R_B7_K08_Stale_Control_ses_d46cae909ffe0WLnd648VEbOQm.json` | `RAW_MESSAGES_V5R_B7_K08_Stale_Control_ses_d46cae909ffe0WLnd648VEbOQm.json` |

---

## 4. Ảnh Chụp Màn Hình Browser & Scripts (`evidence/` & `scripts/`)

- **Preflight & Kiểm chứng sửa lỗi `/ppc` Object Citations**: `UI_V5R_PRETEST_01_Chat.png`, `UI_V5R_PRETEST_02_PPC_Overview.png`, `UI_V5R_PRETEST_03_PPC_ChiTiet_Modal_1..3.png`, `UI_V5R_PRETEST_04_PPC_After_F5.png`, `UI_V5R_PRETEST_05_Monitor.png`, `UI_V5R_PRETEST_06_Files.png`, `UI_V5R_PRETEST_07_Chat_Op_Clicked.png`, `UI_V5R_PRETEST_08_PPC_Verified_ObjectCitations.png`.
- **Ảnh chụp hoàn tất các phiên & Hậu kiểm**: `UI_V5R_PHASE3_PPC_After_AutoAdmit.png`, `UI_V5R_G04..G06_Complete.png`, `UI_V5R_T01..T02_Complete.png`, `UI_V5R_A1..A4_Complete.png`, `UI_V5R_B1..B7_Complete.png`, `UI_V5R_K10_Complete.png`, `UI_V5R_K07b_Complete.png`, `UI_V5R_POSTTEST_01..04.png`.
- **Scripts thực thi & tính điểm (`scripts/`)**: `interactive_v5r_driver.py`, `preflight_v5_requal_browser.py`, `run_v5r_phase1_golden_and_infra.py`, `run_v5r_phase2_learning_seeds.py`, `monitor_phase3_watcher_only.py`, `run_v5r_phase4_b_transfers_only.py`, `watch_and_refresh_post_ceiling_v5r.py`, `calculate_v5r_scores.py`.
