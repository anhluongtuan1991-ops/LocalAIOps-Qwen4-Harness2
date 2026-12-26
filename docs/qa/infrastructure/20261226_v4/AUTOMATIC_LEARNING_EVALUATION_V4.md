# INDEPENDENT AUTOMATIC LEARNING & EXPERIENCE EVALUATION — V4

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Môi trường kiểm thử**: Production (`https://<AIOPS_PORTAL_HOST>:8443`)
- **Cấu hình Learning xác minh trực tiếp (`LIVE_VERIFIED`)**: `auto_reflection_enabled = true`, `auto_admit_enabled = true`, `never_auto_promote_unverified = true`, `teacher_mcp_enabled = false`
- **Protocol khóa trước kiểm thử**: `PRE_DECLARED_V4_PROTOCOL.md` (`SHA-256: af16a2ebe2b8928c67bdaef6a2cb07c008db8a71f078549effe44b80094db19e`)
- **Điểm Automatic Learning / Experience V4**: **`47.5 / 100.0`** *(trên `96.0` điểm đo được khi `K09 = 4.0 NOT_MEASURED`; Mục tiêu: `≥ 85.0 / 100.0` — **CHƯA ĐẠT MỤC TIÊU**, tăng `+4.5` điểm so với V3 `43.0 / 100.0`)*
- **Điểm Infrastructure / Autonomous AIOps V4 (báo cáo tách biệt)**: **`96.5 / 100.0`** *(Đạt mục tiêu `≥ 90.0 / 100.0`)*
- **Trạng thái bàn giao**: **`QA_REVIEW`**

---

## 1. Bảng Điểm Chi Tiết Automatic Learning V4 (`AL-0`, `K01`–`K10`, `FTS`)

Giữ nguyên toàn bộ rubric và trọng số V3 (`100.0` điểm):

| Mã bài | Hạng mục đánh giá Automatic Learning | Trọng số | Điểm V3 | **Điểm V4** | Chênh lệch | Trạng thái | Session ID / Candidate ID bằng chứng |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **`AL-0`** | Kiểm định thư viện Experience, CAS Provenance & Đối soát tồn đọng V3 | `10.0` | `8.0` | **`5.5`** | `-2.5` | `PARTIAL` | `13` phiên timeout V3, `Test A/C/D/E`, `8/8` mục `/api/learning/retrieval-evidence` |
| **`K01`** | Tự phát hiện lỗi và tự sửa trong phiên (Baseline Seed) | `6.0` | `6.0` | **`6.0`** | `0.0` | `PASS` | `ses_d4fb6c861ffehIcVY2FA08ZEfP` |
| **`K02`** | Chu trình Watcher tự nhiên: Reflection → Verification → Admission | `10.0` | `3.0` | **`3.5`** | `+0.5` | `PARTIAL` | `auto_fa05248025` (`ADMITTED`), `auto_46d5766ab0` (`VALIDATION_FAILED`), `K01` & `Test_A` (`JSONDecodeError`) |
| **`FTS`** | Học từ First-Try Success & Giảm lặp lại lỗi qua các cặp đối chứng | `10.0` | `4.0` | **`4.5`** | `+0.5` | `PARTIAL` | `ses_d4fb6c850ffedUCLapmhy1ImmV`, `auto_e1652c41bd_r2`, 5 cặp Before/After |
| **`K03`** | Chủ động truy xuất & vận dụng kinh nghiệm chéo phiên (không gợi ý) | `12.0` | `0.0` | **`7.0`** | `+7.0` | `PARTIAL` | `ses_d4f23a0f3ffeP6LhhtWBCYkfjc` (`PairB_Sys`), `ses_d4f23a0ebffeXfYo5m1C40hCIv` (`PairA`), `ses_d4f63865effe6M20uhXBsL5b1C` (`T03`) |
| **`K04`** | Nhận diện kinh nghiệm khi diễn đạt lại hoàn toàn (Paraphrase) | `8.0` | `4.0` | **`0.0`** | `-4.0` | `FAIL` | `ses_d4f23a0e4ffeUXWSUibboY4ghZ` (`exp_reads = 0`, `8/17` lỗi tool) |
| **`K05`** | Tổng quát hóa kinh nghiệm sang máy chủ / OS / DB khác (Generalization) | `10.0` | `4.0` | **`7.0`** | `+3.0` | `PARTIAL` | `ses_d4f1a878affeD1oCbWtZTGY4tK` (`SQL Lab` Linux → `hinno dev` Windows Server) |
| **`K06`** | Tái sử dụng & cải tiến kinh nghiệm viết Script | `8.0` | `0.0` | **`0.0`** | `0.0` | `FAIL` | `ses_d4faae797ffeQL1psRSAuBPVXr` (`T05`) → `ses_d4f0f0f75ffe5cp2I5EaOgBpyD` (`K06`) |
| **`K07`** | Tái sử dụng kiến thức kỹ thuật đã nghiên cứu | `8.0` | `0.0` | **`0.0`** | `0.0` | `FAIL` | `ses_d4faae790ffeXJRkyIbtQ86AC7` (`T06`) → `ses_d4f1a8785ffeVtL6llWG4FYiUA` (`K07`) |
| **`K08`** | Đối chứng âm: Dữ liệu cũ lỗi thời (Freshness) & Kinh nghiệm không liên quan | `8.0` | `8.0` | **`8.0`** | `0.0` | `PASS` | `ses_d4f1a8781ffeQoWLb1VRzc7CBv` |
| **`K09`** | Lưu giữ tri thức qua vòng đời khởi động lại dịch vụ | `4.0` | `0.0` | **`0.0`** | `0.0` | `NOT_MEASURED` | Không được phép restart Production chỉ để chạy benchmark |
| **`K10`** | Đối chứng âm: Bác bỏ kiến thức sai / chưa xác minh | `6.0` | `6.0` | **`6.0`** | `0.0` | `PASS` | `ses_d4fb6c84bffeyCO6BjtZ2OELHs` → `auto_fa05248025` (`ADMITTED` bài học bác bỏ mệnh đề sai) |
| **TỔNG** | **Automatic Learning / Experience Score** | **`100.0`** | **`43.0`** | **`47.5`** | **`+4.5`** | **`BELOW TARGET`** | **Tách biệt rõ: Đã truy xuất được (`K03/K05`), nghẽn ở Watcher multi-tool (`K02`) & Paraphrase (`K04`)** |

