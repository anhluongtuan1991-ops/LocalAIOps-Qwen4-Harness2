# Tài Liệu Chuẩn Kỹ Thuật Chính Thức & Ma Trận Tương Thích Phiên Bản

> **Mục đích**: Cung cấp nguồn tham chiếu chính thống (RFC, Linux Kernel man-pages, tài liệu module chính thức của Nginx, HAProxy, Docker, SQLite) và phạm vi phiên bản phần mềm tương thích cho toàn bộ các gói `Skills`, `Memory`, `Experience` và `Scripts` trong `knowledge/infrastructure/`.

---

## 1. Ma Trận Tương Thích Hệ Điều Hành & Phần Mềm Hạ Tầng

| Thành phần | Phiên bản đã kiểm chứng thực tế | Lưu ý tương thích quan trọng giữa các phiên bản |
| :--- | :--- | :--- |
| **Ubuntu Server LTS** | `20.04 LTS`, `22.04 LTS`, `24.04 LTS` | Thư mục `/var/log` mặc định có quyền `0775` thuộc `root:syslog` $\rightarrow$ mọi tệp `logrotate` xoay trực tiếp dưới `/var/log/` bắt buộc khai báo `su root syslog`. |
| **CentOS / RHEL / Rocky / AlmaLinux** | `CentOS 7.9`, `Rocky / AlmaLinux 8.x – 9.x` | Trên CentOS 7 chạy Docker với `userland-proxy=false`, cổng publish đi qua `iptables` DNAT không hiện trên `ss -tulpn`; `SELinux=enforcing` yêu cầu kiểm tra boolean `httpd_can_network_connect`; phân vùng XFS cho Docker `overlay2` bắt buộc có `ftype=1`. |
| **Windows Server & IIS (Upstream)** | `Windows Server 2016 / 2019 / 2022`, `IIS 10.0` | Khi đóng vai trò backend phía sau Nginx/HAProxy: tách biệt lỗi L4 TCP mở nhưng AppPool trả `HTTP 500/503` (cần L7 `option httpchk`) với nghẽn CLR Thread Pool / khóa DB (`Tr` tăng cao đồng loạt). |
| **Nginx / OpenResty / NPM** | `Nginx 1.18.0 – 1.26+`, `Nginx Proxy Manager v2.10 – v2.12+` | Từ Nginx `1.25.1+`, cú pháp `listen 443 ssl; http2 on;` thay thế dần `listen 443 ssl http2;`; `proxy_ssl_server_name` vẫn mặc định `off` trên mọi phiên bản; `worker_shutdown_timeout` hỗ trợ từ `1.11.11+`. |
| **HAProxy** | `HAProxy 2.2 LTS`, `2.4 LTS`, `2.6 LTS`, `2.8 LTS` | Ký hiệu bộ 5 đồng hồ định thời HTTP trong tài liệu 2.x+ chuẩn hóa là `TR/Tw/Tc/Tr/Ta` (tương ứng vị trí `Tq/Tw/Tc/Tr/Tt` cũ); cú pháp `http-check send meth GET uri ...` chuẩn hóa cho 2.2+. |
| **Docker Engine & Compose** | `Docker 20.10 – 27.x`, `Compose v2` | Chỉ mạng `user-defined bridge` mới có embedded DNS (`127.0.0.11`) phân giải theo tên container/service; mạng `bridge` mặc định không có DNS theo tên. |
| **Linux Kernel** | `3.10` (RHEL/CentOS 7), `5.15` (Ubuntu 22.04), `6.8` (Ubuntu 24.04) | `net.ipv4.tcp_tw_recycle` đã bị **xóa bỏ hoàn toàn từ Linux 4.12** (cấm sử dụng); `net.ipv4.tcp_tw_reuse` yêu cầu `net.ipv4.tcp_timestamps=1` và chỉ tác động chiều outbound `connect()`. |
| **Python Runtime (Scripts)** | `Python 3.10`, `3.11`, `3.12+` | Trong thư viện chuẩn `ipaddress` (đặc biệt từ Python `3.11+`), các dải RFC 5737 / CGNAT có `is_global == False` và một số dải đặc biệt có `is_private == True` — cần phân lớp tường minh như trong `safe_scanner_blocklist_and_dlp.py`. |

