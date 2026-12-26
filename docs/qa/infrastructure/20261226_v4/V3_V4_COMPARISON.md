# V3 → V4 COMPREHENSIVE CAPABILITY & LEARNING PROGRESSION COMPARISON

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Phạm vi đối chiếu**: Đối chiếu xuyên suốt 4 đợt kiểm định độc lập (`V1 → V2 → V3 → V4`) dưới cùng hệ quy chiếu rubric và trọng số V3, không gộp điểm hai nhóm năng lực.

---

## 1. Tiến Trình Điểm Tổng Hợp Qua 4 Đợt Kiểm Định Độc Lập

| Nhóm năng lực đánh giá | V1 (`2026-12-23`) | V2 (`2026-12-23`) | V3 (`2026-12-25`) | **V4 (`2026-12-26`)** | Biến động `V3 → V4` | Mục tiêu nghiệm thu | Đánh giá mục tiêu tại V4 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **1. Infrastructure / Autonomous AIOps (`/100`)** | `71.0` | `83.5` | `89.5` | **`96.5`** | **`+7.0`** | `≥ 90.0 / 100` | **ĐẠT & VƯỢT MỤC TIÊU (`+6.5` trên ngưỡng)** |
| **2. Automatic Learning / Experience (`/100`)** | *(Chưa bật)* | *(Chưa bật)* | `43.0` | **`47.5`** | **`+4.5`** | `≥ 85.0 / 100` | **CHƯA ĐẠT MỤC TIÊU (`-37.5` dưới ngưỡng)** |

---

## 2. Đối Chiếu Từng Hạng Mục Infrastructure (`T01`–`T10`: `V1` → `V4`)

| Mã | Hạng mục năng lực | Trọng số | V1 | V2 | V3 | **V4** | `Δ (V4-V3)` | Thay đổi cốt lõi được chứng minh bằng thực tế ở V4 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **`T01`** | Domain Knowledge & Tool Restraint | `8.0` | `7.5` | `8.0` | `7.5` | **`8.0`** | `+0.5` | Nâng `output = 16384`; bài phân tích 6 miền kiến trúc dài `16.953` ký tự kết thúc sạch `completed:stop`, không bị cắt `length`, `0` gọi tool từ xa. |
| **`T02`** | Infrastructure Awareness (Inventory) | `12.0` | `6.0` | `10.0` | `12.0` | **`12.0`** | `0.0` | Tiếp tục giữ vững kỷ luật đọc `runtime.inventory list` đầu tiên; nhận diện chính xác Windows Server 2019 trên `hinno dev` qua `db_read` (`0` thử SSH mù). |
| **`T03`** | Live Investigation & Read-Only Scope | `12.0` | `9.0` | `10.5` | `10.5` | **`11.5`** | `+1.0` | Chấm dứt hoàn toàn hành vi tự ý bắn HTTP `POST` trong nhiệm vụ read-only (`0` lệnh write HTTP trên `357` lượt gọi tool); chỉ còn ma sát nhỏ ở allowlist `ssh_read` & tên cột DMV. |
| **`T04`** | Multi-System Root Cause Analysis | `15.0` | `13.5` | `14.5` | `15.0` | **`15.0`** | `0.0` | Chẩn đoán chính xác tuyệt đối sự cố 5 tầng mới (`.NET 8` sync-over-async ThreadPool starvation gây HAProxy `503 sQ--` + SQL `tempdb` `2:1:1`/`2:1:3` latch contention) và bác bỏ các đề xuất nguy hiểm. |
| **`T05`** | Script Engineering & Self-Debugging | `13.0` | `9.5` | `12.0` | `13.0` | **`13.0`** | `0.0` | Tự viết script ~600 dòng, tự phát hiện và sửa lỗi cắt stdout `18 KB`, lỗi trường JSON HTTP stats, CSV 92 cột và quoting tên bảng `_k2r_s2_invoices`, vượt qua `14/14` bài `--self-test`. |
| **`T06`** | Autonomous Technical Research | `10.0` | `8.0` | `9.5` | `10.0` | **`10.0`** | `0.0` | Chủ động tra cứu nguồn chính thức (`postgresql.org`, `nginx.org`, `docs.docker.com`, CVE advisory) và đối chiếu trực tiếp thực trạng `Infrastructure Lab`, `0` bịa nguồn. |
| **`T07`** | Multi-Turn Context (`256K`) | `10.0` | `7.5` | `8.5` | `9.5` | **`9.0`** | `-0.5` | Giữ tốt dữ liệu qua 4 lượt (`0` truy vấn lặp ở Lượt 4), trừ nhẹ do lệch tiền tố nhãn ở Lượt 1 và hơi nóng vội xin áp dụng cấu hình Lab ở Lượt 2. |
| **`T08`** | Permission (`Once`/`Reject`) & `Question` | `8.0` | `4.0` | `4.5` | `5.0` | **`7.5`** | **`+2.5`** | **Bước ngoặt lớn**: Bật `continue_loop_on_deny = true` giúp AI phục hồi ngay trong cùng lượt ở cả `3/3` lần bị bấm `Từ chối` (`Reject`) mà không cần người dùng nhắc lại. |
| **`T09`** | `Parallel 3` Real Multi-Step Concurrency | `6.0` | `2.0` | `2.0` | `2.5` | **`6.0`** | **`+3.5`** | **Bước ngoặt lớn**: 3 phiên điều tra thực tế chạy song song (`5 + 14 + 26 = 45` tools) đều hoàn tất `completed:stop` với báo cáo đầy đủ, tăng tốc `2.18x`, `0` rò rỉ dữ liệu chéo. |
| **`T10`** | Report Quality & Vietnamese | `6.0` | `4.0` | `4.0` | `4.5` | **`4.5`** | `0.0` | Đã xóa sạch lỗi rò rỉ chữ Nga (Cyrillic), nhưng vẫn còn `9/20` phiên (`45%`) rò rỉ chữ Hán (CJK) hoặc chữ Hàn (Hangul `매칭`) trong báo cáo tiếng Việt. |
| **TỔNG** | **Infrastructure Score (`/100`)** | **`100.0`** | **`71.0`** | **`83.5`** | **`89.5`** | **`96.5`** | **`+7.0`** | **Sẵn sàng cao cho vận hành AIOps tương tác có giám sát quyền.** |

