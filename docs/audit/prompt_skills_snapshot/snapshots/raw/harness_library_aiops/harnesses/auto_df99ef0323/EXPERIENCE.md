# Experience Candidate — auto_df99ef0323

- **Category:** `first_try_success`
- **Version:** `v1`
- **Cue:** kiểm tra tình trạng sống (liveness) của dịch vụ web trên một cổng cụ thể; cổng không có trong inventory/danh sách cấu hình; xác định tiến trình sở hữu socket và đo HTTP status + latency
- **Source Session:** `ses_d54ea0717ffeHHJ75yhMchCzfI` (msg_count=5, last_msg=msg_2ab16d8de001og8z0wx47fkuW7)
- **Raw Trace SHA-256:** `2518e2cfccc07360d67b6adbaf05694321a8c0917fa1d2b084c46a9023fff39f`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-3e78e953933b44d9aef388f5` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Có quyền chạy lệnh read-only trên AI Host (bash) với iproute2 (`ss`) và `curl` khả dụng, Cổng cần kiểm tra có thể nằm trên AI Host hoặc trên một remote endpoint qua SSH; `ssh_read` chỉ cho phép một lệnh read-only mỗi lần gọi nên phải tách riêng từng host, Inventory/cấu hình tĩnh có thể thiếu hoặc lỗi thời so với trạng thái runtime thực tế — không được kết luận 'không tồn tại' chỉ dựa trên inventory, Dịch vụ trên cổng nói chuyện qua HTTP/HTTPS để probe bằng curl; nếu là giao thức phi-HTTP thì cần thay bằng probe tương ứng (TCP connect, banner, health endpoint riêng), Chỉ áp dụng cho kiểm tra quan sát (read-only), không khởi động/không thay đổi trạng thái dịch vụ, Kết luận 'healthy' chỉ hợp lệ khi có bằng chứng ở tầng ứng dụng (HTTP code + latency), không chỉ dựa trên socket LISTEN

## Lesson & Procedure
Khi được hỏi 'dịch vụ trên cổng X có còn sống không', hãy xác minh theo 4 bước quan sát thay vì tin vào inventory tĩnh: (1) Định vị cổng — chạy `ss -ltn 'sport = :X'` trên host local và song song trên các remote endpoint (qua SSH read-only) để biết cổng thực sự nằm ở đâu; một cổng không có trong inventory vẫn có thể đang listen, và ngược lại listen ở host này không có nghĩa là có ở host kia. (2) Định danh tiến trình — chạy lại với `ss -ltnp` để ánh xạ socket sang tiến trình/PID/fd (chỉ làm được khi có đủ quyền). (3) Probe tầng ứng dụng — `curl -s -o /dev/null -w 'HTTP %{http_code}, connect %{time_connect}s, total %{time_total}s' --max-time 5 http://127.0.0.1:X/` để lấy mã HTTP và độ trễ kết nối/tổng; socket LISTEN một mình không chứng minh dịch vụ phản hồi được (có thể treo ở tầng app). (4) Xác thực danh tính — lấy mẫu nhỏ nội dung phản hồi (`| head -c 300`) để chắc chắn đúng service đang nói về nó, tránh báo nhầm service. Sau đó báo cáo ngắn theo đúng 4 trục: tiến trình/PID + địa chỉ bind, mã HTTP, connect/total latency, và kết luận có treo/timeout hay không. Luôn dùng `--max-time` để probe không tự treo và `|| true`/exit-code để không làm hỏng pipeline.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `Cổng 18000 LISTEN trên 0.0.0.0:18000 trên AI Host (Recv-Q 0, Send-Q 5 backlog)`
- `Socket chủ sở hữu: python3, pid=1120343, fd=3`
- `GET / trên 127.0.0.1:18000 trả HTTP 200, connect 0.000138s, total 0.010106s`
- `Body phản hồi là HTML lang="vi", title 'AIOps Local — Qwen4 + Strata + Harness²', có link /style.css`
- `Endpoint lab-infra (ep_42d07b7a) trả về chỉ header của `ss`, exit_code 0, elapsed 0.264s → không có listener trên 18000 tại thời điểm kiểm tra`
- `Agent tự nêu inventory (chưa được kiểm chứng bằng tool trong trace): Nginx 18080, HAProxy 18081/18404, PostgreSQL 5432, SQL Server 1433, HINNO-SQL-DEV 1485 — không có 18000`
- `Trạng thái tại thời điểm đo (1798166718–1798166735 epoch ms) chỉ có giá trị tham chiếu, không đảm bảo còn đúng`
