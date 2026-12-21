<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-13 — Chuyển Đổi Kiến Trúc Cắt Bỏ Bước Nhảy Proxy Kép (`PA1 -> PA2`) Và Phân Vùng CPU/Worker Giữa Nginx Với HAProxy Đồng Cư

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Nginx + HAProxy Co-habitation`, `Staged Architecture Migration (PA1 -> PA2)`, `Linux CPU / NUMA Worker Affinity`

## Cue
Khi trên cùng một máy chủ Linux (`16` luồng CPU) đang chạy song song cả Nginx lẫn HAProxy theo chuỗi nối tiếp lịch sử (`Nginx :443 -> 127.0.0.1:<port> HAProxy -> Backend IIS`), gây tốn gấp đôi socket/context-switch và quản trị viên muốn chuyển dần sang định tuyến trực tiếp từ Nginx tới Backend đồng thời hỏi: *"Đẩy hết 16 worker cho Nginx trên máy đang chạy cả HAProxy có ổn không, và chuẩn bị sẵn cấu hình để khi có lệnh là switch qua ngay được không?"*.

## Context
Máy chủ cân bằng tải trung tâm (Ubuntu `16 vCPU`) vừa gánh Nginx xử lý TLS/HTTP2/Gzip cho toàn bộ domain nội bộ, vừa chạy HAProxy giữ nhiều cổng cân bằng tải TCP/HTTP cho các phân hệ khác. Trước đây toàn bộ vhost trên Nginx đều đi vòng thêm 1 bước qua `127.0.0.1` của HAProxy trên cùng máy đó.

## Hypotheses
1. **H1 (Rủi ro nếu cấp toàn bộ `16` workers cho Nginx trên máy đồng cư HAProxy)**: Nginx nén gzip và giải mã TLS rất ngốn CPU; nếu Nginx mở đủ `16` workers chiếm toàn bộ `16` luồng xử lý, vào đỉnh tải nó sẽ chèn ép trực tiếp event-loop thời gian thực của HAProxy (vốn cực nhạy với độ trễ lập lịch CPU) và các luồng ngắt mạng `ksoftirqd`, gây tăng `Tw`/`Tc` giả tạo trên các cổng HAProxy còn lại!
2. **H2 (Rủi ro nếu chuyển thẳng `Nginx -> Backend` một bước không qua giai đoạn đệm)**: Nếu cắt bỏ HAProxy ngay lập tức cho mọi nhóm backend mà chưa kiểm tra xem nhóm nào đang phụ thuộc vào sticky cookie, ACL sharding theo đường dẫn (`/shard01/`) hay L7 healthcheck đặc thù của HAProxy sẽ làm hỏng định tuyến phiên hoặc gửi nhầm tải vào node IIS đang lỗi.

## Lesson
- **Chiến lược Chuyển đổi 2 Bước Có Đường Lùi Tức Thì (`PA1 -> PA2`)**:
  - **Bước `PA1` (Ổn định tại chỗ + Gài sẵn đường lên `PA2`)**: Giữ luồng hiện hữu nhưng bật `keepalive`, chuẩn hóa buffer/header, đồng thời viết sẵn và kiểm tra cú pháp (`nginx -t`) các khối `upstream` trực tiếp + tệp cấu hình chuẩn bị cho `PA2` kèm bản sao lưu `.bak` nguyên trạng. Nhờ chuẩn bị trước, khi có lệnh duyệt ngoài giờ cao điểm có thể chuyển sang `PA2` chỉ bằng thao tác kích hoạt nhẹ nhàng và quay lui về `PA1` trong `<10 giây` nếu phát hiện bất thường (vì cổng HAProxy cũ vẫn đang chạy nguyên vẹn, không bị tắt đột ngột!).
  - **Bước `PA2` (Cắt hop trung gian chọn lọc)**: Chỉ chuyển thẳng sang Nginx `upstream` (`least_conn` + `keepalive` + `max_fails`/`fail_timeout` + `proxy_next_upstream`) đối với các cụm API/FE phù hợp; giữ lại HAProxy cho các cổng yêu cầu L7 active check/ACL sharding phức tạp.
- **Quy hoạch tách CPU Affinity (`Worker Partitioning`) trên máy `16 vCPU` đồng cư**:
  - Không đẩy cả `16` workers cho Nginx! Chia tách rõ ràng tập nhân CPU (theo topology `lscpu` / NUMA node): ví dụ ghim Nginx (`worker_processes 8; worker_cpu_affinity ...`) vào nửa cụm vCPU thứ nhất và ghim HAProxy (`nbthread 6`–`8`, `cpu-map`) vào nửa cụm vCPU còn lại (chừa dư địa cho OS & `softirq`). Hai dịch vụ chạy song song hoàn toàn không giẫm chân lên L1/L2 cache và scheduler của nhau!

## Evidence
- Sau khi hoàn tất `PA1` rồi chuyển đổi có kiểm soát sang `PA2` kết hợp tách tập nhân CPU giữa Nginx và HAProxy (đồng thời xử lý dứt điểm lỗi cấu hình vhost liên quan), độ trễ vòng lặp loopback `127.0.0.1` trên các tuyến đã chuyển đổi giảm về `0`, tải CPU phân bổ đều giữa các core, không còn cảnh báo thiếu kết nối và cả hai dịch vụ Nginx + HAProxy đồng cư ổn định suốt khung giờ cao điểm.

## Confidence
`HIGH` — Đã triển khai thực tế qua đủ cả hai pha `PA1` và `PA2` với phép đo đối chứng trước/sau trên máy chủ đa nhân.

## Limitations
- Khi ghim cứng `worker_cpu_affinity` và `cpu-map`, nếu sau này quản trị viên hạ tầng ảo hóa (VMware/KVM) thay đổi giảm số lượng vCPU của máy ảo (ví dụ hạ từ `16` xuống `8` vCPU), mặt nạ bit CPU vượt quá số core hiện có sẽ sinh cảnh báo hoặc gom worker về core còn lại — cần ghi chú rõ số core thiết kế ngay phía trên dòng `worker_cpu_affinity` trong tệp cấu hình.
