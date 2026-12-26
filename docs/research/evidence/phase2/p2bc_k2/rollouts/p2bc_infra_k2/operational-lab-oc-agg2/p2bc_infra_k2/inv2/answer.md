Danh mục đã được xác minh. Tiếp theo, chạy các kiểm tra thực tế song song — HTTP health, stats CSV, và các lệnh qua SSH:

Các lệnh ghi xuống `/tmp` đã bị chặn do rule, nhưng việc đọc file thì bình thường (stats CSV đã được lưu thành công). Tôi sẽ dùng script để phân tích và chạy các lệnh qua SSH để kiểm tra tiến trình và tài nguyên.

Script yêu cầu truyền `--url`. Tôi sẽ chạy nó cùng với một lệnh đếm worker và kiểm tra bên phía host về mặt container:

# Báo cáo kiểm thử hạ tầng lab-infra (06/12, thực tế qua endpoint & SSH)

## 1) HTTP /health

| Endpoint | Lệnh | Kết quả |
|---|---|---|
| Nginx `:18080/health` | `curl -s -w 'HTTP_CODE=%{http_code}' http://127.0.0.1:18080/health` | **HTTP 200** — body `{"status": "ok", "service": "lab-infra-api", ...}` |
| HAProxy `:18081/health` | `curl` tương tự | **HTTP 200** — `{"status": "ok", ...}` |
| HAProxy Stats `:18404` | `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` (URL trong nháy đơn) | **200**, CSV hợp lệ (header `# pxname,svname,...`, 6 dòng) |

**HAProxy stats** (parse bằng `scripts/haproxy_stats.py`, map theo header, không dùng index cứng):
- `lab_http_front/FRONTEND`: OPEN, stot=34, **hrsp_2xx=31, hrsp_4xx=3**, hrsp_5xx=0
- `lab_api_back/app1`: **status=UP, check L4OK** ("Layer4 check passed"), weight=1, act=1, bck=0, **downtime=0**, scur=0, stot=lbtot=34
- `stats` listener: 2xx=78 (chính là các curl check vừa thực hiện)

→ Lưu ý: 3请求 4xx trên `app1` trùng khớp với việc chỉ route `/health` và `/api/*` (404 là đúng config, không phải lỗi).

## 2) Tiến trình & tài nguyên bên trong container `lab-infra` (SSH `ep_42d07b7a`)

- **Kernel/host**: `uname -r` → `5.15.0-181-generic`; uptime host 190 ngày.
- **Processes**: `ps aux | egrep 'nginx|haproxy'` →
  - `root 13 ... nginx: master process nginx` + **56 worker** (`grep -c '[n]ginx: worker'` = 56)
  - `root 89 haproxy -f /etc/haproxy/haproxy.cfg` (RSS ~2MB)
- **Disk**: `df -h /` → `overlay 1.3T, used 843G, avail 402G, 68%`
- **Memory**: `free -m` → total 64284 MB, used 19540, **available 31950 MB**, buff/cache 41427; swap 542/8191 MB dùng
- **Load average**: 26.10 → cao (190 ngày uptime host, worth watching nhưng không ảnh hưởng procs nginx/haproxy chạy bình thường)
- Container check qua host `docker ps` (chạy song song trong workspace):
  ```
  lab-pg     Up 10 hours
  lab-mssql  Up 10 hours
  lab-infra  Up 10 hours
  ```
  (`docker ps` từ trong container SSH báo "Cannot connect to the Docker daemon" — đúng kỳ vọng, `/var/run/docker.sock` không mount vào trong.)

## Kết luận
Hạ tầng **ONLINE toàn bộ**: Nginx + HAProxy /health đều 200, backend `app1` UP với L4 check pass, không có downtime/5xx; tiến trình nginx (master + 56 workers) và haproxy chạy ổn định; disk còn 402G (68% used), RAM available ~32GB. Lưu ý duy nhất: load host ~26 và `lab-pg`/`lab-mssql` endpoints trong inventory đang `UNREACHABLE` do thiếu module `pg8000`/`pytds` (lỗi module, không phải DB chết).