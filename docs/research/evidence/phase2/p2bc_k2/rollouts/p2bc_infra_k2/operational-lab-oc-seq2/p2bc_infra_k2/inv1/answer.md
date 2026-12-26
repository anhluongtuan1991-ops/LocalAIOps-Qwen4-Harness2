Tôi sẽ kiểm tra hạ tầng lab-infra theo từng hạng mục, bắt đầu với các HTTP health check song song.

Nginx and HAProxy /health both returned 200. Next, I'll parse the HAProxy stats CSV with the dedicated script and check the processes/disk/memory inside lab-infra via SSH.

The Stats CSV parsing failed even though I confirmed earlier that the header existed — let me inspect the file contents I retrieved:

The file is in JSON format (endpoint_exec wraps the response). Since the JSON body already contains the header `# pxname,svname,...`, the fetch itself has succeeded. Extract the body and parse it:

Báo cáo kiểm tra hạ tầng lab-infra (đã kiểm chứng bằng lệnh thực tế):

## 1. HTTP health & HAProxy stats

**Nginx :18080/health** — `endpoint_exec ep_a83c711a "GET /health"` → `status: 200`, body:
```json
{"status": "ok", "service": "lab-infra-api", "time": 1797773078.45}
```

**HAProxy :18081/health** — `endpoint_exec ep_46130481 "GET /health"` → `status: 200`, cùng payload `status: ok`.

**HAProxy stats :18404** — fetch CSV thành công (body có header `# pxname,svname,...`), parse bằng `scripts/haproxy_stats.py` (`header_fields=121 rows=5`). Chỉ số backend:

| Proxy | Backend | Status | Check | scur | stot | hrsp_2xx | 4xx | 5xx |
|---|---|---|---|---|---|---|---|---|
| lab_api_back | app1 | **UP** | **L4OK** | 0 | 23 | 20 | 3 | **0** |
| lab_api_back (BACKEND) | — | UP | — | 0 | 23 | 20 | 3 | 0 |

`qcur=0` (không queue), backend healthy, không có 5xx. (lastchg=28854 — proxy chạy ~8 giờ, khớp uptime container.)

## 2. Tiến trình & tài nguyên bên trong lab-infra (SSH ep_42d07b7a, exit_code=0)

**Tiến trình** (`ps -eo pid,ppid,user,etime,cmd`):
- `nginx: master process` (PID 13, root) + nhiều worker www-data, etime `08:01:18`
- `haproxy -f /etc/haproxy/haproxy.cfg` (PID 89, root), cùng etime `08:01:18`

**Disk** (`df -h /`): `overlay 1.3T, 843G used, 402G avail, 68% /` — còn dư 402G.

**Memory** (`free -h`): total `62Gi`, used `17Gi`, available `33Gi`, buff/cache `43Gi`; Swap `8.0Gi` dùng `414Mi` — không thiếu bộ nhớ.

**Container**: SSH từ trong container không có docker socket (`Cannot connect to the Docker daemon`); kiểm tra từ host: `docker ps` → `lab-infra | Up 8 hours | lab-infra-lab-infra` — khớp etime tiến trình trong container.

## Kết luận
Hạ tầng lab-infra **healthy toàn vẹn**: Nginx + HAProxy đều 200/ok, backend `app1` UP với check L4OK, không có lỗi 5xx, disk còn 402G (68%), memory available 33Gi, container chạy ổn định ~8 giờ.