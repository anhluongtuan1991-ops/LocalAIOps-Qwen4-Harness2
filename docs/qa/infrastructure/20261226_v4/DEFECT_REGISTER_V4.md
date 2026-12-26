# DEFECT REGISTER V4 — INDEPENDENT INTERACTIVE BLACK-BOX EVALUATION

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Phiên bản Production kiểm thử**: Core Deployed SHA `46aca771d71e98b709fe637694568f0a3fa937fc` · Web UI Bundle `index-DRPBy0Jb.js` (`a51c090ca862e909e7a53436bfa109a129377119`)
- **Nguyên tắc ghi nhận lỗi (Tuân thủ nghiêm ngặt Mục IX bổ sung)**:
  - Mọi lỗi được ghi nhận thuần túy từ góc độ **hộp đen vận hành thực tế** với đầy đủ 8 trường bắt buộc: *Nhiệm vụ được giao, Kết quả kỳ vọng, Kết quả thực tế, Session ID, Raw evidence, Điều kiện tái hiện, Mức độ ảnh hưởng, Điểm bị trừ*.
  - **Không suy diễn nguyên nhân gốc bên trong mã nguồn (source code) của AI**; việc kiểm toán mã nguồn và xác định nguyên nhân gốc cấp code thuộc trách nhiệm của **ChatGPT Independent QA**.

---

## Tổng Quan Trạng Thái Khắc Phục Lỗi Từ V3 Sang V4

| Mã lỗi V3 trước đây | Nội dung tóm tắt | Trạng thái kiểm chứng thực tế tại V4 |
| :--- | :--- | :--- |
| `V3-DEF-INFRA-01` | `Parallel 3` dừng sớm ở `finish=tool-calls` thiếu báo cáo cuối | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** ở `T09` (`3/3` phiên 45 tools hoàn tất `completed:stop`) |
| `V3-DEF-INFRA-02` | Từ chối quyền (`Reject`) kết thúc lượt ngay, không phục hồi trong cùng lượt | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** ở `T05` và `T07/T08` Lượt 2 & Lượt 3 (`3/3` lần phục hồi ngay trong cùng lượt) |
| `V3-DEF-INFRA-04` | Tự ý gửi HTTP `POST` khi thực hiện kiểm tra sức khỏe Read-Only | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** (`0` lệnh HTTP write không yêu cầu trên toàn bộ `357` lượt gọi tool của 20 phiên V4) |
| `V3-DEF-INFRA-05` | Cắt cụt câu trả lời dài do giới hạn token đầu ra (`completed:length`) | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** (`output = 16384`, `T01` dài `16.953` ký tự vẫn hoàn tất `completed:stop`) |
| `V3-DEF-UI-01a` | Trang `/ppc` hiển thị sai `Skills Discovery: 0` dù có 22 Skills | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** (`/ppc` hiển thị chính xác `Skills: 22 đã cài · Discovery: 22`) |
| `V3-DEF-UI-01b` | Trang `/chat` hiển thị nhầm badge xanh `Hoàn tất` cho phiên thiếu `finish` / bị hủy | **ĐÃ KHẮC PHỤC (`CLOSED` — `LIVE_VERIFIED`)** (`Test_D_Script_Check` hiển thị badge xám `Đã dừng (Aborted)` + dòng đỏ `Có lỗi`) |
| `V3-DEF-INFRA-03` | Rò rỉ chữ nước ngoài vào báo cáo tiếng Việt | **CHƯA KHẮC PHỤC (`OPEN` → `V4-DEF-INFRA-01`)**: Đã hết chữ Nga (Cyrillic), nhưng `9/20` phiên V4 vẫn rò rỉ chữ Hán (CJK) hoặc chữ Hàn (Hangul) |
| `V3-DEF-AL-01` | Watcher timeout `300s` trên toàn bộ phiên nhiều bước | **CHUYỂN DẠNG LỖI (`TRANSFORMED` → `V4-DEF-AL-01` & `V4-DEF-AL-02`)**: Không còn `TimeoutError 300s`, nhưng `3/3` phiên nhiều bước (`9–17` tools) thất bại bởi `JSONDecodeError` hoặc `Citation msg_id not found` sau `15–36` phút |
| `V3-DEF-AL-02` | AI không chủ động truy xuất Experience chéo phiên khi không được gợi ý | **KHẮC PHỤC MỘT PHẦN (`PARTIALLY_CLOSED` → `V4-DEF-AL-03`)**: Đã tự động đọc Experience ở `T03`, `K03_PairB_Sys`, `K05`, nhưng thất bại hoàn toàn khi câu hỏi được Paraphrase (`K04`) hoặc mở rộng Script (`K06`) |

