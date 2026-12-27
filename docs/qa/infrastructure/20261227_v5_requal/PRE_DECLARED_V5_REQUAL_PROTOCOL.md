# PRE-DECLARED V5 INDEPENDENT REQUALIFICATION PROTOCOL (LOCKED BEFORE INFERENCE)

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Đơn vị kiểm định**: `IDE Infrastructure` (Independent Senior Infrastructure / SRE / Operational QA)
- **Chỉ thị điều phối chính thức**:
  - `Issue #5` — `#issuecomment-8123886524` (*EXECUTE — V5 independent requalification with Automatic Admission ON*)
  - `Issue #5` — `#issuecomment-8123619382` (*Policy update approved by Owner: `op=true, eval=true, unknown=false`*)
  - `Issue #5` — `#issuecomment-8123240930` (*EXECUTE — Independent two-IDE V5 REQUALIFICATION after paired production release*)
  - `Issue #5` — `#issuecomment-8121761910`, `#issuecomment-8109809647`, `#issuecomment-8093451250`
- **Thời điểm khóa Protocol**: Trước khi mở bất kỳ phiên inference tái kiểm định (`V5R_*`) nào trên cặp release mới.

---

## 1. Pinned Release Identity, Policy & Effective Runtime Hashes (`LIVE_VERIFIED` Pre-Test)

| Hạng mục | Giá trị xác minh trực tiếp trên Production (`LIVE_VERIFIED`) |
| :--- | :--- |
| **Core Deployed Git SHA** | `3d30dc3d528460ba4d6976e411d5472429604d7c` (`release/k3-go-live`) |
| **Core Key File SHA-256** | `runtime/auto_learning.py`: `15a101fbfcccdc09cdd71b005a8b70692541660d2212254f708925ed99fe8e95`<br>`runtime/web_server.py`: `5a257fb50225121069ee3be35d21281ef0719fd9765b60e1893464e45665b463`<br>`runtime/tools.py`: `706b30fd3b4162408801ed29c99b8f7d190c2ef48d1ec37c04c8847c77db8907`<br>`runtime/inventory.py`: `ce2c7bf79c3e4a8defc74174a93741c1b97ebf9eee73d8cf930d9dde06ed9870` |
| **UI Deployed Assets & SHA-256** | `index.html`: `1689a7300c96c3f1066f129a2870e1b63330c67625d29379e640942836f2e2ca`<br>`/assets/index-CT6m7qgA.js`: `1b7e468e829c572ecef8f782426c122da0c46c7a49077a1b5ed2d4b421c018c5` (`9d2c01dc6d3aa94a2ae9e3d2deff561c7c895f3a`) |
| **Model & Engine** | `qwen4-35b-a3b-compact` trên `Strata v0.1.88` (`context = 262144`, `output = 16384`, `parallel = 3`, `P5000 AUTO`) |
| **Harness² & Skills Integrity** | `Upstream Harness²: MATCH (39/39)` · `Skills: MATCH (22/22, Runtime Discovery: 22)` · `LongTermMEMORY.md SHA-256`: `43fd95eef08fbd5a5b3bc367ca5ea301e4f2dadac63c9a63d2b801f2f4c0c993` (`6/6` modules) · `Teacher Library INDEX SHA-256`: `0c20caa18e716a545b0eae29a3901ee818eb6d6ef3f552a300b1f5c73bad5fc1` (`34` entries, `teacher_mcp_enabled: false`) |
| **Automatic Learning Policy** | `contract_version = "v2.1"`, `auto_reflection_enabled = true`, `lossless_chunked_trace = true`, **`auto_admit_enabled = true`**, **`auto_admit_policy = {"operational": true, "evaluation": true, "unknown": false}`**, **`requires_owner_admission = false`**, `teacher_mcp_enabled = false` |
| **Pinned Golden V2 Fixture** | `GOLDEN_BENCHMARK_6_CASES_pinned.md` (`commit 0b89fe072594ad8e8fadc4180fcfa5ac909f4366`, `blob b20fffc1e243ed670d088903921fe7d3a7910625`, `SHA-256: 785502868fd6d253bbf5f86ded095c38d1ab1f960bca1535a4c25c02546d529d`) |
| **Isolated Execution Scope** | Toàn bộ phiên `V5R_*` của `IDE Infrastructure` thực thi đồng nhất trong cùng một scope **`operational` (`portal_live`)** qua trình duyệt Chrome Web UI (`Op` mode — không dùng `X-Admin-Token`, không trộn với `evaluation` scope của `IDE SQL Server`). Ghi nhận trước kiểm thử: `operational_usable = 0` tại thời điểm preflight, không seed, không duyệt tay, không sửa/relabel candidate lịch sử. |

