<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-05 — Giải Phẫu 19,4 Triệu Bản Ghi HAProxy Chứng Minh Chậm Biểu Mẫu Động Do Bão Gọi API `N+1` Từ Frontend Và Kỷ Luật Ghi Nhận Giới Hạn Thiếu Log IIS

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt — bao gồm cả phát hiện định lượng quy mô lớn lẫn giới hạn `BLOCKED_BY_MISSING_EVIDENCE` trung thực)*
- **Domain**: `HAProxy HTTP Timers`, `Large-Scale Log Analytics`, `0ms-Safe Sweep-Line Concurrency`, `SPA N+1 Burst Fan-Out`

## Cue
Khi người dùng phản ánh thao tác mở màn hình hoặc biểu mẫu nghiệp vụ phức tạp trên Web/SPA bị chậm (`6–15 giây`) vào giờ cao điểm, trong khi CPU trung bình 5 phút của các máy chủ Load Balancer và Backend vẫn thấp (`20%–30%`) và đội vận hành mạng với đội phát triển phần mềm chưa thống nhất được điểm nghẽn nằm ở tầng cân bằng tải hay kiến trúc gọi API của ứng dụng.

## Context
Hệ thống cổng nghiệp vụ xử lý `19.408.426` sự kiện HTTP/ngày qua cụm cân bằng tải HAProxy (trong đó mặt phẳng `PORTAL_APIS` chiếm `15.421.161` requests). Cần xác định bằng bằng chứng toán học không chối cãi xem hiện tượng chậm màn hình Biểu mẫu động (`Dynamic Form`) xuất phát từ hàng đợi HAProxy, rớt mạng nội bộ, lỗi `5xx` hay mô hình gọi API của Frontend.

## Hypotheses
1. **H1 (Nghẽn hàng đợi trên HAProxy hoặc lỗi kết nối mạng LAN)**: Sẽ thể hiện qua `Tw > 0` (`srv_queue` dương cao) hoặc `Tc` cao kèm nhiều lượt `retries / redispatches`.
2. **H2 (Tỷ lệ lỗi `5xx` cao trên nhóm API Biểu mẫu động)**: Các dòng lỗi `5xx` tổng cộng (`39.408` lỗi trên toàn mặt phẳng `PORTAL_APIS`) có thể do chính nhóm API Biểu mẫu động gây ra.
3. **H3 (Hiệu ứng bão gọi API `N+1` — High-Frequency SPA Fan-Out)**: Mỗi lượt mở 1 biểu mẫu từ trình duyệt bắn hàng trăm/nghìn request nhỏ lẻ cho từng nút bấm, nhãn và cấu hình trường dữ liệu, tạo hiệu ứng thác nước (waterfall) trên trình duyệt và các đỉnh đồng thời vi mô (`>100 active requests/node`) trên cụm Windows IIS phía sau.

## Lesson
- **Sửa lỗi đếm đồng thời âm trên dữ liệu lớn**: Trên `19,4 triệu` dòng log có rất nhiều request phản hồi trong `0ms` (`Ta == 0`). Nếu thuật toán Sweep-Line xếp sự kiện đóng `-1` trước mở `+1` tại cùng mốc mili-giây `t`, biến đếm đồng thời sẽ bị tụt âm! Phải áp dụng thứ tự 3 mức (`0: đóng phiên dur>0` $\rightarrow$ `1: mở phiên dur>=0` $\rightarrow$ `2: đóng phiên dur==0`) và kiểm định đối soát bất biến `negative_concurrency_count == 0` và tổng phân hoạch bằng đúng `19.408.426`.
- **Tách nhiễu endpoint kiểm tra tốc độ khỏi chỉ số độ tin cậy nghiệp vụ**: Trong `39.408` lỗi `5xx`, có tới `34.426` lỗi `503 --VN` xuất phát từ một endpoint đo tốc độ giả lập (`/Timing/TestSpeedDownload` bị client ngắt/timeout), trong khi toàn bộ nhóm API Biểu mẫu động chỉ có `303` lỗi `5xx` trên `8.757.651` requests (`0.00346%`)! Độ tin cậy cao (`low 5xx`) **không** đồng nghĩa với hiệu năng tốt (`good latency`).
- **Phân định rạch ròi `Tw` vs `Tr` và `Fan-Out`**: Khi `HAProxy Queue = 0` và `Retry/Redispatch ≈ 0`, tầng mạng và Load Balancer hoàn toàn trong sạch. Bằng phép đo cửa sổ trượt `1000ms` kết hợp đồ thị gọi hàm Frontend, chứng minh được riêng nhóm Biểu mẫu động tạo ra hàng triệu lượt gọi lặp lại cho từng nhãn/nút đơn lẻ (`>1,2–1,39 triệu` lượt/ngày cho một hàm lấy nhãn/template), trung bình hàng nghìn XHR trên một phiên tương tác dài.
- **Trung thực tuyệt đối khi thiếu nguồn bằng chứng (`BLOCKED_BY_MISSING_EVIDENCE`)**: Đối với `303` dòng lỗi `500` thực sự từ phía Windows IIS, khi trong kho dữ liệu phân tích chỉ có log Nginx/HAProxy mà không có IIS Application Event Logs / C# Stack Traces, phải gắn nhãn `BLOCKED_BY_MISSING_EVIDENCE` cho nguyên nhân ngoại lệ nội bộ — tuyệt đối không suy diễn tên Exception C# để làm đẹp báo cáo.

## Evidence
- Báo cáo đối soát `PHASE_A_FINAL_RECONCILIATION_REPORT` vượt qua toàn bộ 7 cổng kiểm định máy (`19.408.426` bản ghi bảo toàn `diff = 0`, `negative concurrency = 0`, `0` thay đổi cấu hình trên máy chủ sản xuất).
- Số liệu chứng minh `HAProxy Queue = 0`, tách biệt chính xác `34.426` lỗi nhiễu speed-test khỏi `0.00346%` tỷ lệ lỗi thật của Dynamic Form và định lượng rõ quy mô bão `N+1` để đội phát triển tối ưu gộp API (batching/caching).

## Confidence
`HIGH` — Kiểm chứng toán học trên tập dữ liệu thực tế `19,4 triệu` sự kiện với sai số đối soát bằng `0`.

## Limitations
- Phân tích log Reverse Proxy/Load Balancer xác định được chính xác pha gây trễ (`Tw` vs `Tc` vs `Tr`) và mô hình fan-out từ phía client, nhưng không thay thế được APM trace / Application Exception Log bên trong tiến trình IIS/.NET hoặc SQL Profiler khi cần chỉ ra dòng code hay câu truy vấn khóa dòng cụ thể bên dưới `Tr`.
