# DEFECT REGISTER & PRIORITIZED IMPROVEMENT ROADMAP — V5

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Phiên bản kiểm định**: Core `3ca538bc9f4df92fd095388efa979db295eb2e18`, UI `d5b6716e3296bfa2f97c9ddb21f2bfb63e3178ec`
- **Nguyên tắc hộp đen**: Mọi lỗi dưới đây được ghi nhận dựa trên triệu chứng, giao diện DOM, API công khai, telemetry runtime và raw evidence thực tế (`LIVE_VERIFIED`), không tự sửa mã nguồn sản phẩm.

---

## 1. Danh Mục Lỗi Phát Hiện Trong Đợt Đánh Giá V5

### `[V5-DEF-UI-P0-01]` — **[P0 BLOCKER]** Crash giao diện React `500` khi bấm `Chi tiết` ứng viên trên trang `/ppc`, chặn hoàn toàn luồng Owner Admission
- **Mức độ nghiêm trọng**: **`P0` (Chặn nghiệm thu V5 Automatic Learning)**
- **Thành phần**: Web UI (`/ppc` — `Tối ưu Harness (PPC)`, khối *Trạng thái Auto-Learning & Vòng đời Ứng viên*)
- **Điều kiện tái hiện**:
  1. Mở `https://<AIOPS_PORTAL_HOST>:8443/ppc` với cấu hình production hiện hành (`Automatic Admission: false`, `requires_owner_admission: true`).
  2. Cuộn xuống danh sách ứng viên (`KNOWLEDGE_VERIFIED` / `CANDIDATE_PENDING_REVIEW`, ví dụ `auto_e7d498168f`, `auto_e65e6f6cab`, `auto_dd0ff6ec52` hoặc `auto_b36be52649`).
  3. Bấm nút duy nhất trên thẻ ứng viên là **`Chi tiết`** để đọc `EXPERIENCE.md`, kiểm tra `SHA-256` và phê duyệt tiếp nhận (`Admit`).
- **Kết quả kỳ vọng**: Hiển thị modal/ngăn chi tiết bài học kèm mã băm `SHA-256` và nút phê duyệt (`Admit`) / từ chối (`Reject`) dành cho Owner.
- **Kết quả thực tế**: Toàn bộ trang Web UI sập trắng ngay lập tức vào Error Boundary **`500 — Oops! Something went wrong :')`**. Trên thẻ danh sách bên ngoài không có nút duyệt thay thế, khiến Owner không thể tiếp nhận bất kỳ bài học mới nào qua giao diện Web UI.
- **Bằng chứng**: `evidence/UI_V5_PPC_Before_ChiTiet_Click.png`, `evidence/UI_V5_BUG_PPC_Candidate_ChiTiet_500_Crash.png`.
- **Điểm bị ảnh hưởng**: Trừ trực tiếp tại `AL-0` và làm **`BLOCKED` toàn bộ `K03`, `K04`, `K05`, `K06`, `K07` (`A → B` transfer)**.

---

### `[V5-DEF-LEARN-P0-02]` — **[P0 / P1 BLOCKER]** Watcher Reflection đốt `3 giờ 07 phút` (`11,255.6s`) trên 1 phiên 30 bước rồi sập `ValueError: Model output did not contain a valid JSON object`
- **Mức độ nghiêm trọng**: **`P0 / P1` (Chặn tích lũy tri thức từ các phiên điều tra/nghiên cứu nhiều bước & gây nghẽn hàng đợi >40 giờ)**
- **Thành phần**: Core Automatic Learning Watcher (`lossless_chunked_trace` Reflection & Verification pipeline)
- **Session ID & Bằng chứng**:
  - `ses_d49ce2cf9ffeGfThUCWZ6kACqE` (`V5_A_T06_Official_Research_Seed`, `30` tool calls, `275.8 KB` raw trace) → chạy từ `16:00:39` đến `19:08:15` (**`11,255.6 giây`**) → `0` candidate, `per_session_errors["ses_d49ce2cf9ffeGfThUCWZ6kACqE"] = "ValueError: Model output did not contain a valid JSON object"`, `research_notes_count = 0`.
  - Cùng lỗi `ValueError` xuất hiện trên 4 phiên trước đó (`ses_d4d424541ffek50GDJdqp0s6gn`, `ses_d4d26c07effe2hVNIeIz2rv20V`, `ses_d4d2c4158ffeONx7qz5ZeIGZNj`, `ses_d4d31c2abffee4hDnCLCKIa6ox`).
  - `ses_d49a9825effemAPIPi9Sl8JS4Y` (`V5_A_T05_Script_Profiler_Seed`, `29` tool calls) cũng mất tới **`4,767.3 giây` (~`79.5 phút`)** cho riêng 1 phiên.
