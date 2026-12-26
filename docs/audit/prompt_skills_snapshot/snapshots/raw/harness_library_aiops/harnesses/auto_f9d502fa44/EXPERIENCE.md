# Experience Candidate — auto_f9d502fa44

- **Category:** `first_try_success`
- **Version:** `v1`
- **Cue:** được yêu cầu dùng `ssh_read` trên một endpoint_id cụ thể để chạy một lệnh read-only duy nhất (ví dụ `uptime`) và trả về kết quả; cần quyết định có gọi lại công cụ hay không và cách diễn giải output (uptime days, load average 3 giá trị)
- **Source Session:** `ses_d59ab99fbffeCbJyXBIg478KZb` (msg_count=3, last_msg=msg_2a65491ac0017Ur6orzLHqH49B)
- **Raw Trace SHA-256:** `223821c19fa8a7df401bda1f9993cd4d923574cadf86795244dc7fda49949ba4`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-0d0d5c7382314bec8f169425` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Có kênh thực thi read-only trên endpoint cần kiểm tra (`ssh_read` với `endpoint_id` hợp lệ trong inventory) và lệnh yêu cầu là read-only, không thay đổi trạng thái host, Công cụ trả về metadata độ tin cậy rõ ràng (`ok`, `exit_code`, `truncated`, `total_chars`, `elapsed_s`) — chỉ khi có các trường này mới được phép kết luận 'output là đầy đủ và hợp lệ' mà không gọi lại, Lệnh cho ra output ngắn, tĩnh tại thời điểm gọi (uptime/load average là snapshot); nếu cần xu hướng thì phải lấy nhiều mẫu có chủ đích theo thời gian, không suy ra xu hướng dài hạn từ một lần gọi, Kết luận chỉ được giới hạn ở những gì có trong `stdout`: với `uptime` thì đọc đúng thứ tự load average là 1 / 5 / 15 phút để nói về xu hướng tải hiện tại, và không suy đoán nguyên nhân (process nào gây tải) khi chưa chạy lệnh bổ sung như `ps`/`top`, Không khái quát sang lệnh có副作用 (write/restart): `ssh_read` chỉ phù hợp cho quan sát; hành động thay đổi trạng thái cần kênh và quy trình riêng, Nếu `ok:false` hoặc `exit_code != 0` thì đây là tín hiệu lỗi kênh/lệnh, không được trình bày kết quả như một trạng thái healthy của host

## Lesson & Procedure
Khi được yêu cầu 'dùng ssh_read chạy lệnh X trên endpoint Y', hãy coi đây là một phép đo quan sát một phát và xử lý theo 3 bước. (1) Gọi đúng MỘT lần `ssh_read` với `endpoint_id` + `command` (kèm mô tả ngắn), không gọi lại 'phòng ngừa' — công cụ read-only trả về kết quả xác định, gọi lại chỉ tăng round-trip và token. (2) Xác nhận độ tin cậy bằng chính metadata của output trước khi diễn giải: `ok:true`, `exit_code:0`, `truncated:false`, `total_chars` nhỏ — ba marker này cùng nhau là bằng chứng đủ để coi stdout là đầy đủ (trong phiên này: `ok:true`, `exit_code:0`, `truncated:false`, `total_chars:72`, `elapsed_s:0.254`). Nếu `exit_code != 0` hoặc `ok:false`, đó là lỗi thực thi/kênh, phải báo lỗi chứ không trình bày số liệu như trạng thái bình thường. (3) Báo cáo chỉ những giá trị nguyên văn có trong stdout và nêu rõ giới hạn bằng chứng: với `uptime`, tách ra 'thời gian up' (độ dài uptime) và ba số load average theo thứ tự 1 / 5 / 15 phút — chỉ khi 1-min < 5-min < 15-min mới được nói 'tải đang giảm', và đó là xu hướng tại thời điểm đo, không phải kết luận về nguyên nhân hay về tương lai; muốn nói về nguyên nhân phải probe thêm (`ps`, `top`, `vmstat`) trong cùng phiên. Nguyên tắc tổng quát: một lệnh read-only thành công là một snapshot, không phải một kết luận nhân quả — giá trị của bước này nằm ở việc dùng metadata làm bằng chứng độ đầy đủ và giữ câu trả lời đúng bằng lượng thông tin đã đo.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `endpoint_id dùng trong phiên: ep_42d07b7a (SSH read-only)`
- `stdout uptime: '04:34:49 up 193 days, 22:34, 0 users, load average: 2.66, 4.17, 5.96'`
- `metadata: exit_code 0, ok true, truncated false, total_chars 72, elapsed_s 0.254`
- `chỉ có 1 lần gọi ssh_read cho cả phiên, finish 'tool-calls' rồi 'stop', không có retry`
- `cwd của agent: /data/aiops-qwen4/workspace/portal_live`