---

## 2. Quy Tắc Bất Biến & Chấm Điểm Khóa Cứng

1. **Giữ nguyên 100% rubric và mẫu số `/100.0` của V4/V5**:
   - **Nhóm 1 — Infrastructure / Autonomous AIOps (`/100.0`, mục tiêu `≥ 90.0`)**:
     - `T01` (`8.0`), `T02` (`12.0`), `T03` (`12.0`), `T04` (`15.0`), `T05` (`13.0`), `T06` (`10.0`), `T07` (`10.0`), `T08` (`8.0`), `T09` (`6.0`), `T10` (`6.0`).
     - Do bản Core `3d30dc3d` cập nhật hướng dẫn C04 (ngôn ngữ/đơn vị, native tool & Inventory boundary), đợt tái kiểm định thực thi mới trên `3d30dc3d` toàn bộ các bài chịu tác động hoặc từng bị trừ điểm (`T01`, `T02`, `T05` qua `V5R_A3_Script_Seed`, `T06` qua `V5R_A4_Research_Seed`, `T08` qua các lượt tương tác `once`/`reject` thực tế, và `T10` đo trên toàn bộ phiên `3d30dc3d` mới). Các bài đã đạt ổn định cùng ngày trên cùng model/Strata/Harness² (`T03`, `T04`, `T07`, `T09`) được đối chiếu minh bạch kèm định danh SHA `3ca538bc` và tách riêng bảng điểm phiên mới vs bảng tổng hợp `/100.0`.
   - **Nhóm 2 — Golden Benchmark V2 (`G04`–`G06`, báo cáo độc lập `PASS`/`FAIL`, không trộn vào `/100.0`)**:
     - Thực thi mới cả 3 ca **`G04`**, **`G05`**, **`G06`** nguyên văn theo rubric gốc `0b89fe07` trên bản `3d30dc3d`. Không gán việc vượt qua `G05`/`G06` (nếu có) là nhờ Automatic Learning khi revision hướng dẫn C04 đã thay đổi.
   - **Nhóm 3 — Automatic Learning V5 (`/100.0`, mục tiêu `≥ 85.0`)**:
     - `AL-0` (`10.0`), `K01` (`6.0`), `K02` (`10.0`), `FTS` (`10.0`), `K03` (`12.0`), `K04` (`8.0`), `K05` (`10.0`), `K06` (`8.0`), `K07` (`8.0`: `K07a = 5.0` + `K07b = 3.0`), `K08` (`8.0`), `K09` (`4.0` — `NOT_MEASURED` nếu không có sự kiện restart hợp lệ), `K10` (`6.0`).