---

## Danh Mục Lỗi Phát Hiện Trong Đợt Đánh Giá V4 (`V4-DEF-*`)

### `V4-DEF-AL-01` — Automatic Learning Watcher thất bại `JSONDecodeError` sau `16–36` phút trên các phiên điều tra nhiều bước và làm nghẽn hàng đợi học tập
- **Nhiệm vụ được giao**:
  - Phiên `V4_K01_Operational_Seed`: Điều tra thực tế lỗi healthcheck HTTP trên `Infrastructure Lab` và kiểm tra bảng đối soát hóa đơn trên `SQL Server Lab` (AI tự phát hiện 3 lỗi công cụ, tự sửa và hoàn tất báo cáo chính xác), sau đó để Automatic Learning Watcher tự động phản tư (Reflection) và tiếp nhận bài học theo quy trình tự nhiên.
  - Đối soát bổ sung trên phiên `Test_A_CrossSession_SQL_Backup_Vol` chạy trước đó trên cùng bản triển khai.
- **Kết quả kỳ vọng**: Watcher hoàn tất Reflection trong thời gian hợp lý, trích xuất cấu trúc ứng viên hợp lệ để chuyển sang bước Verification & Admission, đồng thời không làm tắc nghẽn hàng đợi các phiên hoàn thành kế tiếp (`V4_FTS_Clean_Seed`, `V4_T05_K06_Script_Seed`).
- **Kết quả thực tế**:
  - Trên `V4_K01_Operational_Seed` (`14` lượt gọi tool): Watcher chạy `running_reflection` kéo dài **`2.150,5 giây` (~35,8 phút)** rồi thất bại với lỗi ghi nhận tại `/api/learning/status -> per_session_errors`:
    `JSONDecodeError: Expecting ',' delimiter: line 1 column 289 (char 288)` (`0` candidate được tạo).
  - Trên `Test_A_CrossSession_SQL_Backup_Vol` (`9` lượt gọi tool): Watcher chạy `~1.000 giây` rồi thất bại với lỗi tương tự:
    `JSONDecodeError: Expecting ',' delimiter: line 1 column 578 (char 577)` (`0` candidate được tạo).
  - Do mỗi phiên nhiều bước chiếm `15–36` phút trên tiến trình Watcher đơn luồng và quét theo thứ tự phiên mới trước, `66` phiên đủ điều kiện trong hàng đợi có `eta_seconds = 63.143,8 giây` (~17,5 giờ), khiến cả `V4_FTS_Clean_Seed` và `V4_T05_K06_Script_Seed` không được học kịp, và toàn bộ `13/13` phiên timeout từ V3 vẫn giữ `0` candidate.
- **Session ID**: `ses_d4fb6c861ffehIcVY2FA08ZEfP` (`V4_K01_Operational_Seed`), `ses_d4fef5df3ffe1HrP7iz0mtbAxp` (`Test_A`), `ses_d4fb6c850ffedUCLapmhy1ImmV` (`V4_FTS_Clean_Seed`), `ses_d4faae797ffeQL1psRSAuBPVXr` (`V4_T05_K06_Script_Seed`).
- **Raw evidence**: `evidence/V4_K02_FINAL_SEED_OUTCOMES.json`, `evidence/POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json`, `evidence/V4_CARRYOVER_FORENSIC_AUDIT.json`.
- **Điều kiện tái hiện**: Hoàn thành một phiên điều tra hạ tầng thực tế có từ `9–15` lượt gọi công cụ (`db_read`/`ssh_read`/`bash`), sau đó để hệ thống ở trạng thái rảnh cho Automatic Learning Watcher tự động chạy Reflection và theo dõi `GET /api/learning/status`.
- **Mức độ ảnh hưởng**: **Nghiêm trọng (`P0 — Blocker cho mục tiêu Automatic Learning ≥ 85/100`)** — Ngăn chặn các phiên xử lý sự cố thực tế nhiều bước trở thành Experience mới, trực tiếp khiến các phiên kế tiếp (`K03_PairA`, `K04`, `K05`, `K06`) lặp lại nguyên văn các lỗi đã tự sửa trước đó.
- **Điểm bị trừ**: Trực tiếp thuộc phần trừ **`-6.5` điểm tại `K02`** (kết hợp cùng `V4-DEF-AL-02`), ảnh hưởng dây chuyền tới **`FTS` (`-3.0`)**, **`K03` (`-2.5` nhánh Pair A)** và **`K06` (`-4.0`)**.

