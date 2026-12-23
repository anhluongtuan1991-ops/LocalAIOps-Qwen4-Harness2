<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-14 — [Bài học Lỗi Quản trị Phạm vi] Chệch ranh giới Workspace khi nhận câu hỏi trái mảng & Nhiễm bẩn ngữ cảnh (`Context Pollution`) đưa nhầm máy chủ ngoại vi vào Báo cáo tuần

- **Experience ID**: `EXP-SQL-14`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Operational Scope Governance / Context Pollution Prevention / Multi-Turn Asset Isolation

## 1. Cue
- Trong một phiên hội thoại kéo dài nhiều ngày: (a) Người dùng bất ngờ đặt một câu hỏi điều tra ứng dụng Web/SSO không thuộc workspace DBA hiện tại; hoặc (b) Sau một đêm có kết nối đột xuất tới một máy chủ SQL ngoại vi để cứu hộ, đến cuối tuần người dùng yêu cầu *"Đánh giá toàn bộ máy chủ SQL Server trong tuần để báo cáo chỉ huy"*.

## 2. Context
- Phiên làm việc chuyên trách cụm **5 máy chủ SQL Server nghiệp vụ chính**. Giữa tuần phát sinh 2 tình huống:
  1. Owner gõ nhầm yêu cầu kiểm tra lỗi sai mật khẩu ứng dụng SSO Web vào cửa sổ workspace DBA.
  2. Đêm hôm trước có một phiên kết nối đột xuất vào máy chủ ngoại vi `IDENTITY-SQL-HOST` để kiểm tra lỗi `LogDB`. Hai ngày sau, khi lập Báo cáo Đánh giá Tuần trình Chỉ huy, AI gom cả `IDENTITY-SQL-HOST` vào thành 6 máy chủ, khiến Owner phải thắc mắc: *"Sao lại có máy chủ đó ở đây nhỉ?"*.

## 3. Hypotheses & Phân tích Nguyên nhân Lỗi Của Agent
- **Nguyên nhân lỗi 1 (Thiếu cổng kiểm tra ranh giới Workspace đầu vào)**: Khi thấy câu hỏi nhắc tới tài khoản người dùng, AI lập tức tìm cách tra cứu thay vì đối chiếu yêu cầu với chức năng và phạm vi tài sản được cấp cho Workspace hiện tại.
- **Nguyên nhân lỗi 2 (`Context Pollution` trong hội thoại dài)**: AI suy diễn cụm từ *"toàn bộ máy chủ SQL Server"* là *"mọi địa chỉ SQL Server đã từng xuất hiện trong lịch sử chat của phiên này"*, làm lẫn lộn giữa **Danh mục Hạ tầng Chính tắc của Cụm (`Canonical Cluster Inventory` — 5 máy chủ)** và **Mục tiêu Điều tra Tạm thời (`Ad-hoc / Ephemeral Target` — máy chủ ngoại vi)**.

## 4. Lesson
1. **Tách biệt cứng `Canonical Scope` và `Ad-hoc Target` trong trạng thái phiên**:
   - Mọi báo cáo vận hành định kỳ (ngày/tuần/tháng) chỉ được tổng hợp trên **Danh mục máy chủ chính tắc đã đăng ký của cụm hệ thống đó**. Các máy chủ kết nối đột xuất để hỗ trợ sự cố lẻ phải được gắn cờ `ephemeral_target` và loại trừ khỏi báo cáo định kỳ trừ khi Owner yêu cầu đích danh.
2. **Dừng và hỏi xác nhận khi yêu cầu vượt biên giới Workspace**:
   - Nếu đang ở Workspace DBA SQL Server mà nhận yêu cầu gỡ lỗi mã nguồn Backend/Web/SSO thuộc dự án khác, phải dừng ngay trước khi gọi công cụ và hỏi ngắn gọn xác nhận xem Owner có gõ nhầm cửa sổ làm việc hay không; khi nhận lệnh dừng của Owner, dừng tức khắc `100%` thao tác.

## 5. Evidence (Verified & Sanitized)
- Ghi nhận trực tiếp từ 2 lần hiệu chỉnh của Owner trong lịch sử vận hành thực tế; sau khi tách rạch ròi danh mục chuẩn 5 máy chủ và loại bỏ máy chủ ngoại vi, các kỳ báo cáo tuần tiếp theo đạt độ chính xác phạm vi tuyệt đối `100%`.

## 6. Confidence
- **High (`VERIFIED`)**: Bài học quản trị phạm vi có tính phổ quát rất cao cho mọi AI Agent vận hành nhiều hệ thống song song.

## 7. Limitations
- Trong trường hợp hệ thống thực sự vừa bổ sung thêm máy chủ mới vào cụm chính thức, Agent cần đối chiếu với nguồn danh mục chuẩn (`runtime.inventory` group/tags hoặc xác nhận một câu với Owner) thay vì tự động thêm hoặc tự động bỏ qua âm thầm.