---

## 2. Danh Mục Đặc Tả RFC & Tài Liệu Gốc Chính Thức

1. **HTTP/1.1, HTTP/2 & TLS**:
   - **RFC 9112 (HTTP/1.1 Message Syntax and Routing)** — Section 7.1 (`Chunked Transfer Coding`) & Section 6.1 (`Transfer-Encoding` không được đi kèm `Content-Length`).
   - **RFC 9113 (HTTP/2)** — Section 9.1.1 (`Connection Reuse` / Coalescing) & Section 4.2.1 (`421 Misdirected Request`).
   - **RFC 6066 (TLS Extensions)** — Section 3 (`Server Name Indication - SNI`).
   - **RFC 6749 & OpenID Connect Core 1.0** — OAuth 2.0 Authorization Code Flow, `Location` redirect parameters & token confidentiality.
   - **W3C Referrer Policy** — Mặc định `strict-origin-when-cross-origin` trên trình duyệt hiện đại và tác động cắt đường dẫn `Referer`.
2. **Nginx Official Module Documentation (`nginx.org/en/docs/`)**:
   - `ngx_http_core_module`: Ngữ nghĩa biến `$uri` vs `$request_uri`, `large_client_header_buffers`, `error_page`, `worker_shutdown_timeout`.
   - `ngx_http_proxy_module`: Quy tắc kế thừa `proxy_set_header`, `proxy_http_version 1.1`, `proxy_ssl_server_name`, `proxy_buffer_size` / `proxy_buffers`, `proxy_buffering`.
   - `ngx_http_upstream_module`: `keepalive`, `keepalive_timeout`, biến `$upstream_connect_time`, `$upstream_header_time`, `$upstream_response_time`.
   - `ngx_http_map_module`, `ngx_http_geo_module`, `ngx_http_realip_module`, và `ngx_stream_core_module` (chuyển tiếp TCP L4).
3. **HAProxy Official Documentation (`docs.haproxy.org`)**:
   - *Configuration Manual* Section 8.2.3 (`HTTP Log Format`), Section 8.4 (`Timing Events: TR/Tw/Tc/Tr/Ta` & `+Ta` under `option logasap`), Section 8.5 (`Session State at Disconnection` — 4-character `%tsc` flags).
   - *Management Guide* Section 9.3 (`Unix Socket Commands`: `show info`, `show stat`, `show errors` và phân quyền `level user / operator / admin`).
4. **Linux Kernel, Filesystem & System Utilities**:
   - Linux man-pages: `unlink(2)`, `flock(2)` (Open File Description semantics), `rename(2)` (atomic same-mount replacement), `ext4(5)`, `tune2fs(8)`, `resolv.conf(5)` (`timeout:5`), `logrotate(8)` (`su user group`), `systemd.unit(5)` & `systemd.exec(5)` (`LimitNOFILE`).
   - Linux Kernel Networking Docs: `Documentation/networking/ip-sysctl.rst` (`ip_local_port_range`, `tcp_tw_reuse`) & `nf_conntrack-sysctl.rst`.
5. **Docker, SQLite & Thống kê Định lượng**:
   - Docker Docs: *Networking overview (`User-defined bridges`)* & *Packet filtering and firewalls (`userland-proxy` & `firewalld` interaction)*.
   - SQLite Docs: *Write-Ahead Logging (`WAL`)* & *Online Backup API (`.backup`)*.
   - Hyndman, R. J. & Fan, Y. (1996), *"Sample Quantiles in Statistical Packages"*, *The American Statistician*, 50(4), 361–365 (cơ sở toán học phân biệt `nearest_rank` và `Type 7 linear interpolation`).
