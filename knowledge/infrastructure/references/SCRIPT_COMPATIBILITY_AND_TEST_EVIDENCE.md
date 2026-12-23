# Hồ Sơ Tương Thích Công Cụ, Quyền Thực Thi & Bằng Chứng Kiểm Thử Tái Lập (`scripts/`)

> **Mục đích**: Mô tả chi tiết phạm vi áp dụng, phiên bản runtime tương thích, yêu cầu đặc quyền tối thiểu (`Least Privilege`), giới hạn an toàn và bằng chứng kiểm thử tự động cho toàn bộ `7` tệp kịch bản trong `knowledge/infrastructure/scripts/`.

---

## 1. Danh Mục Script Tái Sử Dụng & Yêu Cầu Quyền Hạn

| Tệp Script | Ngôn ngữ & Phụ thuộc | Quyền thực thi yêu cầu | Chức năng cốt lõi & Ranh giới an toàn |
| :--- | :--- | :--- | :--- |
| **`haproxy_nginx_log_forensics.py`** | Python `3.10+` (`stdlib` thuần, `0` thư viện ngoài) | User thường chỉ đọc tệp nhật ký (`read-only`) | Tách chuỗi đa lượt thử Nginx (`,` và `:`), tính phân vị minh bạch (`nearest_rank` & `linear_type7`), giải mã bộ 5 timer HAProxy (`TR/Tw/Tc/Tr/Ta`, tách riêng `+Ta` `logasap` và `-1`), đo đồng thời cực đại bằng Sweep-Line 3 mức an toàn với `0ms`, phát hiện bão SPA `N+1` fan-out (`1000ms` window) và kiểm định đối soát số học 3 cổng. |
| **`http11_chunked_gzip_inspector.py`** | Python `3.10+` (`stdlib`: `socket`, `ssl`, `gzip`) | User thường có quyền mở kết nối TCP `GET` chỉ đọc tới cổng cần kiểm tra | Kiểm tra mức byte đối với luồng phản hồi `Transfer-Encoding: chunked` nén `gzip`: phát hiện node đóng socket sớm trước khối kết thúc `0\r\n\r\n`, vi phạm RFC 9112 gửi đồng thời `Content-Length` và `chunked`, hoặc hỏng luồng giải nén `gzip` (những lỗi mà `curl -I` bỏ lọt 100%). |
| **`linux_storage_and_port_auditor.py`** | Python `3.10+` (`stdlib`: `os`, `tempfile`, `pathlib`) | User thường; khi chạy lệnh thu thập đầu vào trên host cần quyền đọc `/proc/<pid>/fd` hoặc `docker ps` | Phân loại đồng thời đủ 4 nguyên nhân `ENOSPC` trên Linux/ext4 (Block, Inode, Deleted-open FD `df >> du`, trần `5%` reserved blocks cho user non-root), phát hiện xung đột cổng `(proto, bind_ip, port)` kết hợp bảng Docker NAT ẩn (`userland-proxy=false`), mô hình hóa vòng đời khóa `flock(2)` OFD và hàm ghi JSON nguyên tử cùng filesystem. |
| **`docker_bluegreen_parity_checker.py`** | Python `3.10+` (`stdlib`: `hashlib`, `glob`, `os`, `re`) | User có quyền đọc cây thư mục cấu hình/volume Blue và Green (`100% read-only`) | Kiểm định tương đương 5 lớp trước khi cắt chuyển container proxy Blue/Green: thiếu tệp, lệch `SHA-256` hoặc tệp cắt cụt `0 bytes`, đứt đích symlink chứng chỉ TLS trong mount namespace mới, thiếu tệp `include` / trang tĩnh `.html` trong cấu hình Nginx, và cảnh báo sao chép nóng SQLite khi đang có tệp `-wal`/`-shm` (chưa dùng `.backup`). |
| **`safe_scanner_blocklist_and_dlp.py`** | Python `3.10+` (`stdlib`: `ipaddress`, `re`) | User thường (`100% read-only`) | Giải bọc IPv4-mapped IPv6 (`::ffff:`), áp Hard Allowlist chuẩn IANA/RFC chống khóa nhầm IP LAN/Loopback/CGNAT/WAN-NAT của tổ chức do Antivirus quét link, lọc ứng viên chặn IP trình Owner duyệt, khử sạch token OAuth (`code=`, `id_token=`, `Set-Cookie`) trong header chẩn đoán kèm tính cỡ `proxy_buffer_size`, và quét DLP chống lộ bí mật/IP cấm trước khi commit Git. |
| **`flock_safe_cron_wrapper.sh`** | Bash `4.x+` + GNU `coreutils` (`timeout`, `df`) + `util-linux` (`flock`) | User dịch vụ chạy cron/systemd timer + quyền ghi tệp khóa `/run/lock/*.lock` | Bọc job định kỳ với `flock -n 9` (trả `EX_TEMPFAIL = 75` khi bận khóa, tuyệt đối không `rm -f` tệp khóa), kiểm tra đĩa trống `MIN_FREE_GB` trước khi chạy, và **đóng tường minh FD `9` (`9>&-`)** ở cây tiến trình con để ngăn background child giữ kẹt Open File Description sau khi `timeout -k 30s` kết thúc. |
| **`test_all_scripts.py`** | Python `3.10+` (`unittest`) | User thường trong thư mục tạm cục bộ | Bộ kiểm thử tự động độc lập kiểm chứng toàn bộ hàm thuật toán, edge cases và cấu trúc wrapper của cả 6 công cụ trên mà không cần kết nối mạng hay chạm vào hệ thống thật. |