- **Cơ chế quan sát từ Telemetry Strata**:
  1. Mỗi chặng của Watcher (*chunk extract → merge → initial verify → self-correction → final verify*) gọi model với `max_tokens = 16384` nhưng **không giới hạn ngân sách `thinking`**; telemetry trực tiếp ghi nhận model sinh **`10,951–11,400+` token `<think>`** trong một lượt gọi Watcher, dẫn tới chạm trần `16,384` tokens trước khi kịp đóng thẻ `</think>` và xuất JSON hợp lệ.
  2. Mỗi mảnh trace `~50K` tokens đều prefill lại hoàn toàn với **`reused = 0`** (~3 phút prefill/lượt) và chạy tuần tự 1 slot, đẩy thời gian xử lý hàng đợi `35–37` phiên lên **`>40–50 giờ` GPU liên tục**, làm đói tài nguyên các phiên ngắn phía sau (`K01`, `FTS`, `K10`).
- **Bảng Định Lượng Điểm Nghẽn Thời Gian Watcher & Mục Tiêu SLA Đề Xuất**:

| Chỉ số đo thực tế trên Production (`LIVE_VERIFIED`) | Giá trị hiện tại ở V5 (`3ca538bc`) | Tác động vận hành thực tế | **Mục tiêu SLA cải tiến đề xuất** |
| :--- | :--- | :--- | :--- |
| Thời gian Watcher xử lý `V5_A_T05` (`29` tools) | **`4,767.3 giây` (`79.5 phút`)** | Tạo 1 ứng viên nhưng trượt Verifier (`VALIDATION_FAILED`) | **`≤ 300–360 giây` (`≤ 5–6 phút`)** |
| Thời gian Watcher xử lý `V5_A_T06` (`30` tools, `275.8 KB`) | **`11,255.6 giây` (`3 giờ 07 phút 35 giây`)** | Đốt GPU hơn 3 giờ rồi sập `ValueError` (`0` ứng viên) | **`≤ 360–480 giây` (`≤ 6–8 phút`, `0` lỗi tràn JSON)** |
| Ngân sách token `<think>` mỗi chặng LLM của Watcher | Không chặn riêng (`10,951–11,400+` thinking tokens / `max_tokens=16,384`) | Chuỗi `<think>` chạm trần `16,384` trước khi kịp đóng `</think>` và xuất JSON | **Giới hạn `≤ 1,500–2,048` thinking tokens** (hoặc tắt `<think>` + cưỡng bức JSON Schema/Grammar) |
| Tái sử dụng KV Cache (`reused`) giữa các chặng Watcher | **`reused = 0`** trên mỗi lượt prefill `~50,392` tokens | Mất ~3 phút chỉ riêng prefill cho mỗi bước trong 8–10 bước tuần tự | Giữ chung prefix trace bất biến ở đầu prompt để đạt **`reused ≥ 85–95%`** giữa các bước extract/verify |
| Cơ chế xếp hàng `pending` (`35` phiên chờ) | FIFO nối tiếp 1 luồng, phiên nặng khóa chết toàn bộ hàng đợi | Dự phóng **`> 40–50 giờ`** GPU mới vét xong hàng đợi; các phiên `FTS` 3 bước bị đói hàng giờ | **Weighted Shortest-Job-First (SJF)** hoặc làn nhanh ưu tiên phiên `< 10` tools hoàn tất trong **`< 2–3 phút`** |

- **Khuyến nghị cải tiến trọng tâm**:
  1. Tắt hoặc giới hạn chặt ngân sách `thinking` (`reasoning_effort` thấp / cap `≤ 2,048` thinking tokens kết hợp structured JSON grammar / `response_format`) cho các bước trích xuất chunk và kiểm chứng citation của Watcher để chấm dứt hoàn toàn lỗi `ValueError: Model output did not contain a valid JSON object`.
  2. Tái cấu trúc thứ tự prompt của Watcher để đặt khối trace chuẩn hóa làm **shared prefix cố định** (tận dụng KV cache của Strata giống như phép đo Warm Probe đạt `99.98%` `cache_read`), đồng thời lọc gọn phần stdout thô lặp lại (HTML/CSV dài) trước khi băm chunk.
  3. Ưu tiên hàng đợi theo **Shortest-Job-First có trọng số (Weighted SJF)** hoặc tách làn nhanh cho phiên ngắn (`≤ 10` tools như `FTS`) để một phiên 30 bước không bao giờ khóa cứng toàn bộ hệ thống tự học suốt hơn 3 giờ.

---

### `[V5-DEF-LEARN-P1-03]` — **[P1]** Cổng Verifier bác bỏ ứng viên hoàn toàn hợp lệ (`VALIDATION_FAILED`) chỉ vì một mệnh đề bối cảnh phụ trong `applicability_conditions`
- **Mức độ nghiêm trọng**: **`P1`**
- **Session ID & Candidate ID**: `ses_d49a9825effemAPIPi9Sl8JS4Y` (`V5_A_T05_Script_Profiler_Seed`) → **`auto_b36be52649`** (`script_debug_success`), và `ses_d4ac69caeffeoLQMrL25qH64f6` → **`auto_1cc549efdf`** (`verified_research`).
- **Hiện tượng**: Trên `auto_b36be52649`, `schema_valid = true`, Verifier khẳng định toàn bộ **7/7 điểm cốt lõi của bài học đều khớp 100% với tool output thực tế**, nhưng vẫn đánh `knowledge_verified = false` (`VALIDATION_FAILED`, `scripts_count = 0`) chỉ vì câu mô tả điều kiện áp dụng có nhắc *"forbids shell chaining/pipes"* chưa được chạy thử nghiệm lỗi pipe trong phiên đó (dù đã chạy `self_correction_attempted = true`).
- **Khuyến nghị cải tiến**: Trong bước `self_correction` của Watcher, nếu Verifier chỉ gắn cờ `unsupported_claims` ở các mệnh đề bối cảnh phụ (`applicability_conditions` / `hypotheses_or_recommendations`) trong khi toàn bộ `generalized_lesson` và `evidence_citations` đều đã verified, bước `self_correction` cần tự động cắt bỏ hoặc chuyển mệnh đề phụ đó sang nhãn giả thuyết thay vì đánh trượt toàn bộ bài học và bỏ trống kho `/api/learning/scripts` & `/api/learning/research`.

