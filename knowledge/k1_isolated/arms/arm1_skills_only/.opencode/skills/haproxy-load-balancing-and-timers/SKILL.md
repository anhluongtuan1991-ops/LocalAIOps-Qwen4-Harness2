---
name: haproxy-load-balancing-and-timers
description: Phương pháp chẩn đoán chuyên sâu HAProxy 2.x+: giải mã bộ 5 đồng hồ định thời (TR/Tw/Tc/Tr/Ta & cờ +Ta logasap), mã kết thúc 4 ký tự (%tsc), đọc stats socket an toàn (show stat / show errors), kiểm định khung truyền HTTP/1.1 chunked-gzip mức socket, tinh chỉnh healthcheck và nhân bản proxy sidecar cho tác vụ batch nặng.
---

# haproxy-load-balancing-and-timers — Chẩn Đoán HAProxy, Healthcheck & Khung Giao Thức

## 1. Điều kiện áp dụng
Áp dụng khi hệ thống sử dụng HAProxy làm tầng cân bằng tải HTTP/TCP với các tình huống:
- Phát sinh lỗi `502`, `503`, `504` ngắt quãng hoặc hàng loạt dù các công cụ giám sát uptime (`ping`, `HEAD /`, `GET /health`) vẫn báo `200 OK`.
- Người dùng phản ánh độ trễ tăng cao giờ cao điểm nhưng CPU trung bình của máy chủ Load Balancer và Backend vẫn thấp (`20%–30%`).
- Một node hoặc phân mảnh lưu trữ (`shard`) thường xuyên rớt `DOWN` rồi `UP` lại sau vài chục giây, hoặc cần tách luồng xử lý báo cáo/PDF nặng sang proxy độc lập để tránh nghẽn dây chuyền (`Head-of-Line / pool starvation`).

## 2. Phương pháp phân tích và điều tra
1. **Tránh bẫy quét wildcard trên kho log lịch sử lớn**:
   - Không chạy `grep ... /var/log/haproxy.log*` trên máy chủ sản xuất (dễ gây `PipeTimeout` và nghẽn Disk I/O do đọc các tệp xoay vòng nhiều GB).
   - Bước đầu tiên luôn lấy bức tranh tức thời qua CSV stats endpoint (`curl -s 'http://127.0.0.1:<stats_port>/stats;csv;norefresh'` — bắt buộc đặt URL trong nháy đơn vì dấu `;`) hoặc Unix stats socket chỉ đọc, sau đó mới lọc có giới hạn trên tệp `/var/log/haproxy.log` hiện hành.
2. **Giải phẫu bộ 5 đồng hồ HTTP `TR/Tw/Tc/Tr/Ta` kết hợp mã kết thúc `%tsc` 4 ký tự**:
   - `TR`: Thời gian nhận đủ HTTP request header từ client sau khi xong TCP/TLS (`-1` nếu client ngắt sớm).
   - `Tw`: Thời gian nằm chờ trong hàng đợi HAProxy do chạm `maxconn` (`-1` nếu hủy trước khi rời queue).
   - `Tc`: Thời gian bắt tay TCP từ HAProxy tới backend server (`-1` nếu kết nối thất bại).
   - `Tr`: Thời gian backend xử lý tới byte response header đầu tiên (`-1` nếu server đóng sớm hoặc hết hạn `timeout server`).
   - `Ta`: Tổng thời gian hoạt động của request. **Quy tắc bắt buộc**: Khi cấu hình bật `option logasap`, HAProxy ghi dấu cộng phía trước (`+Ta`, ví dụ `+56`), nghĩa là ghi log ngay khi xong header và **chưa tính thời gian truyền body** — phải tách riêng `+Ta` khỏi phân phối thời gian hoàn tất phiên!
3. **Tách lỗi phần tử đơn lẻ (`Single-Node Fault`) khỏi lỗi toàn cụm**:
   - Thống kê phân bố `502/503/504` theo từng cặp `(backend_name, server_name)` trước khi nghi ngờ mạng hoặc CSDL.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Nghẽn hàng đợi `Tw` trên HAProxy (`sQ--`) vs Nghẽn thực thi backend `Tr` (`sH--`)**:
  - `Tc ≈ 1ms, Tr ≈ 90ms` nhưng `Tw >> 1000ms` (kèm `srv_queue > 0` hoặc `sQ--`): Request xếp hàng tại HAProxy do xung đồng thời vượt `server maxconn`, không phải code API chạy chậm. Không được tăng mù `maxconn` lên gấp chục lần nếu chưa đối chiếu giới hạn thread pool / DB connection pool của backend!
  - `Tw = 0ms, Tc = 1ms` nhưng `Tr >> 3000ms` (hoặc `sH--` chạm `timeout server`): Request đã vào tới backend nhưng bị kẹt thread/lock DB hoặc tác vụ kết xuất file nặng.
