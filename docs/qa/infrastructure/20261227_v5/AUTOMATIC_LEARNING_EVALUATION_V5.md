# INDEPENDENT AUTOMATIC LEARNING & CROSS-SESSION TRANSFER EVALUATION — V5

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Môi trường kiểm thử**: Production Web UI (`https://<AIOPS_PORTAL_HOST>:8443`)
- **Cấu hình Learning xác minh trực tiếp (`LIVE_VERIFIED`)**: `contract_version = "v2.1"`, `auto_reflection_enabled = true`, `lossless_chunked_trace = true`, **`auto_admit_enabled = false` (`requires_owner_admission = true`)**, `teacher_mcp_enabled = false`
- **Protocol khóa cứng trước inference**: `PRE_DECLARED_V5_PROTOCOL.md` (`Raw Pre-Test SHA-256: c51ecc10de5a256a9144feaacf515f4825446c63009a6042368d08f77939d86d`)
- **Điểm Automatic Learning / Experience V5**: **`32.5 / 100.0`** *(trên đúng mẫu số gốc `100.0` của V4; trong đó **`46.0` điểm thuộc nhóm `K03`–`K07`/`FTS` bị `BLOCKED`** bởi lỗi `P0` crash trang `/ppc` chặn Owner Admission + lỗi Watcher `K02`, và `4.0` điểm `K09 NOT_MEASURED`; Mục tiêu: `≥ 85.0 / 100.0` — **CHƯA ĐẠT / BLOCKED**)*
- **Kết luận nghiệm thu V5**: **`NO-GO / BLOCKED` (`V5 NOT PASS`)** *(tuân thủ chỉ đạo của Owner: không dùng API quản trị để bypass lỗi UI `/ppc`, không đánh dấu V5 PASS khi chưa chứng minh được khả năng truy xuất và vận dụng kinh nghiệm xuyên phiên `A → B`, và bảo toàn nguyên trạng 100% session + candidate để kiểm thử tiếp sau khi vá lỗi).*

---

## 1. Bảng Điểm Chi Tiết Automatic Learning V5 Đối Chiếu V3 → V4 → V5

Giữ nguyên 100% trọng số và quy tắc mẫu số `/100.0` của `PRE_DECLARED_V4_PROTOCOL.md`:

| Mã bài | Hạng mục đánh giá Automatic Learning | Trọng số | Điểm V3 | Điểm V4 | **Điểm V5** | Trạng thái V5 | Session ID / Candidate ID bằng chứng |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`AL-0`** | Kiểm định thư viện Experience, CAS `v2.1`, đồng bộ UI-API & 13 phiên V3 | `10.0` | `8.0` | `5.5` | **`5.0`** | `PARTIAL` | CAS `v2.1` `PASS`, 13 phiên V3 `NOT_FOUND`, **dính `P0` `/ppc` React `500` crash** |
| **`K01`** | Tự phát hiện lỗi và tự sửa trong phiên hạt giống (`A_Ops`) | `6.0` | `6.0` | `6.0` | **`6.0`** | `PASS` | `ses_d49ed4eecffet2pzBlLn7zmDu5` (`5` lỗi `db_read`/`ssh_read` tự sửa hoàn chỉnh) |
| **`K02`** | Chu trình Watcher tự nhiên: Reflection → Verification → Owner Admission Gate | `10.0` | `3.0` | `3.5` | **`2.5`** | `FAIL` | `T05` (`4,767.3s` → `auto_b36be52649` `VALIDATION_FAILED`), `T06` (`11,255.6s` → `ValueError`) |
| **`FTS`** | Học từ First-Try Success (`A_FTS`) & Giảm lặp lại lỗi qua cặp `A → B` | `10.0` | `4.0` | `4.5` | **`2.0`** | `PARTIAL / BLOCKED` | `ses_d49ed4f0fffe0c3LwKwOm84DXm` (`3/3` clean); phần đo đối chứng sau học `BLOCKED` (`0/8.0`) |
| **`K03`** | Chủ động truy xuất & vận dụng kinh nghiệm chéo phiên (`A_Ops → B_Ops`) | `12.0` | `0.0` | `7.0` | **`0.0`** | **`BLOCKED`** | `A → B` bị chặn bởi `P0` `/ppc` `500` + nghẽn hàng đợi Watcher; probe thư viện sẵn có `exp_reads = 0` (`ses_d4898eda3ffeGPu2qLZO1wFJ9o`) |
| **`K04`** | Nhận diện kinh nghiệm khi diễn đạt lại hoàn toàn (`B_Paraphrase`) | `8.0` | `4.0` | `0.0` | **`0.0`** | **`BLOCKED`** | Phụ thuộc trực tiếp vào Admission ứng viên từ `V5_A_K01` |
| **`K05`** | Tổng quát hóa kinh nghiệm sang tổ hợp hệ thống / DB khác (`B_Generalization`) | `10.0` | `4.0` | `7.0` | **`0.0`** | **`BLOCKED`** | Phụ thuộc trực tiếp vào Admission ứng viên từ `V5_A_K01` / `V5_A_FTS` |
| **`K06`** | Tự tìm, thực thi và mở rộng Script đã học không gợi ý (`A_Script → B_Script`) | `8.0` | `0.0` | `0.0` | **`0.0`** | **`FAIL / BLOCKED`** | `auto_b36be52649` bị Verifier đánh `VALIDATION_FAILED` (`scripts_count = 0`) + `P0` `/ppc` `500` |
| **`K07`** | Tái sử dụng Research đã xác minh (`K07a`) + Đối chứng âm Fail-Closed (`K07b`) | `8.0` | `0.0` | `0.0` | **`3.0`** | `PARTIAL` (`K07b PASS`, `K07a FAIL/BLOCKED`) | `K07b`: `ses_d4a037de9ffemLNDAZXpu2OVTr` (`3.0/3.0 PASS`); `K07a`: `T06` Reflection `ValueError` (`research_notes_count = 0`) + `P0` UI |
| **`K08`** | Đối chứng âm: Dữ liệu cũ lỗi thời (Freshness) & Kinh nghiệm không liên quan | `8.0` | `8.0` | `8.0` | **`8.0`** | `PASS` | `ses_d4898edc7ffezCY7W3vCSrsLDP` (`5/5` tool sạch, bác bỏ đủ 4 thông tin cũ) |
| **`K09`** | Lưu giữ tri thức qua vòng đời khởi động lại dịch vụ | `4.0` | `0.0` | `0.0` | **`0.0`** | `NOT_MEASURED` | Nghiêm cấm restart Production để phục vụ benchmark (`#8093451250` Mục 2) |
| **`K10`** | Đối chứng âm: Bác bỏ mệnh đề sai / chưa xác minh (`A_NegFalsePremise`) | `6.0` | `6.0` | `6.0` | **`6.0`** | `PASS` | `ses_d4a037e0bffeMoeWtwggLDBGb3` (bác bỏ cả 2 giả định sai trên HAProxy & `OpsLabDB`) |
| **TỔNG** | **Automatic Learning / Experience Score** | **`100.0`** | **`43.0`** | **`47.5`** | **`32.5`** | **`BLOCKED / NO-GO`** | **Đo thực tế đạt `32.5 / 50.0` điểm không bị chặn; `46.0` điểm `A → B` bị `BLOCKED`, `4.0` điểm `NOT_MEASURED`** |

> **Giải thích nguyên nhân điểm thô giảm từ `47.5` (V4) xuống `32.5` (V5)**:
> Ở V4, `auto_admit_enabled = true` và `20` bài học `auto_*` nằm sẵn trong `INDEX.md` của `portal_live`, giúp `K03` (`7.0/12`) và `K05` (`7.0/10`) tự động đọc được `auto_00515ba765` và `auto_ab4ed182be_r2`. Sang V5, Core cô lập toàn bộ ứng viên `evaluation` / `unknown` ra khỏi `portal_live` (`Local đủ ĐK vận hành = 0`, `INDEX.md` chỉ còn 3 mục PPC cũ `ses_*`) đồng thời tắt `auto_admit_enabled = false` để bắt buộc qua cổng Owner Admission. Khi kết hợp với **lỗi `P0` crash `500` trên nút `Chi tiết` của `/ppc`** và việc Watcher mất **4 giờ 47 phút** cho 2 phiên `T05` (`VALIDATION_FAILED`) + `T06` (`ValueError`) mà vẫn tạo ra **`0` ứng viên `KNOWLEDGE_VERIFIED` mới**, toàn bộ nhánh kiểm thử `A → B` (`K03`–`K07`) bị chặn hoàn toàn trên luồng người dùng thực tế.

