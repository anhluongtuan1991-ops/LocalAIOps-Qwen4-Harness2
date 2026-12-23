# Sổ Tay Lệnh Chẩn Đoán Nhanh Chỉ Đọc (`100% Read-Only Diagnostic QuickRef`)

> **Nguyên tắc sử dụng**: Toàn bộ các lệnh dưới đây là **chỉ đọc (`0` tác động cấu hình, `0` gián đoạn dịch vụ, có giới hạn đầu ra tránh treo `PipeTimeout`)**, dùng để thu thập bằng chứng thực tế xác minh hoặc bác bỏ giả thuyết.

---

## 1. Đo Tách 4 Pha Giao Thức (`DNS -> TCP -> TLS -> TTFB`) & Kiểm Chứng HTTP/2 Coalescing

```bash
# 1. Đo tách 4 pha độ trễ (luôn bật pipefail nếu nối ống để giữ mã thoát của curl)
curl -sS -o /dev/null --connect-timeout 5 --max-time 15 \
  -w "http=%{http_code} ver=%{http_version} dns=%{time_namelookup}s tcp=%{time_connect}s tls=%{time_appconnect}s ttfb=%{time_starttransfer}s total=%{time_total}s\n" \
  https://service.example.org/health/ready

# 2. Kiểm thử cục bộ một vhost trên cổng staging/production mà không phụ thuộc DNS ngoài
curl -ksS --resolve app.example.org:443:127.0.0.1 -I https://app.example.org/

# 3. Tái hiện lỗi HTTP 421 Misdirected Request (HTTP/2 Connection Coalescing qua chứng chỉ Wildcard)
curl -ksS --http2 -H "Host: app-files.example.org" \
  --resolve app.example.org:443:127.0.0.1 \
  -o /dev/null -w "Coalesced_HTTP=%{http_code}\n" https://app.example.org/
```

---

## 2. Kiểm Tra Cấu Hình Hiệu Lực & Trạng Thái Worker Nginx

```bash
# Đọc toàn bộ cấu hình đang nạp (cả khối http {} L7 lẫn stream {} L4 TCP) & kiểm tra cú pháp tĩnh
nginx -T 2>/dev/null | grep -n -E "server_name|proxy_pass|keepalive|stream|listen"
nginx -t

# Phát hiện các tiến trình 'worker process is shutting down' bị treo ngốn CPU
ps -eo pid,ppid,pcpu,pmem,etime,args --sort=-pcpu | grep "nginx:" | grep -v grep

# Phân bố mã HTTP trên 5.000 dòng log gần nhất (tự tìm mã sau chuỗi HTTP/x.x, không phụ thuộc lệch cột)
tail -n 5000 /var/log/nginx/access.log | awk 'match($0, /HTTP\/[0-9.]+" [0-9]{3}/) {print substr($0, RSTART+RLENGTH-3, 3)}' | sort | uniq -c | sort -nr
```

---

## 3. Đọc Trạng Thái Tức Thời & Lỗi Giao Thức HAProxy (Tránh Quét Wildcard Log Lớn)

```bash
# 1. Lấy bảng CSV stats dưới 1 giây (BẮT BUỘC bọc URL trong nháy đơn vì ký tự ';')
curl -sS 'http://127.0.0.1:18404/stats;csv;norefresh' | cut -d, -f1,2,18,19,21,22,34,57 | column -s, -t | head -n 40

# 2. Đọc bộ đệm lỗi khung HTTP/chunked bị từ chối thành 502 (dùng socket level operator chỉ đọc)
socat - UNIX-CONNECT:/run/haproxy/stats.sock <<< "show errors" | head -n 80

# 3. Kiểm tra cú pháp tệp cấu hình HAProxy ngoại tuyến
haproxy -c -f /etc/haproxy/haproxy.cfg
```

---

## 4. Chẩn Đoán Lưu Trữ Linux VFS (`ENOSPC`), Ngăn Xếp TCP (`TIME_WAIT` / `conntrack`) & Đồng Hồ NTP

```bash
# Bộ 3 lệnh bắt trọn 4 nguyên nhân ENOSPC (Block, Inode, Deleted-Open FD, ext4 5% Reserve)
df -hT && df -i
du -xhd1 / 2>/dev/null | sort -h
find /proc/[0-9]*/fd -lname '*(deleted)*' -printf '%p -> %l\n' 2>/dev/null | head -n 50

# Kiểm tra quyền thư mục /var/log và chạy thử khô logrotate
stat -c "%a %U:%G %n" /var/log
logrotate -d /etc/logrotate.d/haproxy 2>&1 | grep -iE "error|insecure|skipping" || echo "LOGROTATE_DRYRUN_CLEAN"

# Kiểm tra cạn cổng ephemeral TIME_WAIT theo đích, listen backlog và bảng nf_conntrack
ss -s
ss -tan state time-wait | awk 'NR>1 {print $4}' | sort | uniq -c | sort -nr | head -n 10
ss -tlpn
sysctl net.ipv4.ip_local_port_range net.ipv4.tcp_tw_reuse net.ipv4.tcp_timestamps net.netfilter.nf_conntrack_count net.netfilter.nf_conntrack_max 2>/dev/null

# Kiểm tra đồng bộ thời gian hệ thống (NTP / Chrony)
timedatectl status
chronyc tracking 2>/dev/null || true
```

---

## 5. Kiểm Toán Máy Chủ Docker Đồng Cư Đa Hệ Thống

```bash
# Ánh xạ Container <-> Host Port <-> Mạng Custom Bridge (kèm cổng DNAT ẩn khi tắt userland-proxy)
docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}"
ss -tulpn
iptables -t nat -S DOCKER 2>/dev/null || true

# Kiểm chứng danh sách Database và kích thước thật bên trong đúng container PostgreSQL dự án
docker exec <project_pg_container> psql -U <db_user> -d postgres \
  -c "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database WHERE datistemplate = false ORDER BY pg_database_size(datname) DESC;"
```