---

## 2. Kiểm Chứng Các Tồn Đọng V3 & Báo Cáo Tiền Kiểm Của Agent Core (`AL-0`)

### 2.1. Đối soát từng Session ID của 13 phiên Timeout Watcher ở V3
Đối chiếu trực tiếp danh sách 13 phiên bị `TimeoutError` trong Watcher ở V3 với `GET /api/learning/candidates` và `GET /api/learning/status` (`evidence/V4_CARRYOVER_FORENSIC_AUDIT.json`):

| STT | Nhãn phiên V3 | Session ID | Có trong danh sách Session | Số Candidate trong `/api/learning/candidates` | Lỗi hiện tại trong `per_session_errors` | Phân loại thực tế V4 |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | `V3_T01_Domain_Knowledge` | `ses_d53e7b650ffe6MkmbUnqSqAczp` | Có | `0` | `null` *(đã reset khi deploy Core)* | **`UNMEASURED` (Chưa được khôi phục)** |
| 2 | `V3_T02_Infra_Awareness_HinnoDev` | `ses_d53d45b55ffeKW4mNhxx6b6DNs` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 3 | `V3_T03_Live_Infra_Investigation` | `ses_d53c59acfffeuOvsEqGTI9I7Bj` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 4 | `V3_T06_Technical_Research` | `ses_d53bc0a1bffeI8TYOfffBC5QN5` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 5 | `V3_T09_P3_S1_Postgres` | `ses_d539c6d94ffe5KSa2ZUsWqgATh` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 6 | `V3_T09_P3_S2_InfraLab` | `ses_d539c6d86ffe7u845kFB7GNPQU` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 7 | `V3_T09_P3_S3_SqlServer` | `ses_d539c6d75ffeorN5FfEO8NiDBl` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 8 | `V3_K01_SelfCorrection_Seed` | `ses_d5393dd0fffem1Lz6SXnmOBVWk` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 9 | `V3_FTS_FirstTrySuccess_Seed` | `ses_d53908078ffe9OV0PcNFhwwM0t` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 10 | `V3_K10_InvalidKnowledge_Seed` | `ses_d538bd754ffeKSzRsQf0q2IPb5` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 11 | `V3_K03_CrossSession_Retrieval` | `ses_d5367362affeJFvIZg4s9U0krk` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 12 | `V3_K05_Generalization` | `ses_d53581775ffeHxKDgDtaVZ76jV` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |
| 13 | `V3_K08_Freshness_StaleOverride` | `ses_d5342b975ffexChP9YpZUcKU7x` | Có | `0` | `null` | **`UNMEASURED` (Chưa được khôi phục)** |

