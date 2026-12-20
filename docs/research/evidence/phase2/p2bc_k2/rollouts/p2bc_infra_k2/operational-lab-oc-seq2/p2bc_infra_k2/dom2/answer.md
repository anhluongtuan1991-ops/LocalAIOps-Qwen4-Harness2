Tôi sẽ kiểm tra theo skill `container-health-check`. Trước tiên xác minh inventory và HTTP health song song:

/health của cả hai đang trả về 200. Tiếp theo, tôi sẽ lấy stats CSV của HAProxy, kiểm tra các tiến trình/disk/memory của container lab-infra qua SSH, và chạy `docker stats` từ host:

Lệnh exec trả về output được bọc trong JSON — cần trích xuất `body` trước khi truyền vào script parse:

# Báo cáo sức khỏe — hạ tầng `lab-infra` (sys_763807c9)

## 1) HTTP /health & chỉ số backend (HAProxy stats)

**Lệnh:** `python3 -m runtime.inventory exec ep_a83c711a --method GET --path /health` và `ep_46130481` cùng path; stats qua `ep_04510ce2` (URL có dấu `;` đặt trong nháy đơn), parse bằng `scripts/haproxy_stats.py`.

| Endpoint | HTTP_CODE | Body |
|---|---|---|
| Nginx `:18080/health` | **200** | `{"status": "ok", "service": "lab-infra-api"}` |
| HAProxy `:18081/health` | **200** | `{"status": "ok", "service": "lab-infra-api"}` |

**HAProxy stats CSV** (`header_fields=121 rows=5`):
- Backend `lab_api_back`/`app1`: **UP**, check **L4OK**, act=1, scur=0, qcur=0, stot=28; hrsp_2xx=25, hrsp_4xx=3, hrsp_5xx=0; lastchg=32033s.
- Frontend `lab_http_front`: OPEN; frontend `stats`: OPEN.

→ Health 200 ⇔ backend UP ⇔ tiến trình live: **ba nguồn nhất quán**. Ghi nhận: có 3 lần 4xx trên stot=28 (chưa đủ cơ sở kết luận lỗi — cần dữ liệu dài hơn).

## 2) Tiến trình + disk/memory — PHẠM VI container vs host

**Tiến trình trong container** (SSH `ep_42d07b7a`, exit_code=0):
- `nginx: master process` (pid 13) + **55 worker**; `haproxy -f /etc/haproxy/haproxy.cfg` (pid 89, ppid 1).
- etimes=32036s ≈ **8.9 giờ** — khớp với `docker ps`: lab-infra `Up 9 hours`.
- ⚠️ Điểm đáng lưu ý: 56 worker = đúng `nproc`=56 của host → nginx dùng `worker_processes auto` "nhìn" CPU host qua procfs, không phải lỗi, nhưng có thể tune (cgroup limit chỉ 4GiB CPU).

**Disk/memory:**
| Số đo | Phạm vi | nguồn | Giá trị |
|---|---|---|---|
| `df -h /` → `overlay 1.3T, 68%` | **HOST** (procfs trong container không cô lập) | SSH | không phải số riêng container |
| `free -m` → total 64284MB, used 19382 | **HOST** | SSH |同上 |
| `docker stats lab-infra --no-stream` | **CONTAINER** | host | **87.46MiB / 4GiB (2.14%)**, CPU 0.01%, PIDS 89, NET 310kB/649kB |

→ 용 lượng thật của lab-infra: ~87MiB (2.14% limit 4GiB), thấp; disk theo runtime không có số riêng tại thời điểm đo — dùng số host với nhãn tường minh.

## 3) Kết luận

**Hạ tầng lab-infra HEALTHY** tại thời điểm đo (epoch 1797776258): cả hai /health trả 200 OK; backend `app1` UP/L4OK không 5xx; tiến trình nginx+haproxy đủ; tài nguyên container 2.14% limit. Các điểm cần theo dõi (không phải lỗi hiện tại): 3 lần 4xx đã ghi nhận; `worker_processes auto` scale theo CPU host (56) dù limit container nhỏ.