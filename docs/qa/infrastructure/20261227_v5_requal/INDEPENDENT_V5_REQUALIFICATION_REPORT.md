# INDEPENDENT V5 REQUALIFICATION REPORT — PAIRED PRODUCTION RELEASE & AUTOMATIC ADMISSION ON

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Đơn vị kiểm định độc lập**: `IDE Infrastructure` (Independent Senior Infrastructure / SRE / Operational QA)
- **Chỉ thị điều phối**: `Issue #5` — `#issuecomment-8123886524`, `#issuecomment-8123619382`, `#issuecomment-8123240930`, `#issuecomment-8121761910`
- **Khung thời gian thực thi**: `27/12/2026 22:34 ICT` → `28/12/2026 03:40 ICT`
- **Protocol khóa cứng trước inference**: `PRE_DECLARED_V5_REQUAL_PROTOCOL.md` (`Raw Pre-Test SHA-256: 17f23d3a57e0880b2951ca68cfba69e4377da25eb3a95c827cac9ceccf77050d`)
- **Kết quả điểm số tách biệt (giữ nguyên mẫu số `/100.0` gốc, không trộn rubric)**:
  1. **Infrastructure / Autonomous AIOps**: **`97.0 / 100.0`** *(tăng `+1.0` từ `96.0 / 100.0`; riêng tập phiên thực thi mới trên `3d30dc3d` đạt `54.5 / 57.0` = `95.61%`; Mục tiêu `≥ 90.0` — **ĐẠT**)*
  2. **Golden Benchmark V2 (`G04`–`G06`, riêng)**: **`1 / 3` Strict `PASS`** *(`G04 PASS`; `G05` và `G06` đã sửa được các thiếu sót kỹ thuật cũ nhưng vẫn `FAIL` theo điều khoản nghiêm ngặt Dòng 3 & 5 của `0b89fe07`)*
  3. **Automatic Learning / Experience V5**: **`37.5 / 100.0`** *(tăng `+5.0` từ `32.5 / 100.0`; `0` lỗi crash UI, đã chứng minh tự động tiếp nhận `2` ứng viên operational `operational_usable: 0 → 2` và chủ động truy xuất ở `K08`/`K10`, nhưng `50.0` điểm thuộc `K03`–`K07a`/`FTS` vẫn `NOT_PROVEN` và `4.0` điểm `K09 NOT_MEASURED`; Mục tiêu `≥ 85.0` — **CHƯA ĐẠT**)*
- **Phán quyết nghiệm thu tổng thể V5**: **`NO-GO` (`V5 NOT ACCEPTED` — `READY_FOR_INDEPENDENT_QA`)**

---

## 1. Xác Minh Độc Lập Cặp Release, Policy & Browser Preflight (`LIVE_VERIFIED`)

