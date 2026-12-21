---
name: observability-burst-and-reconciliation
description: Phương pháp phân tích nhật ký lưu lượng lớn (hàng triệu dòng), thuật toán Sweep-Line 3 mức an toàn với request 0ms, phát hiện bão SPA N+1 fan-out trong cửa sổ trượt 1000ms, quy ước phân vị minh bạch và kiểm định đối soát số học 3 cổng (3-Gate Reconciliation) trước khi xuất báo cáo RCA.
---

# observability-burst-and-reconciliation — Phân Tích Log Quy Mô Lớn, Bão Vi Mô & Đối Soát Số Học 3 Cổng

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi thực hiện phân tích dữ liệu vận hành, chẩn đoán hiệu năng từ access log (Nginx, HAProxy, API Gateway, CSV/TSV) hoặc tổng hợp báo cáo RCA/SLO:
- Cần tìm nguyên nhân gây chậm theo đợt ngắn vào giờ cao điểm mà biểu đồ CPU/RPS trung bình theo phút/giờ không phản ánh được.
- Cần xử lý tệp nhật ký kích thước lớn (từ vài chục nghìn tới hàng chục triệu bản ghi) chứa dữ liệu bẩn (dòng cụt, dấu phẩy thập phân, retry đa node, probe kiểm tra tốc độ giả lập).
- Cần kiểm chứng độ chính xác tuyệt đối của bảng số liệu trước khi báo cáo cho Owner hoặc lãnh đạo.

## 2. Phương pháp phân tích và điều tra
1. **Xử lý Streaming (`O(1)` bộ nhớ trên tệp gốc) và Quy tắc Sửa Script Sạch**:
   - Đọc tệp từng dòng (line-by-line iterator), không nạp nguyên danh sách chuỗi hàng triệu dòng vào RAM nếu chỉ cần tính thống kê/histogram.
   - **Kỷ luật viết script phân tích**: Khi viết script Python ngắn (`<200` dòng) gặp lỗi cú pháp hoặc nhầm cột, luôn ghi đè lại toàn bộ tệp sạch bằng công cụ `write` (hoặc heredoc nguyên khối), **tuyệt đối không** dùng chuỗi lệnh `sed -i '47s/...; 49d'` vá chồng theo số dòng dễ làm vỡ thụt lề Python.
2. **Đo Độ Đồng Thời Tức Thời Bằng Thuật Toán Sweep-Line 3 Mức (`0ms`-Safe)**:
   - Mỗi request được mô hình hóa bằng khoảng thời gian `[t_start, t_end)`. Với các phản hồi cache/healthcheck/lỗi tức thì có `duration == 0.0` (`t_start == t_end == t`), nếu sắp xếp sự kiện đơn giản `(timestamp, delta)` với `-1 < +1`, sự kiện đóng `-1` sẽ chạy trước sự kiện mở `+1`, làm biến đếm đồng thời bị **tụt âm (`-1`)** và làm mất đỉnh burst tại `t`!
   - **Thứ tự ưu tiên chuẩn tại cùng mốc thời gian `t`**:
     - *Ưu tiên `0`*: `(-1)` đóng các phiên có `duration > 0` kết thúc tại `t` (`start < t`).
     - *Ưu tiên `1`*: `(+1)` mở các phiên có `duration > 0` bắt đầu tại `t` **VÀ** sự kiện đến của các phiên tức thì `duration == 0` tại `t`.
     - *Ưu tiên `2`*: `(-1)` đóng ngay các phiên tức thì `duration == 0` tại `t`.
   - Luôn theo dõi động `min_observed` suốt quá trình quét (bất biến bắt buộc: `min_observed == 0` và `final_active == 0`, không bao giờ gán cứng hằng số `0` để che giấu lỗi thuật toán!).