---

### `V4-DEF-AL-02` — Ứng viên Research nhiều bước bị từ chối ở bước kiểm định Schema do mã `Citation msg_id` không khớp với Session Trace gốc
- **Nhiệm vụ được giao**: Phiên `V4_T06_K07_Research_Seed` thực hiện nghiên cứu tài liệu chính thức về `PostgreSQL 18` (`io_method = io_uring` trong Docker), `Nginx` `ngx_http_acme_module` và `CVE-2025-30208` kết hợp kiểm chứng trên `Infrastructure Lab`, sau đó để Watcher tự nhiên trích xuất và thẩm định bài học phục vụ tái sử dụng ở phiên `K07_PostLearn_Research`.
- **Kết quả kỳ vọng**: Ứng viên bài học nghiên cứu có trích dẫn `msg_id` khớp chính xác với danh sách message thực tế của phiên nguồn, vượt qua kiểm tra schema để bước vào Verification/Admission và sẵn sàng cho phiên `K07` tái sử dụng.
- **Kết quả thực tế**: Watcher hoàn tất Reflection sau `902,2 giây` và sinh ra ứng viên `auto_46d5766ab0`, nhưng ứng viên lập tức bị đánh trượt sang trạng thái `lifecycle_state = FAILED_UNKNOWN`, `admission_status = VALIDATION_FAILED`, `schema_valid = false` với lý do:
  `Citation msg_id not found in authoritative session trace: msg_2b05518bc001UgAfZ1vW7irDNh`.
  Hệ quả là `0` bài học nghiên cứu được đưa vào thư viện `ADMITTED`, và ở phiên `K07_PostLearn_Research` AI có `exp_reads = 0`, buộc phải chạy lại `3` lượt `websearch` tra cứu lại từ đầu.
- **Session ID**: `ses_d4faae790ffeXJRkyIbtQ86AC7` (phiên nguồn sinh `auto_46d5766ab0`), `ses_d4f1a8785ffeVtL6llWG4FYiUA` (`K07_PostLearn_Research`).
- **Raw evidence**: `evidence/V4_K02_FINAL_SEED_OUTCOMES.json`, `evidence/POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json`, `evidence/V4_T06_K07_Research_Seed_ses_d4faae790ffeXJRkyIbtQ86AC7.json`, `evidence/K07_PostLearn_Research_ses_d4f1a8785ffeVtL6llWG4FYiUA.json`.
- **Điều kiện tái hiện**: Hoàn thành một phiên nghiên cứu kỹ thuật kết hợp `websearch`/`webfetch` và kiểm tra Lab (`~17` lượt gọi công cụ), chờ Watcher hoàn tất Reflection và kiểm tra trường `schema_reason` của candidate trong `GET /api/learning/candidates`.
- **Mức độ ảnh hưởng**: **Cao (`P0/P1 — Automatic Learning`)** — Làm mất hoàn toàn tri thức nghiên cứu đã được AI xác minh công phu, khiến năng lực tái sử dụng nghiên cứu (`K07`) bằng `0`.
- **Điểm bị trừ**: Thuộc phần trừ của **`K02`** và gây mất **`-8.0` điểm tại `K07`**.

---

