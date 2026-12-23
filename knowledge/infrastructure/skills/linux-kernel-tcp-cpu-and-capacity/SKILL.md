---
name: linux-kernel-tcp-cpu-and-capacity
description: Phương pháp chẩn đoán và tối ưu ngăn xếp TCP nhân Linux (TIME_WAIT ephemeral port exhaustion, ip_local_port_range, tcp_tw_reuse, nf_conntrack), tiến trình Nginx worker shutting down treo CPU, phân vùng CPU/NUMA cho máy chủ đồng cư Nginx+HAProxy, và phân định nghẽn giữa Linux Proxy với Windows Server IIS upstream.
---

# linux-kernel-tcp-cpu-and-capacity — Tinh Chỉnh Nhân Linux TCP, CPU/NUMA & Phân Định Tải Đa Hệ Điều Hành

## 1. Điều kiện áp dụng
Kích hoạt kỹ năng này khi gặp các hiện tượng hiệu năng và tài nguyên cấp hệ thống:
- Log Nginx/ứng dụng báo `connect() failed (99: Cannot assign requested address)`, `worker_connections are not enough`, hoặc kernel dmesg báo `nf_conntrack: table full, dropping packet`.
- Máy chủ ít vCPU (ví dụ `2 vCPU`) bị ngốn CPU cao bất thường dù lưu lượng hiện tại không tăng đột biến, hoặc cần phân chia số worker trên máy chủ nhiều luồng chạy đồng thời cả Nginx lẫn HAProxy.
- Cần xác định rõ một API phản hồi chậm (`3s–20s`) là do tầng Linux Load Balancer hay do nghẽn Worker Process / Application Pool / Thread Pool trên cụm Windows Server IIS phía sau.

## 2. Phương pháp phân tích và điều tra
1. **Định lượng chính xác không gian bộ tứ TCP (`4-Tuple Capacity Math`)**:
   - Một kết nối outbound từ Proxy tới một địa chỉ backend cố định `(local_ip, remote_ip, remote_port)` chỉ còn đúng 1 biến tự do là `local_port` nằm trong `net.ipv4.ip_local_port_range` (mặc định `32768..60999` = `28.232` cổng).
   - Với thời gian giữ `TIME_WAIT` `60 giây` trên Linux, nếu không tái sử dụng kết nối (`keepalive`), chỉ cần tốc độ gọi `>= 470 req/s` tới cùng một `remote_ip:port` (ví dụ Nginx forward sang `127.0.0.1:8080` của HAProxy nội bộ!) sẽ lấp kín toàn bộ `28.232` cổng!
2. **Kiểm tra danh sách tiến trình thực tế thay vì chỉ nhìn tổng `%CPU`**:
   - Đối chiếu `nproc`, `uptime` (load average vs core count) và `ps -eo pid,ppid,pcpu,pmem,etime,args --sort=-pcpu` để phát hiện các tiến trình worker thế hệ cũ bị treo ở trạng thái `shutting down` sau nhiều lần `reload`.
3. **Tách biệt nguyên nhân Linux Proxy vs Windows Server IIS Backend**:
   - So sánh `$request_time` (`rt`) của Nginx và `Ta` của HAProxy với `$upstream_header_time` (`uht`) / `Tr`: nếu `Tw = 0, Tc <= 2ms` và `uht ≈ rt`, toàn bộ thời gian chờ nằm ở máy chủ Windows IIS / DB phía sau, không nằm ở tầng Linux Proxy.

## 3. Các giả thuyết cạnh tranh cần xem xét
- **H1 — Cạn cổng Ephemeral `TIME_WAIT` & Hiệu lực Tức thì (`0s` Downtime) của `sysctl`**:
  - Tham số nhân `net.ipv4.ip_local_port_range` và `net.ipv4.tcp_tw_reuse=1` (đòi hỏi `net.ipv4.tcp_timestamps=1` đang bật) được nhân Linux đọc trực tiếp tại thời điểm gọi syscall `connect()`. Áp dụng qua `sysctl -w` / `sysctl --system` có hiệu lực **ngay lập tức cho các kết nối outbound mới mà KHÔNG cần restart Nginx/HAProxy hay reboot máy chủ**!
  - **Cảnh báo kiến thức lỗi thời**: Tuyệt đối không bao giờ đề xuất `net.ipv4.tcp_tw_recycle=1` — tham số này đã bị xóa hoàn toàn khỏi nhân Linux từ bản `4.12` vì làm rớt gói tin của người dùng đứng sau NAT!
  - **Gốc rễ vs Triệu chứng**: Mở rộng `ip_local_port_range` (ví dụ `10240 65535`) chỉ tăng dư địa cổng; giải pháp trị tận gốc bắt buộc là bật `upstream keepalive` (`HTTP/1.1` + `Connection ""`) để tái sử dụng kết nối sẵn có.