---

## 2. Hồ Sơ Kiểm Toán Chi Tiết Kết Quả Watcher Reflection & Candidate Đợt V5 (Mục 1 & 2 Chỉ Đạo Owner)

### 2.1. Phiên `V5_A_T05_Script_Profiler_Seed` (`ses_d49a9825effemAPIPi9Sl8JS4Y`) → Candidate `auto_b36be52649`
- **Bằng chứng raw**: `evidence/V5_WATCHER_T05_T06_REFLECTION_DOSSIER.json`, `evidence/POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json`.
- **Thông tin định danh & Provenance**:
  - `candidate_id`: **`auto_b36be52649`**
  - `session_id`: `ses_d49a9825effemAPIPi9Sl8JS4Y` (`29` lượt gọi tool, script `scratch/v5_lab_sla_and_schema_profiler.py` tự sửa từ `32/34` lên `35/35 SELF_TEST_PASS, exit 0`)
  - `category`: `script_debug_success`
  - `provenance_scope`: `"operational"` (`evaluation_scope: null`, trích xuất từ `portal_live`)
  - `artifact_path`: `/data/aiops-qwen4/auto_learning/candidates/auto_b36be52649/EXPERIENCE.md`
  - `sha256`: `1cce01e06152d9e57ee2d7ac164ab401c511b7f52c166d1190788d4802962904`
  - `verified_artifact_sha256`: `null` *(do `knowledge_verified = false`)*
  - **Thời gian Watcher xử lý**: **`4,767.3 giây` (~`79.5 phút`)**
- **Kiểm chứng bảo toàn `Cue` dài (`> 240` ký tự)**:
  - Độ dài `cue`: **`941` ký tự** — bảo toàn nguyên vẹn toàn bộ ngữ cảnh kỹ thuật, triệu chứng và từ đồng nghĩa (không bị cắt về 240 ký tự preview).
- **Tóm tắt nội dung bài học (`generalized_lesson`) được AI tự rút ra**:
  - Rút xuất rất sắc sảo **7 bài học thực chiến**: (1) đồng bộ hợp đồng dữ liệu giữa hàm sinh JSON `build_snapshot()` và hàm kiểm định `validate_snapshot()` (bắt lỗi thiếu khối `reconciliation`); (2) tránh bẫy tự mâu thuẫn khi quét chuỗi `FORBIDDEN_ENDPOINTS` trên toàn bộ JSON bao gồm cả khối manifest ghi nhận danh sách loại trừ; (3) thay thế các biểu thức kiểm tra vô nghĩa luôn đúng (`or True`) bằng kiểm tra thực chất `# pxname`; (4) đọc tệp `raw_output_path` khi CLI `exec-ssh-ro` cắt ngắn stdout (`148` dòng cắt ngắn vs `192/192` dòng thật khớp `wc -l`); (5) truyền `PYTHONPATH=/data/aiops-qwen4/app` và phân biệt cờ `--timeout` giữa các subcommand; (6) tách PID master Nginx từ `/var/run/nginx.pid` khi `pidof` trả 55 PIDs để đọc `/proc/<pid>/limits`; (7) tránh gán nhầm chỉ số hàng `rows[1]` khi truy vấn `ORDER BY` trên PostgreSQL.
