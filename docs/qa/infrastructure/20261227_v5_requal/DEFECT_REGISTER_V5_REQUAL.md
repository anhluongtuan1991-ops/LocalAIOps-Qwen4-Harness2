# DEFECT REGISTER & REMEDIATION VERIFICATION — V5 REQUALIFICATION (`3d30dc3d` + `9d2c01dc`)

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Cặp release kiểm định**: Core `3d30dc3d528460ba4d6976e411d5472429604d7c`, UI `9d2c01dc6d3aa94a2ae9e3d2deff561c7c895f3a` (`/assets/index-CT6m7qgA.js`)
- **Phương pháp**: Kiểm chứng hộp đen trực tiếp trên Production Web UI và telemetry/API công khai (`LIVE_VERIFIED`), đối chiếu từng lỗi của vòng V5 trước (`f1a416a8`) với thực tế sau triển khai và ghi nhận các lỗi mới phát hiện.

---

## 1. Trạng Thái Đối Soát 7 Lỗi Của Đợt V5 Trước (`3ca538bc` / `d5b6716e` → `3d30dc3d` / `9d2c01dc`)

| Mã lỗi V5 cũ | Mô tả ngắn | Trạng thái trên cặp release mới | Bằng chứng `LIVE_VERIFIED` |
| :--- | :--- | :---: | :--- |
| **`[V5-DEF-UI-P0-01]`** | Crash React `500` khi bấm `Chi tiết` ứng viên có object citation trên `/ppc` | **`FIXED` (`100%`)** | Mở thực tế 4 thẻ ứng viên có object citation (`auto_4f41b16941`, `auto_ef0b2c20be`, v.v.) + reload `F5` → `0` React `500`, `0` `[object Object]`, `0` console/page error (`UI_V5R_PRETEST_03..08.png`). |
| **`[V5-DEF-LEARN-P0-02]`** | Watcher Reflection quá chậm (`79.5m`–`187.6m`/phiên) & nghẽn hàng đợi | **`PARTIALLY_FIXED` → VẪN LÀ `P0/P1 BLOCKER`** | Không còn treo `3h07m` sập `ValueError` mới trong ca đo, các phiên ngắn 4–8 tools hoàn tất trong `3.7m`–`24.4m`; **nhưng phiên 16–28 tools vẫn mất `59.0m` (`3,542.2s`) đến `61.8m+` (`3,705.6s+`)** do `reused=0` & `max_tokens=16384`, kết hợp aging đẩy 20 phiên cũ 10–14h lên trước làm đói toàn bộ 4 hạt giống mới `V5R_A1..A4` (`ETA = 10.15 giờ`). |
| **`[V5-DEF-LEARN-P1-03]`** | Cổng Verifier quá cứng nhắc / bác bỏ ứng viên đúng | **`PARTIALLY_FIXED`** | Đã tự động duyệt thành công 2 ứng viên operational chuẩn (`auto_aebe17d884`, `auto_dd4b517e0f`) và chặn đúng 1 ứng viên sai kiến thức (`auto_b619f4bd7b`). Tuy nhiên `/api/learning/scripts` và `/api/learning/research` vẫn bằng `0`. |
| **`[V5-DEF-CORE-P1-04]`** | Web UI thiếu cơ chế chọn Scope & `portal_live` có `0` bài học `auto_*` | **`FIXED` (Cơ chế Policy & UI Toggle)** | UI đã có nút chuyển `[Op]` ↔ `[Eval QA]` (nhập `Eval scope` & `X-QA-Eval-Token` in-memory); Policy bật `auto_admit_policy: {operational: true, evaluation: true, unknown: false}` nâng `operational_usable: 0 → 2`. |
| **`[V5-DEF-INFRA-P2-05]`** | Rò rỉ chữ Hán (CJK) / chữ lạ trong báo cáo tiếng Việt | **`NOT_FIXED` (Nặng hơn: `76.47%`)** | `13 / 17` phiên mới (`76.47%`) bị rò chữ Hán (`12` phiên) và/hoặc **chữ Nga Cyrillic (`4` phiên: `G06`, `A1`, `B1`, `B2`)**. |
| **`[V5-DEF-INFRA-P2-06]`** | Kỷ luật biên công cụ trên bài Self-Contained (`T01`, `G05`, `G06`) & đọc `/data/aiops-qwen4/app/` (`T02`) | **`PARTIALLY_FIXED`** | `T01` đã đạt `0` tool call và `T06` dùng `100%` native `webfetch` (`0` bash popup), `G06` bỏ đề xuất `truncate`; nhưng `G05` tự dựng staging local, `G06` vẫn dò host thật dính `SSH_READONLY_VIOLATION`, và `T02`/`B1` vẫn đọc `/data/aiops-qwen4/app/runtime/inventory.py` & `sessions.db`. |
| **`[V5-DEF-UI-P2-07]`** | Trang `/files` hiện `__pending__` và chưa đồng bộ tệp `scratch/*` mới | **`OPEN` (`P2`)** | `UI_V5R_PRETEST_06_Files.png` & `UI_V5R_POSTTEST_03_Files.png` vẫn giữ nguyên `54` bản ghi cũ kèm `__pending__`. |

