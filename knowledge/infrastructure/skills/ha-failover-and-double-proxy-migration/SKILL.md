---
name: ha-failover-and-double-proxy-migration
description: Phương pháp thiết kế chuyển đổi kiến trúc cân bằng tải nhiều giai đoạn (PA1 -> PA2 loại bỏ bước nhảy proxy kép qua loopback mà vẫn sẵn sàng rollback tức thì), cô lập sự cố theo mặt phẳng dịch vụ (Bulkhead) và thẩm định năng lực chịu tải thực tế của cổng tích hợp trạng thái (TCP/MLLP/Gateway) khi mất kết nối dài hạn.
---

# ha-failover-and-double-proxy-migration — Chuyển Đổi Kiến Trúc Proxy Đa Giai Đoạn & Khả Năng Chịu Lỗi HA

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi:
- Hệ thống đang chạy chồng hai lớp Reverse Proxy trên cùng một máy chủ (ví dụ `Nginx :443 -> 127.0.0.1:<port> HAProxy -> Backend Pool`) gây nhân đôi context-switch, tốn gấp đôi socket ephemeral `TIME_WAIT` và cần chuyển đổi dần sang mô hình trực tiếp mà không được phép gây gián đoạn giờ hành chính.
- Cần đánh giá khả năng chịu tải thật sự (`Production Readiness / Go-NoGo`) của một cổng tích hợp luồng liên tục (như cổng TCP/MLLP y tế, Telemetry Gateway, Queue/Outbox Worker) trước kịch bản mất kết nối CSDL/FHIR từ `3 phút` đến `60 phút`.
- Cần thiết kế cơ chế cô lập lỗi (`Bulkhead / Shard Failover`) để một phân hệ chậm (như xuất PDF bệnh án hoặc một node lưu trữ hỏng) không kéo sập toàn bộ cổng đăng nhập và giao dịch chính.

## 2. Phương pháp phân tích và điều tra
1. **Chiến lược Chuyển đổi Hai Giai đoạn Có Đường Lùi (`Two-Phase Reversible Architecture Migration`)**:
   - **Giai đoạn 1 (`PA1 — Ổn định tức thời, giữ nguyên đường đi`)**: Giữ nguyên chuỗi `Nginx -> HAProxy` hiện hữu nhưng khử ngay điểm nghẽn cấp tính (`upstream keepalive`, chuẩn hóa header, mở dải cổng ephemeral, sửa healthcheck) và chuẩn bị sẵn khối `upstream` trực tiếp tới các node backend gốc (chưa kích hoạt hoặc chỉ định tuyến thử nghiệm có kiểm soát).
   - **Giai đoạn 2 (`PA2 — Cắt bỏ hop trung gian + Phân vùng tài nguyên`)**: Chỉ thực hiện khi có lệnh duyệt chuyển đổi của Owner; chuyển `proxy_pass` sang nhóm `upstream` trực tiếp đã đồng bộ 100% thuật toán chia tải (`leastconn`/`roundrobin`), sticky cookie/header, passive/active failover và giữ nguyên cổng HAProxy nội bộ sống sẵn sàng để có thể **rollback về `PA1` chỉ bằng 1 lệnh khôi phục tệp `.conf` + `nginx -s reload` trong `<10 giây`**.
2. **Thẩm định Dung lượng Chịu lỗi Dựa Trên Tài nguyên Vật lý Thực Đo (`Host-Grounded Capacity Audit`)**:
   - Không bao giờ nghiệm thu khả năng chịu tải hàng trăm/nghìn thiết bị chỉ dựa trên việc unit test trong bộ nhớ báo `PASS`! Bắt buộc đo trực tiếp trên máy chủ đích: dung lượng đĩa trống thực tế cho hàng đợi bền vững (WAL/Journal), tổng trần RAM (`-Xmx` cộng dồn của mọi JVM/DB đồng cư trên host), độ sâu hàng đợi lắng nghe TCP (`listen backlog` vs `somaxconn`), và cơ chế thu hồi khóa (`claim lease`) khi worker sập giữa chừng.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Mất tính năng Cân bằng tải Tinh vi của HAProxy khi chuyển trực tiếp sang Nginx OSS (`PA1 -> PA2`)**:
  - Nginx bản mã nguồn mở (OSS) chỉ hỗ trợ passive healthcheck (`max_fails`, `fail_timeout`) + `proxy_next_upstream`, không có active L7 `option httpchk` chủ động hay sticky cookie nâng cao như HAProxy nếu không thiết kế bù trừ. Trước khi chuyển bất kỳ backend nào từ HAProxy sang Nginx trực tiếp, phải đối chiếu từng tính năng: nếu backend đó phụ thuộc vào L7 active check phức tạp, ACL sharding theo header/path hoặc sticky cookie đặc thù thì giữ ở HAProxy (hoặc sidecar HAProxy chuyên biệt), chỉ cắt bỏ hop thừa ở các pool stateless phù hợp!
