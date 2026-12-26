# Experience Candidate — auto_00515ba765

- **Category:** `error_self_corrected`
- **Version:** `v1`
- **Cue:** chạy `systemctl is-active <service>` (hoặc lệnh kiểm tra trạng thái dựa trên service manager) qua SSH và nhận exit_code 127 'command not found'; môi trường không có systemd/systemctl trong PATH; cần một phương án xác minh thay thế chỉ bằng 
- **Source Session:** `ses_d54ec3be4ffevjb0VFtrY0lm1r` (msg_count=4, last_msg=msg_2ab1461f8001Qb55qm3yxJC2we)
- **Raw Trace SHA-256:** `5729e265458bb860cba2cd63150f1c3c896b13d58bcce88c5170ae0f96b6dca1`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-fbf86311f38c4a738c8c9de6` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Có kênh thực thi read-only trên endpoint cần kiểm tra (ở đây là `ssh_read` với endpoint_id trong inventory) và quyền đọc process list (`ps aux`), Sự thiếu của service manager phải được KHẲNG ĐỊNH bằng bằng chứng thực tế (exit_code 127 + 'systemctl: command not found'), không được suy đoán từ tên host/nhãn môi trường, Service chạy dưới dạng tiến trình có tên lệnh nhận diện được trong `ps` (ví dụ 'nginx: master process' / 'nginx: worker process'); nếu service được chạy inline trong PID 1 của container thì mẫu `ps` có thể không đủ, Kết luận được phép giới hạn ở 'tiến trình tồn tại'; mọi khẳng định về 'đang phục vụ/healthy' cần thêm probe tầng socket/HTTP (`ss -ltnp`, `curl --max-time`) mà chưa được chạy trong phiên này, Không khái quát hóa sang host có systemd: trên host chuẩn, `systemctl is-active` vẫn là nguồn chân lý và không cần fallback, Chỉ áp dụng cho thao tác quan sát (read-only); không khởi động/restart/không thay đổi trạng thái service

## Lesson & Procedure
Khi một lệnh kiểm tra trạng thái dựa trên service manager (ví dụ `systemctl is-active nginx`) trả về exit_code 127 kèm 'command not found', đó là tín hiệu 'service manager không tồn tại trong môi trường này', KHÔNG phải 'service đang chết'. Hãy tự sửa ngay trong cùng phiên bằng cách lùi xuống tầng tiến trình: chạy `ps aux | grep "[nginx]"` (dùng kỹ thuật đặt dấu ngoặc vuông để tránh tự khớp chính tiến trình grep), rồi báo cáo đúng những gì quan sát được — tiến trình master (user, PID), số lượng và dải PID của các worker, và nêu rõ giới hạn của bằng chứng. Nguyên tắc quan trọng: (1) sự tồn tại của tiến trình chỉ chứng minh binary đang chạy, không chứng minh nó đang listen hay phản hồi được — nếu câu hỏi là 'service có healthy không' thì phải probe thêm tầng socket/HTTP (`ss -ltnp 'sport = :PORT'`, `curl --max-time 5 -o /dev/null -w 'HTTP %{http_code}'`) trước khi kết luận; (2) không được báo cáo số lượng tiến trình theo trí nhớ hay theo văn xuôi tự do — phải đếm trực tiếp từ output của công cụ (ở đây output liệt kê 1 master PID 13 và 56 worker www-data với PID không liên tục từ 14 đến 90); (3) không khẳng định đặc điểm môi trường (container, không có systemd ở PID 1, thiếu cả `service`, tên host) nếu chưa probe chúng — chỉ nói điều đã đo được.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `Endpoint dùng cho lệnh: ep_42d07b7a (SSH), lệnh đầu tiên耗时 0.325s`
- `Kết quả lệnh đầu: ok=false, exit_code=127, stdout 'bash: line 1: systemctl: command not found', total_chars=43`
- `Kết quả lệnh fallback: ok=true, exit_code=0, total_chars=5079, elapsed 0.265s`
- `ps cho thấy nginx master process chạy user root tại PID 13 (khởi động từ Dec20)`
- `56 dòng worker process chạy user www-data, PID không liên tục trong dải 14–90 (14,15,16,18–25,28,32,33,35–50,55,62,65–79,81–88,90)`
- `Các PID/timestamp/elapsed_s và số dòng ps chỉ có giá trị tại thời điểm chạy, không tái sử dụng làm tri thức`