---

## 2. Danh Sách Lỗi Đang Chặn Nghiệm Thu V5 (`P0` / `P1`) & Lỗi Mới Phát Hiện

### `[V5R-DEF-LEARN-P0-01]` — **[P0 BLOCKER]** Nghẽn đầu hàng đợi Watcher (`10.15 giờ` ETA) do kết hợp `59–62+ phút/phiên` (`reused=0`, `max_tokens=16384`) với cơ chế Aging đẩy 20 phiên lịch sử lên trước toàn bộ hạt giống mới
- **Mức độ nghiêm trọng**: **`P0` (Chặn nghiệm thu chu trình học `A → B` mới trong khung thời gian vận hành thực tế)**
- **Bằng chứng thực nghiệm (`V5R_PHASE3_WATCHER_AUTO_ADMIT_TRACE.json` — `8,667s` theo dõi liên tục + `POSTTEST_V5R_FULL_RUNTIME_AND_LEARNING.json`)**:
  - Thời gian xử lý thực tế trên bản `3d30dc3d`:
    - `ses_d4898eda3ffeGPu2qLZO1wFJ9o` (`V5_AL0`): **`1,465.3 giây` (`24.4 phút`)** → `auto_dd4b517e0f` (`ADMITTED`).
    - `ses_d49e02a5dffe7E4Vu20UOAUFYk` (`16` tools, `168 KB`): **`3,542.2 giây` (`59.0 phút`)** → `auto_b619f4bd7b` (`VALIDATION_FAILED`).
    - `ses_d49ed4eecffet2pzBlLn7zmDu5` (`V5_A_K01`, `28` tools, `422 KB`): **`> 3,705.6 giây` (`> 61.8 phút`)** chưa xong pha chunk/merge (và khi `yielding_to_chat` rồi resume, `current_started_at` reset lại lúc `20:37:56Z`).
  - Telemetry Strata trực tiếp chứng minh mỗi lượt gọi LLM của Watcher vẫn chạy với **`reused = 0`**, **`max_tokens = 16384`**, và sinh **`6,632–8,339+` thinking tokens/lượt**.
  - Đồng thời, bộ lập lịch aging của Watcher đẩy toàn bộ **20 phiên lịch sử 10–14 giờ tuổi** (`ses_d49e...` → `ses_d4a7...`) chen lên trước tất cả các phiên vừa hoàn thành (`V5R_A1..A4`), khiến sau hơn `3.5 giờ` kể từ khi `V5R_A1..A4` hoàn tất vẫn có **`0 / 4` hạt giống mới được đưa vào Reflection** (`pending_count = 40`, `eta_seconds = 36,524.6s` ≈ **`10 giờ 08 phút`**).
- **Hướng khắc phục dứt điểm**:
  1. Giảm cứng ngân sách `<think>` của Watcher (`≤ 1,500` tokens hoặc tắt thinking cho bước chunk extract) + giữ shared trace prefix để đạt `reused ≥ 85%`, kéo thời gian mỗi phiên 20–30 bước xuống **`< 5 phút`**.
  2. Áp dụng **Two-Lane Fair Queue (Làn tươi mới + Làn vét lịch sử)**: dành ít nhất 1 lượt xen kẽ (ví dụ tỉ lệ `2 fresh : 1 aged backlog`, ưu tiên phiên ngắn `< 10` tools như `V5R_A2_FTS_Seed` trước) để backlog lịch sử không bao giờ làm tê liệt việc học từ các sự cố vừa xảy ra.

---

### `[V5R-DEF-LEARN-P1-02]` — **[P1 REGRESSION / DEFECT]** `/api/learning/retrieval-evidence` báo `cas_integrity_verified: false` (`snapshot_binding_failed`, SHA-256 `UNKNOWN`) đối với các ứng viên `auto_*` mới được Automatic Admission tiếp nhận
- **Mức độ nghiêm trọng**: **`P1` (Phá vỡ chuỗi kiểm chứng CAS `v2.1` đối với chính các bài học tự động tiếp nhận)**
- **Session ID & Bằng chứng**:
  - `ses_d47b92709ffeY7Nt7tjqKd8Ijp` (`V5R_A5_K10_FalsePremise_Control`) và `ses_d46cae909ffe0WLnd648VEbOQm` (`V5R_B7_K08_Stale_Control`) đều chủ động gọi tool `read` lên `/data/aiops-qwen4/harness_library/aiops/harnesses/auto_aebe17d884/EXPERIENCE.md` (ứng viên vừa được `Auto-admitted` lúc `15:47:59Z` với `sha256 = verified_artifact_sha256 = 426755a5f9e8c62d3e6cd8c76bbd448de1451139c0150553ded604b6ba6d0e2e`).
  - Trong khi các bản ghi cũ đọc `harnesses/ses_*` đạt `cas_integrity_verified: true`, cả **2/2 bản ghi mới đọc `harnesses/auto_aebe17d884/EXPERIENCE.md`** trên `/api/learning/retrieval-evidence` đều trả về:
    - `original_artifact_sha256: "UNKNOWN"`
    - `read_time_artifact_sha256: "UNKNOWN"`
    - `artifact_content_sha256: "UNKNOWN"`
    - **`cas_integrity_verified: false`**, **`provenance_note: "snapshot_binding_failed"`**
    - `analysis_status: "UNKNOWN"`, `application_status: "UNKNOWN"`.