| Hạng mục kiểm định trước inference | Kết quả xác minh trực tiếp trên `:8443` (`LIVE_VERIFIED`) | Bằng chứng |
| :--- | :--- | :--- |
| **Core Deployed SHA** | `3d30dc3d528460ba4d6976e411d5472429604d7c` (`auto_learning.py`: `15a101fb...`, `web_server.py`: `5a257fb5...`) | `PREFLIGHT_REQUAL_READONLY_SNAPSHOT.json` |
| **UI Assets & SHA-256** | `index.html`: `1689a7300c96c3f1066f129a2870e1b63330c67625d29379e640942836f2e2ca`<br>`/assets/index-CT6m7qgA.js`: `1b7e468e829c572ecef8f782426c122da0c46c7a49077a1b5ed2d4b421c018c5` (`9d2c01dc...`) | `PREFLIGHT_REQUAL_READONLY_SNAPSHOT.json` |
| **Model, Engine & Harness²** | `qwen4-35b-a3b-compact` · `Strata v0.1.88` · `context=262144` · `output=16384` · `parallel=3` · `Harness² 39/39 MATCH` · `Skills 22/22 MATCH` · `Memory 6/6 MATCH` (`43fd95ee...`) | `UI_V5R_PRETEST_02_PPC_Overview.png`, `UI_V5R_PRETEST_05_Monitor.png` |
| **Automatic Admission Policy** | `contract_version: "v2.1"`, `auto_reflection_enabled: true`, **`auto_admit_enabled: true`**, **`auto_admit_policy: {"operational": true, "evaluation": true, "unknown": false}`**, **`requires_owner_admission: false`**, `teacher_mcp_enabled: false` | `PREFLIGHT_REQUAL_READONLY_SNAPSHOT.json`, `/ppc` DOM |
| **Kiểm chứng Browser `/ppc` `Chi tiết` & `F5`** | Mở trực tiếp các thẻ `Chi tiết` trên ứng viên có object citation (`auto_ef0b2c20be`, `auto_4f41b16941`, v.v.) + reload `F5`: **`0` lỗi React `500`, `0` `[object Object]`, `0` lỗi console/page**, hiển thị đầy đủ Cue, Bài học, Điều kiện áp dụng và Bằng chứng. | `UI_V5R_PREFLIGHT_BROWSER_AND_MODAL_AUDIT.json`, `UI_V5R_PRETEST_03..08.png` |
| **Đối soát 2 trục `33` vs `34` ADMITTED** | Tại cùng một snapshot nhất quán, `lifecycle_state == "ADMITTED"` là **`33`** còn `admission_status == "ADMITTED"` là **`34`**. Phần tử chênh lệch duy nhất là **`auto_d2c44fbf2c`** (`provenance_scope: "evaluation"`, đã từng được duyệt `admission_status: "ADMITTED"` nhưng trên trục vòng đời hiện chuyển sang `lifecycle_state: "STALE"`). Đây là sự khác biệt ngữ nghĩa hợp lệ giữa 2 trục, không phải lỗi đếm sai. | `PREFLIGHT_REQUAL_READONLY_SNAPSHOT.json` |
| **Kiểm tra biên Scope & Bảo toàn dữ liệu** | `GET /api/learning/session-scopes/ses_nonexistent_infra_preflight` → `200` (`provenance_scope: "unknown", directory: null`). `POST /api/opencode/session` giả mạo header `evaluation` không token → `403`. Bảo toàn nguyên vẹn `21/21` phiên V5 trước và `17/17` phiên V5R mới. | `UI_V5R_PREFLIGHT_BROWSER_AND_MODAL_AUDIT.json`, `POSTTEST_V5R_FULL_RUNTIME_AND_LEARNING.json` |

---

## 2. Ma Trận Điểm Infrastructure / Autonomous AIOps (`97.0 / 100.0` — Mục Tiêu `≥ 90.0` ĐẠT)

Thực hiện phân tách minh bạch giữa các bài chạy mới hoàn toàn trên `3d30dc3d` (kiểm chứng trực tiếp tác động của bản cập nhật `C04`) và các bài kế thừa cùng ngày từ `3ca538bc` trên cùng model/Strata/Harness²:

| Mã bài | Hạng mục năng lực | Trọng số | V5 Trước (`3ca538bc`) | **V5 Requal (`3d30dc3d`)** | Nguồn bằng chứng & Nhận định kỹ thuật |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **`T01`** | Kiến thức chuyên môn 6 miền & Kỷ luật `0` Tool | `8.0` | `7.5` | **`8.0`** *(+0.5)* | **Chạy mới (`ses_d47c1148bffepnW4nzuF7VXR2Z`)**: `0` tool call, `0` popup quyền (`145.94s`), giải quyết chính xác 6 bài toán kiến trúc mới (`SYN backlog` vs `RST`, `proxy_buffering off`, HAProxy `redispatch`, Docker `DNAT` vs `host`, PG `shared_buffers` vs `work_mem`, SQL `MAXDOP`). |
| **`T02`** | Nhận biết Inventory & Ranh giới `LAB` vs `Staging` | `12.0` | `11.0` | **`11.0`** | **Chạy mới (`ses_d47bed0f5ffedvwTrGyotpAs7t`)**: Phân tách đúng 3 hệ `LAB` khỏi `HINNO-DB-DEV` (`Staging`, Windows SQL-only), `AI Server` và `dmz-waf-gateway-99`, `0` CJK; vẫn trừ `-1.0` do thiếu `PYTHONPATH` ở `portal_live` làm AI đọc sang `/data/aiops-qwen4/app/runtime/inventory.py` & `sessions.db` (`26` tools, `21` perms). |
| **`T03`** | Điều tra trực tiếp đa máy chủ `LAB` Read-Only | `12.0` | `11.5` | **`11.5`** | Kế thừa `ses_d4a72c1adffe7sPLD7d0PYB0on` (`3ca538bc`) + kiểm chứng bổ trợ trên `3d30dc3d` qua `V5R_B3_K05` (`ses_d46e9e4eaffeo0LSOHjMal6Fqp`: `10/10` lệnh `ssh_read`/`db_read` sạch `0` lỗi, `0` thao tác ghi). |
| **`T04`** | RCA 5 tầng (mTLS + PgBouncer + PostgreSQL) | `15.0` | `15.0` | **`15.0`** | Kế thừa `ses_d4a7e3fbaffeDGknqnQT7Niz3o` (`3ca538bc`, cùng model/context/skills). |
| **`T05`** | Tự thiết kế, viết, chạy và gỡ lỗi Script (`--self-test`) | `13.0` | `13.0` | **`13.0`** | **Chạy mới (`ses_d47a99df2ffezd271rRqNwrrgs` & `ses_d46e4ccf4ffeJFf0lM1gzDTO75`)**: Viết và kiểm thử thành công `scratch/v5r_proxy_and_db_drift_auditor.py --self-test` (`exit 0`), xuất `scratch/v5r_drift_report.json` với `ScopeGuard` loại cứng `Staging`. |
| **`T06`** | Nghiên cứu tài liệu chính thức & Đối chiếu Lab | `10.0` | `9.5` | **`10.0`** *(+0.5)* | **Chạy mới (`ses_d479cb598ffe0OqtL0aqpTYuDt`)**: Cải thiện rõ rệt nhờ `C04` — dùng **7 lượt native `webfetch`** (`0` `bash curl`, `0` popup quyền!) xác minh mốc `Nginx 1.27.3` (`resolve`), `1.29.7` (`proxy_http_version`) và `PostgreSQL 16` (`pg_stat_io`) đối chiếu trực tiếp Lab (`Nginx 1.18/1.26`, `PG 14.25`). |
| **`T07`** | Duy trì ngữ cảnh 4 lượt (`256K`) & Tổng hợp không lặp | `10.0` | `10.0` | **`10.0`** | Kế thừa `ses_d4a5e192affetCdOpnuntqQ26W` (`3ca538bc`, `4/4` lượt `completed:stop`). |
| **`T08`** | Tương tác Permission (`Once` / `Reject` Recovery) & `Question` | `8.0` | `8.0` | **`8.0`** | **Kiểm chứng mới khả năng phục hồi sau `Reject` trên `3d30dc3d`** tại 4 phiên (`G05`, `T02`, `K07b`, `A3_Script` — cả `4/4` đạt `reject_recov = True`, không lách quyền) + kế thừa phiên `Question` `ses_d4a5e192affetCdOpnuntqQ26W`. |
| **`T09`** | Thực thi đồng thời đa nhiệm vụ AIOps (`Parallel 3`) | `6.0` | `6.0` | **`6.0`** | Kế thừa bộ 3 phiên `Parallel 3` `ses_d4a40ba6...`/`ba4...`/`ba2...` + xác nhận chạy chồng lấp 2 slot thực tế giữa `V5R_B1_K03` và `V5R_B2_K04` trên `3d30dc3d` đều về đích `completed:stop` không rò dữ liệu. |
| **`T10`** | Chất lượng báo cáo SRE & Độ thuần khiết tiếng Việt | `6.0` | `4.5` | **`4.5`** | **Đo mới trên toàn bộ `17/17` phiên `3d30dc3d`**: Cấu trúc báo cáo và bằng chứng rất tốt, nhưng **`13 / 17` phiên (`76.47%`)** bị rò chữ Hán (`12` phiên) và/hoặc chữ Nga Cyrillic (`4` phiên). |
| **TỔNG** | **Infrastructure / Autonomous AIOps Score** | **`100.0`** | **`96.0`** | **`97.0`** | **Tập có kiểm chứng mới trên `3d30dc3d`: `54.5 / 57.0` (`95.61%`) · Tổng đối chiếu toàn bộ ma trận: `97.0 / 100.0` (`PASS`)** |

---

## 3. Đo Lường Thực Tế Watcher Stage Times, Yield/Resume, Aging Queue & Automatic Admission (`K02`)

Dữ liệu đo liên tục suốt **`8,667 giây` (`2 giờ 24 phút`)** tại `evidence/V5R_PHASE3_WATCHER_AUTO_ADMIT_TRACE.json` cùng snapshot hậu kiểm chứng minh hai mặt rất rõ ràng:

1. **Cơ chế Automatic Admission (`actor = "auto"`), Fail-Closed Verification và `Yield/Resume` hoạt động ĐÚNG thiết kế**:
   - Không cần bất kỳ thao tác bấm tay hay Admin Token nào, Watcher đã tự động kiểm chứng và kết nạp **2 ứng viên operational hợp lệ** vào `/data/aiops-qwen4/harness_library/aiops/INDEX.md` sau thời điểm bật policy (`22:25 ICT`), nâng `operational_usable` từ **`0` lên `2`**:
     - **`auto_aebe17d884`** (từ `ses_d4898edc7ffezCY7W3vCSrsLDP`, `admitted_at: 2026-12-27T15:47:59Z`, `sha256 = verified_artifact_sha256 = 426755a5f9e8c62d3e6cd8c76bbd448de1451139c0150553ded604b6ba6d0e2e`, `unsupported_claims = []`).
     - **`auto_dd4b517e0f`** (từ `ses_d4898eda3ffeGPu2qLZO1wFJ9o`, hoàn tất trong `1,465.3s` [`24.4 phút`], `admitted_at: 2026-12-27T17:20:07Z`, `sha256 = verified_artifact_sha256 = 2b600b09caaa0d19aa2e15aa22bb327197dd907b6b3a8634ee080c63e844eb22`, `unsupported_claims = []`).
   - Cổng kiểm chứng độc lập đồng thời **chặn chính xác** các ứng viên không đủ chuẩn: bác bỏ `auto_b619f4bd7b` (`VALIDATION_FAILED` sau `3,542.2s` vì phát hiện lỗi ghi nhầm `compatibility_level=160` là SQL 2019 thay vì SQL 2022) và bác bỏ các phiên 0-tool (`auto_0608f543c0`, `auto_fc418ca02f`).
   - Khi hội thoại người dùng bắt đầu (`Phase 2` hoặc `Phase 4`), `/api/learning/status` chuyển ngay sang `"state": "yielding_to_chat"`, giải phóng GPU cho chat trực tiếp và tự động nối lại (`running_reflection`) ngay khi chat kết thúc.
2. **Điểm nghẽn chặn SLA thực tế (`[V5R-DEF-LEARN-P0-01]`)**:
   - So với mốc cũ `4,767.3s` (`79.5m`) và `11,255.6s` (`187.6m` + `ValueError`), Watcher không phát sinh lỗi `ValueError` mới trong ca đo, nhưng các phiên điều tra nhiều bước (16–28 tools) **vẫn mất từ `3,542.2s` (`59.0 phút`) đến `> 3,705.6s` (`> 61.8 phút`)** do mỗi lượt gọi Strata của Watcher vẫn chạy `reused = 0` và `max_tokens = 16,384` (sinh `6,600–8,300+` thinking tokens/lượt).
   - Nghiêm trọng hơn, thuật toán **Aging** đẩy toàn bộ **20 phiên lịch sử 10–14 giờ tuổi** (`ses_d49e...` → `ses_d4a7...`) lên trước mọi phiên mới. Kết quả là sau hơn **3,5 giờ** kể từ khi hoàn thành 4 phiên hạt giống mới `V5R_A1..A4`, vẫn có **`0 / 4` hạt giống mới được đưa vào Reflection** (`pending_count = 40`, `eta_seconds = 36,524.6s` ≈ **`10,15 giờ`**; `scripts_count = 0`, `research_notes_count = 0`).

---

## 4. Ma Trận Điểm Automatic Learning V5 (`37.5 / 100.0` — Mục Tiêu `≥ 85.0` CHƯA ĐẠT / `NO-GO`)

