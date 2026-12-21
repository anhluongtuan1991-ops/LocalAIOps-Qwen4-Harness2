# Bất Biến Giao Thức, Nhân Hệ Điều Hành & Quy Ước Đo Lường Định Lượng

> **Mục đích**: Tài liệu tham chiếu ổn định lâu dài thuộc `memory/` — lưu giữ các cơ chế kỹ thuật cấp nhân Linux, ngăn xếp TCP/HTTP/TLS, Nginx, HAProxy và công thức đối soát toán học không phụ thuộc vào trạng thái tức thời của bất kỳ máy chủ cụ thể nào.

---

## 1. Bất Biến Thời Gian & Cú Pháp Nginx (`ngx_http_upstream` & `ngx_http_v2`)

| Chủ đề | Bất biến kỹ thuật đã kiểm chứng | Hệ quả chẩn đoán & cấu hình |
| :--- | :--- | :--- |
| **Quan hệ tích lũy biến thời gian** | Với mỗi lượt thử upstream thành công: `0 <= $upstream_connect_time (uct) <= $upstream_header_time (uht) <= $upstream_response_time (urt)`. Khi tái sử dụng socket từ `keepalive` pool, `uct ≈ 0.000s` (không phát sinh bắt tay TCP/TLS mới). | Nếu `uct` vọt lên `1.000s / 3.000s`: rớt gói TCP `SYN` (mạng, firewall, `nf_conntrack` đầy hoặc tràn `listen backlog` ở đích). Nếu `uct <= 0.002s` nhưng `uht` lớn: nghẽn xử lý bên trong ứng dụng/DB phía sau. |
| **Chuỗi đa giá trị `,` và `:`** | Nhiều lượt thử trong cùng `upstream` pool phân tách bằng `", "` (`"3.001, 0.012"`); chuyển hướng nội bộ qua `X-Accel-Redirect` / `error_page` sang upstream khác phân tách bằng `" : "` (`"0.050 : 0.010"`). Dấu `"-"` biểu thị lượt thử bị hủy trước khi hoàn tất pha đó. | Bộ phân tích log bắt buộc tách theo cả `","` và `":"`; một dòng log client (`1` `$request_time`) có thể sinh `>= 1` lượt thử upstream. |
| **Kế thừa `proxy_set_header`** | Mảng `proxy_set_header` trong Nginx kế thừa theo nguyên tắc **tất cả hoặc không gì cả**: khai báo dù chỉ `1` dòng `proxy_set_header` trong `location {}` sẽ hủy bỏ toàn bộ các dòng `proxy_set_header` ở cấp `server {}` / `http {}`. | Mọi khối `location {}` có tùy biến header phải khai báo trọn bộ `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto` và `Connection`. |
| **Phân nhánh WebSocket vs Keepalive** | Gán cứng `proxy_set_header Connection "upgrade";` cho các route HTTP/REST thông thường buộc upstream đóng socket sau mỗi phản hồi, vô hiệu hóa `keepalive`. | Khai báo ở cấp `http {}`: `map $http_upgrade $connection_upgrade { default upgrade; '' ''; }` rồi dùng `proxy_http_version 1.1; proxy_set_header Connection $connection_upgrade;`. |
| **HTTP/2 Coalescing (`421`)** | Trình duyệt gộp nhiều sub-domain cùng IP và cùng SAN chứng chỉ vào một kết nối TLS/HTTP2 duy nhất. Nginx kiểm tra tính tương thích cấu hình SSL giữa `server {}` đàm phán SNI ban đầu và `server {}` nhận header `:authority` (`Host`). | Mọi vhost chia sẻ cùng chứng chỉ Wildcard/SAN trên một cổng `:443` phải đồng bộ tham số SSL cấp kết nối (`ssl_protocols`, `ssl_ciphers`, `ssl_session_tickets`, `ssl_verify_client`). |

---

## 2. Bất Biến Định Thời & Mã Trạng Thái HAProxy 2.x+ (`mode http`)