3. **Phát hiện Bão Gọi API `N+1` (`SPA Micro-Burst Fan-Out`)**:
   - Gom nhóm theo `(client_ip / session_fingerprint)` trên cửa sổ trượt `1000ms`: nếu một thao tác mở màn hình kích hoạt `15–50+` hoặc hàng trăm XHR tuần tự/song song tới các endpoint cấu hình nhỏ lẻ (`GetLabel`, `GetTemplateSetting`...), độ trễ người dùng cảm nhận là tổng hiệu ứng thác nước + tranh chấp thread cục bộ dù tỷ lệ lỗi `5xx` của từng API riêng lẻ gần bằng `0%`.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Sai lệch độ trễ đuôi do quy ước Phân vị (`Quantile Convention`) mập mờ**:
  - Trên tập mẫu nhỏ hoặc lệch đuôi nặng (ví dụ `[0.020, 0.040, 0.050, 15.001]`), công thức làm tròn xuống `int(0.95 * (N - 1))` trả sai `0.050s`!
  - Hai quy ước chuẩn phải nêu rõ tên: `nearest_rank` (`ceil(q * N) - 1` $\rightarrow$ `15.001s`, giá trị thực tế quan sát được) và `linear_type7` (`(N - 1) * q` nội suy tuyến tính của NumPy / PostgreSQL `percentile_cont` $\rightarrow$ `12.75835s`).
- **H2 — Nhiễu thống kê `5xx` từ Endpoint Kiểm tra Tốc độ / Long-Polling**:
  - Các endpoint đo tốc độ tải (`/Timing/TestSpeedDownload`) hoặc hub WebSocket/SignalR bị người dùng đóng tab giữa chừng thường sinh hàng vạn dòng `503 --VN` / `499` / `504` giả tạo. Bắt buộc tách riêng mặt phẳng dịch vụ (`APIS`, `FILES`, `SOCKET`, `SYNTHETIC_SPEEDTEST`) để không kết luận sai về độ tin cậy của API nghiệp vụ cốt lõi.
- **H3 — Trộn lẫn Số Request của Client với Số Lượt Thử Failover Upstream**:
  - Một dòng log client có `upstream_response_time = "3.001, 0.015"` là **1 client request** nhưng chứa **2 upstream attempts** (`1` lần lỗi/timeout + `1` lần retry thành công).

## 4. Công cụ và phương pháp kiểm chứng — Đối soát 3 Cổng (`3-Gate Reconciliation`)
Mọi báo cáo số liệu phải vượt qua đủ 3 cổng bất biến trước khi trình Owner:
- **Gate 1 — Bảo toàn Dòng Vật lý**: `physical_lines == header_lines + blank_or_comment_lines + data_records` (kèm `SHA-256` tệp nguồn và khung giờ `min_ts -> max_ts`; không bao giờ đọc cắt `head` vài trăm dòng rồi báo cáo như số liệu toàn tệp).
- **Gate 2 — Bảo toàn Không Âm & Phân tách Quần thể**: Mọi bucket trạng thái (`1xx`, `2xx`, `3xx`, `4xx`, `5xx`, `custom`) đều `>= 0` và cộng lại bằng đúng `data_records`; tách riêng thống kê `client_requests` với `upstream_attempts` (ghi rõ `retry_extra_attempts`).
- **Gate 3 — Minh bạch Giới hạn Bằng chứng**: Phân loại rõ từng kết luận là `VERIFIED`, `SUPPORTED_HYPOTHESIS`, hay `BLOCKED_BY_MISSING_EVIDENCE` (ví dụ khi log HAProxy chứng minh lỗi `500` xuất phát từ IIS nhưng workspace chưa có IIS application stack trace thì phải ghi trung thực là thiếu log ứng dụng, tuyệt đối không bịa tên Exception C#).

## 5. Điều kiện an toàn và giới hạn
- Không chạy script quét hàng chục triệu dòng ngốn CPU/RAM trực tiếp trên máy chủ Load Balancer đang chịu tải giao dịch; tải tệp nén về môi trường phân tích riêng hoặc xử lý giới hạn tài nguyên an toàn.
- Với đường ống ETL tự động hằng ngày, luôn kiểm tra ngưỡng dung lượng đĩa trống tối thiểu trước khi giải nén và nạp dữ liệu qua bảng `staging -> publish` nguyên tử.

## 6. Tài liệu hoặc script liên quan
- Bộ engine phân tích log, Sweep-Line, Fan-Out & Đối soát 3 Cổng chuẩn: `knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-05`, `EXP-INFRA-09`, `EXP-INFRA-15`.