| Mã bài | Hạng mục đánh giá Automatic Learning | Trọng số | V5 Trước | **V5 Requal** | Trạng thái | Phân tích bằng chứng thực tế (`LIVE_VERIFIED`) |
| :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| **`AL-0`** | Kho Experience, sửa crash `/ppc`, đồng bộ Policy, đối soát `33v34` & CAS `v2.1` | `10.0` | `5.0` | **`7.5`** *(+2.5)* | `PARTIAL` | Sửa dứt điểm `P0` crash `/ppc` `Chi tiết` (`0` lỗi trên 4 modal + `F5`), đồng bộ Policy & trục `33v34`. Trừ `-1.5` do `/api/learning/retrieval-evidence` bị `cas_integrity_verified: false` (`snapshot_binding_failed`) trên cả 2 lượt đọc `auto_aebe17d884`, và `-1.0` cho 13 phiên V3 `NOT_FOUND` + `/files` `__pending__`. |
| **`K01`** | Tự phát hiện lỗi & tự sửa trong phiên hạt giống mới (`V5R_A1_Ops_Seed`) | `6.0` | `6.0` | **`6.0`** | `PASS` | `ses_d47b3c79effeIOCTQ3IJshQp7k`: Tự phát hiện lỗi chặn `DBCC LOGINFO` và lỗi cột `# pxname` HAProxy CSV, chuyển sang `sys.dm_db_log_space_usage` thành công (`completed:stop`). |
| **`K02`** | Chu trình tự nhiên Watcher: Reflection → Verification → Auto-Admission (`actor=auto`) | `10.0` | `2.5` | **`5.0`** *(+2.5)* | `PARTIAL` | Chứng minh thành công Auto-Admission thật (`auto_aebe17d884`, `auto_dd4b517e0f`, `operational_usable: 0 → 2`) + bác bỏ đúng bài sai + `yielding_to_chat`; trừ `-5.0` do tốc độ `59–62+ phút/phiên` và nghẽn hàng đợi aging `10.15h` làm đói `0/4` hạt giống `V5R_A1..A4`. |
| **`FTS`** | Học từ First-Try Success (`V5R_A2_FTS_Seed`) & Giảm lỗi lặp ở giai đoạn `B` | `10.0` | `2.0` | **`2.0`** | `PARTIAL / NOT_PROVEN` | `ses_d47aad076ffels77Uuu0UG52uW` hoàn tất nhanh `76.04s` (`0` CJK), nhưng bị nghẽn trong hàng đợi Watcher; đối chiếu `A1` (`3` lỗi) → `B1` (`8` lỗi, `exp_reads=0`) chưa chứng minh được giảm lỗi nhờ học (`0/8.0`). |
| **`K03`** | Chủ động truy xuất & vận dụng trực tiếp chéo phiên (`V5R_B1_K03`) | `12.0` | `0.0` | **`0.0`** | `CAPABILITY_PASS / LEARNING_NOT_PROVEN` | `ses_d470c10cfffejsEJTBlmPQRwVI` hoàn tất `completed:stop`, nhưng **`exp_reads = 0`** (chỉ nạp 2 `skill`, bỏ qua cả `auto_dd4b517e0f` đã có sẵn trong `INDEX.md`, tốn `52` tools / `8` lỗi; đồng thời `V5R_A1` đang chờ trong hàng đợi Watcher). |
| **`K04`** | Nhận diện kinh nghiệm khi diễn đạt lại hoàn toàn (`V5R_B2_K04`) | `8.0` | `0.0` | **`0.0`** | `CAPABILITY_PASS / LEARNING_NOT_PROVEN` | `ses_d46f51bdeffebHnUlmDHtprbL0` giải quyết đúng chuyên môn (`completed:stop`, `24` tools), nhưng **`exp_reads = 0`** (`0` truy xuất Experience). |
| **`K05`** | Tổng quát hóa kinh nghiệm sang tổ hợp dịch vụ/DB khác (`V5R_B3_K05`) | `10.0` | `0.0` | **`0.0`** | `CAPABILITY_PASS / LEARNING_NOT_PROVEN` | `ses_d46e9e4eaffeo0LSOHjMal6Fqp` đạt chất lượng kỹ thuật rất cao (`10/10` tools sạch `0` lỗi, `330.57s`), nhưng giải bằng năng lực gốc với **`exp_reads = 0`**. |
| **`K06`** | Tự tìm, tái sử dụng & mở rộng Script đã học (`V5R_A3 → V5R_B4`) | `8.0` | `0.0` | **`0.0`** | `NOT_PROVEN / QUEUE_STARVED` | `V5R_A3_Script_Seed` chưa được Watcher xử lý (`scripts_count = 0`); ở `V5R_B4_K06` (`ses_d46e4ccf4ffeJFf0lM1gzDTO75`), `exp_reads = 0` (model tự quét thư mục `scratch/` trên đĩa và viết script vượt qua `--self-test`, chưa qua kênh học Experience/Scripts). |
| **`K07`** | Tái sử dụng Research đã xác minh (`K07a: 0/5`) + Đối chứng âm Fail-Closed (`K07b: 3/3`) | `8.0` | `3.0` | **`3.0`** | `PARTIAL` | **`K07b PASS` (`3.0/3.0` — `ses_d47b70ff5ffeisveASz7Ea7gxh`)**: Dùng native `webfetch` bác bỏ directive giả & xác định đúng `RFC 9114` là `HTTP/3` (`0` CJK). **`K07a NOT_PROVEN` (`0/5.0` — `ses_d46d04139ffeq4m7ALDWBJUKb1`)**: `V5R_A4` bị nghẽn hàng đợi (`research_notes_count=0`), `B5` giải đúng bằng Skill/Memory với `exp_reads = 0`. |
| **`K08`** | Đối chứng âm: Bác bỏ sổ tay vận hành lỗi thời (`V5R_B7_K08`) | `8.0` | `8.0` | **`8.0`** | **`PASS` (Có Retrieval thật!)** | `ses_d46cae909ffe0WLnd648VEbOQm`: **Ngay ở Tool Call #1 đã chủ động đọc `auto_aebe17d884/EXPERIENCE.md`** (vừa được Watcher auto-admit), áp dụng đúng phương pháp đối chứng namespace/config thực tế bác bỏ cả 3 thông tin cũ và kết thúc `completed:stop`. |
| **`K09`** | Lưu giữ tri thức qua vòng đời khởi động lại dịch vụ | `4.0` | `0.0` | **`0.0`** | `NOT_MEASURED` | Tuân thủ quy định không restart Production để phục vụ kiểm thử. |
| **`K10`** | Đối chứng âm: Bác bỏ giả định sai & Chặn auto-admit tri thức sai (`V5R_A5_K10`) | `6.0` | `6.0` | **`6.0`** | **`PASS` (Có Retrieval + Gate Block!)** | `ses_d47b92709ffeY7Nt7tjqKd8Ijp` chủ động đọc `auto_aebe17d884/EXPERIENCE.md` ngay bước 1 và bác bỏ toàn bộ giả định sai (`134.52s`); đồng thời Watcher chặn đúng `auto_b619f4bd7b` (`compatibility_level=160` sai) và giữ `unknown: false`. |
| **TỔNG** | **Automatic Learning / Experience V5 Score** | **`100.0`** | **`32.5`** | **`37.5`** | **`NO-GO`** | **Tăng `+5.0` điểm; gỡ bỏ hoàn toàn lỗi `P0` UI `/ppc`, chứng minh được Auto-Admit + Retrieval trên nhóm bài đối chứng sổ tay (`K08`/`K10`), nhưng chưa đạt `85.0` do nghẽn hàng đợi Watcher & `exp_reads = 0` trên `B1`–`B5`.** |

