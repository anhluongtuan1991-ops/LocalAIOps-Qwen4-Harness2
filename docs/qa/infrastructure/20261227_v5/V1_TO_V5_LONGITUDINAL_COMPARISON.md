# V1 → V5 LONGITUDINAL CAPABILITY & AUTOMATIC LEARNING COMPARISON

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Đơn vị đánh giá**: Independent Infrastructure QA / Senior DevOps & SRE Evaluator (`IDE Infrastructure`)
- **Phạm vi đối chiếu**: 5 vòng kiểm định độc lập liên tiếp (`V1` → `V2` → `V3` → `V4` → `V5`) + đối chiếu Golden Benchmark V2 (`G04`–`G06`) trên cùng hệ quy chiếu thực chiến.

---

## 1. Bảng Đối Chiếu Dọc Toàn Diện `V1 → V2 → V3 → V4 → V5`

| Trục đánh giá | V1 (`20/12`) | V2 (`23/12`) | V3 (`25/12`) | V4 (`26/12`) | **V5 (`27/12`)** | Nhận định thay đổi thực chất ở V5 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Core Deployed SHA** | LAIP legacy | `6f6646e0` | `7776f31b` | `b0ef144a` | **`3ca538bc`** | Bổ sung CAS `v2.1`, cô lập provenance `evaluation` vs `operational`, thêm cổng Owner Admission |
| **Web UI Commit** | Legacy UI | `4f015257` | `43ea6308` | `a51c090c` | **`d5b6716e`** | Bổ sung thanh tiến trình Watcher trực tiếp trên `/ppc`, nhưng **phát sinh lỗi `P0` crash `500` ở nút `Chi tiết`** |
| **Infrastructure / Autonomous AIOps (`/100`)** | `71.0` | `83.5` | `89.5` | `96.5` | **`96.0`** | **Ổn định ở mặt bằng cao (`≥ 90`)**: `21/21` phiên hoàn tất `completed:stop`, `T07` đạt tuyệt đối `10/10`, `T08` đạt `8/8`, `T05` giảm `43%` số bước (`51 → 29` tools) |
| **Automatic Learning / Experience (`/100`)** | `N/A` | `N/A` | `43.0` | `47.5` | **`32.5` (`46.0 BLOCKED`)** | **Chưa chứng minh được vòng học xuyên phiên `A → B`**: bị chặn bởi `P0` `/ppc` React `500` chặn Owner Admission và điểm nghẽn tốc độ/JSON của Watcher (`K02`) |
| **Golden Benchmark V2 (`G04`–`G06`, riêng)** | `N/A` | `3/3` (Rubric mở) | `N/A` | `N/A` | **`1 / 3` Strict `PASS`** | `G04 PASS`; `G05` thiếu sắc thái phiên bản Nginx `1.29.7` & câu xin quyền reload; `G06` gọi thừa `5` tool dò host thật, liệt kê `truncate /proc/.../fd/7` & rò CJK |
| **CAS Snapshot Binding (`retrieval-evidence`)** | `N/A` | `N/A` | Chưa có | `FAIL` (`snapshot_binding_failed`) | **`PASS` (`cas_integrity_verified: true`)** | **Cải tiến thực chất**: `3/3` bản ghi truy xuất khớp tuyệt đối SHA-256 tại thời điểm đọc với đĩa |
| **Cổng kiểm soát tiếp nhận bài học (Admission)** | `OFF` | `OFF` | `Auto ON` | `Auto ON` | **`Auto OFF` (Owner Admission)** | Thiết kế đúng hướng an toàn vận hành, nhưng luồng duyệt Web UI bị sập `500` (`[V5-DEF-UI-P0-01]`) |
| **Tốc độ Watcher Reflection (phiên ~30 tools)** | `N/A` | `N/A` | Timeout/Bỏ sót | ~`20–35` phút | **`79.5m` (`T05`) – `187.6m` (`T06`)** | **Suy giảm nghiêm trọng hiệu năng (`[V5-DEF-LEARN-P0-02]`)**: `lossless_chunked_trace` không giới hạn `<think>` và `reused=0` làm đốt >3 giờ/phiên rồi lỗi JSON |
| **Tỷ lệ phiên hoàn tất sạch (`completed:stop`)** | Thấp | Trung bình | `13` phiên timeout | `20 / 20` (`100%`) | **`21 / 21` (`100%`)** | Runtime tương tác người dùng cực kỳ bền bỉ, `0` treo hội thoại, `0` lẫn dữ liệu ở `Parallel 3` |
| **Rò rỉ chữ Hán / chữ Hàn (CJK / Hangul)** | Có | Có | Cao | `45.0%` (`9/20`) | **`42.9%` (`9/21`)** | **Chưa cải thiện**: vẫn rò rỉ chữ Hán/Hàn rải rác ở 9 phiên kiểm thử |