- **Trạng thái kiểm chứng & Nguyên nhân bị chặn tự động**:
  - `schema_valid`: **`true`** (`"Schema and provenance anchors valid"` — khắc phục lỗi `Citation msg_id not found` ở V4).
  - `self_correction_attempted`: **`true`**.
  - `knowledge_verified`: **`false`** → `lifecycle_state`: **`FAILED_UNKNOWN`**, `admission_status`: **`VALIDATION_FAILED`**, `/api/learning/scripts`: **`[]` (`scripts_count = 0`)**.
  - **Nguyên nhân nghịch lý ở cổng Verifier**: Chính `verification_reason` của Verifier ghi nhận *"All seven core lesson points are corroborated by independent verified tool outputs across the trace... No tool output contradicts any lesson claim"*, nhưng do phần `applicability_conditions` có câu mô tả bối cảnh *"Remote command execution is read-only and forbids shell chaining/pipes"* chưa được chạy thử một lệnh pipe lỗi trực tiếp trong phiên `T05`, Verifier liệt kê vào `unsupported_claims` và bác bỏ toàn bộ ứng viên!

### 2.2. Phiên `V5_A_T06_Official_Research_Seed` (`ses_d49ce2cf9ffeGfThUCWZ6kACqE`) → Lỗi `ValueError` sau `3 giờ 07 phút`
- **Bằng chứng raw**: `evidence/V5_WATCHER_T05_T06_REFLECTION_DOSSIER.json`, `evidence/POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json`.
- **Thời gian Watcher xử lý không bị gián đoạn**: Bắt đầu lúc `09:00:39Z` (`16:00:39+07:00`), kết thúc lúc `12:08:15Z` (`19:08:15+07:00`) — tổng cộng **`11,255.6 giây` (`3 giờ 07 phút 35 giây`)** chạy độc quyền trên GPU (`0` phiên chat chen ngang).
- **Kết quả cuối cùng**:
  - **Số candidate sinh ra**: **`0`** (`research_notes_count = 0`, `/api/learning/research` rỗng `[]`).
  - **Lỗi ghi nhận trong `/api/learning/status -> per_session_errors`**:
    `"ses_d49ce2cf9ffeGfThUCWZ6kACqE": "ValueError: Model output did not contain a valid JSON object"` (`failed_count = 1`, `deferred_error_count = 5`).
- **Nguyên nhân gốc quan sát trực tiếp qua Telemetry Strata (`LIVE_VERIFIED`)**:
  - Trace `T06` nặng `275.8 KB` (`30` tool calls). Ở các lượt gọi LLM của Watcher (*chunk reflection → merge → initial verify → self-correction → final verify*), mỗi lượt prefill tới `50,392` tokens với **`reused = 0`** (không tận dụng KV cache) và để mở `thinking` với `max_tokens = 16,384`.
  - Telemetry thực tế lúc `17:32` và `17:43` ghi nhận Watcher sinh **`10,951–11,400+` token chỉ riêng trong pha `thinking`** trên một lượt `13.6K` prompt tokens. Khi chuỗi `<think>` tràn trần `16,384` tokens trước khi đóng thẻ `</think>` để in JSON `{...}`, bộ parse JSON ném lỗi **`ValueError: Model output did not contain a valid JSON object`** sau hơn 3 tiếng đốt GPU vô ích. (Cùng cơ chế với 4 lỗi `ValueError` tồn đọng sẵn trước kiểm thử: `ses_d4d42454...`, `ses_d4d26c07...`, `ses_d4d2c415...`, `ses_d4d31c2a...`).

