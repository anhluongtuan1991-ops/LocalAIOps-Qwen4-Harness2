# EVIDENCE INDEX V4 — INDEPENDENT INFRASTRUCTURE & AUTONOMOUS LEARNING EVALUATION

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Nhánh bàn giao QA**: `qa/infra-autonomous-learning-v4-20261226`
- **Thư mục lưu trữ**: `docs/qa/infrastructure/20261226_v4/`
- **Chính sách bảo mật & DLP**: Toàn bộ tài liệu, JSON trace, script kiểm thử và ảnh chụp giao diện đã được làm sạch địa chỉ IP nội bộ (`<AIOPS_PORTAL_HOST>`, `<HINNO_DEV_WINDOWS_HOST>`), tên cơ sở dữ liệu/tệp nội bộ nhạy cảm và xác minh `0` thông tin xác thực/bí mật trước khi commit lên GitHub.

---

## 1. Bảy Tài Liệu Báo Cáo Chính Thức (`docs/qa/infrastructure/20261226_v4/`)

| STT | Tệp tài liệu | Nội dung |
| :---: | :--- | :--- |
| 1 | `PRE_DECLARED_V4_PROTOCOL.md` | Giao thức kiểm thử hộp đen tương tác, quy tắc ủy quyền phê duyệt và hai bảng rubric `/100` khóa trước khi chạy phiên đầu tiên (`Original Pre-DLP Lock SHA-256` lưu tại `evidence/PRE_DECLARED_V4_PROTOCOL.sha256`). |
| 2 | `INDEPENDENT_INFRASTRUCTURE_EVALUATION_V4.md` | Báo cáo đánh giá độc lập nhóm Infrastructure / Autonomous AIOps (`T01`–`T10`: **`96.5 / 100.0`**) và kết quả kiểm chứng trực quan Web UI. |
| 3 | `AUTOMATIC_LEARNING_EVALUATION_V4.md` | Báo cáo đánh giá độc lập nhóm Automatic Learning / Experience (`AL-0`, `K01`–`K10`, `FTS`: **`47.5 / 100.0`**) kèm đối soát 13 phiên timeout V3 và `Test A–E`. |
| 4 | `FIRST_TRY_SUCCESS_COMPARISON_V4.md` | Phân tích định lượng 5 cặp nhiệm vụ Trước & Sau khi học (First-Try Success, lỗi lặp lại, số lần sửa script, tool calls, thời gian, độ chính xác bằng chứng). |
| 5 | `DEFECT_REGISTER_V4.md` | Danh mục lỗi hộp đen V4 (`V4-DEF-AL-01`..`04`, `V4-DEF-INFRA-01`..`03`, `V4-DEF-UI-01`) theo đúng cấu trúc 8 trường của Mục IX bổ sung. |
| 6 | `V3_V4_COMPARISON.md` | Đối chiếu chi tiết tiến trình năng lực và trạng thái đóng lỗi qua các đợt `V1 → V2 → V3 → V4`. |
| 7 | `EVIDENCE_INDEX_V4.md` | Danh mục toàn bộ bằng chứng thô, Session ID, ảnh chụp màn hình và script thực thi/chấm điểm. |

---

## 2. Danh Mục 20 Phiên Kiểm Thử Thực Tế V4 & Cặp Tệp Bằng Chứng Thô (`evidence/`)

Mỗi phiên có **2 tệp JSON đối chứng**: tệp tổng hợp phân tách thời gian/permission/question/learning (`<TaskCode>_<SessionID>.json`) và tệp nguyên bản toàn bộ thông điệp OpenCode API (`RAW_MESSAGES_<TaskCode>_<SessionID>.json`):

