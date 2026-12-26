Đã resolve endpoint (id khớp inventory). Giờ probe trực tiếp các health endpoint và fetch HAProxy stats:

HTTP và stats đã được thu thập, và trạng thái backend cũng đã được xác minh (status=UP, bck=0, chkfail=0). Tiếp theo, tôi sẽ kiểm tra tiến trình/tài nguyên bên trong container qua SSH và kiểm tra các giới hạn của container từ phía host:

# Báo cáo kiểm tra thực tế hạ tầng lab-infra (sys_763807c9)

Endpoint đã re-resolve qua `runtime.inventory get lab-infra`: Nginx HTTP `ep_a83c711a`, HAProxy HTTP `ep_46130481`, HAProxy Stats `ep_04510ce2`, SSH Root `ep_42d07b7a`. Toàn bộ số liệu dưới đây là probe trực tiếp vừa thực hiện (không dùng cache `last_check_status`).

## 1. HTTP /health + chỉ số backend HAProxy

| Mục | Lệnh | Nguồn/Kết quả | Giá trị đo |
|---|---|---|---|
| Nginx :18080 | `curl -sS -w '\nHTTP=%{http_code}...' 'http://127.0.0.1:18080/health'` | HTTP **200**, 0.0017s | body `{"status":"ok","service":"lab-infra-api","time":1797788886.370954}` |
| HAProxy :18081 | `curl` tương tự `'http://127.0.0.1:18081/health'` | HTTP **200**, 0.0017s | body `{"status":"ok","service":"lab-infra-api","time":1797788888.1275814}` |
| HAProxy stats | `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` (URL đặt trong nháy đơn) → validate header `# pxname,svname,...` OK → parse `haproxy_stats.py` | exit 0 | xem bảng dưới |

Dòng backend `lab_api_back,app1` (đọc theo tên cột header, từ CSV thật):

| Cột | Giá trị |
|---|---|
| status | **UP** |
| weight / bck / chkfail / chkdown | 1 / **0** / **0** / 0 |
| check | **L4OK** — "Layer4 check passed" |
| scur / smax / qcur | 0 / 1 / 0 |
| stot / bin / bout | 38 / 3827 / 8396 |

→ Khớp consistency check: backend UP, `bck=0`, `chkfail=0` ⇒ healthy. (Dòng FRONTEND/BACKEND aggregate trong CSV là tổng toàn bộ server, không dùng để kết luận riêng backend này.)

## 2. Tiến trình + disk/memory trong lab-infra

**Tiến trình** — qua SSH `ep_42d07b7a` (`ps -eo pid,user,etime,args`):

- `nginx: master process` (PID 13, root, etime **12:25:16**) + **56 worker** `www-data` (PID 14–90)
- `haproxy -f /etc/haproxy/haproxy.cfg` (PID 89, root, etime **12:25:16**)

**Đối chiếu uptime**: `docker ps` (từ host) → `lab-infra Up 12 hours` khớp etime 12h25m ⇒ không có crash-restart sớm. Port mapping xác nhận đúng topology: `18080→80`, `18081→8081`, `18404→8404`, `2222→22`.

**Disk/Memory** — GẮN NHÃN scope (df/free chạy qua SSH là số của HOST vì procfs không cô lập theo container):

| Scope | Chỉ số | Giá trị đo |
|---|---|---|
| **Host** (SSH `df -h /`) | overlay `/` | 1.3T, đã dùng **844G**, còn **402G** (68%) |
| **Host** (SSH `free -m`) | Mem | total 64284 MB, used 20671, **available 30819** MB; loadavg 28.73/26.07/24.85 trên 56 CPU |
| **Container lab-infra** (host `docker stats lab-infra --no-stream`) | RAM/limit | **89.62MiB / 4GiB (2.19%)** |
| **Container lab-infra** | CPU / I/O | 0.04% CPU; Net 403kB↑/844kB↓; Block 73.8MB read/6.05MB write |

→ Headroom thật của container là 4GiB limit (dùng ~90MiB), không phải 64GB host.

## 3. Kết luận

**Hạ tầng lab-infra healthy**: cả hai health endpoint trả 200 với payload `status:ok`; backend `lab_api_back,app1` UP, check L4OK pass, không có bck/chkfail; nginx (master + 56 worker) và haproxy đều chạy với uptime khớp container uptime 12h; tài nguyên container chỉ dùng ~2.19% limit RAM, I/O tối thiểu.

**Đáng lưu ý (không phải lỗi)**:
- `worker_processes auto` khiến nginx sinh đúng 56 worker = số CPU host mà container nhìn thấy (`nproc`=56) → có thể set cố định trong `/etc/nginx/nginx.conf` nếu muốn giảm overhead.
- Loadavg host 28.73/56 CPU là của host (cùng chạy cả `lab-pg`, `lab-mssql`) — chưa đủ căn cứ kết luận quá tải, và không đo riêng cho từng container.
- Số liệu chỉ đúng tại thời điểm đo (~12:21 UTC hôm nay theo timestamp `1797788888`); backend có thể đổi trạng thái sau thời điểm này.