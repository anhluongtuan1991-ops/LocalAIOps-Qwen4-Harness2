HTTP probes both return 200. Continuing to check HAProxy stats, SSH processes, and Docker container info:

Đã có đủ dữ liệu thô. Parsing stats bằng script chuẩn của workspace để tránh đọc sai cột:

# Báo cáo kiểm tra thực tế — Infrastructure Lab (`lab-infra`, sys_763807c9)

Mọi số liệu dưới đây là probe sống chạy trực tiếp hôm nay (21/12/2026), không dùng cache `last_check_*` của inventory.

## 1. Health HTTP + chỉ số backend

**Nginx `:18080/health`** (endpoint `ep_a83c711a`) — **PASS**
```
$ curl -s http://127.0.0.1:18080/health
{"status": "ok", "service": "lab-infra-api", "time": 1797788845.5464275}   HTTP=200
```

**HAProxy `:18081/health`** (endpoint `ep_46130481`) — **PASS**
```
$ curl -s http://127.0.0.1:18081/health
{"status": "ok", "service": "lab-infra-api", "time": 1797788846.9982362}   HTTP=200
```

**HAProxy stats `:18404`** (endpoint `ep_04510ce2`, parse bằng `scripts/haproxy_stats.py` theo header, không index tay) — backend **PASS**:
| backend/server | status | act | bck | chkfail | chkdown | check | scur | stot | 2xx/4xx | downtime | lastchg (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `lab_api_back`/`app1` | **UP** | 1 | **0** | **0** | 0 | L4OK "Layer4 check passed" | 0 | 38 | 35/3 | 0 | 44800 |

Thỏa 3 điều kiện backend healthy: `status=UP` + `bck=0` + `chkfail=0`. `lastchg=44800s ≈ 12h24m` khớp với tiến trình/container uptime (mục 2) → không có failover/restart sau check.

## 2. Tiến trình + disk/memory trong lab-infra

**Tiến trình** (SSH `ep_42d07b7a`, `exit_code: 0`):
```
 13  1  root     12:24:52  nginx: master process nginx
 14  13 www-data 12:24:52  nginx: worker process   ... (58 worker www-data)
 89  1  root     12:24:52  haproxy -f /etc/haproxy/haproxy.cfg
```
Đếm bằng lệnh: `ps -e -o args | grep -c 'nginx: worker process'` → **58**; `grep -c '^haproxy'` → **1** (chạy từ đầu, etime 12h24m52s ≈ 12.4h). Khớp `docker ps` → `lab-infra  Up 12 hours` ⇒ không có crash-restart.

**Disk — scope HOST (nhãn rõ):** SSH từ trong container thấy procfs/overlay của host, không phải limit riêng của container:
```
$ df -h /   →  overlay  1.3T  844G used  402G avail  68% /
$ free -m   →  total 64284MB, used 20750MB, available 30740MB
$ loadavg   →  26.59 25.47 24.63  |  nproc = 56
```

**Memory/CPU — scope CONTAINER (`docker stats lab-infra --no-stream` từ host, giá trị giới hạn thật):**
```
CPU 0.05%  |  MEM 89.71MiB / 4GiB (2.19%)  |  PIDS 89  |  NET 399kB/836kB  |  BLK 73.8MB/6.04MB
```
Container dùng ~90MiB trong limit 4GiB — headroom rất lớn. (Số 64GB ở trên là *host*, không phải limit container.)

## 3. Kết luận

**Healthy toàn bộ theo từng mục bằng chứng:**
- Nginx 200 + HAProxy 200 payload đúng spec; backend `lab_api_back/app1` UP, L4OK, `bck=0`, `chkfail=0`, `downtime=0`.
- nginx master (1) + 58 worker và haproxy chạy, etime 12h24m khớp uptime container 12h → ổn định, không restart.
- Container `lab-infra` tiêu thụ 89.71MiB/4GiB (2.19%), CPU 0.05%, PIDS 89.

Hai note (không phải lỗi): (1) `worker_processes auto;` khiến container nhìn thấy 56 CPU host → sinh 58 worker nginx, đáng cân nhắc tuning; (2) load host 26.59/56 CPU là quan sát host-scope, không phản ánh riêng container — mọi kết luận trên chỉ khẳng định điều đã đo.