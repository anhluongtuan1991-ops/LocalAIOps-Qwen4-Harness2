<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-INFRA-08 — Cạn Kiệt Cổng Ephemeral `TIME_WAIT` (`28.000+` Sockets) Giữa Nginx Và HAProxy Cùng Bẫy Trễ DNS Dự Phòng `+5.000ms`

- **Candidate Status**: `TEACHER_CANDIDATE_PENDING_QA` *(Ứng viên kinh nghiệm thực tế trình QA kiểm duyệt; không phải kết quả tự sinh từ Selection/Reflection của Harness²)*
- **Domain**: `Linux Kernel TCP Stack`, `Ephemeral Port Exhaustion (TIME_WAIT)`, `Nginx Upstream Keepalive`, `Linux glibc DNS Timeout`

## Cue
Khi endpoint `/health` nông vẫn trả `200 OK (2–4ms)` nhưng vào giờ cao điểm log Nginx xuất hiện hàng loạt cảnh báo `connect() failed (99: Cannot assign requested address)` / `worker_connections are not enough` kèm `>24.000` kết nối `TIME_WAIT` dồn vào một đích upstream duy nhất, hoặc khi mọi giao dịch gọi sang dịch vụ phụ thuộc đều chậm thêm đúng một hằng số `~5.000ms`.

## Context
1. Trên máy chủ tải nội bộ chạy đồng thời Nginx (`:443`) chuyển tiếp lưu lượng sang HAProxy cục bộ (`127.0.0.1:<port>`), khi lưu lượng người dùng tăng mạnh vào buổi sáng (nhiều hơn giai đoạn trước do mở rộng phân hệ nghiệp vụ và fan-out request từ SPA), hệ thống bất ngờ phát sinh lỗi `502` ngắt quãng dù CPU và RAM máy chủ vẫn còn dư nhiều.
2. Ở một nhánh dịch vụ liên thông khác, các lượt gọi xác thực sang upstream bên ngoài thỉnh thoảng bị cộng thêm đúng `5,01 giây` độ trễ dù ứng dụng đích xử lý chỉ mất `25ms`.

## Hypotheses
1. **H1 (Tại sao trước đây không bị mà bây giờ mới nổ lỗi trên máy chủ tải?)**: Khi lưu lượng trung bình vượt ngưỡng tới hạn `~470 req/s` đi qua cùng một bộ tứ `(127.0.0.1, 127.0.0.1, <haproxy_port>)` mà không có `keepalive` (mỗi request mở và đóng 1 socket TCP mới giữ `TIME_WAIT` `60 giây`), tổng số socket `TIME_WAIT` chạm trần dải cổng mặc định của Linux `32768..60999` (`28.232` cổng)! Dưới ngưỡng `470 req/s` hệ thống chạy êm suốt nhiều tháng, nhưng vừa vượt ngưỡng là nổ lỗi `99: Cannot assign requested address` tức thì.
2. **H2 (Đứt `keepalive` do lỗi cấu hình ẩn trong `location {}`)**: Dù đã khai báo `upstream { keepalive 64; }`, nhưng trong `location {}` thiếu `proxy_http_version 1.1; proxy_set_header Connection "";` (hoặc bị dòng `proxy_set_header Connection "upgrade";` ghi đè), khiến Nginx vẫn đóng kết nối sau mỗi request!
3. **H3 (Dấu vân tay `+5.000ms` từ `/etc/resolv.conf` vs `nf_conntrack` đầy)**: Trễ cố định `5.000ms` ở pha `time_namelookup` là do nameserver đầu tiên trong `/etc/resolv.conf` mất phản hồi (`timeout:5` mặc định của `glibc`); còn trễ `1.000ms / 3.000ms` ở `time_connect` là do rớt gói `SYN` (`nf_conntrack: table full`).

## Lesson
- **Tách 4 pha bằng `curl -w` và đếm `ss -tan state time-wait` theo đích**: Chỉ cần 2 lệnh chỉ đọc này là phân biệt được ngay lỗi DNS (`+5.000ms`), lỗi `conntrack` (`+1.000ms/+3.000ms` + `dmesg`), hay lỗi cạn cổng ephemeral `TIME_WAIT` (`>24.000` socket tới cùng 1 `ip:port`).
- **Trị tận gốc kết hợp nới dư địa `0s` Downtime**:
  1. *Trị tận gốc*: Khai báo đủ `keepalive 256;` trong `upstream {}` kèm `proxy_http_version 1.1;` và `proxy_set_header Connection $connection_upgrade;` (qua `map` trả `""` khi không phải WebSocket) trong `location {}`. Số socket `TIME_WAIT` giảm ngay từ `>28.000` xuống chỉ còn vài chục kết nối `ESTABLISHED` tái sử dụng!
  2. *Nới dư địa cấp nhân không cần restart*: `sysctl -w net.ipv4.ip_local_port_range="10240 65535"` và `net.ipv4.tcp_tw_reuse=1` (cần `net.ipv4.tcp_timestamps=1`) được nhân đọc ngay lúc gọi `connect()`, áp dụng `0s` downtime mà **không cần restart Nginx/HAProxy hay reboot máy chủ** (và tuyệt đối không dùng `tcp_tw_recycle` đã bị xóa khỏi kernel 4.12+).
- **Cách giải thích cho lãnh đạo không thuần kỹ thuật**: Ví dải cổng mặc định như "quầy phát 28.000 thẻ ra vào, mỗi thẻ dùng xong phải khử trùng 60 giây mới phát lại; trước đây khách ít thì quay vòng kịp, nay lượng khách tăng vượt 470 lượt/giây mà mỗi tờ giấy lại phát 1 thẻ mới nên hết sạch thẻ — giải pháp là cho phép một luồng liên thông dùng chung thẻ đang mở (`keepalive`) và mở rộng tủ thẻ lên 55.000 số".

## Evidence
- Kiểm tra lịch sử 14 ngày `error.log*` và `ss -tan state time-wait` xác nhận sự tương quan trực tiếp giữa thời điểm lưu lượng giờ cao điểm chạm trần `~28.200` socket `TIME_WAIT` trên loopback với đợt cảnh báo kết nối. Sau khi bật chuẩn `upstream keepalive` + `map` `$connection_upgrade` và tinh chỉnh `sysctl`, lượng `TIME_WAIT` tụt từ hàng vạn xuống `< 200`, `0` lỗi `EADDRNOTAVAIL`.

## Confidence
`HIGH` — Xác minh định lượng bằng toán học `4-tuple` (`28.232 ports / 60s ≈ 470.5 req/s`) khớp hoàn toàn với số liệu socket thực tế trước và sau khi khắc phục.

## Limitations
- `net.ipv4.tcp_tw_reuse=1` chỉ áp dụng cho chiều **outbound (`connect()`)** từ máy chủ đi ra (như Nginx gọi sang HAProxy/Backend), không áp dụng cho chiều **inbound (`listen()`)** từ người dùng Internet gọi vào cổng `:443`.