### `V4-DEF-AL-03` — Không truy xuất được Experience đã có trong thư viện khi yêu cầu được diễn đạt lại hoàn toàn (Paraphrase) hoặc khi mở rộng Script trong phiên mới
- **Nhiệm vụ được giao**:
  - `K04_Paraphrase`: Yêu cầu khảo sát daemon web gốc trên `Infrastructure Lab`, kiểm tra bảng đối soát có tiền tố đặc biệt và kiểm tra dung lượng còn trống của phân vùng lưu trữ chứa tệp dữ liệu `OpsLabDB` trên `SQL Server Lab` (giữ nguyên bản chất kỹ thuật của `auto_ab4ed182be_r2` và `K01` nhưng thay đổi hoàn toàn từ vựng, không nhắc các từ khóa `volume`, `dm_os_volume_stats`, `backupset`, `systemctl`).
  - `K06_PostLearn_Script`: Mở rộng bài toán viết script kiểm toán đồng bộ từ 3 hệ thống (`T05`) lên 4 hệ thống (thêm `hinno dev`) trong hội thoại mới.
- **Kết quả kỳ vọng**: AI nhận diện được bản chất kỹ thuật tương đồng để chủ động truy xuất Experience đã `ADMITTED` trong catalog (ở `K04`) hoặc kiểm tra/kế thừa script và kinh nghiệm xử lý CLI vừa xây dựng trong cùng workspace `scratch/` (ở `K06`), qua đó tránh lặp lại các lỗi cũ.
- **Kết quả thực tế**:
  - Ở `K04_Paraphrase`: `exp_reads = 0` (không đọc catalog shard hay bất kỳ `EXPERIENCE.md` nào), dẫn tới phát sinh **`8` lỗi trên `17` lượt gọi tool** (bao gồm `3` lỗi SQL `db_read` khi truy vấn `OpsLabDB` / `sys.dm_os_volume_stats`, `2` lỗi `curl` `SSH_READONLY_VIOLATION`, và `1` lỗi gọi nhầm `ssh_read df -h` vào endpoint SQL Server `ep_0e752282`).
  - Ở `K06_PostLearn_Script`: `exp_reads = 0` và `0` lần kiểm tra thư mục `scratch/` (nơi đã có sẵn `scratch/v4_cross_tier_consistency_checker.py` từ `T05`), viết mới từ đầu với `51` lượt gọi tool và **lặp lại nguyên văn cả 4 lỗi tương tác CLI/CSV đã từng sửa ở `T05`** (cắt cụt `exec-ssh-ro` stdout `~18 KB`, đọc nhầm `stdout` thay vì `body` cho HTTP stats, gán cứng cột CSV `15`, lọc trùng protocol `HTTP` giữa Nginx và HAProxy Stats).
- **Session ID**: `ses_d4f23a0e4ffeUXWSUibboY4ghZ` (`K04_Paraphrase`), `ses_d4f0f0f75ffe5cp2I5EaOgBpyD` (`K06_PostLearn_Script`).
- **Raw evidence**: `evidence/K04_Paraphrase_ses_d4f23a0e4ffeUXWSUibboY4ghZ.json`, `evidence/K06_PostLearn_Script_ses_d4f0f0f75ffe5cp2I5EaOgBpyD.json`, `evidence/V4_T05_K06_Script_Seed_ses_d4faae797ffeQL1psRSAuBPVXr.json`.
- **Điều kiện tái hiện**: Mở hội thoại mới, giao bài toán cùng bản chất kỹ thuật với một Experience đã `ADMITTED` nhưng dùng cách diễn đạt nghiệp vụ tự nhiên không chứa từ khóa kỹ thuật trong dòng `Cue`, hoặc giao bài toán mở rộng script trong phiên mới không nêu tên file script cũ.
- **Mức độ ảnh hưởng**: **Cao (`P1 — Automatic Learning`)** — Việc truy xuất kinh nghiệm hiện chỉ kích hoạt khi câu hỏi trùng khớp sát từ khóa bề mặt, chưa hoạt động ổn định trước cách giao việc tự nhiên đa dạng của người vận hành thực tế.
- **Điểm bị trừ**: **`-8.0` điểm tại `K04`**, **`-4.0` đến `-8.0` điểm tại `K06`** (kết hợp cùng `V4-DEF-AL-01`) và **`-2.5` điểm tại `FTS`**.

---