| Thành phần | Ngữ nghĩa chuẩn xác | Quy tắc xử lý thống kê & vận hành |
| :--- | :--- | :--- |
| **`TR/Tw/Tc/Tr/Ta`** | `TR`: nhận đủ HTTP request header; `Tw`: chờ trong queue HAProxy; `Tc`: bắt tay TCP tới server; `Tr`: chờ byte HTTP response header đầu tiên từ server; `Ta`: tổng thời gian HTTP request còn hiệu lực trên HAProxy. | Loại bỏ tường minh giá trị `-1` khỏi phép tính trung bình/phân vị của từng pha và ghi nhận riêng số lượng mẫu bị hủy (`aborted_neg1_count`). |
| **Cờ `+Ta` (`option logasap`)** | Dấu `+` trước `Ta` (ví dụ `+48`) báo hiệu dòng log được ghi sớm ngay khi nhận xong response header, chưa cộng thời gian truyền thân tệp lớn. | Tách riêng quần thể `+Ta` khỏi quần thể `Ta` hoàn chỉnh khi đánh giá tổng băng thông/thời gian tải tệp. |
| **Mã kết thúc `%tsc` 4 ký tự** | Ký tự 1 = nguyên nhân đóng (`C` client đóng, `S` server đóng, `P` proxy đóng, `c` client timeout, `s` server/queue timeout); Ký tự 2 = trạng thái phiên lúc đóng (`R` đọc request, `Q` trong queue, `C` đang connect, `H` chờ response header, `D` đang truyền data). | `sQ--`: nghẽn hàng đợi `maxconn`; `SC--`/`sC--`: đứt kết nối TCP tới backend; `sH--`: treo xử lý tại backend vượt `timeout server`; `SH--`/`PH--` với `Ta < 100ms`: backend crash socket hoặc xuất khung HTTP/chunked sai chuẩn RFC 9112. |

---

## 3. Bất Biến Nhân Linux (VFS, Khóa Tệp, Ngăn Xếp Mạng & Đồng Hồ)

1. **Điều kiện giải phóng dung lượng VFS (`inode reclamation`)**:
   - Hệ thống tệp Linux chỉ trả lại data blocks về tập block tự do của superblock khi **đồng thời** `i_nlink == 0` (đã xóa mọi hardlink thư mục) **VÀ** `open_fd_count == 0` (mọi tiến trình đã đóng file descriptor trỏ tới inode đó).
2. **Vùng dự trữ `ext4` (`Reserved Blocks`)**:
   - Mặc định `5%` dung lượng phân vùng `ext4` chỉ cấp phát cho tiến trình có `fsuid == 0` (`root`) hoặc `CAP_SYS_RESOURCE`. Tiến trình dịch vụ non-root chạm ngưỡng `ENOSPC` ngay tại `95%` dung lượng vật lý.
3. **Vòng đời khóa `flock(2)`**:
   - Khóa `flock` gắn với cấu trúc **Open File Description (`struct file`)** trong nhân. Khi `fork()`/`exec()` tiến trình con mà không bật `FD_CLOEXEC` (hoặc không đóng FD như `9>&-`), tiến trình con giữ tham chiếu tới cùng `struct file` và tiếp tục giữ khóa độc quyền ngay cả khi tiến trình cha đã kết thúc.
4. **Dấu vân tay định thời giao thức (`Protocol Timer Fingerprints`)**:
   - `~5.000ms` ở `time_namelookup`: `resolv.conf` `options timeout:5` chờ nameserver đầu tiên bị chết.
   - `~1.000ms`, `~3.000ms`, `~7.000ms` ở `time_connect`: Chuỗi exponential backoff của gói `TCP SYN` bị rớt (do firewall drop, `nf_conntrack` đầy hoặc tràn `SYN/accept backlog` tại đích).

---

## 4. Bất Biến Toán Học Cho Phân Tích Nhật Ký Quy Mô Lớn

1. **Quy ước Phân vị Tường minh (`Explicit Quantiles`)**:
   - Với dãy đã sắp xếp tăng dần `x[0 .. N-1]` (`N >= 1`) và mức phân vị `q in (0, 1]`:
     - **`nearest_rank`**: chỉ số `k = max(0, ceil(q * N) - 1)` $\rightarrow$ luôn trả về một giá trị thực tế đã xuất hiện trong tập mẫu.
     - **`linear_type7`** (Hyndman & Fan Type 7 — chuẩn mặc định của NumPy, R, Excel, PostgreSQL `percentile_cont`): vị trí thực `h = (N - 1) * q`, nội suy tuyến tính giữa `floor(h)` và `ceil(h)`.
   - Không bao giờ dùng công thức cắt phần nguyên `int(q * (N - 1))` vì gây sai số âm nghiêm trọng trên tập mẫu nhỏ hoặc lệch đuôi.
2. **Thứ tự Sweep-Line 3 Mức tại cùng thời điểm `t`**:
   - Với các phiên `[start, end)` (`dur = end - start >= 0`): sắp xếp khóa `(timestamp, priority)` trong đó `priority = 0` cho sự kiện đóng phiên `dur > 0`, `priority = 1` cho mọi sự kiện mở phiên (`dur > 0` lẫn `dur == 0`), và `priority = 2` cho sự kiện đóng phiên tức thì `dur == 0`. Đảm bảo biến đếm đồng thời không bao giờ âm và không bỏ sót đỉnh xung `0ms`.