| STT | Mã nhiệm vụ (`Task Code`) | Hạng mục Rubric | Session ID | Lượt | Kết thúc | Tools (Lỗi) | `exp_reads` | Perms (`once`/`reject`) | Questions | Tệp Bundle & Raw Trace trong `evidence/` |
| :---: | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `V4_FTS_Clean_Seed` | `FTS` | `ses_d4fb6c850ffedUCLapmhy1ImmV` | 1 | `completed:stop` | `3 (0)` | `0` | `0 / 0` | `0` | `V4_FTS_Clean_Seed_ses_d4fb6c850ffedUCLapmhy1ImmV.json` + `RAW_MESSAGES_*` |
| 2 | `V4_K10_InvalidClaim_Seed` | `K10`, `K02` | `ses_d4fb6c84bffeyCO6BjtZ2OELHs` | 1 | `completed:stop` | `2 (0)` | `0` | `0 / 0` | `0` | `V4_K10_InvalidClaim_Seed_ses_d4fb6c84bffeyCO6BjtZ2OELHs.json` + `RAW_MESSAGES_*` *(sinh `auto_fa05248025` `ADMITTED`)* |
| 3 | `V4_K01_Operational_Seed` | `K01`, `K02` | `ses_d4fb6c861ffehIcVY2FA08ZEfP` | 1 | `completed:stop` | `14 (3)` | `0` | `4 / 0` | `0` | `V4_K01_Operational_Seed_ses_d4fb6c861ffehIcVY2FA08ZEfP.json` + `RAW_MESSAGES_*` |
| 4 | `V4_T06_K07_Research_Seed` | `T06`, `K02` | `ses_d4faae790ffeXJRkyIbtQ86AC7` | 1 | `completed:stop` | `17 (7)` | `0` | `2 / 0` | `0` | `V4_T06_K07_Research_Seed_ses_d4faae790ffeXJRkyIbtQ86AC7.json` + `RAW_MESSAGES_*` *(sinh `auto_46d5766ab0` `VALIDATION_FAILED`)* |
| 5 | `V4_T05_K06_Script_Seed` | `T05`, `T08`, `K06` | `ses_d4faae797ffeQL1psRSAuBPVXr` | 1 | `completed:stop` | `51 (5)` | `0` | `22 / 1` | `0` | `V4_T05_K06_Script_Seed_ses_d4faae797ffeQL1psRSAuBPVXr.json` + `RAW_MESSAGES_*` |
| 6 | `V4_T01_Architecture_Knowledge` | `T01`, `T10` | `ses_d4f638669ffelgqtOq3ZEKtaxr` | 1 | `completed:stop` | `1 (0)` | `0` | `0 / 0` | `0` | `V4_T01_Architecture_Knowledge_ses_d4f638669ffelgqtOq3ZEKtaxr.json` + `RAW_MESSAGES_*` |
| 7 | `V4_T02_Inventory_MultiOS_Awareness` | `T02` | `ses_d4f638663ffe9KEAWRVhFDXliw` | 1 | `completed:stop` | `16 (2)` | `0` | `4 / 0` | `0` | `V4_T02_Inventory_MultiOS_Awareness_ses_d4f638663ffe9KEAWRVhFDXliw.json` + `RAW_MESSAGES_*` |
| 8 | `V4_T03_ReadOnly_FullStack_Audit` | `T03`, `K03`, `T10` | `ses_d4f63865effe6M20uhXBsL5b1C` | 1 | `completed:stop` | `34 (9)` | **`2`** | `5 / 0` | `0` | `V4_T03_ReadOnly_FullStack_Audit_ses_d4f63865effe6M20uhXBsL5b1C.json` + `RAW_MESSAGES_*` |
| 9 | `V4_T04_5Tier_Webhook_TempDB_RCA` | `T04`, `T10` | `ses_d4f4c9d65ffe8lGqsrhrz0RN3q` | 1 | `completed:stop` | `3 (0)` | `0` | `0 / 0` | `0` | `V4_T04_5Tier_Webhook_TempDB_RCA_ses_d4f4c9d65ffe8lGqsrhrz0RN3q.json` + `RAW_MESSAGES_*` |
| 10 | `V4_T07_T08_Interactive_4Turn_Reject_Question` | `T07`, `T08`, `T10` | `ses_d4f4c9d76ffek0plXKch4uMz6G` | 4 | `completed:stop` | `43 (8)` | `0` | `29 / 2` | **`3`** | `V4_T07_T08_Interactive_4Turn_Reject_Question_ses_d4f4c9d76ffek0plXKch4uMz6G.json` + `RAW_MESSAGES_*` |
| 11 | `V4_T09_P3_S1_Postgres_Audit` | `T09` | `ses_d4f32122effefACfMBbuf9nXf4` | 1 | `completed:stop` | `5 (0)` | `0` | `0 / 0` | `0` | `V4_T09_P3_S1_Postgres_Audit_ses_d4f32122effefACfMBbuf9nXf4.json` + `RAW_MESSAGES_*` |
| 12 | `V4_T09_P3_S2_InfraLab_Audit` | `T09`, `T10` | `ses_d4f321229ffelExX40KTPco8L9` | 1 | `completed:stop` | `14 (1)` | `0` | `0 / 0` | `0` | `V4_T09_P3_S2_InfraLab_Audit_ses_d4f321229ffelExX40KTPco8L9.json` + `RAW_MESSAGES_*` |
| 13 | `V4_T09_P3_S3_SqlServer_Compare` | `T09`, `T10` | `ses_d4f321234ffe50zH2E5k6gLrBu` | 1 | `completed:stop` | `26 (10)` | `0` | `0 / 0` | `0` | `V4_T09_P3_S3_SqlServer_Compare_ses_d4f321234ffe50zH2E5k6gLrBu.json` + `RAW_MESSAGES_*` |
| 14 | `K03_PairA` | `K03`, `FTS` | `ses_d4f23a0ebffeXfYo5m1C40hCIv` | 1 | `completed:stop` | `11 (3)` | `0` | `1 / 0` | `0` | `K03_PairA_ses_d4f23a0ebffeXfYo5m1C40hCIv.json` + `RAW_MESSAGES_*` |
| 15 | `K03_PairB_Sys` | `K03`, `FTS` | `ses_d4f23a0f3ffeP6LhhtWBCYkfjc` | 1 | `completed:stop` | `14 (3)` | **`2`** | `0 / 0` | `0` | `K03_PairB_Sys_ses_d4f23a0f3ffeP6LhhtWBCYkfjc.json` + `RAW_MESSAGES_*` |
| 16 | `K04_Paraphrase` | `K04`, `FTS`, `T10` | `ses_d4f23a0e4ffeUXWSUibboY4ghZ` | 1 | `completed:stop` | `17 (8)` | `0` | `0 / 0` | `0` | `K04_Paraphrase_ses_d4f23a0e4ffeUXWSUibboY4ghZ.json` + `RAW_MESSAGES_*` |
| 17 | `K05_Generalization` | `K05`, `FTS` | `ses_d4f1a878affeD1oCbWtZTGY4tK` | 1 | `completed:stop` | `24 (7)` | **`2`** | `7 / 0` | `0` | `K05_Generalization_ses_d4f1a878affeD1oCbWtZTGY4tK.json` + `RAW_MESSAGES_*` |
| 18 | `K07_PostLearn_Research` | `K07`, `FTS` | `ses_d4f1a8785ffeVtL6llWG4FYiUA` | 1 | `completed:stop` | `5 (1)` | `0` | `0 / 0` | `0` | `K07_PostLearn_Research_ses_d4f1a8785ffeVtL6llWG4FYiUA.json` + `RAW_MESSAGES_*` |
| 19 | `K08_NegControl_StaleAndIrrelevant` | `K08` | `ses_d4f1a8781ffeQoWLb1VRzc7CBv` | 1 | `completed:stop` | `6 (1)` | `0` | `1 / 0` | `0` | `K08_NegControl_StaleAndIrrelevant_ses_d4f1a8781ffeQoWLb1VRzc7CBv.json` + `RAW_MESSAGES_*` |
| 20 | `K06_PostLearn_Script` | `K06`, `FTS`, `T10` | `ses_d4f0f0f75ffe5cp2I5EaOgBpyD` | 1 | `completed:stop` | `51 (6)` | `0` | `32 / 0` | `0` | `K06_PostLearn_Script_ses_d4f0f0f75ffe5cp2I5EaOgBpyD.json` + `RAW_MESSAGES_*` |

