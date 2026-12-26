# Experience Candidate — auto_7b4eb15f8d

- **Category:** `error_self_corrected`
- **Version:** `v1`
- **Cue:** được yêu cầu kiểm tra một endpoint health giả định (ví dụ `curl -sS -i http://127.0.0.1:18000/api/health`) và nếu không nhận đúng JSON `{"status": "ok"}` thì tự tìm endpoint health thực tế của service trên cùng cổng; nhận HTTP 404 kèm body 
- **Source Session:** `ses_d54f216c7ffeDe7Mv5haioXZC5` (msg_count=4, last_msg=msg_2ab1389b5001BYdxtsoT8u0akv)
- **Raw Trace SHA-256:** `25504e21019738f39e385869f39b5f0293a963a2fbf69857877fb21086331b0c`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-d70aaeab9cfd40ce9cb5501f` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Có quyền chạy lệnh read-only (bash) trên chính host chứa cổng cần kiểm tra, với `ss` (iproute2) và `curl` khả dụng — nếu cổng nằm ở host khác thì phải dùng kênh read-only riêng cho từng host, Service phải nói chuyện qua HTTP/HTTPS để probe bằng curl; với giao thức phi-HTTP cần thay bằng probe tương ứng (TCP connect, banner, health endpoint riêng), Kết luận 'sai path' phải dựa trên status line + Server header + body thực tế của 404 (ví dụ `HTTP/1.1 404 Not Found` + `{"error": "not_found"}`), không được suy đoán; nếu là 'connection refused'/'no route to host' thì đó là dấu hiệu port không mở, khác trường hợp này, Kết luận 'healthy' chỉ hợp lệ khi có route trả 200 VÀ body khớp hợp đồng health mong đợi (`{"status": "ok"}`); socket LISTEN một mình hoặc một route 200 trả metadata runtime không đủ làm bằng chứng, Danh sách path ứng viên là heuristic; nếu tất cả đều 404 thì phải dừng brute-force và chuyển sang bằng chứng nguồn (đọc script/entrypoint của PID đang listen, route table/OpenAPI, access log) thay vì đoán tiếp, Payload cần giới hạn (`| head -c N`) để tránh tràn output; mọi mô tả về nội dung endpoint nào bị cắt bởi `head -c` phải được nêu là giới hạn bằng chứng, Chỉ áp dụng cho thao tác quan sát read-only; không restart/sửa/không thay đổi trạng thái service

## Lesson & Procedure
Khi một endpoint health 'giả định' trả 404, đó là bằng chứng về SAI ĐƯỜNG DẪN, không phải bằng chứng service chết — hãy tự sửa ngay trong cùng phiên theo 5 bước. (1) Đọc status line + Server header + body của 404: nếu vẫn nhận được phản hồi HTTP có cấu trúc (ở đây `HTTP/1.1 404 Not Found`, `Server: BaseHTTP/0.6 Python/3.10.12`, body `{"error": "not_found"}`) thì một HTTP server đang sống và chỉ route là sai; chỉ khi 'connection refused'/'no route to host' mới nghi ngờ port không mở. (2) Định vị tiến trình sở hữu socket: `ss -tlnp | grep -E ':PORT\b'` để lấy PID/fd (ở đây python3, pid 1120343, bind 0.0.0.0:18000) — biết được service là gì và có thể truy source/entrypoint nếu cần. (3) Duyệt có hệ thống danh sách path ứng viên trong MỘT vòng lặp thay vì nhiều round-trip: `for p in /health /api/status /status /healthz /api/health/ /api/v1/health /api/healthcheck; do echo "== $p"; curl -sS -i http://127.0.0.1:PORT$p | head -c 600; done` — dùng `head -c` để giới hạn payload và `echo "== $p"` để đối chiếu từng kết quả. (4) Chọn route trả 200 có body khớp hợp đồng health, và PHÂN BIỆT health endpoint với info/status endpoint: route 200 trả metadata runtime (mode, port, pending permissions...) không được dùng làm bằng chứng 'healthy'. (5) Kết luận ngắn theo 3 trục: route sai đã dùng + bằng chứng 404, route đúng + bằng chứng (HTTP code + body nguyên văn), trạng thái service — kèm nêu giới hạn của bằng chứng (payload bị cắt, chưa đọc source). Nguyên tắc tổng quát: 404 trên một port đang có listener là tín hiệu 'tôi đang đoán sai path', và cách xử lý đúng là thu bằng chứng (listener + route enumeration) chứ không phải báo 'service down'.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `Port kiểm tra: 127.0.0.1:18000 (bind thực tế 0.0.0.0:18000)`
- `Listener: python3, pid 1120343, fd=3, backlog 5 (theo output `ss -tlnp`)`
- `Server header: BaseHTTP/0.6 Python/3.10.12`
- `Date header các lần probe: Fri, 25 Dec 2026 02:41:38 → 02:41:54 GMT`
- `404 body: {"error": "not_found"}, Content-Length 22`
- `/health: HTTP 200 OK, Content-Length 16, body {"status": "ok"}`
- `/api/status: HTTP 200 OK, Content-Length 1226 nhưng bị cắt ở 600 byte; chứa mode=chat_live_exclusive, opencode_serve_port 4096, opencode_pending_permissions count 2`
- `7 path ứng viên được thử: 2 trả 200 (/health, /api/status), 5 trả 404 (/status, /healthz, /api/health/, /api/v1/health, /api/healthcheck)`
- `Tổng cộng 3 lần gọi bash, ~22.2k token (cache read 20.8k) cho toàn phiên`