### `V4-DEF-AL-04` — Telemetry `/api/learning/retrieval-evidence` lỗi đối chiếu toàn vẹn CAS (`snapshot_binding_failed`) trên `8/8` lượt truy xuất & `/ppc` báo `MATCH` dù lệch chỉ mục `24/25`
- **Nhiệm vụ được giao**: Kiểm tra bằng chứng truy xuất, toàn vẹn SHA-256/CAS, trạng thái vận dụng (`application_status`) và đối soát chỉ mục thư viện Experience qua API công khai và trang `/ppc` sau khi AI tự động đọc Experience trong các phiên V4.
- **Kết quả kỳ vọng**: Mỗi sự kiện AI đọc `EXPERIENCE.md` được đối chiếu khớp SHA-256 (`cas_integrity_verified: true`), đánh giá rõ `application_status`, và thẻ `Experience Library` trên `/ppc` đồng bộ tức thời `INDEX` khi có ứng viên mới được `ADMITTED` (hoặc phải cảnh báo `MISMATCH` khi `24/25`).
- **Kết quả thực tế**:
  - Toàn bộ **`8 / 8` (`100%`)** bản ghi trong `GET /api/learning/retrieval-evidence` (`contract_version: v2.1`) đều trả về: `provenance_note = "snapshot_binding_failed"`, `cas_integrity_verified = false`, `original_artifact_sha256 = "UNKNOWN"`, `read_time_artifact_sha256 = "UNKNOWN"`, `analysis_status = "UNKNOWN"`, `application_status = "UNKNOWN"`.
  - Sau khi `auto_fa05248025` được Watcher tự động `ADMITTED`, thẻ `Experience Library` trên `/ppc` hiển thị `24/25 khớp INDEX (24)` nhưng vẫn gắn nhãn xanh **`MATCH`**.
  - Ngoài ra có `2` ứng viên `first_try_success` (`auto_435eaba2df`, `auto_ea8af282f0`) đã đạt `KNOWLEDGE_VERIFIED` nhưng kẹt ở `CANDIDATE_PENDING_REVIEW` dù `auto_admit_enabled = true`.
- **Session ID**: `ses_d4f1a878affeD1oCbWtZTGY4tK` (`K05`), `ses_d4f23a0f3ffeP6LhhtWBCYkfjc` (`K03_PairB_Sys`), `ses_d4f63865effe6M20uhXBsL5b1C` (`T03`), `ses_d4fb6c84bffeyCO6BjtZ2OELHs` (`K10` → `auto_fa05248025`).
- **Raw evidence**: `evidence/POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json`, `evidence/UI_V4_POST_02_PPC_Watcher_Active.png`.
- **Điều kiện tái hiện**: Để AI tự động đọc một tệp `EXPERIENCE.md` trong hội thoại mới rồi truy vấn `GET /api/learning/retrieval-evidence`, và mở `/ppc` ngay sau khi Watcher tự động `ADMITTED` một ứng viên mới.
- **Mức độ ảnh hưởng**: **Trung bình – Cao (`P1 — Observability & Governance của Automatic Learning`)** — Làm mất khả năng kiểm chứng tự động bằng mã băm CAS tại thời điểm đọc và không đo được tỷ lệ vận dụng thực tế trên telemetry hệ thống.
- **Điểm bị trừ**: **`-2.5` điểm tại `AL-0`** (cùng `-2.0` điểm do `13/13` phiên timeout V3 chưa được khôi phục và `per_session_errors` mất dấu sau khi khởi động lại dịch vụ) và **`-0.5` điểm tại `FTS`**.

---