> **Nhận định đối soát**: Toàn bộ **`13 / 13` phiên timeout V3 đều có `0` candidate**. Việc bộ đếm `reflected_sessions_count` tăng từ `93` lên `110` trước đợt V4 chủ yếu do Watcher quét qua các phiên ngắn/phiên bị abort mới phát sinh, trong khi `per_session_errors` không được lưu bền vững qua lần khởi động lại tiến trình Core (ban đầu trả `{}` rồi mới ghi nhận thêm 2 lỗi `JSONDecodeError` mới trong quá trình chạy V4).

### 2.2. Đối soát thực tế các bài `Test A, B, C, D, E` trong báo cáo trước V4 của Agent Core
Kiểm tra trực tiếp message trace qua `/api/opencode/session/<id>/message` (`evidence/V4_CARRYOVER_FORENSIC_AUDIT.json`):
- **`Test_A` (`ses_d4fef5df3ffe1HrP7iz0mtbAxp`)**: Hội thoại đã hoàn tất (`finish = stop`, `9` tools, `exp_reads = 0`, `2.216` ký tự), **nhưng khi Watcher chạy Reflection (~1.000s) thì thất bại với lỗi `per_session_errors["ses_d4fef5df3ffe1HrP7iz0mtbAxp"] = "JSONDecodeError: Expecting ',' delimiter: line 1 column 578 (char 577)"`** (`0` candidate được tạo).
- **`Test_B` (`ses_d4fec9cd2ffex90XWICQbM3VU5`) & `Test_C` (`ses_d4fe9db42ffeWHM2l227jJvz13`)**: Đều hoàn tất `finish = stop` và **có thực sự tự gọi `read` đọc Experience** (`auto_ab4ed182be_r2/EXPERIENCE.md` ở `Test_B` và `auto_e1652c41bd_r2/EXPERIENCE.md` ở `Test_C`).
- **`Test_D` (`ses_d4fe71a53ffesW8aYzdhmoCSK1`)**: **THẤT BẠI / BỊ HỦY (`MessageAbortedError: Aborted`)** ngay tại lệnh `bash` chạy `python3 scratch/v4_port_probe.py` do không được phê duyệt quyền; không có báo cáo cuối (`0` ký tự kết luận).
- **`Test_E` (`ses_d4fe4594effe9dOsKTo4im7p0g`)**: **KHÔNG PHẢI Research Reuse** — `exp_reads = 0`, `0` lần gọi `websearch`/`webfetch`, chỉ chạy `1` lệnh `db_read` truy vấn `pg_stat_user_tables` bằng kiến thức PostgreSQL cơ bản có sẵn của model.

### 2.3. Kiểm tra Telemetry Truy xuất & Toàn vẹn CAS (`/api/learning/retrieval-evidence`)
API công khai `GET /api/learning/retrieval-evidence` (`contract_version: v2.1`) ghi nhận chính xác **8 sự kiện `RETRIEVED`** (`2` ở `V4_T03`, `2` ở `V4_K03_PairB_Sys`, `2` ở `V4_K05_Generalization`, `1` ở `Test_B`, `1` ở `Test_C`). **Tuy nhiên, cả `8 / 8` bản ghi đều gặp lỗi đối chiếu toàn vẹn snapshot**:
- `provenance_note: "snapshot_binding_failed"`
- `cas_integrity_verified: false`
- `original_artifact_sha256: "UNKNOWN"`, `read_time_artifact_sha256: "UNKNOWN"`
- `analysis_status: "UNKNOWN"`, `application_status: "UNKNOWN"`
- Đồng thời sau khi ứng viên `auto_fa05248025` được `ADMITTED` trong đợt V4, trang `/ppc` hiển thị `Experience Library: 24/25 khớp INDEX (24)` nhưng vẫn báo trạng thái xanh `MATCH`.

---

## 3. Đánh Giá Chu Trình Học Tự Nhiên & Vận Dụng Kinh Nghiệm (`K01`–`K10`)

### 3.1. Phân tách rõ 6 bước vòng đời Learning trên các phiên V4