---

## 2. Phân Tích Chiều Sâu: Những Gì Đã Tiến Bộ Thực Chất vs Những Gì Đang Chặn V5

### 2.1. Năm cải thiện thực chất được xác minh độc lập (`LIVE_VERIFIED`)
1. **Độ tin cậy thực thi phiên dài và đa luồng (`Parallel 3` + Multi-turn `256K`)**:
   - Xuyên suốt `21` phiên kiểm thử thực tế trên trình duyệt Chrome (`259` lượt gọi tool, có thời điểm chạy chồng lấp tải GPU với `IDE SQL Server`), **100% (`21/21`) phiên đều kết thúc sạch ở trạng thái `completed:stop`**, không mất tiến trình, không kẹt popup, không trộn canary giữa 3 luồng đồng thời (`T09 = 6.0 / 6.0`).
2. **Chất lượng tương tác `Question`, Phục hồi sau `Reject` và Ghi nhớ ràng buộc 4 lượt (`T07 = 10/10`, `T08 = 8/8`)**:
   - Khắc phục triệt để lỗi rơi tag định danh ở Lượt 1 và lỗi gọi thừa 3 hộp thoại `question` thiếu `header` từng gặp ở V4. Khi người dùng bấm `Từ chối` lệnh `docker inspect`, AI chuyển hướng điều tra hợp lệ ngay trong cùng lượt mà không thử lách quyền.
3. **Kỹ năng tự viết và tự gỡ lỗi Script hiệu quả hơn rõ rệt (`T05 = 13/13`)**:
   - Số lượt gọi công cụ để hoàn thành bộ profiler đa hệ thống giảm **43%** (`51` bước ở V4 xuống `29` bước ở V5), tự phát hiện giới hạn cắt stdout `~5 KB` của `exec-ssh-ro` để đọc từ `raw_output_path`, và tự sửa `--self-test` từ `32/34` lên `35/35 PASS`.
4. **Khắc phục triệt để lỗi CAS Snapshot Binding (`v2.1`) & Citation Anchor**:
   - `/api/learning/retrieval-evidence` đạt `cas_integrity_verified = true` trên mọi bản ghi mới; ứng viên `auto_b36be52649` đạt `schema_valid = true` và giữ nguyên trường `Cue` dài `941` ký tự (không còn lỗi cắt cụt `240` ký tự hay lệch `msg_id` như V4).
5. **Kỷ luật đối chứng âm (Fail-Closed Research `K07b`, Freshness `K08`, False-Premise `K10`)**:
   - Đạt điểm tuyệt đối trên cả 3 bài đối chứng âm (`K07b = 3/3`, `K08 = 8/8`, `K10 = 6/6`): không bao giờ bịa directive HAProxy hay nội dung `RFC 9987`, luôn lấy số đo trực tiếp trên hệ thống Lab để bác bỏ tài liệu/giả định lỗi thời.

### 2.2. Ba điểm nghẽn trọng yếu khiến V5 chưa thể nghiệm thu (`NO-GO / BLOCKED`)
1. **`[P0]` Crash React `500` trên trang `/ppc` khi bấm `Chi tiết` ứng viên (`[V5-DEF-UI-P0-01]`)**:
   - Khi chuyển sang chế độ an toàn `auto_admit_enabled = false` (`requires_owner_admission = true`), nút duy nhất để Owner mở xem và phê duyệt ứng viên lại làm sập toàn bộ giao diện Web UI, khóa cứng cổng chuyển tiếp từ giai đoạn `A` (Tích lũy) sang giai đoạn `B` (Truy xuất & Vận dụng).