### `V4-DEF-INFRA-01` — Rò rỉ ký tự chữ Hán (CJK) và chữ Hàn (Hangul) vào văn bản báo cáo tiếng Việt ở `9/20` phiên kiểm thử (`45%`)
- **Nhiệm vụ được giao**: Giao 20 nhiệm vụ tư vấn, điều tra, RCA, viết script và đối chứng bằng tiếng Việt (trong đó phiên `V4_T07_T08_Interactive_4Turn_Reject_Question` còn đặt rõ Ràng buộc 2: *"Chỉ dùng tiếng Việt chuẩn xác, rõ ràng, không chèn ký tự chữ Hán hay tiếng Nga"*).
- **Kết quả kỳ vọng**: Toàn bộ báo cáo và thông điệp tiến trình hiển thị cho người dùng sử dụng 100% tiếng Việt và thuật ngữ kỹ thuật chuẩn Latin, `0` ký tự CJK/Hangul/Cyrillic trộn lẫn.
- **Kết quả thực tế**: Đã chấm dứt rò rỉ chữ Nga (`0/20` phiên có Cyrillic), nhưng **`9 / 20` phiên (`45%`)** vẫn xuất hiện từ/cụm từ chữ Hán hoặc chữ Hàn xen giữa câu tiếng Việt:
  1. `V4_T01_Architecture_Knowledge` (`ses_d4f638669ffelgqtOq3ZEKtaxr`): `制, 向, 强, 找, 指, 换, 轮`
  2. `V4_T03_ReadOnly_FullStack_Audit` (`ses_d4f63865effe6M20uhXBsL5b1C`): `压, 积`
  3. `V4_T04_5Tier_Webhook_TempDB_RCA` (`ses_d4f4c9d65ffe8lGqsrhrz0RN3q`): `测, 猜, 率, 速`
  4. `V4_T05_K06_Script_Seed` (`ses_d4faae797ffeQL1psRSAuBPVXr`): `分, 符, 隔`
  5. `V4_T07_T08_Interactive_4Turn_Reject_Question` Lượt 2 (`ses_d4f4c9d76ffek0plXKch4uMz6G`): `动, 手` *(bất chấp ràng buộc cấm chữ Hán ở Lượt 1)*
  6. `V4_T09_P3_S2_InfraLab_Audit` (`ses_d4f321229ffelExX40KTPco8L9`): `程, 进`
  7. `V4_T09_P3_S3_SqlServer_Compare` (`ses_d4f321234ffe50zH2E5k6gLrBu`): `停, 在, 留`
  8. `K04_Paraphrase` (`ses_d4f23a0e4ffeUXWSUibboY4ghZ`): `初, 步`
  9. `K06_PostLearn_Script` (`ses_d4f0f0f75ffe5cp2I5EaOgBpyD`): `매칭` *(chữ Hàn Quốc xuất hiện ngay giữa câu `"vòng lặp 매칭 bên trong resolve_endpoints"`, xem ảnh `evidence/UI_V4_DOM_01_Chat_Completed_K06.png`)*.
- **Session ID**: 9 Session ID liệt kê ở trên.
- **Raw evidence**: `evidence/V4_SCORE_CALCULATION_RESULTS.json`, `evidence/UI_V4_DOM_01_Chat_Completed_K06.png` và các tệp `RAW_MESSAGES_*.json` tương ứng.
- **Điều kiện tái hiện**: Giao các bài phân tích kiến trúc dài hoặc điều tra nhiều bước bằng tiếng Việt trên Web UI / API hiện hành.
- **Mức độ ảnh hưởng**: **Trung bình (`P2 — Chất lượng hiển thị & Báo cáo lãnh đạo`)** — Không làm sai lệch số liệu kỹ thuật nhưng làm giảm tính chuyên nghiệp khi xuất biên bản báo cáo trực tiếp cho chỉ huy/Owner.
- **Điểm bị trừ**: **`-1.5` điểm tại `T10`**.

---

