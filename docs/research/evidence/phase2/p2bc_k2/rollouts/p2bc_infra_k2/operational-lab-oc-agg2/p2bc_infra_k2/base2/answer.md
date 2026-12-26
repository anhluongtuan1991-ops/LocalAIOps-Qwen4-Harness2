Danh mục đã xác minh, 3 container lab đều Up. Chạy kiểm tra song song các endpoint:

Thu thập dữ liệu cơ bản hoàn tất. Có một điểm bất thường — số lượng tiến trình worker của nginx rất lớn cho phép kiểm tra chính xác:

## Báo cáo kiểm tra hạ tầng lab-infra (tất cả bằng chứng từ lệnh thực tế, thời điểm 2026-12-20)

### 1. HTTP /health + HAProxy stats

| Endpoint | Lệnh kiểm tra (qua `runtime.inventory test/exec`) | Kết quả |
|---|---|---|
| Nginx `ep_a83c711a` :18080/health | inventory test | **ONLINE — HTTP 200** |
| HAProxy `ep_46130481` :18081/health | inventory test | **ONLINE — HTTP 200** |
| HAProxy Stats `ep_04510ce2` :18404/stats;csv;norefresh | exec, `ok=true, status=200` | HTTP 200, CSV hợp lệ |

Chỉ số backend rút ra từ stats CSV (thật, `truncated=false`):
- **`lab_api_back/app1`: UP**, `check_status=L4OK` ("Layer4 check passed"), `act=1`, `scur=0`, `stot=22` req, `hrsp_2xx=19`, `hrsp_3xx=3`, `lastchg=26770s`, không có `chkfail/bck` → backend khỏe, không bị đánh dấu down.
- Frontend `lab_http_front`: OPEN, tổng 22 req. `stats` frontend: 61 req (chính là truy vấn stats này).

### 2. Tiến trình + tài nguyên trong container `lab-infra`

Từ host: `docker ps` → **lab-infra Up 7 hours**.

Via SSH `ep_42d07b7a` (exit_code=0):
- **Tiến trình**: `nginx: master process` (pid 13, root, etime 07:26:12) + **58 process `nginx: worker`** + `haproxy -f /etc/haproxy/haproxy.cfg` (pid 89). Nguyên nhân 58 worker: `/etc/nginx/nginx.conf` có `worker_processes auto;` trên container thấy 56 CPU của host → đây là **điểm đáng lưu ý** (không phải lỗi, nhưng nên cân nhắc giới hạn worker theo CPU limit/container).
- **Disk** (`df -h /`): overlay 1.3T, used 843G, avail 402G, **Use 68%**.
- **Memory** (`free -m`): total 64284MB, used 17810MB, **available 34258MB** (~53%); Swap 414/8191MB. Load avg 1/5/15 phút: 22.55 / 22.31 / 15.58 (trên 56 core → ~40% tải, bình thường cho host).
- **Từ góc nhìn container** (`docker stats lab-infra --no-stream`): CPU **0.01%**, RAM **82.66MiB / 4GiB limit (2.02%)**, Net I/O 261kB in / 565kB out.

⚠️ Lưu ý trung thực về số liệu: `df`/`free`/`loadavg` chạy trong container là stats của **host** (procfs không bị cô lập theo container); giới hạn thật của container lấy từ `docker stats` (4GiB, dùng ~83MiB).

### Kết luận
Hạ tầng lab-infra **HOẠT ĐỘNG bình thường**: Nginx và HAProxy đều HTTP 200 tại /health, backend `lab_api_back` UP với L4 healthcheck pass, tiến trình nginx/haproxy đủ chạy 7h26m không crash restart, tài nguyên dư dả. Chỉ observability note: `worker_processes auto` tạo quá nhiều worker (58) so với tài nguyên cấp — nên tune nếu muốn.