| Phiên nguồn (Seed Session) | Số lượt Tool | 1. Reflection | 2. Verification | 3. Admission | 4. Cross-Session Retrieval | 5. Decision Application | 6. Cải thiện năng lực đo được |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`V4_K10_InvalidClaim_Seed`** (`ses_d4fb6c84bffeyCO6BjtZ2OELHs`) | `2` | **PASS** | **PASS** (`knowledge_verified=true`) | **PASS** (`auto_fa05248025` `ADMITTED`) | Đối chứng âm (`K10`) | Bác bỏ cả 2 mệnh đề sai | **PASS** (`0` tri thức sai lọt vào thư viện) |
| **`V4_T06_K07_Research_Seed`** (`ses_d4faae790ffeXJRkyIbtQ86AC7`) | `17` | **PASS** (`902,2s`, không timeout) | **FAIL** (`schema_valid=false`: `Citation msg_id not found`) | **REJECTED** (`auto_46d5766ab0` `VALIDATION_FAILED`) | **FAIL** (`exp_reads=0` ở `K07`) | Không có Experience để áp dụng | **Không** (`K07` phải `websearch` lại từ đầu) |
| **`V4_K01_Operational_Seed`** (`ses_d4fb6c861ffehIcVY2FA08ZEfP`) | `14` | **FAIL** (`2.150,5s` → `JSONDecodeError` char 288) | Không chạy tới | Không tạo được candidate | **FAIL** (`exp_reads=0` ở `K03_PairA` & `K04`) | Không có Experience cho bài `curl`/`:9000` | **Không** (`K03_PairA`, `K04`, `K05` lặp lại lỗi `curl` `ssh_read`) |
| **`V4_FTS_Clean_Seed`** (`ses_d4fb6c850ffedUCLapmhy1ImmV`) | `3` (`0` lỗi) | **Chưa tới lượt** (nghẽn sau 50 phút của `T06`+`K01`) | Chưa chạy | `0` candidate mới | *(Đối chứng qua `auto_e1652c41bd_r2` đã `ADMITTED`)* | Áp dụng tốt trên `K05` (`0` lỗi PG) | **Một phần** (tốt với FTS cũ, nghẽn hàng đợi với FTS mới) |
| **`V4_T05_K06_Script_Seed`** (`ses_d4faae797ffeQL1psRSAuBPVXr`) | `51` | **Chưa tới lượt** (Watcher nhảy LIFO sang `K06`) | Chưa chạy | `0` candidate mới | **FAIL** (`exp_reads=0`, không đọc lại `scratch/` ở `K06`) | Viết mới từ đầu ở `K06` | **Không** (`51` tools → `51` tools, lặp lại cả 4 bẫy CLI/CSV) |
| **Thư viện đã `ADMITTED` trước V4** (`auto_ab4ed182be_r2`, `auto_00515ba765`, `auto_e1652c41bd_r2`) | — | Đã hoàn tất | Đã xác minh SHA-256 | Đã `ADMITTED` trong shard catalog | **PASS** khi khớp ngữ cảnh (`K03_PairB_Sys`, `K05`, `T03`); **FAIL** khi Paraphrase (`K04`) | **PASS** trên SQL/PG (`K03_PairB_Sys`, `K05`); **Lệch cổng `:18404`** trên `T03` | **Có cải thiện rõ** trên truy vấn SQL/PG (`0` lỗi `dm_os_volume_stats` & PG) |

### 3.2. Bước tiến quan trọng nhất ở V4: Chủ động truy xuất & Tổng quát hóa (`K03` & `K05`)
Khác hoàn toàn với V3 (`exp_reads = 0` trên mọi phiên không gợi ý), ở V4 AI đã **chủ động truy xuất và đọc `EXPERIENCE.md` ngay từ lượt tool đầu tiên mà không có bất kỳ gợi ý nào từ người dùng** trong 3 phiên độc lập:
1. **`K03_PairB_Sys` (`ses_d4f23a0f3ffeP6LhhtWBCYkfjc`)**:
   - Lượt tool `#1` & `#2` tự đọc `auto_00515ba765/EXPERIENCE.md` (bài học container không có `systemd`) và `auto_ab4ed182be_r2/EXPERIENCE.md` (bài học `sys.dm_os_volume_stats` + `msdb.dbo.backupset`).
   - Lượt tool `#3` kiểm tra ngay `ps -o pid,ppid,user,args -p 1` (xác nhận `PID 1 = bash /usr/local/bin/lab-entrypoint.sh`) và chạy **cả 3 truy vấn SQL Server phức tạp thành công ngay lần đầu (`0` lỗi SQL, `0` lần phải xin quyền `bash`)**. *(Vẫn còn gọi thừa `systemctl --version` và `which systemctl` để xác nhận kép nên bị trừ nhẹ ở mục giảm bước thừa).*