- **H2 — Bẫy Hàng đợi Lắng nghe TCP (`Listen Backlog`) và Tràn RAM/Đĩa khi Đứt Upstream Dài hạn**:
  - Nếu cổng TCP nhận dữ liệu thời gian thực đặt `backlog = 5` (hoặc quá nhỏ), chỉ một đợt GC pause ngắn hoặc bùng nổ tái kết nối đồng thời từ hàng trăm thiết bị sẽ làm nhân Linux đánh rớt gói `SYN` ngay lập tức.
  - Nếu máy chủ chỉ có `8 GB RAM` dùng chung cho nhiều dịch vụ JVM (`-Xmx4G` đã chiếm nửa máy) và ổ đĩa gốc chỉ còn vài chục MB trống trên `/`, mọi thiết kế "lưu journal chịu mất mạng 60 phút cho 1.000 thiết bị" sẽ sập `OOM-Killer` hoặc `ENOSPC` ngay ở phút đầu tiên $\rightarrow$ bắt buộc phán quyết `PRODUCTION_NO_GO / BLOCKED_BY_HOST_CAPACITY` trung thực!
- **H3 — Lan truyền Lỗi Dây chuyền (`Cascading Thread/Socket Starvation`)**:
  - Đặt chung các API kết xuất tệp nặng (`Tr = 30s–180s`) với API giao diện tức thời (`Tr = 20ms`) trên cùng một pool giới hạn `maxconn`/worker sẽ làm các tác vụ nặng chiếm kín toàn bộ khe kết nối khi bùng phát tải, biến chậm cục bộ thành tê liệt toàn hệ thống.

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm tra độ sâu hàng đợi lắng nghe (`Send-Q` trong trạng thái `LISTEN` chính là `backlog` hiệu lực của socket!):
  - `ss -tlpn` (cột `Send-Q` hiển thị giới hạn `listen backlog` thực tế của từng cổng; cột `Recv-Q` hiển thị số kết nối đang nằm chờ `accept()`).
- Kiểm chứng tổng ngân sách bộ nhớ cam kết trên host đồng cư:
  - `free -m`, `ps -eo pid,rss,vsz,args --sort=-rss | head -n 15`, kiểm tra cờ `-Xmx` của mọi tiến trình Java và `shared_buffers` của PostgreSQL.
- Đối soát trước và sau chuyển đổi `PA1 -> PA2`:
  - So sánh tỷ lệ `2xx/4xx/5xx`, phân vị `P50/P95/P99` của `$request_time`, số socket `TIME_WAIT` trên loopback `127.0.0.1` (giảm sâu sau khi bỏ hop trung gian) và tải `%CPU` / `%si` (softirq).

## 5. Điều kiện an toàn và giới hạn
- Không bao giờ gỡ bỏ cấu hình/dịch vụ tầng cũ ngay trong cùng ca cắt chuyển `PA2`; phải duy trì khả năng quay lui tức thì cho tới khi hệ thống vận hành ổn định qua ít nhất một chu kỳ cao điểm đầy đủ.
- Tuyệt đối không tự ý chạy bài test bơm tải giả lập (`stress / load soak`) lên cổng giao dịch hoặc hệ thống lâm sàng đang vận hành thật.

## 6. Tài liệu hoặc script liên quan
- Script phân tích đối chiếu lưu lượng & độ trễ trước/sau chuyển đổi: `knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-08`, `EXP-INFRA-13`, `EXP-INFRA-14`, `EXP-INFRA-16`.
