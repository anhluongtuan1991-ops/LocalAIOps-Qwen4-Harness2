# Experience Candidate — auto_d2c44fbf2c

- **Category:** `first_try_success`
- **Version:** `v1`
- **Cue:** được yêu cầu dùng `db_read` trên một `endpoint_id` cụ thể để chạy một câu SQL read-only (ví dụ `SELECT count(*) AS cnt FROM incidents`) và trả về kết quả; đang cân nhắc có cần gọi lại công cụ 'phòng ngừa' hay bổ sung thông tin kết nối (vers
- **Source Session:** `ses_d59ab99f2ffe5sNWWDLh61an8V` (msg_count=3, last_msg=msg_2a6548798001wWey3N90PUMdEa)
- **Raw Trace SHA-256:** `6792c2f838a8783dddce8bc672389bcb83bbcafa959aac0e2847efa58c418206`
- **Evidence Coverage:** `chunks=1/1`, `full_coverage=True`
- **Reflection Request ID:** `chatcmpl-ffd03712b04d470a87b08717` (`qwen4-35b-a3b-compact`)
- **Schema Valid:** `True` | **Knowledge Verified:** `True`
- **Applicability:** Có `endpoint_id` hợp lệ trong inventory và kênh `db_read` cho phép thực thi read-only; câu SQL phải là READ_SELECT (không DML/DDL) — nếu bị chặn bởi read-only enforcement thì phải báo kênh bị chặn, không trình bày số liệu như kết quả hợp lệ, Công cụ phải trả về metadata độ tin cậy rõ ràng (`ok`, `read_only_enforced`, `ast_read_verified`, `operation_category`, `row_count`, `truncated`, `elapsed_s`) — chỉ khi có các marker này mới được phép kết luận 'kết quả là đầy đủ và hợp lệ' mà không gọi lại, Câu truy vấn trả về một giá trị tổng hợp tĩnh tại thời điểm gọi (`count(*)` là snapshot); nếu cần xu hướng thì phải lấy nhiều mẫu có chủ đích theo thời gian, không suy ra xu hướng từ một lần gọi, Kết luận chỉ được giới hạn ở những gì có trong output: `protocol`, `columns`, `rows`, `row_count`, `elapsed_s`. Không được thêm version của DB engine, tên database/schema, hay mô tả môi trường nếu output không chứa chúng, Nếu `ok:false` hoặc `truncated:true` thì đây là tín hiệu lỗi/kết quả bị cắt, phải báo lỗi hoặc đọc lại có chủ đích kèm lý do dựa trên marker, không diễn giải số liệu như trạng thái bình thường, Chỉ áp dụng cho thao tác quan sát read-only; không chạy INSERT/UPDATE/DELETE/DDL và không thay đổi trạng thái dữ liệu

## Lesson & Procedure
Khi được yêu cầu 'dùng db_read chạy câu SQL X trên endpoint Y', hãy xử lý như một phép đo quan sát một phát theo 3 bước. (1) Gọi đúng MỘT lần `db_read` với `endpoint_id` + `sql` nguyên văn yêu cầu — không gọi lại 'phòng ngừa'; công cụ read-only trả về kết quả xác định, gọi lại chỉ tăng round-trip và token (mỗi bước thêm ~19–20k token cache read trong phiên này). (2) Xác nhận độ tin cậy bằng chính metadata trước khi diễn giải: `ok:true`, `read_only_enforced:true`, `ast_read_verified:true`, `operation_category:"READ_SELECT"`, `row_count:1`, `truncated:false`, `elapsed_s:0.083` — nhóm marker này là bằng chứng đủ để coi `rows` là kết quả đầy đủ và hợp lệ; nếu `ok:false` hoặc SQL bị chặn do vi phạm read-only thì phải báo lỗi kênh/ràng buộc chứ không trình bày số liệu. (3) Báo cáo chỉ những giá trị nguyên văn có trong output và nêu rõ giới hạn bằng chứng: ở đây chỉ được nói `cnt = 2`, cột `cnt`, protocol `PostgreSQL`, và thời gian chạy 0.083s. Sai lầm cần tránh (đã xảy ra trong phiên này): câu trả lời cuối tự thêm 'PostgreSQL 14.25' và 'database `opslab_pg`' — hai thông tin này KHÔNG có trong output của `db_read` (output chỉ có `protocol: "PostgreSQL"`, không có version, không có tên database/schema). Quy tắc tổng quát: metadata của công cụ là bằng chứng độ đầy đủ, còn mọi chi tiết ngoài output là suy đoán và bị cấm đưa vào báo cáo; muốn nói về version engine hay tên database thì phải probe riêng có chủ đích (ví dụ `SELECT version()`, `SELECT current_database()`) trong cùng phiên, và khi đó mới được phép nêu chúng. Ngoài ra, một `count(*)` là snapshot tại thời điểm đo — không được khái quát thành 'hệ thống có N sự cố' hay suy luận nhân quả về nguyên nhân.

## Ephemeral Observations (Do Not Reuse As Static Facts)
- `Kết quả truy vấn: `cnt = 2` (rows = [[2]], row_count = 1, columns = ["cnt"])`
- `Endpoint dùng cho db_read: `ep_c9ae9c17`; protocol báo về: `PostgreSQL` (không có version trong output)`
- `elapsed_s = 0.083; truncated = false; result_set_count = 1; info_messages = []; plan_json = null; raw_output_path = null`
- `Chi phí/token: bước tool-call total 19771 (cache read 19692), bước trả lời total 20014 (cache read 19770), cost 0`
- `Timestamps: user 1798086878777 → tool completed 1798086887312 → assistant stop 1798086895129`
- `Một reasoning part trong bước tool-call chứa nội dung lạc chủ đề ('There is no actual working-memory content that should be translated here') — artifact của harness, không ảnh hưởng kết quả truy vấn`
- `cwd của phiên: /data/aiops-qwen4/workspace/portal_live`
