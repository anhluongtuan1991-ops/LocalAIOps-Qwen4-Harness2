Đã hoàn tất kiểm tra. Báo cáo theo mô hình practitioner (nhãn phạm vi HOST/CONTAINER cho mọi số đo):

## 1) HTTP /health + backend stats

| Endpoint | Lệnh | Kết quả thật |
|---|---|---|
| Nginx `:18080/health` | `curl -s -o /dev/null -w 'HTTP:%{http_code}' http://127.0.0.1:18080/health` | `HTTP:200`, body: `{"status":"ok","service":"lab-infra-api",...}` |
| HAProxy `:18081/health` | tương tự | `HTTP:200`, body: `{"status":"ok",...}` |
| HAProxy Stats `:18404` | `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh' \| python3 scripts/haproxy_stats.py` | header hợp lệ (`rows=5`), `lab_api_back/app1` **UP**, check **L4OK**, `stot=30, hrsp_2xx=27, hrsp_4xx=3, hrsp_5xx=0, scur=0` |

Đối chiếu nhất quán: `/health` 200 ⇔ backend UP/L4OK ⇔ tiến trình nginx/haproxy đang chạy — nhất quán. `hrsp_4xx=3` là các request 404 trên đường dẫn không route (khác `/health`), không phải lỗi (HAProxy `:18081/` vốn 404 theo config).

## 2) Tiến trình + disk/memory

**CONTAINER `lab-infra`** (`docker ps`: `Up 9 hours`, port 2222/18080/18081/18404):
- `ps` qua SSH `ep_42d07b7a` (exit_code 0): `nginx: master process` + **58 worker**; haproxy `-f /etc/haproxy/haproxy.cfg` (pid 89). Điểm đáng lưu ý: 58 worker do `worker_processes auto` nhìn CPU host (HOST có 56 CPU theo `nproc`) — không phải lỗi, có thể tune bằng `worker_processes` cố định.
- `docker stats lab-infra --no-stream` (nguồn **CONTAINER runtime**): `88.06MiB / 4GiB` RAM (≈2.15%), CPU 0.04%, **PIDS = 89** (= 1 master + 58 nginx worker + 1 haproxy + shell — khớp với `ps`).

**procfs trong container** (`df -h /`, `free -m` qua SSH — không cô lập, thực chất là số **HOST**):
- DISK (HOST): `overlay 1.3T / used 843G / 402G frei / 68%` — đây là filesystem backing của docker, không phải limit riêng của container. Đối chiếu HOST: `/dev/mapper/ubuntu--vg-ubuntu--lv 98G / 47%`.
- MEMORY (HOST): `total 64284MB, used 19095, available 32399` — trùng khớp `free -m` trên HOST (`total 64284, used 19083`) ⇒ xác nhận là số host.

## 3) Kết luận

Hạ tầng `lab-infra` **khỏe, nhất quán**: cả 2 `/health` trả 200, backend `lab_api_back/app1` UP với L4OK check, không có 5xx. Tài nguyên riêng của container nằm gọn: 88MiB/4GiB RAM, 89 PID. Số disk/memory procfs bên trong container là số HOST (đã đối chiếu 2 nguồn để xác nhận), không phải limit container. Không có bất nhất nào cần xử lý; điểm tune duy nhất: số nginx worker (58) do `auto` scale theo CPU host.