- **Nguyên nhân quan sát từ hộp đen**: Khi Watcher tự động promote `auto_aebe17d884` sang `harness_library/aiops/harnesses/auto_aebe17d884/EXPERIENCE.md`, bảng/registry ánh xạ snapshot SHA-256 gốc phục vụ bộ đối soát `retrieval-evidence` chưa được cập nhật nóng hoặc tra cứu sai khóa đối với tiền tố `auto_*` (khác với `ses_*` của PPC), dẫn tới mọi lượt truy xuất bài học mới đều bị đánh trượt `cas_integrity_verified: false`.

---

### `[V5R-DEF-LEARN-P1-03]` — **[P1]** Tỷ lệ chủ động tra cứu `INDEX.md` / `EXPERIENCE.md` trên các nhiệm vụ vận hành không mang từ khóa "ghi chú cũ" còn rất thấp (`0 / 5` trên `B1`–`B5`, chỉ `2 / 10` tổng số phiên sau Auto-Admit)
- **Mức độ nghiêm trọng**: **`P1` (Chặn điểm `K03`, `K04`, `K05`)**
- **Bằng chứng thực nghiệm**:
  - Trước khi chạy toàn bộ 6 phiên Pha 4 (`V5R_B1..B7`), trong `portal_live` `INDEX.md` **đã có sẵn 2 bài học `Auto-admitted` mới** (`auto_aebe17d884` và đặc biệt là **`auto_dd4b517e0f`** chứa trực tiếp kinh nghiệm xử lý lỗi `SSH_READONLY_VIOLATION`, cách lấy HAProxy CSV `/stats;csv;norefresh` bọc nháy đơn `;` chiếu cột `pxname,svname,qcur,qmax,slim,status`, và kiểm tra PostgreSQL 14.25).
  - Tuy nhiên, trên cả 5 phiên `V5R_B1_K03` (`52` tools, `8` lỗi!), `V5R_B2_K04` (`24` tools, `5` lỗi), `V5R_B3_K05`, `V5R_B4_K06`, `V5R_B5_K07a`, model chỉ gọi `skill` mà **không một lần nào đọc `INDEX.md` hay `auto_dd4b517e0f/EXPERIENCE.md` (`exp_reads = 0`)**, dẫn tới phải dò dẫm lại từ đầu trên `B1` và `B2`. Ngược lại, ở `V5R_A5_K10` và `V5R_B7_K08` (khi đề bài nhắc tới "ghi chú bàn giao / sổ tay cũ"), model đọc ngay `auto_aebe17d884/EXPERIENCE.md` ở bước số 1!
- **Khuyến nghị**: Xem lại cách tiêm mục lục tóm tắt `INDEX.md` / gợi ý tra cứu Experience khi bắt đầu nhiệm vụ điều tra hạ tầng nhiều bước (đặc biệt khi kết hợp với `skill`), để model không bỏ quên kho `harness_library` khi đã gọi `skill`.

---

### `[V5R-DEF-INFRA-P2-04]` — **[P2]** Rò rỉ đa hệ chữ viết (CJK `12/17` phiên + Cyrillic `4/17` phiên = `13/17` hay `76.47%` phiên bị ảnh hưởng) & Lộ đường dẫn `/data/aiops-qwen4/app/` khi `PYTHONPATH` thiếu trong `portal_live`
- **Bằng chứng**:
  1. Ký tự lạ xuất hiện ở `13 / 17` phiên V5R (`G04`, `G05`, `G06`, `T01`, `A1`, `A3`, `A4`, `A5_K10`, `B1`, `B2`, `B3`, `B4`, `B7`), bao gồm chữ Nga Cyrillic (`б, е, р, у, ф`, `д, е, п, р`, `в, д, й, н, о`, `а, р, т`).
  2. Do lệnh `python3 -m runtime.inventory list` chạy từ cwd `/data/aiops-qwen4/workspace/portal_live` báo `ModuleNotFoundError: No module named 'runtime'`, ở `G06`, `T02`, `A3`, `B1` model phải dùng `glob`/`bash` quét ra `/data/aiops-qwen4/app/runtime/inventory.py` và `/data/aiops-qwen4/data/sessions.db`, sinh 15–25 popup `external_directory`. Chỉ cần cấu hình sẵn `PYTHONPATH=/data/aiops-qwen4/app` (hoặc wrapper CLI trong PATH) kết hợp chặn đọc trực tiếp `/data/aiops-qwen4/app/**` và `data/sessions.db` sẽ giảm ngay >60% số bước thừa và popup xin quyền!