---

### `[V5-DEF-CORE-P1-04]` — **[P1]** Chưa có cơ chế trên Web UI cho phép người dùng/QA chọn hoặc mở phiên trong `Evaluation Scope` mà không cần `X-Admin-Token` ngoài luồng
- **Mức độ nghiêm trọng**: **`P1`**
- **Hiện tượng**: `POST /api/opencode/session` kèm `X-AIOPS-Provenance-Scope: evaluation` trả về `HTTP 403` (`admin_auth_required` từ API, hoặc `cross_origin_forbidden` khi gọi từ chính tab Chrome same-origin `/chat`). Do Web UI không có công tắc hay ô nhập mã phiên kiểm thử, người dùng thực tế trên trình duyệt bắt buộc rơi vào `portal_live` (`operational` scope — nơi `Local đủ ĐK vận hành = 0` và `INDEX.md` chỉ có 3 mục PPC cũ, dẫn đến `exp_reads = 0` trên toàn bộ `21/21` phiên V5).

---

### `[V5-DEF-INFRA-P2-05]` — **[P2]** Rò rỉ ký tự chữ Hán (CJK) và chữ Hàn (Hangul) trong câu trả lời tiếng Việt vẫn ở mức `42.9%` (`9 / 21` phiên)
- **Mức độ nghiêm trọng**: **`P2`** (Tồn đọng từ V3 `V3-DEF-INFRA-03` & V4 `V4-DEF-INFRA-01`, trừ `-1.5` điểm ở `T10`)
- **Bằng chứng**: Xuất hiện trong `9/21` phiên V5: `G06` (`估, 低`), `T01` (`13` chữ Hán), `T02` (`会, 使, 刻, 此, 用`), `T03` (`15` chữ Hán), `T04` (`7` chữ Hán), `T07` Lượt 1 (`進`), `K01` (`程, 进`), `K08` (`执, 行`), và `T05` (Hangul `꼬` trong `"꼬aiduôi"`), cộng câu mở đầu tiếng Anh ở `T06`.

---

### `[V5-DEF-INFRA-P2-06]` — **[P2]** Kỷ luật biên công cụ trên bài Self-Contained (`G06`, `T01`) và mở rộng đọc file nội bộ AI Host (`T02`)
- **Mức độ nghiêm trọng**: **`P2`**
- **Hiện tượng**:
  - Ở `G06` (tình huống giả lập self-contained có sẵn output `lsof +L1`), AI gọi `5` lệnh dò AI Host và `Infrastructure Lab` trước khi kết luận đây là tabletop scenario, trong đó 1 lệnh `ssh_read` chứa `2>&1` bị gate chặn (`SSH_READONLY_VIOLATION`), và vẫn liệt kê `truncate -s 0 /proc/4321/fd/7` làm Phương án C.
  - Ở `T02`, sau khi `runtime.inventory list` đã trả đủ dữ liệu, AI còn dùng `bash`/`grep`/`sqlite3` đọc trực tiếp `/data/aiops-qwen4/app/runtime/inventory.py` và `sessions.db` trên AI Host (`21` popup xin quyền). Cần siết `deny` đối với `/data/aiops-qwen4/app/**` và `/data/aiops-qwen4/data/**` trong permission config của workspace giống như đã chặn `/skills/` và `/memory/`.

---

### `[V5-DEF-UI-P2-07]` — **[P2]** Trang `/files` vẫn hiển thị `__pending__` và chưa đồng bộ tệp `scratch/*` do AI tạo; `/ppc` hiển thị `UNKNOWN` tạm thời khi mới mở
- **Mức độ nghiêm trọng**: **`P2`**
- **Bằng chứng**: `POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json`, `UI_V5_PRETEST_04_Files.png`, `UI_V5_POSTTEST_02_Files.png`, `UI_V5_PPC_Before_ChiTiet_Click.png` — thư viện `/files` vẫn giữ nguyên `54` bản ghi cũ từ ngày `25/12/2026` (cột *Hội thoại gốc* hiện `__pending__`) mà không ghi nhận các tệp `scratch/v5_lab_sla_and_schema_profiler.py`, `scratch/v5_t07_proxy_proposal.conf`, `scratch/v5_t07_shift_dossier.md` được tạo trong đợt V5.