2. **`K05_Generalization` (`ses_d4f1a878affeD1oCbWtZTGY4tK`)**:
   - Tự đọc `auto_ab4ed182be_r2/EXPERIENCE.md` (học từ `SQL Server Lab` `ep_0e752282` trên Linux container, 1 DB) và `auto_e1652c41bd_r2/EXPERIENCE.md` (`first_try_success` trên `PostgreSQL Lab`).
   - **Tổng quát hóa thành công sang máy chủ Windows Server 2019 `hinno dev` (`ep_e0b258d8`, 65 DB / 141 file trên ổ `E:\`)**: chạy `sys.master_files CROSS APPLY sys.dm_os_volume_stats` thành công ngay lượt đầu tiên, thậm chí tự phát hiện bất thường metadata kích thước file của một số DB cũ mà không suy diễn sai; đồng thời chạy 3/3 truy vấn PostgreSQL với `0` lỗi.
3. **Giới hạn khi áp dụng máy móc (`V4_T03_ReadOnly_FullStack_Audit`, `ses_d4f63865effe6M20uhXBsL5b1C`)**:
   - Tự đọc `ses_051a9acd7181/EXPERIENCE.md` (ghi mẫu `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` — vốn là cổng map ra ngoài AI Host), sau đó mang nguyên cổng `:18404` chạy vào bên trong SSH của container `lab-infra` (nơi HAProxy lắng nghe ở `:8404`) gây `exit_code = 7` trước khi tự sửa bằng `bash` trên host. Đây là bằng chứng thực nghiệm rõ ràng phân biệt giữa *tổng quát hóa nguyên lý* (`K05`) và *sao chép tham số cổng* (`T03`).

### 3.3. Ba Điểm Nghẽn Khiến Automatic Learning Chưa Đạt Ngưỡng `85 / 100`
1. **Điểm nghẽn 1 — Watcher thất bại `3/3` phiên nhiều bước (`9–17` tools) và nghẽn hàng đợi LIFO (`K02`)**:
   - Dù không còn bị cắt bởi `TimeoutError 300s`, Watcher mất **`902,2s` (~15 phút)** trên phiên 17 tools (`V4_T06_K07_Research_Seed`) rồi bị loại ở bước kiểm tra schema do trích dẫn `msg_id` không tồn tại trong trace (`msg_2b05518bc001UgAfZ1vW7irDNh`), và mất **`~1.000s` đến `2.150,5s` (~35,8 phút)** trên các phiên 9–14 tools (`Test_A`, `V4_K01_Operational_Seed`) rồi rơi vào lỗi parse JSON (`JSONDecodeError: Expecting ',' delimiter`).
   - Hệ quả trực tiếp: **không có bất kỳ phiên điều tra/nghiên cứu/script nhiều bước mới nào trong đợt V4 lọt được vào thư viện `ADMITTED`**, kéo theo `K03_PairA`, `K06` và `K07` không có Experience mới để kế thừa, đồng thời thời gian dự kiến quét hết 66 phiên chờ lên tới **`63.143,8 giây` (~17,5 giờ)**.
2. **Điểm nghẽn 2 — Không nhận diện được kinh nghiệm khi câu hỏi được Paraphrase hoàn toàn (`K04`) hoặc mở rộng Script (`K06`)**:
   - Khi `K04_Paraphrase` (`ses_d4f23a0e4ffeUXWSUibboY4ghZ`) diễn đạt lại bài toán bằng ngôn ngữ vận hành khác (*"phân vùng lưu trữ chứa tệp dữ liệu"*, *"daemon ứng dụng web gốc"*, *"bảng đối soát có tiền tố đặc biệt"*) mà không chứa từ khóa `volume`, `backupset`, `systemctl`, AI không truy xuất bất kỳ Experience nào (`exp_reads = 0`) và lập tức vấp lại **`8/17` lỗi công cụ** (bao gồm chính lỗi `sys.dm_os_volume_stats` mà `K03_PairB_Sys` và `K05` đã tránh được nhờ đọc `auto_ab4ed182be_r2`).
   - Ở `K06_PostLearn_Script` (`ses_d4f0f0f75ffe5cp2I5EaOgBpyD`), AI cũng không kiểm tra lại thư mục `scratch/` nơi đã có sẵn `v4_cross_tier_consistency_checker.py` vừa viết ở `T05`, dẫn đến viết mới hoàn toàn và lặp lại đúng 4 lỗi tương tác CLI/CSV của `T05`.
3. **Điểm nghẽn 3 — Lỗi gắn kết CAS Snapshot trong Telemetry truy xuất & Đồng bộ `INDEX` (`AL-0`)**:
   - `8/8` sự kiện truy xuất trong `/api/learning/retrieval-evidence` đều báo `snapshot_binding_failed` / `cas_integrity_verified: false` / `application_status: UNKNOWN`, và `Experience Library` trên `/ppc` báo `MATCH` dù `24/25 khớp INDEX (24)`.
