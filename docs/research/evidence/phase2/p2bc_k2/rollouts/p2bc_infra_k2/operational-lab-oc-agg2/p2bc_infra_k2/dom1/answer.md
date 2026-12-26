Nginx OK. Tiếp: HAProxy health + stats CSV, và SSH vào lab-infra.

Nginx + HAProxy đều 200. Giờ parse stats CSV theo tên cột và kiểm tra tiến trình/tài nguyên qua SSH + docker phía host.

Fix the stats parsing: the previous script had `r[1:]` misaligned with the header (which caused all the svname=None values). Run it again + fetch `docker stats` from the host.

# Báo cáo sức khỏe lab-infra (2026-12-20)

IDs đã resolve lại qua `python3 -m runtime.inventory get lab-infra`: Nginx `ep_a83c711a`, HAProxy `ep_46130481`, Stats `ep_04510ce2`, SSH root `ep_42d07b7a` (khớp snapshot inventory: cả 4 endpoint `last_check_status=ONLINE`).

## 1. HTTP /health & HAProxy stats

**a) Nginx :18080** — lệnh `python3 -m runtime.inventory exec ep_a83c711a "GET /health"`:
```
"status": 200, "url": "http://127.0.0.1:18080/health",
"body": {"status": "ok", "service": "lab-infra-api", "time": 1797781468.0631006}
```
→ **UP, bình thường** (200 + `status: ok`).

**b) HAProxy :18081** — lệnh `python3 -m runtime.inventory exec ep_46130481 "GET /health"`:
```
"status": 200, "url": "http://127.0.0.1:18081/health",
"body": {"status": "ok", "service": "lab-infra-api", ...}
```
→ **UP, bình thường**.

**c) HAProxy Stats :18404** — fetch CSV qua `ep_04510ce2` rồi parse theo **tên cột header** (chỉ dòng server, loại bỏ FRONTEND/BACKEND aggregate). Kết quả:
```
lab_api_back/app1: status=UP act=1 bck=0 chkfail=0 stot=33 bin=3387 bout=7277 lbtot=33 check_status=L4OK check_desc='Layer4 check passed'
```
→ Backend `app1` **UP / L4OK**, không `bck`, không `chkfail`. (`stot` tăng 32→33 giữa 2 lần fetch = chính các request kiểm tra của tôi;这里是 snapshot.)

## 2. Tiến trình & tài nguyên — SSH root vào lab-infra (`ep_42d07b7a`, `exit_code=0`)

**a) Tiến trình** — `ps -eo pid,user,etime,args | grep -E 'nginx|haproxy' | grep -v grep`:
```
13 root   10:22:05 nginx: master process nginx
14 www-data ... (48 worker process, cùng etime)
89 root   10:22:05 haproxy -f /etc/haproxy/haproxy.cfg
```
→ nginx master + workers và haproxy `-f /etc/haproxy/haproxy.cfg` đều chạy, **uptime ~10h22m không restart**.

**b) Disk/Memory inside (đọc qua procfs — đây là số liệu HOST, procfs không bị cô lập; `/.dockerenv` có mặt, cgroup `0::/`):**
```
overlay  1.3T  843G  402G  68% /
Mem: total 64284  used 19552  available 31938
nproc = 56
loadavg: 26.11 24.50 24.49   (31/1882 procs)
```
→ Disk còn 402G avail (68% used — OK); RAM host còn headroom ~32GB; load ~26/56 cores (~46%).

**c) Số thật của container** — từ host: `docker ps` thấy `lab-infra Up 10 hours`; `docker stats lab-infra --no-stream ...`:
```
lab-infra  CPU: 0.19%  Mem: 87.7MiB / 4GiB (2.14%)
```
→ Container thực tế chỉ dùng **87.7MiB/4GiB (2.14%)**, CPU 0.19% — headroom lớn.

## Kết luận tổng

| Mục | Trạng thái |
|---|---|
| Nginx :18080, HAProxy :18081 | ✅ 200 `ok` |
| Backend `app1` (HAProxy) | ✅ UP/L4OK, bck=0, chkfail=0 |
| nginx/haproxy process, uptime | ✅ sống, etime 10h22m |
| Disk host / RAM container | ✅ 402G avail; 87.7MiB/4GiB |

**Đáng lưu ý (không phải lỗi):** container thấy ~48 worker nginx (`worker_processes auto` + nproc=56 của host) → nên tune `worker_processes` nhỏ hơn; disk 68% nhưng còn nhiều avail; loadavg host ~26 cao hơn bình thường nhưng dưới số core. **Chưa đo:** không kiểm tra DB/replication (ngoài phạm vi yêu cầu).