Cả hai endpoint HTTP đang trả về 200, và CSV từ HAProxy stats là hợp lệ (backend `lab_api_back/app1` hiển thị UP, L4OK). Tiếp theo, tôi sẽ kiểm tra tiến trình, disk/memory bên trong lab-infra (kết hợp qua SSH + Docker runtime, phân biệt rõ giữa phạm vi HOST/CONTAINER):

Dữ liệu đã được thu thập nhưng cần chính xác số lượng worker của nginx, đồng thời đối chiếu với thông số kỹ thuật của `worker_processes auto` (nhãn procfs HOST vs. container):

# Báo cáo trạng thái hạ tầng lab-infra (đo thực tế, 2026-12-20)

## 1. HTTP /health + chỉ số backend

| Kiểm tra | Lệnh | Kết quả thật |
|---|---|---|
| Nginx `:18080/health` | `curl -o /dev/null -w 'HTTP %{http_code}' http://127.0.0.1:18080/health` | **HTTP 200**, exit=0 |
| HAProxy `:18081/health` | `curl -sS http://127.0.0.1:18081/health` | **HTTP 200**, body `{"status": "ok", "service": "lab-infra-api", ...}` |
| HAProxy Stats `:18404` | `curl -sS 'http://127.0.0.1:18404/stats;csv;norefresh'` | CSV hợp lệ (header `# pxname,...`) |

Backend qua stats CSV: `lab_api_back/app1` → **status=UP**, `check_status=L4OK` ("Layer4 check passed"), `scur=0`, `stot=24`, check_duration=2ms. **Đối chiếu nhất quán**: /health 200 ⇔ backend UP ⇔ tiến trình haproxy đang chạy — không có điểm bất nhất.

## 2. Tiến trình + disk/memory trong lab-infra

**Tiến trình** (SSH root vào container, `python3 -m runtime.inventory exec ep_42d07b7a`):
- nginx: `pgrep -c nginx` → **57** (1 master pid 13 + 56 worker)
- haproxy: `pgrep -c haproxy` → **1** (pid 89, `haproxy -f /etc/haproxy/haproxy.cfg`)
- Observation: `/etc/nginx/nginx.conf` có `worker_processes auto;` → scale theo CPU HOST (nproc=56 ⇒ đúng 56 worker). Không phải lỗi; điểm có thể tune.

**Disk/memory — 2 tập số theo phạm vi** (procfs trong container KHÔNG cô lập, nên phải phân biệt):

| Phạm vi | Nguồn | Số đo |
|---|---|---|
| **HOST** (đọc procfs qua container) | `df -h /` → `overlay 1.3T, 843G used, 68%`; `free -m` → Mem total **64284MB** (33397MB available); `nproc` = 56 | Đây là số toàn host — bằng chứng: Mem total 64284MB >> limit 4GiB của container |
| **CONTAINER** (container runtime riêng) | `docker stats lab-infra --no-stream` từ host | CPU **0.05%**, MEM **82.52MiB / 4GiB (2.01%)**, Block I/O 64.4MB/5.47MB |

Container chạy ổn định: `docker ps` → `lab-infra Up 8 hours` (image `lab-infra-lab-infra`).

## Kết luận

Hạ tầng lab-infra **khỏe**: cả 2 health endpoint 200, backend APP1 UP/L4OK, tiến trình nginx+haproxy đủ, container tiêu thụ tài nguyên rất thấp (2% limit). Điểm đáng lưu ý duy nhất: 56 nginx worker do `worker_processes auto` nhìn CPU host — thừa so với mức tải thực tế của container (0.05% CPU), có thể tune nếu muốn. Mọi số liệu trên đều từ lệnh thực tế, không có giá trị phỏng đoán.