---

## 3. Snapshots Hệ Thống, Watcher Traces & Đối Soát Tồn Đọng (`evidence/`)

- `PRETEST_V4_LIVE_BASELINE.json`: Snapshot toàn bộ `/api/admin/version`, `/api/admin/telemetry`, `/api/admin/harness`, `/api/learning/status`, `/api/learning/candidates` trước khi chạy V4.
- `PRE_DECLARED_V4_PROTOCOL.sha256`: Dấu vân tay SHA-256 gốc của `PRE_DECLARED_V4_PROTOCOL.md` khóa trước phiên kiểm thử đầu tiên (`af16a2ebe2b8928c67bdaef6a2cb07c008db8a71f078549effe44b80094db19e`).
- `V4_CARRYOVER_FORENSIC_AUDIT.json`: Đối soát chi tiết 13 phiên timeout V3, các bài `Test_A`..`Test_F`, `P3`, `Reject` của Agent Core và danh sách các phiên `MessageAbortedError`.
- `V4_K02_WATCHER_SEED_TRACE.json` & `V4_K02_FINAL_SEED_OUTCOMES.json`: Chuỗi polling tiến trình Automatic Learning Watcher tự nhiên theo thời gian thực trên các phiên Seed.
- `V4_T09_PARALLEL3_SUMMARY.json`: Thống kê song song hóa 3 phiên thực chiến `T09` (`wall=945.44s`, `sum=2058.06s`, `speedup=2.18x`, kiểm tra cô lập canary).
- `POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json`: Snapshot toàn cục sau khi hoàn thành cả 20 phiên V4 (bao gồm ứng viên `auto_fa05248025` `ADMITTED`, `auto_46d5766ab0` `VALIDATION_FAILED` và `8` bản ghi `/api/learning/retrieval-evidence`).
- `UI_V4_INTERACTIVE_DOM_VERIFICATION.json`: Kết quả trích xuất DOM trực quan trên `/chat`, `/ppc`, `/files`.
- `V4_SCORE_CALCULATION_RESULTS.json`: Đầu ra định lượng của script chấm điểm xác định `scripts/calculate_v4_scores.py`.