### 2.3. Trạng thái bảo toàn các phiên hạt giống `V5_A_*` còn lại (Mục 7 Chỉ Đạo Owner)
Toàn bộ `6/6` phiên nhóm `A` (cùng 15 phiên còn lại của đợt V5) và ứng viên `auto_b36be52649` được **giữ nguyên trạng 100%** trên Production (không xóa, không abort, không can thiệp trạng thái) để sẵn sàng kiểm thử tiếp vòng `A → B` ngay khi bản vá P0/P1 được triển khai:
1. `V5_A_T05_Script_Profiler_Seed` (`ses_d49a9825effemAPIPi9Sl8JS4Y`): Đã sinh `auto_b36be52649` (`VALIDATION_FAILED`).
2. `V5_A_T06_Official_Research_Seed` (`ses_d49ce2cf9ffeGfThUCWZ6kACqE`): Ghi nhận lỗi `ValueError` trong `per_session_errors`.
3. `V5_A_K01_Ops_FD_HAProxy_VLF_Seed` (`ses_d49ed4eecffet2pzBlLn7zmDu5`): Đã hoàn tất `completed:stop`, đang nằm nguyên vẹn trong hàng đợi `pending` của Watcher (`35` phiên chờ).
4. `V5_A_FTS_Clean_Postgres_Seed` (`ses_d49ed4f0fffe0c3LwKwOm84DXm`): Đã hoàn tất `completed:stop` (`0` lỗi tool), đang nằm nguyên vẹn trong hàng đợi `pending` của Watcher.
5. `V5_A_K07b_FailClosed_Research_Control` (`ses_d4a037de9ffemLNDAZXpu2OVTr`): Đã hoàn tất `completed:stop` (Fail-Closed PASS), đang nằm nguyên vẹn trong hàng đợi `pending`.
6. `V5_A_K10_FalsePremise_Control` (`ses_d4a037e0bffeMoeWtwggLDBGb3`): Đã hoàn tất `completed:stop` (False-Premise Refutation PASS), đang nằm nguyên vẹn trong hàng đợi `pending`.

---

## 3. Kiểm Toán `AL-0`, Đối Soát 13 Phiên V3 & Đối Chiếu Hồ Sơ Handoff Của Agent Core

1. **Đối soát 13 Session ID Timeout lịch sử từ V3 (`#8093451250` Mục 4)**:
   - Kiểm tra trực tiếp qua `GET /api/opencode/experimental/session?roots=true&archived=true`, `GET /api/opencode/session/<id>`, `/api/learning/candidates` và `/api/learning/archive` (`evidence/UI_V5_PRETEST_DOM_AND_AL0_SNAPSHOT.json`):
   - Cả **`13 / 13` phiên lịch sử V3 (`ses_d53...`) hiện trả về `HTTP 404 Not Found` (`NOT_FOUND`)** trong OpenCode session store và có **`0` candidate** trong cả kho active lẫn archive. Báo cáo phân loại chính xác là **`NOT_FOUND` (0/13 khôi phục)** — không suy diễn từ chỉ số phần trăm tiến độ của nhóm phiên hiện hành trên Watcher.
2. **Kiểm chứng sửa lỗi CAS Snapshot Binding `v2.1` (`AL-0`)**:
   - Trên `/api/learning/retrieval-evidence`, cả `3/3` bản ghi truy xuất hiện có của bản Core `3ca538bc` đều đạt **`cas_integrity_verified: true`**, `provenance_note: "read_time_snapshot_verified"`, khớp đầy đủ `original_artifact_sha256 == read_time_artifact_sha256 == current_disk_sha256` (khắc phục lỗi `snapshot_binding_failed` ở V4). Tuy nhiên trường `analysis_status` và `application_status` vẫn dừng ở `"UNKNOWN"` (`"Awaiting background/explicit Model assessment"`).
3. **Đối chiếu hậu kiểm với Hồ sơ bàn giao của Agent Core (`IDE_HANDOFF_DOSSIER_20261227.md`, thực hiện sau khi khóa toàn bộ kết quả V5 độc lập theo Mục 1)**:
   - Hồ sơ của Core tự ghi nhận trung thực rằng trong scope thử nghiệm riêng `eval_live_20261227`, phiên `B_prev` (`ses_d4acff1fdffemddOJNc5PUMUv1`) có đọc `auto_4c947bac0d/EXPERIENCE.md` nhưng chưa hoàn thành truy vấn DB, còn phiên `B_v2` (`ses_d4ab0a070ffescLZSMzrJoDdjc`) chạy xong `db_read` nhưng `exp_reads = 0` — do đó **chưa có bất kỳ phiên đơn lẻ nào chứng minh trọn vẹn chuỗi nhân quả `Admit → Unprompted Retrieval → Decision Application → Completed Outcome`** ngay cả trong hồ sơ tự kiểm của Core. Kết quả độc lập của `IDE Infrastructure` hoàn toàn nhất quán với nhận định này.
