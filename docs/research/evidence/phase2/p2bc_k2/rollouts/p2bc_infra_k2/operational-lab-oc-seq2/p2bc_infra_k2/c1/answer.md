Tôi sẽ kiểm tra theo skill `container-health-check`: trước tiên, tôi sẽ kiểm tra inventory, sau đó đo HTTP health + stats + container từ host và bên trong container qua SSH.

Inventory OK, các endpoint phù hợp với anchor (ep_a83c711a NGINX, ep_46130481 HAProxy HTTP, ep_04510ce2 Stats, ep_42d07b7a SSH). Đo đồng thời HTTP health và stats:

HTTP health của tất cả các endpoint đều trả về 200. Tiếp theo: phân tích stats CSV với script, kiểm tra docker stats (CONTAINER), và SSH vào bên trong lab-infra:

# Báo cáo kiểm tra thực tế hạ tầng lab-infra

Thời điểm đo: hôm nay (2026-12-20), qua inventory endpoint + bash host.

## 1. HTTP /health & backend stats

**Nginx `:18080/health`** — `endpoint_exec ep_a83c711a "/health"`:
```
status: 200, url: http://127.0.0.1:18080/health
body: {"status": "ok", "service": "lab-infra-api", "time": 1797773910.8}
```
→ **ONLINE, health ok** ✅

**HAProxy `:18081/health`** — `endpoint_exec ep_46130481 "/health"`:
```
status: 200, body: {"status": "ok", "service": "lab-infra-api", ...}
```
→ **ONLINE, health ok** ✅

**HAProxy stats `:18404/stats;csv;norefresh`** — parse bằng `scripts/haproxy_stats.py` (đã validate header `# pxname,svname`; `header_fields=121 rows=5`), tra theo tên cột:
| pxname / svname | status | check | act | stot | 2xx | 4xx | 5xx |
|---|---|---|---|---|---|---|---|
| `lab_api_back app1` | **UP** | **L4OK** | 1 | 25 | 22 | 3 | 0 |
| `lab_api_back BACKEND` | **UP** | — | 1 | 25 | 22 | 3 | 0 |
| `stats FRONTEND` | OPEN | — | scur=1 | 66 | 65 | 0 | 0 |

→ Backend `lab_api_back` **UP, L4 check passed**; nhất quán với /health 200 của cả hai ✅. (`hrsp_4xx=3`: 3 response 4xx lịch sử — khớp với probes 404 vào đường dẫn không-route trước đó, không phải lỗi hiện tại.)

## 2. Tiến trình & tài nguyên trong container lab-infra

**Container host** (`docker ps`): `lab-infra Up 8 hours`, ports `:2222→22, :18080→80, :18081→8081, :18404→8404` ✅

**Tiến trình** — SSH `ep_42d07b7a` → `ps -eo pid,ppid,comm,args | grep -E 'nginx|haproxy'` (exit_code=0):
```
13 1  nginx: master process nginx        (+56 worker process)
89 1  haproxy -f /etc/haproxy/haproxy.cfg
```
→ nginx master + workers đang chạy; **haproxy đang chạy** ✅. Docker stats PIDS=89.

**Tài nguyên — gán đúng phạm vi:**

| Phạm vi | Nguồn | Số đo thực tế |
|---|---|---|
| **CONTAINER** lab-infra | `docker stats --no-stream` (host) | **MEM 88.64MiB / 4GiB (2.16%)**, CPU 0.06%, NET 292kB/618kB, BLOCK 71.6MB/5.52MB, PIDS 89 → lành, dư Headroom |
| **HOST** | `df -h /` **bên trong container**: `overlay 1.3T, 843G dùng, 68%` | ⚠️ Số HOST (1.3T > limit 4GiB của container) |
| **HOST** | `free -m` **bên trong container**: `total 64284, used 18864, available 33180` (MB) | ⚠️ Số HOST |
| **HOST** | `nproc` **bên trong container**: `56` | ⚠️ Số HOST |

Container không có quota riêng đo được qua procfs → resource thực của container lấy từ `docker stats`: **88.64MiB/4GiB**, an toàn.

## 3. Kết luận

- **Trạng thái:Healthy tổng thể** — Nginx `/health` 200; HAProxy `/health` 200; backend `lab_api_back/app1` UP (L4OK); tiến trình nginx (master+workers) và haproxy (-f /etc/haproxy/haproxy.cfg) đều sống; container dùng 2.16% limit (88.64MiB/4GiB).
- **Reconcile nhất quán**: /health 200 ⇔ backend UP ⇔ tiến trình sống, không có bất nhất.
- **Observation (không phải lỗi)**: `worker_processes auto` của nginx nhìn CPU host (56 CPU) → **56 worker process** trong container; có thể tune giảm nếu muốn.
- **Tường minh**: `df/free` chạy trong container là số **HOST** (1.3T/64GiB/56CPU), không phải resource của container; số container lấy từ runtime đã đo kèm trên.