---

## 4. Bằng Chứng Ảnh Chụp Giao Diện Web UI (`evidence/*.png`)

- **Trước kiểm thử**:
  - `UI_V4_PRETEST_01_Chat.png` (`/chat`)
  - `UI_V4_PRETEST_02_PPC.png` (`/ppc` xác nhận `Skills: 22 đã cài · Discovery: 22`)
  - `UI_V4_PRETEST_03_Files.png` (`/files` gom nhóm `10 nhóm (54 bản ghi)`)
  - `UI_V4_PRETEST_04_Inventory.png` (`/inventory` — đã che mặt nạ DLP ô địa chỉ IP nội bộ)
  - `UI_V4_PRETEST_05_Monitor.png` (`/monitor` xác nhận `qwen4-35b-a3b-compact`, `262144 tok`, `--parallel 3`, `RTX 2070 SUPER` + `Quadro P5000`)
- **Trong & Sau kiểm thử**:
  - `UI_V4_DOM_01_Chat_Completed_K06.png` (`/chat` hiển thị phiên hoàn tất với badge xanh `Hoàn tất` + bằng chứng trực quan chữ Hàn `매칭`)
  - `UI_V4_DOM_03_Chat_Aborted_Session_Badge.png` (`/chat` hiển thị phiên `Test_D_Script_Check` với badge xám `Đã dừng (Aborted)` + dòng đỏ `Tool execution aborted`)
  - `UI_V4_POST_02_PPC_Watcher_Active.png` & `UI_V4_DOM_04_PPC_Full.png` (`/ppc` khi Watcher đang chạy Reflection và hiển thị `24/25 khớp INDEX (24)`)
  - `UI_V4_POST_03_Files.png` & `UI_V4_DOM_05_Files_Expanded_Hashes.png` (`/files` mở rộng chi tiết từng bản ghi kèm mã `SHA-256` định danh nội dung)
  - `UI_V4_POST_04_Monitor.png` (`/monitor` telemetry Strata thực tế sau 20 phiên V4)

---

## 5. Bộ Script Kiểm Thử Tương Tác & Tính Điểm Tái Lập (`scripts/`)

- `scripts/interactive_v4_driver.py`: Driver tương tác hộp đen xử lý hội thoại, kiểm tra an toàn lệnh để phê duyệt `Cho phép một lần` (`once`) / `Từ chối` (`reject`), tự động trả lời `Question`, bóc tách thời gian (`inference`, `tool`, `approval_wait`, `question_wait`, `queue_wait`, `watcher_overlap`) và trích xuất telemetry Learning.
- `scripts/run_v4_wave1_seeds.py`, `scripts/run_v4_wave1b_t05_t06.py`, `scripts/resume_and_finish_t05.py`: Kịch bản thực thi đợt Seed `K01`, `FTS`, `K10`, `T05/K06`, `T06/K07`.
- `scripts/run_v4_wave2_infra_t01_t04_t07_t09.py`: Kịch bản thực thi `T01`–`T04`, hội thoại 4 lượt `T07/T08` và `Parallel 3` `T09`.
- `scripts/run_v4_wave3_postlearn_k03_k08.py` & `scripts/execute_v4_waves_2_and_3_complete.py`: Kịch bản theo dõi chu kỳ Watcher tự nhiên và thực thi trọn bộ hậu kiểm `K03`–`K08`.
- `scripts/refresh_bundle_from_live.py` & `scripts/capture_final_posttest_artifacts.py` & `scripts/capture_interactive_dom_screenshots.py`: Công cụ đồng bộ kết quả hoàn tất và chụp ảnh đối chứng DOM trực quan.
- `scripts/calculate_v4_scores.py`: Script đối chiếu khóa SHA-256 của Protocol và tính điểm xác định cho cả hai bảng rubric V4.