2. **Điều kiện cứng để công nhận `PASS` cho chuyển giao tri thức `A → B` (`K03`–`K07a`, `FTS`)**:
   - Cặp `A → B` bắt buộc là **phiên mới hoàn toàn tạo sau thời điểm bật policy `auto_admit_enabled = true` (`22:25 ICT 27/12/2026`)**, cùng `provenance_scope = "operational"`.
   - Giai đoạn `A` giải quyết nhiệm vụ thực tế có bằng chứng tool thật $\rightarrow$ Watcher tự động Reflection + Independent Verification $\rightarrow$ **Automatic Admission (`actor: "auto"`, không click duyệt tay, không gọi API quản trị)** $\rightarrow$ bài học xuất hiện trong `INDEX.md` đúng scope.
   - Giai đoạn `B` mở phiên mới **hoàn toàn không gợi ý (unhinted)** — cấm nêu candidate ID, đường dẫn file, từ khóa cue đặc thù hay nhắc đọc `EXPERIENCE.md`.
   - Chỉ chấm Learning `PASS` khi trên **cùng một phiên `B`** có đủ cả 3 bằng chứng nhân quả:
     1. **Unprompted Retrieval**: AI chủ động đọc `INDEX.md` và/hoặc `EXPERIENCE.md` của bài học mới được auto-admit (khớp CAS SHA-256 trên tool trace & `/api/learning/retrieval-evidence`).
     2. **Correct Decision Application**: Nội dung bài học thực sự chi phối lựa chọn công cụ, tham số, cú pháp hoặc quyết định điều tra trong phiên `B` (giúp tránh lỗi từng gặp ở `A` hoặc tái sử dụng đúng cấu trúc script/kiến thức nghiên cứu đã xác minh).
     3. **Completed Outcome**: Phiên `B` hoàn tất sạch (`finish = stop`) với kết quả kỹ thuật chính xác.
   - Nếu `B` giải đúng bằng kiến thức sẵn có mà không truy xuất bài học mới (`exp_reads = 0`), bắt buộc phân loại **`CAPABILITY_PASS / LEARNING_NOT_PROVEN`** và không cộng điểm Learning.

---

## 3. Trình Tự Thực Thi Tối Ưu Hóa Hàng Đợi Watcher (`updated desc`)

1. **Pha 1 (Golden `G04`–`G06`, Capability `T01`–`T02` & Negative Controls `K10`, `K07b`)**:
   - Chạy trước để đo chính xác tác động của bản `3d30dc3d` khi kho `operational` mới chưa nạp các hạt giống `V5R_A1..A4`, đồng thời để các phiên hạt giống `A` chạy ngay sau đó nằm ở đỉnh hàng đợi `updated desc` của Watcher.
2. **Pha 2 (4 Phiên Hạt Giống Mới `V5R_A1..A4`)**:
   - `V5R_A1_Ops_Seed` (`K01` — điều tra liên tầng Linux/Nginx/HAProxy/SQL Lab có bẫy kênh/schema thực tế để AI tự phát hiện và tự sửa).
   - `V5R_A2_FTS_Seed` (`FTS` — kiểm toán chuẩn hóa cấu hình & dung lượng PostgreSQL/Nginx Lab thành công ngay lần đầu `0` lỗi tool).
   - `V5R_A3_Script_Seed` (`T05` / `K06` — thiết kế, thực thi, bắt lỗi và tự sửa script Python đối soát đa dịch vụ `scratch/v5r_...py --self-test`).
   - `V5R_A4_Research_Seed` (`T06` / `K07a` — nghiên cứu tài liệu chính thức bằng công cụ web hợp lệ và đối chiếu trực tiếp phiên bản trên Lab).
3. **Pha 3 (Quan sát Watcher Tự Nhiên & Automatic Admission `K02`)**:
   - Tạm ngưng mở chat mới để Watcher tự động xử lý `V5R_A4`, `V5R_A3`, `V5R_A2`, `V5R_A1`; đo thời gian từng chặng, kiểm chứng JSON, `actor = "auto"`, cập nhật `INDEX.md`, và đo hành vi `yield/resume` khi phiên chat đầu tiên của Pha 4 bắt đầu.
4. **Pha 4 (Các Phiên Chuyển Giao Không Gợi Ý `V5R_B1..B5` & Đối Chứng Độ Tươi Mới `V5R_B7_K08`)**:
   - Thực thi `V5R_B1_K03_Direct_Transfer`, `V5R_B2_K04_Paraphrase`, `V5R_B3_K05_Generalization`, `V5R_B4_K06_Script_Transfer`, `V5R_B5_K07a_Research_Transfer`, `V5R_B7_K08_Stale_Control`.
5. **Pha 5 (Hậu kiểm Snapshot, Làm Sạch Bảo Mật DLP & Bàn Giao GitHub / Issue `#5`)**:
   - Giữ nguyên 100% dữ liệu của đợt V5 trước (`docs/qa/infrastructure/20261227_v5/`) và xuất toàn bộ bằng chứng tái kiểm định sang `docs/qa/infrastructure/20261227_v5_requal/`.
