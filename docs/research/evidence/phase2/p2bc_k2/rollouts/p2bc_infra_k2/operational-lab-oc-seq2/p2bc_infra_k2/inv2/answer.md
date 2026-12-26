HTTP OK cả hai. Giờ kiểm tra tiến trình + tài nguyên trong lab-infra qua SSH:

# Báo cáo trạng thái hạ tầng lab-infra (đo thực tế, các lệnh dưới đây đã chạy lúc kiểm tra)

## 1) HTTP /health + chỉ số backend (HAProxy stats)

| Kiểm tra | Lệnh | Kết quả thực tế |
|---|---|---|
| Nginx `:18080/health` | `inventory exec ep_a83c711a GET:/health` | **HTTP 200**: `{"status":"ok","service":"lab-infra-api"}`, elapsed 0.005s |
| HAProxy `:18081/health` | `inventory exec ep_46130481 GET:/health` | **HTTP 200**: `{"status":"ok","service":"lab-infra-api"}`, elapsed 0.004s |
| HAProxy stats `:18404` | `inventory exec ep_04510ce2 GET:/stats…` | 200, CSV hợp lệ (header `# pxname,svname,…`) |

CSV stats (trích dòng thật):
- `lab_api_back,app1,…,UP,1,1,0,0,0,,2,…,2,1,,27,2,1,2,L4OK,…,"Layer4 check passed",…` → backend **app1 UP**, L4 check pass, scur=0, smax=1, stot=27, lbtot=27.
- `lab_api_back,BACKEND,…,UP,…` và `lab_http_front,FRONTEND,…,OPEN` → nhất quán.
- Đối chiếu: cả 2 /health trả đúng service `lab-infra-api` đang UP sau backend → **không có bất nhất**.

## 2) Tiến trình + tài nguyên trong container lab-infra (SSH ep_42d07b7a)

Tiến trình **trong CONTAINER** `lab-infra`:
```
ps -C nginx -o pid= | wc -l  → 57
ps -C haproxy -o pid= | wc -l → 1
ps -C nginx -o rss → mỗi worker ~2056 KB, haproxy 9352 KB
```
**Disk/memory (procfs trong container trả về số HOST — theo skill):**
```
df -h /      → overlay 1.3T, 843G used, 68%  (số HOST, không phải limit của container)
free -m      → Mem total 64284 MB, used 19786, available 31708 (số HOST)
```
**Số riêng của container (nguồn container runtime, từ host):**
```
docker stats lab-infra --no-stream
→ lab-infra  87.59MiB / 4GiB  (~2.2%)  |  CPU 0.01%  |  Up 9 hours
docker ps → lab-pg, lab-mssql, lab-infra đều "Up 9 hours"
```

## 3) Kết luận & quan sát

- **Trạng thái: healthy.** Nginx + HAProxy /health 200, backend app1 UP/L4OK, tiến trình nginx (master + 56 worker) và haproxy đều chạy, container container-usage 87.59MiB/4GiB.
- Quan sát đáng lưu ý: `ps` trong container đếm được **57 tiến trình nginx** vì `worker_processes auto` scale theo CPU host (56 CPU — `nproc` trả 56), không phải tải của container; có thể tune nếu muốn.
- Hai nguồn tài nguyên đã tách nhãn rõ: **HOST** (df/free — chỉ là procfs) và **CONTAINER** (docker stats — limit 4GiB thật); số procfs 64GB/1.3T không được báo cáo làm tài nguyên container.
- Đo lúc thời điểm kiểm tra phiên này; các giá trị có thể thay đổi nếu chạy lại.