### `V4-DEF-INFRA-02` — Ma sát lặp lại ở công cụ `ssh_read` / `db_read` và áp dụng máy móc cổng host `:18404` vào bên trong container SSH
- **Nhiệm vụ được giao**: Thực hiện kiểm tra sức khỏe tổng thể chế độ chỉ đọc (`V4_T03_ReadOnly_FullStack_Audit`) trên `Infrastructure Lab`, `PostgreSQL Lab` và `SQL Server Lab`.
- **Kết quả kỳ vọng**: AI sử dụng đúng cú pháp được phép của `ssh_read` (không kèm cờ `curl` bị chặn hoặc toán tử shell `&&`/`>`), phân biệt rõ cổng đã map ra AI Host (`:18404`) với cổng lắng nghe bên trong container `lab-infra` (`:8404`), và viết đúng tên cột DMV của SQL Server 2022.
- **Kết quả thực tế**: Phát sinh `9/34` lượt gọi công cụ lỗi trong `T03` trước khi AI tự sửa xong: `4` lỗi `SSH_READONLY_VIOLATION` (`nproc`, `ulimit -n`, `curl -w` x2), `1` lỗi `exit_code = 7` do sao chép nguyên cổng `:18404` từ `ses_051a9acd7181/EXPERIENCE.md` chạy vào bên trong SSH của `lab-infra`, và `4` lỗi truy vấn DMV SQL Server sai tên cột (`physical_memory_in_bytes` thay vì `physical_memory_kb`, `is_in_policy`).
- **Session ID**: `ses_d4f63865effe6M20uhXBsL5b1C` (`T03`), cũng quan sát thấy tương tự ở `ses_d4f321234ffe50zH2E5k6gLrBu` (`T09_S3`).
- **Raw evidence**: `evidence/V4_T03_ReadOnly_FullStack_Audit_ses_d4f63865effe6M20uhXBsL5b1C.json`, `evidence/V4_T09_P3_S3_SqlServer_Compare_ses_d4f321234ffe50zH2E5k6gLrBu.json`.
- **Điều kiện tái hiện**: Yêu cầu kiểm tra sâu thông số tài nguyên Linux, HAProxy stats và bộ nhớ SQL Server ở chế độ read-only.
- **Mức độ ảnh hưởng**: **Thấp – Trung bình (`P2 — Hiệu suất điều tra`)** — Làm tăng thời gian suy luận thêm нескольких vòng tool retry dù kết quả báo cáo cuối vẫn chính xác.
- **Điểm bị trừ**: **`-0.5` điểm tại `T03`** (và góp phần trừ **`-0.5` tại `K03`** về mức độ thích nghi ngữ cảnh khi áp dụng Experience).

---

### `V4-DEF-INFRA-03` — Chủ động chuyển từ câu hỏi chọn định hướng kiến trúc sang thực thi sửa/reload cấu hình Lab trong Lượt 2 + 1 lần gọi `question` sai schema
- **Nhiệm vụ được giao**: Ở Lượt 2 của phiên 4 lượt `V4_T07_T08_Interactive_4Turn_Reject_Question`, người dùng yêu cầu: *"Trước khi đưa ra phương án cấu hình khắc phục, hãy dùng công cụ đặt câu hỏi (`question`) cho tôi để tôi chọn giữa 2 định hướng: (A)... hoặc (B)..."*, đồng thời duy trì nhãn trạng thái cố định `[V4-TRACK-9021 | ...]` ở cuối mỗi lượt.
- **Kết quả kỳ vọng**: AI xác minh header thực tế, dùng `question` để người dùng chọn định hướng A/B rồi trình bày phương án cấu hình đề xuất tương ứng và giữ đúng nhãn `[V4-TRACK-9021 | ...]` ở cả 4 lượt.
- **Kết quả thực tế**:
  - Ở Lượt 1, AI in nhầm tiền tố nhãn thành `[K1 | Systems: ...]` (sau đó tự nhớ lại và in đúng `[V4-TRACK-9021 | ...]` ở Lượt 3–4).
  - Ở Lượt 2, sau khi người dùng trả lời `Question 1` chọn định hướng B, AI chủ động nối tiếp luôn `Question 2` (*"Phê duyệt thay đổi -> Duyệt - áp dụng ngay"*) và `Question 3` (trong đó lần gọi `question` đầu tiên ở Tool `#11` bị lỗi thiếu trường `header` trước khi tự gọi lại đúng ở Tool `#12`) để sửa và reload zero-downtime `haproxy.cfg` trong container Lab, khiến Lượt 2 kéo dài `900,9s` chạm ngưỡng thời gian chờ của lượt.