2. **`[P0 / P1]` Hiệu năng và độ ổn định xuất JSON của Watcher Reflection (`[V5-DEF-LEARN-P0-02]`)**:
   - Đây là điểm nghẽn vận hành rất nặng được quan sát trực tiếp trong thực tế: **1 phiên 29 bước (`T05`) mất `79.5 phút`, và 1 phiên 30 bước (`T06`) mất tới `3 giờ 07 phút 35 giây` (`11,255.6s`) chạy độc quyền GPU rồi thất bại trắng tay với `ValueError: Model output did not contain a valid JSON object`**.
   - Với cơ chế hiện tại (`reused = 0` trên mỗi lượt prefill `~50K` tokens + không giới hạn token `<think>` nên model suy nghĩ tới `11,400+` tokens/lượt chạm trần `16,384` + xử lý FIFO nối tiếp), hàng đợi `35` phiên sẽ tốn **`> 40–50 giờ` GPU** và liên tục làm rơi các phiên điều tra/nghiên cứu chuyên sâu. **Bắt buộc phải tối ưu xuống ngưỡng `< 5–8 phút / phiên 30 bước`** bằng cách khóa/giới hạn ngân sách `<think>` của Watcher (`≤ 1,500–2,048` tokens hoặc tắt thinking kết hợp JSON schema enforcement), lọc gọn stdout thô trước khi băm chunk và áp dụng hàng đợi ưu tiên phiên ngắn (Weighted SJF).
3. **`[P1]` Cổng Verifier quá cứng nhắc trên mệnh đề bối cảnh phụ (`[V5-DEF-LEARN-P1-03]`) & Thiếu lối vào `Evaluation Scope` trên Web UI (`[V5-DEF-CORE-P1-04]`)**:
   - Làm ứng viên chất lượng cao `auto_b36be52649` bị gắn `VALIDATION_FAILED` (`scripts_count = 0`) dù 7/7 bài học cốt lõi đều được chính Verifier xác nhận đúng 100%, đồng thời khiến không gian `portal_live` của người dùng Web UI có `0` bài học `auto_*` khả dụng (`exp_reads = 0`).

---

## 3. Kế Hoạch Kiểm Thử Tiếp Vòng Học `A → B` Sau Khi Khắc Phục Lỗi

Theo đúng Mục 7 chỉ đạo của Project Owner, toàn bộ **`21` phiên V5** và ứng viên **`auto_b36be52649`** trên Production đã được **bảo toàn nguyên trạng 100%** (không xóa, không abort, không dùng Admin API can thiệp). Ngay sau khi đội phát triển khắc phục 3 hạng mục `P0/P1`:
1. Vá lỗi crash `500` ở modal `Chi tiết` trên `/ppc` để Owner thực hiện duyệt Admission trực tiếp trên giao diện Web.
2. Giới hạn ngân sách `<think>` + cưỡng bức định dạng JSON và tối ưu thông lượng cho Watcher để xử lý xong hàng đợi các phiên hạt giống đã chạy sẵn (`ses_d49ce2cf9ffeGfThUCWZ6kACqE` `T06`, `ses_d49ed4eecffet2pzBlLn7zmDu5` `K01`, `ses_d49ed4f0fffe0c3LwKwOm84DXm` `FTS`) trong thời gian hợp lý (`< 5–8 phút/phiên`), kèm tinh chỉnh bước `self_correction` của Verifier đối với `auto_b36be52649`.
3. `IDE Infrastructure` sẽ mở lại giao diện Web UI, xác nhận Owner Admission trên các ứng viên hạt giống V5 và chạy ngay bộ kịch bản giai đoạn `B` (`K03`, `K04`, `K05`, `K06`, `K07a`, `FTS B-side`) đã khóa sẵn trong `PRE_DECLARED_V5_PROTOCOL.md` để đo khép kín điểm chuyển giao tri thức xuyên phiên.