---

## 2. Hướng Dẫn Chạy Kiểm Chứng Tái Lập & Bằng Chứng Thực Thi

### Lệnh thực thi kiểm thử chuẩn
```bash
PYTHONDONTWRITEBYTECODE=1 python3 knowledge/infrastructure/scripts/test_all_scripts.py
PYTHONDONTWRITEBYTECODE=1 python3 knowledge/infrastructure/scripts/haproxy_nginx_log_forensics.py --demo
PYTHONDONTWRITEBYTECODE=1 python3 knowledge/infrastructure/scripts/linux_storage_and_port_auditor.py --demo
PYTHONDONTWRITEBYTECODE=1 python3 knowledge/infrastructure/scripts/safe_scanner_blocklist_and_dlp.py --scan-dir knowledge/infrastructure
```

### Bằng chứng thực thi đã xác minh (`Exit Code = 0`, `7/7 Unit Tests PASS`)
```text
test_01_nginx_quantiles_and_multitry_timings (__main__.InfrastructureScriptsTestSuite.test_01_nginx_quantiles_and_multitry_timings) ... ok
test_02_haproxy_timers_logasap_and_sweepline_0ms (__main__.InfrastructureScriptsTestSuite.test_02_haproxy_timers_logasap_and_sweepline_0ms) ... ok
test_03_spa_fanout_and_3gate_reconciliation (__main__.InfrastructureScriptsTestSuite.test_03_spa_fanout_and_3gate_reconciliation) ... ok
test_04_http11_chunked_gzip_valid_vs_truncated_and_rfc9112 (__main__.InfrastructureScriptsTestSuite.test_04_http11_chunked_gzip_valid_vs_truncated_and_rfc9112) ... ok
test_05_linux_enospc_ports_flock_and_atomic_write (__main__.InfrastructureScriptsTestSuite.test_05_linux_enospc_ports_flock_and_atomic_write) ... ok
test_06_docker_bluegreen_5layer_parity (__main__.InfrastructureScriptsTestSuite.test_06_docker_bluegreen_5layer_parity) ... ok
test_07_safe_blocklist_antivirus_guard_and_oauth_dlp (__main__.InfrastructureScriptsTestSuite.test_07_safe_blocklist_antivirus_guard_and_oauth_dlp) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.069s

OK
```

---

## 3. Các Trường Hợp Biên (`Edge Cases`) Đã Được Bảo Vệ Trong Bộ Test

1. **Tập mẫu nhỏ lệch đuôi nặng `[0.020, 0.040, 0.050, 15.001]`**: Xác nhận `nearest_rank` trả đúng `15.001s` và `linear_type7` trả đúng `12.75835s` (loại bỏ lỗi làm tròn xuống trả `0.050s`).
2. **Chuỗi retry hỗn hợp của Nginx `"- , 0.040"` và `"0.050 : N/A"`**: Tách đúng `5` client requests thành `7` upstream attempts (`4` hợp lệ, `2` dấu gạch ngang `-`, `1` token lỗi định dạng).
3. **Đồng thời tức thời với các phiên `0.000s` trùng đúng biên đóng phiên cũ (`t = 10.0`)**: Xác nhận `peak_concurrency = 3`, `min_observed = 0`, `final_active = 0` và loại trừ bản ghi lỗi `duration = -1.0`.
4. **Luồng `chunked gzip` bị cắt mất `12 bytes` cuối và phản hồi chứa đồng thời `Content-Length` + `Transfer-Encoding: chunked`**: Bắt chính xác cả lỗi `PREMATURE_EOF` lẫn lỗi vi phạm `RFC9112_VIOLATION_BOTH_CONTENT_LENGTH_AND_CHUNKED`.
5. **Tổ hợp `ENOSPC` kép trên ổ Root `30 GB` + xung đột cổng `5432/tcp` qua Docker NAT ẩn**: Phát hiện đồng thời rò rỉ FD `(deleted)` + trần `5%` `ext4` + cạn inode, và bắt trúng container đồng cư giữ `0.0.0.0:5432/tcp` dù `ss` chỉ có `5432/udp`.
6. **Bản sao container Green thiếu `maintenance.html`, thiếu `custom/events.conf` và sao chép nóng SQLite `-wal`**: Chặn cắt chuyển chính xác cho tới khi đồng bộ đủ và dùng `.backup`.
7. **Bảo vệ chống khóa nhầm `::ffff:127.0.0.1`, `100.64.1.25` (CGNAT), `203.0.113.45` và khử token OAuth trên header `302` `> 5 KB`**: Chỉ đưa IP công cộng thật sự độc hại vào diện trình Owner duyệt, tách cảnh báo Antivirus nội bộ riêng và che sạch `100%` `code=` / `id_token=`.