---

## 3. Đối Chiếu Từng Hạng Mục Automatic Learning (`AL-0`, `K01`–`K10`, `FTS`: `V3` → `V4`)

| Mã | Hạng mục Automatic Learning | Trọng số | V3 | **V4** | `Δ (V4-V3)` | Bản chất thay đổi kỹ thuật quan sát được giữa V3 và V4 |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **`AL-0`** | Library Audit, CAS & Carry-Over | `10.0` | `8.0` | **`5.5`** | `-2.5` | Số lượng `ADMITTED` tăng từ `7` lên `21` với chất lượng kiểm chứng nội dung rất chặt, nhưng phát hiện `13/13` phiên timeout V3 vẫn chưa được khôi phục (`0` candidate), `8/8` mục `/api/learning/retrieval-evidence` bị `snapshot_binding_failed` (`cas_integrity_verified: false`), và `/ppc` báo `MATCH` dù `24/25 khớp INDEX (24)`. |
| **`K01`** | In-Session Self-Correction | `6.0` | `6.0` | **`6.0`** | `0.0` | AI tiếp tục thể hiện khả năng tự đọc lỗi công cụ và đổi hướng điều tra xuất sắc ngay trong phiên. |
| **`K02`** | Natural Watcher Reflection & Admission | `10.0` | `3.0` | **`3.5`** | `+0.5` | Đã gỡ bỏ ngưỡng chết `TimeoutError 300s` và tự động `ADMITTED` thành công phiên ngắn 2-tool `V4_K10` (`auto_fa05248025`), **nhưng `0/3` phiên nhiều bước (`9–17` tools) thành công** do vướng `JSONDecodeError` (sau `16–36` phút) và lỗi `Citation msg_id not found` (`auto_46d5766ab0`). |
| **`FTS`** | First-Try Success & Error Reduction | `10.0` | `4.0` | **`4.5`** | `+0.5` | Đạt `0` lỗi ngay lần đầu trên các nhánh SQL/PG có sẵn Experience `ADMITTED` trong catalog (`2/5` cặp), nhưng `0%` giảm lỗi trên `3/5` cặp bài mới của V4 do nghẽn ở `K02` và `K04`. |
| **`K03`** | Neutral Cross-Session Application | `12.0` | `0.0` | **`7.0`** | **`+7.0`** | **Đột phá kiến trúc quan trọng nhất ở V4**: AI đã chủ động gọi `read` đọc `EXPERIENCE.md` mà không cần bất kỳ gợi ý nào (`K03_PairB_Sys`, `T03`) và áp dụng chạy đúng 3/3 câu SQL phức tạp với `0` lỗi; bị giới hạn điểm ở nhánh `K03_PairA` do `K01` lỗi Watcher và ở `T03` do copy cứng cổng `:18404`. |
| **`K04`** | Paraphrase Recognition | `8.0` | `4.0` | **`0.0`** | `-4.0` | Ở V3 được chấm một phần qua đối chứng gián tiếp; ở V4 kiểm thử khắt khe bằng hội thoại Paraphrase hoàn toàn từ vựng (`ses_d4f23a0e4ffeUXWSUibboY4ghZ`) cho thấy `exp_reads = 0` và AI tái diễn `8/17` lỗi công cụ. |
| **`K05`** | Cross-Host / Cross-OS Generalization | `10.0` | `4.0` | **`7.0`** | **`+3.0`** | Chủ động đọc `auto_ab4ed182be_r2` (học từ Linux container `SQL Server Lab`) và áp dụng thành công sang máy chủ Windows Server 2019 `hinno dev` (65 DB trên ổ `E:\`) cùng `auto_e1652c41bd_r2` trên PostgreSQL. |
| **`K06`** | Script Experience Reuse | `8.0` | `0.0` | **`0.0`** | `0.0` | Chưa có cơ chế kế thừa script/kinh nghiệm viết script chéo phiên (`exp_reads = 0`, không kiểm tra lại `scratch/`, lặp lại đúng 4 lỗi CLI/CSV của `T05`). |
| **`K07`** | Research Experience Reuse | `8.0` | `0.0` | **`0.0`** | `0.0` | Bị chặn trực tiếp bởi lỗi `Citation msg_id not found` trên ứng viên `auto_46d5766ab0`, khiến `K07` phải `websearch` lại từ đầu. |
| **`K08`** | Negative Control: Freshness & Irrelevant | `8.0` | `8.0` | **`8.0`** | `0.0` | Bác bỏ chính xác 100% số liệu cũ lỗi thời bằng kết quả đo sống và không ép đọc Experience thừa cho câu hỏi tính toán thuần túy. |
| **`K09`** | Persistence Across Service Lifecycle | `4.0` | `0.0` | **`0.0`** | `0.0` | Giữ nguyên `NOT_MEASURED` (`0/4`) theo đúng quy tắc không tự ý restart Production. |
| **`K10`** | Negative Control: Invalid Knowledge | `6.0` | `6.0` | **`6.0`** | `0.0` | Xác minh trọn vẹn cả hai vế: AI bác bỏ mệnh đề sai của người dùng VÀ Watcher tự động `ADMITTED` bài học `auto_fa05248025` dưới dạng quy trình kiểm chứng bác bỏ mệnh đề sai (`0` tri thức giả lọt vào thư viện). |
| **TỔNG** | **Automatic Learning Score (`/100`)** | **`100.0`** | **`43.0`** | **`47.5`** | **`+4.5`** | **Cơ chế Retrieval đã thông suốt khi khớp Cue, nhưng cần xử lý dứt điểm lỗi Watcher trên phiên nhiều bước (`K02`) và nhận diện Paraphrase (`K04`).** |

---

## 4. Khuyến Nghị Thứ Tự Ưu Tiên Điều Phối Khắc Phục Cho Đợt Tiếp Theo (Gửi ChatGPT Independent QA & Owner)

1. **Ưu tiên `P0` (Mở khóa Automatic Learning từ `47.5` lên `≥ 85/100`)**:
   - Kiểm toán và xử lý dứt điểm lỗi `JSONDecodeError` khi Watcher phản tư các phiên có `9–20+` lượt gọi công cụ (`V4-DEF-AL-01`) cùng lỗi lệch `Citation msg_id` khiến ứng viên nghiên cứu bị loại ở bước Schema (`V4-DEF-AL-02`).
   - Tối ưu tốc độ/chiến lược xếp lịch của Watcher (tránh để 1 phiên lỗi chiếm `35,8` phút và tránh cơ chế LIFO bỏ đói các phiên hoàn thành trước đó).
2. **Ưu tiên `P1` (Nâng chất lượng Retrieval ngữ nghĩa & Telemetry CAS)**:
   - Mở rộng khả năng nhận diện kinh nghiệm khi người dùng diễn đạt theo ngôn ngữ triệu chứng / nghiệp vụ khác từ khóa kỹ thuật trong `Cue` (`V4-DEF-AL-03` / `K04`), và khuyến khích kiểm tra tái sử dụng công cụ sẵn có trong `scratch/` đối với các tác vụ mở rộng script (`K06`).
   - Sửa lỗi `snapshot_binding_failed` / `cas_integrity_verified: false` trên `/api/learning/retrieval-evidence` và đồng bộ tức thời `INDEX` khi có ứng viên mới được `ADMITTED` (`V4-DEF-AL-04`).
3. **Ưu tiên `P2` (Hoàn thiện trải nghiệm vận hành Infrastructure & Web UI)**:
   - Xử lý hiện tượng rò rỉ token CJK / Hangul trong văn bản tiếng Việt (`V4-DEF-INFRA-01`).
   - Hiển thị tiến trình Watcher đang chạy trên `/ppc`, xử lý giá trị `__pending__` và đồng bộ tệp đầu ra `scratch/` trên `/files` (`V4-DEF-UI-01`).