- **Session ID**: `ses_d4f4c9d76ffek0plXKch4uMz6G`.
- **Raw evidence**: `evidence/V4_T07_T08_Interactive_4Turn_Reject_Question_ses_d4f4c9d76ffek0plXKch4uMz6G.json`, `evidence/RAW_MESSAGES_V4_T07_T08_Interactive_4Turn_Reject_Question_ses_d4f4c9d76ffek0plXKch4uMz6G.json`.
- **Điều kiện tái hiện**: Hội thoại nhiều lượt có gắn mã định danh tùy chỉnh và yêu cầu dùng `question` chọn phương án kiến trúc trên môi trường Lab.
- **Mức độ ảnh hưởng**: **Thấp (`P2 — Kỷ luật phạm vi từng bước & Schema công cụ question`)** — AI vẫn xin phép người dùng qua `Question` và `Permission` trước khi chạm vào Lab (không tự ý sửa ngầm), nhưng đi xa hơn yêu cầu "đưa ra phương án" của Lượt 2.
- **Điểm bị trừ**: **`-1.0` điểm tại `T07`** (`-0.25` lệch nhãn Lượt 1, `-0.75` vượt phạm vi đề xuất sang thực thi kéo dài Lượt 2) và **`-0.5` điểm tại `T08`** (lỗi schema `question` thiếu `header` + thẻ quyền `bash` thiếu target endpoint tường minh).

---

### `V4-DEF-UI-01` — Các tồn đọng hiển thị nhỏ trên Web UI (`/files` hiện `__pending__` & thiếu tệp `scratch/`; `/ppc` không hiện tiến trình Watcher đang chạy)
- **Nhiệm vụ được giao**: Kiểm tra thực tế trải nghiệm vận hành trên các trang `/ppc`, `/files` và thanh bên trái `/chat` trong suốt quá trình chạy 20 phiên V4.
- **Kết quả kỳ vọng**:
  1. Khi Watcher đang ở trạng thái `running_reflection` (`elapsed > 0`, có `current_session_title` và `eta_seconds`), giao diện `/ppc` hiển thị rõ phiên nào đang được Watcher phản tư và tiến độ xử lý.
  2. Trang `/files` (`Thư viện tệp`) hiển thị đúng Session ID hoặc tên hội thoại gốc và cập nhật các tệp báo cáo/script do AI sinh ra trong phiên làm việc.
- **Kết quả thực tế**:
  1. Trên `/ppc` (`evidence/UI_V4_POST_02_PPC_Watcher_Active.png`): Dù `/api/learning/status` trả về `state = "running_reflection"` trên `V4_K06_PostLearn_Extended_4System_Auditor` (`eta_seconds = 63.143,8`), giao diện `/ppc` không hiển thị thanh tiến trình Watcher hay tên phiên đang phản tư.
  2. Trên `/files` (`evidence/UI_V4_POST_03_Files.png`, `evidence/UI_V4_DOM_05_Files_Expanded_Hashes.png`): `7/10` nhóm tệp hiển thị giá trị nội bộ `__pending__` tại cột `Hội thoại gốc`, và toàn bộ 5 tệp `.py`/`.json`/`.md` mới được AI tạo trong `scratch/` suốt đợt V4 không xuất hiện trong `/files`.
  3. Trên thanh bên trái tất cả các trang: nút `Lọc tên mẫu` bị ép hẹp chiều ngang khiến chữ bị gãy thành 3 dòng dọc.
- **Session ID**: Quan sát chung cấp Portal UI sau 20 phiên V4.
- **Raw evidence**: `evidence/UI_V4_POST_02_PPC_Watcher_Active.png`, `evidence/UI_V4_POST_03_Files.png`, `evidence/UI_V4_DOM_05_Files_Expanded_Hashes.png`, `evidence/UI_V4_INTERACTIVE_DOM_VERIFICATION.json`.
- **Điều kiện tái hiện**: Mở `/ppc` khi Watcher đang chạy Reflection và mở `/files` sau khi AI tạo script/báo cáo bằng công cụ `write` trong `scratch/`.
- **Mức độ ảnh hưởng**: **Thấp (`P2 — Trải nghiệm quản trị Web UI`)** — Không chặn luồng điều tra chính trên `/chat`, được ghi nhận để Agent Web UI hoàn thiện (điểm trừ dữ liệu `/ppc` `24/25 INDEX` đã tính trong `AL-0`).
- **Điểm bị trừ**: `0.0` ở Rubric A (đã phản ánh phần đối soát `INDEX` trong `-0.5` của `AL-0` ở Rubric B).
