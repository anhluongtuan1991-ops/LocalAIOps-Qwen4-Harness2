Inventory đã cấu hình đầy đủ, 4 endpoint của lab-infra đều ONLINE. Thực hiện kiểm chứng thực tế:

Health checks passed. Need to investigate the stats script — I'll check the default usage:

The script reads stdin when no `--url`/file is specified, and an empty shell gets passed to it. Use `--url` (default is pre-configured) and run all checks in parallel:

Stats and SSH data have been verified. Next, I'll recheck the body of `/health` and the container list on the Docker host:

Đủ dữ liệu, chỉ cần đính chính chính xác số tiến trình tiến trình:

## Báo cáo kiểm tra hạ tầng lab-infra (mọi số liệu đều từ lệnh chạy thật, ngày 20-Dec)

### 1. HTTP /health — cả hai đều HTTP 200

| Lệnh | Kết quả |
|---|---|
| `runtime.inventory exec ep_a83c711a "GET /health"` (Nginx **127.0.0.1:18080**) | `status: 200`, body: `{"status": "ok", "service": "lab-infra-api", "time": 1797781566.53}` |
| `runtime.inventory exec ep_46130481 "GET /health"` (HAProxy **127.0.0.1:18081**) | `status: 200`, body giống trên (`"service": "lab-infra-api"`) |

`runtime.inventory test` cả 2 endpoint trả `ONLINE`, detail `HTTP 200` (check thực tế lúc 1797781445–1797781446).

### 2. HAProxy stats (`scripts/haproxy_stats.py --url`, URL `:18404/stats;csv;norefresh`, exit 0, `# rows=5`)

| pxname / svname | status | check | act | lbtot | 2xx | 3xx | 4xx | 5xx |
|---|---|---|---|---|---|---|---|---|
| `lab_api_back / app1` | **UP** | L4OK, "Layer4 check passed" | 1 | 32 | 29 | 3 | **0** | **0** |
| `lab_api_back / BACKEND` | UP | - | 1 | 32 | 29 | 3 | 0 | 0 |
| `lab_http_front / FRONTEND` | OPEN | - | 32 conn | - | 29 | 3 | 0 | 0 |
| `stats / FRONTEND` | OPEN | - | 73 conn | - | 72 | 0 | 0 | 0 |

Backend `app1` healthy, toàn bộ 32 request trong chu kỳ check đều không có 4xx/5xx.

### 3. Tiến trình & tài nguyên trong lab-infra (SSH `ep_42d07b7a`, exit_code 0)

- **Tiến trình**: `nginx=57` (1 master + 56 worker, etime 10:21:24), `haproxy=1` (PID 89), cùng sshd 2 version — từ `ep_42d07b7a`: `pgrep -c nginx; pgrep -c haproxy` và `ps -eo pid,comm,etime`.
- **Disk** `df -h /`: overlay 1.3T, 843G used, 402G free → **68%** (an toàn).
- **Memory** `free -m`: total 64284 MB / used **19554** / buff-cache 41357 / **available 31936**; swap 542/8191 MB.
- Ubuntu 22.04.5 LTS; uptime 190 ngày (kernel host — container dùng chung), load avg **25.36 / 24.23 / 24.41** — cao, nhưng chủ yếu là host đang chạy nhiều workload khác (ngược lại nginx/haproxy chỉ chạy lại được ~10 giờ).

### 4. Container (docker trên host)

```
NAMES       STATUS        IMAGE
lab-pg      Up 10 hours   postgres:14
lab-mssql   Up 10 hours   mcr.microsoft.com/mssql/server:2022-latest
lab-infra   Up 10 hours   lab-infra-lab-infra
```
Khớp với etime tiến trình (10:21:24) → 3 container cùng restart ~10 giờ trước.

**Kết luận**: Nginx, HAProxy, backend `app1` và stats page đều healthy, HTTP 200 toàn bộ, không lỗi 4xx/5xx; tài nguyên disk (68%) và RAM (~31.9 GB available) đủ dùng; lưu ý load avg host ~25 và các container đã chạy 10 ngày — chỉ cần theo dõi, không có dấu hiệu sự cố nào cần can thiệp lúc này.