## Báo cáo kiểm tra thực tế hạ tầng lab-infra

**1) HTTP /health & HAProxy stats (bằng chứng: `curl` qua các endpoint đã cấu hình)**

| Kiểm tra | Lệnh | Kết quả thực tế |
|---|---|---|
| Nginx `/health` | `curl http://127.0.0.1:18080/health` | `{"status": "ok", "service": "lab-infra-api", ...}` — **HTTP_CODE=200** |
| HAProxy `/health` | `curl http://127.0.0.1:18081/health` | Cùng payload `lab-infra-api` — **HTTP_CODE=200** |
| HAProxy stats | `curl 'http://127.0.0.1:18404/stats;csv;norefresh'` | Header `# pxname,svname,...` hợp lệ; backend **`lab_api_back/app1`: status=0, check=UP, lbtot=2272** (tăng lên sau các request test); frontend `lab_http_front` OPEN |

**2) Tiến trình & tài nguyên trong container lab-infra (SSH `ep_42d07b7a`, exit_code=0)**

- `ps aux`: **nginx master (PID 13, root)** + nhiều worker `www-data`; **haproxy (PID 89, root)** chạy `-f /etc/haproxy/haproxy.cfg` — cả 2 tiến trình đều đang chạy.
- Disk: `overlay 1.3T`, **Used 843G / Avail 402G — 68%** trên `/`.
- Memory: total **64284 MB**, used **17880 MB**, available **~34188 MB**; swap dùng 414/8191 MB.

**Kết luận**: Nginx và HAProxy đều `HTTP 200` healthy, HAProxy backend `lab_api_back/app1` trạng thái **UP** (L7 qua `/health`, L4 check OK), tiến trình active bên trong container, disk 68% và memory còn dư ~34 GB — hạ tầng ổn định.