Bắt đầu probe trực tiếp theo skill. Trước tiên lấy id endpoint từ danh mục, đồng thời chạy các probe HTTP song song.

I've confirmed the HTTP/HTTPS endpoints are operational. Now I'll check the SSH container process and host Docker statistics.

Đối chiếu còn thiếu: đếm chính xác số worker nginx.

# Báo cáo kiểm tra thực tế hạ tầng lab-infra

Thời điểm đo: lúc report (các timestamp trong output là giá trị đo thật). Toàn bộ probe là lệnh chạy trực tiếp, không dùng cache inventory.

## 1. Health HTTP + backend HAProxy stats

| Mục | Lệnh / nguồn | Kết quả đo |
|---|---|---|
| Nginx `:18080/health` | `curl http://127.0.0.1:18080/health` (HTTP 200) | `HTTP 200`, body `{"status":"ok","service":"lab-infra-api","time":1797781889.0665839}` ✅ |
| HAProxy `:18081/health` | `curl http://127.0.0.1:18081/health` (HTTP 200) | `HTTP 200`, cùng payload `"status":"ok","service":"lab-infra-api"` ✅ |
| HAProxy Stats | `curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'` (URL có nháy đơn, exit_code 0, header `# pxname,...` hợp lệ) | Dòng `lab_api_back,app1`: **status=UP, bck=0, chkfail=0**, check=L4OK ("Layer4 check passed"), stot=36, hrsp_2xx=33, downtime=0, lastchg=37665 ✅ |

Backend `app1` đạt cả 3 điều kiện consistency (UP + bck=0 + chkfail=0) → không có điểm bất thường.

## 2. Tiến trình bên trong lab-infra (SSH `ep_42d07b7a`, exit_code=0)

```
python3 -m runtime.inventory exec ep_42d07b7a "ps -eo pid,comm,etime,args | grep -E 'nginx|haproxy'"
```

- **nginx**: 57 tiến trình tổng (1 master pid 13 + 56 worker), tất cả `etime=10:28:02`
- **haproxy**: 1 tiến trình (pid 89, `haproxy -f /etc/haproxy/haproxy.cfg`), `etime=10:28:02`

Lưu ý: worker hiển thị comm=`nginx` (không phải `www-data` trong lần đo này) — báo cáo đúng gì đã quan sát.

**Đối chiếu uptime**: `docker ps` host → `lab-infra Up 10 hours` ≈ etime tiến trình 10h28m → **khớp, không có crash-restart sớm** ✅.

## 3. Disk/Memory — gắn nhãn scope rõ ràng

```
df -h /  →  overlay 1.3T  843G dùng  402G trống  68% (/)     [HOST scope]
free -m  →  Mem: total 64284 MB, used 18951, available 32539 [HOST scope]
nproc     →  56 ; /proc/loadavg → 24.98 25.20 24.91           [HOST scope]
```

> procfs không bị cô lập theo container nên 3 số trên là **thông số HOST**, không phải limit riêng của container. Limit thật của container lấy từ host `docker stats lab-infra --no-stream`:

```
lab-infra   90f2dd9bfd65   CPU 0.01%   MEM 90.04MiB / 4GiB (2.20%)   PIDS 89   NET 386kB/802kB   BLOCK 73.8MB/5.99MB
```

Container dùng rất nhỏ so với limit 4GiB ✅. **Note tuning** (không phải lỗi): `worker_processes auto` khiến container thấy 56 CPU host → sinh 56 worker; nên cân nhắc giới hạn worker nếu muốn giảm footprint.

## Kết luận

**Healthy — tất cả mục đều pass bằng chứng đo thật:**
1. Nginx `:18080` và HAProxy `:18081` đều trả HTTP 200 với payload đúng chuẩn ✅
2. Backend `app1` UP, không backup/checkfail, Layer4 check passed ✅
3. nginx master + 56 worker và haproxy đều chạy, etime khớp docker uptime 10h (không restart sớm) ✅
4. Tài nguyên container 90.04MiB/4GiB RAM, CPU 0.01%, disk host 68% — không có áp lực tài nguyên tại thời điểm đo ✅

Điều kiện có thể làm kết luận này thay đổi: số liệu phản ánh thời điểm probe (~2 phút), backend có thể DOWN sau khi báo cáo nếu môi trường đổi.