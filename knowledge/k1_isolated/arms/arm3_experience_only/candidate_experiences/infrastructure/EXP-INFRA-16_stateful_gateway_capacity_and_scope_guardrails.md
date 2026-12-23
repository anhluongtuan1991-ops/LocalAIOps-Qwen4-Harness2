<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-16 — Phán Quyết `PRODUCTION_NO_GO` Khi Kiểm Toán Tài Nguyên Thật Của Cổng Tích Hợp `1.000 Thiết Bị`, Giới Hạn Cache Phiên MCP `404` Và Kỷ Luật Dừng Đúng Phạm Vi

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt — bao gồm quyết định chặn triển khai dựa trên bằng chứng hạ tầng vật lý và trường hợp dừng khẩn cấp khi lệch phạm vi)*
- **Domain**: `Production Readiness Auditing`, `Stateful TCP/MLLP Gateway Sizing`, `MCP Streamable HTTP Lifecycle`, `Workspace Scope Guard`

## Cue
1. Khi đội phát triển báo cáo "100% unit test & integration test đã PASS" cho một cổng tích hợp luồng thời gian thực (như cổng TCP/MLLP nhận dữ liệu từ hàng trăm/nghìn thiết bị kèm hàng đợi journal trên đĩa khi đứt mạng `3–60 phút`) và đề nghị đánh giá điều kiện đưa lên máy chủ Production.
2. Khi kết nối giao thức có trạng thái (như MCP Streamable HTTP qua `TLSv1.3`) gặp lỗi `HTTP 404 Session not found` sau khi phía server nâng cấp tầng lưu trữ phiên.
3. Khi nhận được một yêu cầu kỹ thuật nhắm tới hệ thống không thuộc phạm vi workspace/quyền hạn hiện tại.

## Context
- Trong đợt kiểm toán độc lập trước khi phát hành (`Forensic Deployment Audit`) cho dịch vụ cổng tích hợp TCP/MLLP đồng cư cùng máy chủ FHIR (`-Xmx4G`), bộ test phần mềm ở mức mã nguồn đạt `43/43 PASS`. Tuy nhiên, cần khảo sát chỉ đọc trực tiếp trên máy chủ đích thực tế để xác minh máy chủ có gánh nổi yêu cầu thiết kế `1.000 thiết bị` chịu đứt kết nối `60 phút` hay không.
- Trong hai tình huống độc lập khác: (a) phiên kết nối Native MCP Client liên tục báo `404` dù đã sửa tệp cấu hình và reload giao diện; (b) một yêu cầu kiểm toán hiệu năng Stored Procedure của hệ thống HIS được gửi nhầm vào phiên làm việc của workspace Cân bằng tải Nginx/HAProxy.

## Hypotheses
1. **H1 (Ảo giác "Code Test PASS == Production Ready")**: Các bài test trong CI chạy trên dữ liệu nhỏ ngắn hạn không thể phát hiện việc máy chủ vật lý thực tế bị cạn đĩa, thiếu RAM chia sẻ, cấu hình `listen backlog` quá hẹp hoặc đang bật log `DEBUG` làm lộ dữ liệu nhạy cảm.
2. **H2 (Lưu giữ `Mcp-Session-Id` trong RAM của tiến trình nền Client)**: Nếu tiến trình nền của MCP client giữ `Mcp-Session-Id` cũ trong bộ nhớ mà chưa tự gọi lại `initialize` khi nhận `HTTP 404` (theo đặc tả MCP Streamable HTTP), việc chỉ reload cửa sổ UI hoặc sửa tệp cấu hình trên đĩa sẽ không làm mới được phiên.
3. **H3 (Rủi ro thực thi chéo phạm vi nếu cố đoán đường dẫn/kết nối)**: Nếu AI tự ý dò tìm thông tin kết nối sang máy chủ DB nghiệp vụ khác khi đang ở workspace Cân bằng tải, sẽ vi phạm ranh giới cô lập nhiệm vụ và gây rủi ro an toàn nghiêm trọng.

## Lesson
- **Luôn đo năng lực vật lý thực tế của Host trước khi ký duyệt Go-Live**:
  - Kiểm tra chỉ đọc trên máy chủ đích phát hiện: máy chỉ có `4 vCPU / 8 GB RAM` dùng chung (riêng dịch vụ FHIR đồng cư đã giữ `-Xmx4G`), ổ đĩa `/` `40 GB` không tách volume dữ liệu và **chỉ còn trống `18 MB`**, cổng TCP `:2575` có `listen backlog = 5`, tệp `application.properties` để quyền `644`, tiến trình chạy `root` và bật `DEBUG` + `ddl-auto=update`!
  - Khi bằng chứng hạ tầng vật lý mâu thuẫn với yêu cầu chịu tải, AI SRE bắt buộc đưa ra phán quyết trung thực **`PRODUCTION_NO_GO / BLOCKED_BY_HOST_CAPACITY`** kèm danh sách khắc phục hạ tầng tiên quyết (tách volume lưu trữ riêng, nâng RAM/backlog, `chmod 600`, user non-root, hạ log xuống `INFO` và `ddl-auto=none`), bất kể bao nhiêu bài unit test phần mềm đã `PASS`!
- **Phân định chính xác lỗi Client vs lỗi Server trong giao thức Stateful HTTP/MCP**: Phân biệt rõ công cụ bị ẩn ở client với công cụ bị server từ chối `403 Forbidden`, và nhận diện hiện tượng tiến trình nền client giữ `Session-Id` cũ trong RAM khi gặp `404` để xử lý đúng tiến trình thay vì restart mù quáng phía server.
- **Kỷ luật Dừng Khẩn Cấp Khi Lệch Phạm Vi (`Scope Mismatch Stop`)**: Ngay khi phát hiện yêu cầu thuộc về một hệ thống/chuyên môn ngoài workspace hiện hành, dừng lại ở `0` tác động và hỏi Owner xác nhận chuyển đúng ngữ cảnh trước khi chạm vào bất kỳ công cụ kết nối nào.

## Evidence
- Báo cáo kiểm toán chỉ đọc xác minh chính xác mã băm `SHA-256` của bản chạy thực tế, chỉ ra con số `18 MB` đĩa trống và `listen backlog = 5` ngăn chặn kịp thời một ca sự cố sập ổ đĩa/OOM chắc chắn xảy ra nếu cố rollout; đồng thời xác minh bền vững phiên MCP qua PostgreSQL sau khi làm mới đúng tiến trình client và ghi nhận `0` hành động vượt phạm vi trong ca gửi nhầm yêu cầu.

## Confidence
`HIGH` — Được chứng minh bằng số liệu kiểm toán host thực tế, đối soát `SHA-256` binary và nhật ký kiểm thử giao thức.

## Limitations
- Việc kiểm toán tĩnh và kiểm toán tài nguyên host chỉ đọc xác định được các điều kiện **chặn (`NO-GO`) chắc chắn**, nhưng sau khi đã bổ sung đủ phần cứng/ổ đĩa, vẫn cần một bài kiểm thử chịu tải thực tế trên môi trường Staging tách biệt (tuyệt đối không chạy soak test `1.000 thiết bị` trực tiếp trên môi trường lâm sàng đang vận hành).