- **H2 — Tràn bảng `nf_conntrack` gây rớt gói `SYN` theo bậc thang `1s / 3s / 7s`**:
  - Khi `nf_conntrack_count` chạm `nf_conntrack_max`, gói `SYN` bị nhân hủy ngầm làm `Tc`/`uct` nhảy vọt đúng bằng chu kỳ TCP SYN retransmit (`~1.0s`, `~3.0s`).
- **H3 — Đói CPU do tiến trình `nginx: worker process is shutting down` treo vô thời hạn**:
  - Mỗi lần `nginx -s reload` mà không khai báo `worker_shutdown_timeout` (ví dụ `15s–30s`), các worker cũ tiếp tục sống để phục vụ các kết nối WebSocket (`SignalR` / `Socket.IO`) hoặc HTTP/2 stream mở dài hạn, tích tụ 6–10 tiến trình cũ tranh chấp CPU và RAM trên máy chủ chỉ có `2 vCPU`.
- **H4 — Tranh chấp CPU / SoftIRQ khi gán `worker_processes auto` cực đại trên máy chủ đồng cư Nginx + HAProxy**:
  - Trên máy chủ `16 luồng` chạy song song cả Nginx, HAProxy và xử lý ngắt mạng `ksoftirqd`, nếu ép cả Nginx `16` workers lẫn HAProxy `nbthread 16` chồng lên mọi core sẽ gây context-switching và cache thrashing ở tải đỉnh; cần phân bổ số worker/thread và `worker_cpu_affinity` / `cpu-map` tách biệt hợp lý theo topology NUMA (`lscpu`).
- **H5 — Nghẽn cụm Windows Server IIS phía sau**:
  - Khi một node IIS cụ thể trả `500`/`503 Service Unavailable` nhanh (`Tr < 20ms`) trong khi các node IIS anh em cùng pool vẫn `200 OK`: AppPool trên node đó bị crash/rapid-fail protection hoặc lỗi cấu hình cục bộ $\rightarrow$ cần healthcheck L7 của HAProxy tự động cô lập node đó.
  - Khi mọi node IIS đều tăng `Tr` đồng loạt trên cùng một nhóm API (nhưng file tĩnh/API nhẹ trên pool khác vẫn `<20ms`): nghẽn hàng đợi CLR Thread Pool hoặc khóa SQL phía sau nhóm API đó, cần tách backend pool riêng để không làm nghẹt các API đăng nhập/khởi tạo giao diện.

## 4. Công cụ và phương pháp kiểm chứng
- Kiểm tra `TIME_WAIT`, dải cổng ephemeral và `conntrack` (chỉ đọc `100%`):
  - `ss -s`
  - `ss -tan state time-wait | awk 'NR>1 {print $4}' | sort | uniq -c | sort -nr | head -n 10`
  - `sysctl net.ipv4.ip_local_port_range net.ipv4.tcp_tw_reuse net.ipv4.tcp_timestamps net.core.somaxconn net.netfilter.nf_conntrack_count net.netfilter.nf_conntrack_max 2>/dev/null`
- Kiểm tra cấu trúc CPU/NUMA và tiến trình worker:
  - `lscpu | grep -E "CPU\(s\)|Thread|Core|Socket|NUMA"`
  - `ps -eo pid,pcpu,pmem,etime,cmd | grep -E "nginx:|haproxy" | grep -v grep`

## 5. Điều kiện an toàn và giới hạn
- Mọi thay đổi `sysctl` (`/etc/sysctl.d/99-proxy-tuning.conf`), điều chỉnh `worker_cpu_affinity` hoặc thu hồi tiến trình `worker process is shutting down` treo lâu đều thuộc nhóm thay đổi hệ thống — **bắt buộc báo rõ cơ chế, phạm vi ảnh hưởng và xin Owner phê duyệt** (ưu tiên thực hiện ngoài cao điểm đối với các thay đổi cấu trúc lớn).
- Không bao giờ `kill -9` tiến trình `nginx: master process` hay các worker đang `active` phục vụ lưu lượng hiện hành.

## 6. Tài liệu hoặc script liên quan
- Script kiểm toán tài nguyên & phân tích timer: `knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py`, `knowledge/infrastructure/scripts/linux_storage_and_port_auditor.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-05`, `EXP-INFRA-08`, `EXP-INFRA-11`, `EXP-INFRA-13`.