- **H2 — Lỗi cắt cụt khung `Transfer-Encoding: chunked` nén `gzip` từ một node cụ thể (`SH--` / `PH--`)**:
  - Mã `502` nổ rất nhanh (`Ta = 20–120ms`, không phải timeout!) và tập trung `>80%` ở một `server` duy nhất.
  - Các probe `curl -I` (`HEAD`) hoặc `/health` không gửi `Accept-Encoding: gzip` và không sinh payload lớn (`>32 KB`), nên không bao giờ kích hoạt lỗi đóng socket sớm trước chunk kết thúc `0\r\n\r\n` hoặc lỗi gửi kèm đồng thời `Content-Length` và `Transfer-Encoding: chunked` (vi phạm RFC 9112).
- **H3 — Healthcheck chập chờn giả (`503 SCNN <NOSRV>`) do mặc định `timeout check` quá ngắn**:
  - Nếu trong `defaults` / `backend` chỉ khai báo `inter 5s` mà quên `timeout check`, HAProxy có thể áp ngưỡng chờ check rất ngắn (`2s`) trên endpoint đăng nhập/ứng dụng nặng; khi node lưu trữ bận I/O thoáng qua `2.1s`, HAProxy đánh `DOWN` toàn pool gây bão `503 SCNN`. Ngược lại, dùng `option tcp-check` thuần L4 sẽ không phát hiện được node IIS đang trả `HTTP 500` liên tục (cần `option httpchk` kiểm tra mã L7 hợp lệ).
- **H4 — Nguyên tắc thiết kế Sidecar Proxy cho tác vụ Batch PDF/Báo cáo**:
  - Trước khi nhân bản cấu hình proxy sang máy chủ phụ để giảm tải cho LB chính, bắt buộc xác minh LB chính đang forward tới **cụm backend gốc tách biệt** (ví dụ cụm node IIS phía sau). Nếu LB chính thực chất là chính máy chủ ứng dụng chạy trực tiếp thì dựng proxy mới trỏ vòng lại nó không hề giảm tải mà chỉ thêm 1 hop thừa!
  - Khi trỏ thẳng tới các node backend gốc: tách rõ timeout bất đối xứng (`timeout server 300s` cho API sinh PDF đồng bộ vs `60s` streaming cho cổng tải file tĩnh), khóa ACL nguồn chỉ cho các IP worker hợp lệ, và kiểm tra `haproxy -c -f /etc/haproxy/haproxy.cfg` trước khi nạp.

## 4. Công cụ và phương pháp kiểm chứng
- Đọc bảng trạng thái CSV & bộ đệm lỗi giao thức qua quyền tối thiểu (`level user` / `level operator`, tránh gắn `admin.sock` cho công cụ tự động):
  - `curl -sS 'http://127.0.0.1:<port>/stats;csv;norefresh' | cut -d, -f1,2,18,19,21,34,57`
  - `socat - UNIX-CONNECT:/run/haproxy/stats.sock <<< "show errors" | head -n 80`
- Kiểm định mức byte đối với luồng `chunked` + `gzip` trên node nghi vấn bằng `http11_chunked_gzip_inspector.py`.
- Kiểm tra cú pháp tĩnh ngoại tuyến: `haproxy -c -f <config_path>`.

## 5. Điều kiện an toàn và giới hạn
- Chỉ chạy các lệnh đọc (`show info`, `show stat`, `show errors`) trên stats socket; **tuyệt đối không** tự ý gửi `disable server` / `set weight` trên môi trường sản xuất khi chưa có lệnh duyệt của Owner.
- Khi tách/cô lập 1 node lỗi để bảo trì, phải kiểm chứng công suất tải còn lại của các node khỏe trong pool đủ gánh lưu lượng hiện hành.

## 6. Tài liệu hoặc script liên quan
- Script giải mã timer HAProxy & phân rã lỗi: `knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py`
- Script kiểm định byte-stream `chunked gzip`: `knowledge/infrastructure/scripts/http11_chunked_gzip_inspector.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-02`, `EXP-INFRA-05`, `EXP-INFRA-09`, `EXP-INFRA-14`.