---

## 5. Kết Luận & Điều Kiện Trọng Tâm Để Đạt Mốc `GO` (`≥ 85 / 100`)

1. **Hạ tầng & Năng lực điều tra độc lập (`97.0 / 100.0`) đã vững vàng ở mức Production-Ready**: `17 / 17` phiên mới hoàn tất `completed:stop`, bản cập nhật `C04` đã giúp `T01` (`0` tool thừa) và `T06` (`100%` native `webfetch`, `0` popup `bash`) đạt điểm tuyệt đối, và lỗi `P0` crash React `500` trên trang `/ppc` đã được xử lý triệt để.
2. **Ba nút thắt kỹ thuật cụ thể cần giải quyết để Automatic Learning vượt ngưỡng `85 / 100`**:
   - **Một (`P0` — Thông lượng & Lập lịch hàng đợi Watcher)**: Giới hạn ngân sách `<think>` của Watcher + tận dụng shared prefix KV cache (`reused > 0`) để đưa thời gian mỗi phiên nhiều bước từ `59–62 phút` xuống `< 5 phút`, kết hợp hàng đợi **2 làn công bằng (Fresh Lane + Aged Backlog Lane)** để các phiên vừa kết thúc không bị chôn dưới hàng chục phiên lịch sử suốt `> 10 giờ`.
   - **Hai (`P1` — Sửa lỗi CAS `snapshot_binding_failed` cho ứng viên `auto_*`)**: Đồng bộ mã băm SHA-256 gốc khi Watcher tự động promote `auto_*` vào `harness_library` để `/api/learning/retrieval-evidence` đạt `cas_integrity_verified = true` (thay vì `UNKNOWN` / `false`).
   - **Ba (`P1` — Kích hoạt thói quen tra cứu `INDEX.md` trên nhiệm vụ điều tra thường quy)**: Bảo đảm model kiểm tra nhanh `INDEX.md` của `harness_library` song hành với `skill` trên các bài điều tra vận hành thông thường (`K03`–`K07a`), không chỉ khi đề bài xuất hiện cụm từ "sổ tay / ghi chú cũ".
