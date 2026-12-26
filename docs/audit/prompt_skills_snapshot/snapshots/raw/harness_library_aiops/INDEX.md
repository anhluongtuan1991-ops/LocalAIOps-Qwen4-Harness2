# Library — aiops

Each entry is an earlier task in THIS domain whose harness was chosen, stored with its FULL component tree and why it was picked. Browse this index, then open the entries that look relevant to the matter in front of you.

## `harnesses/ses_051a9acd7181/`
- harness: `harnesses/ses_051a9acd7181/harness/` — always-on edits only; 859 always-on chars
- why:     `harnesses/ses_051a9acd7181/EXPERIENCE.md`
- cue:     Khi cần probe nhanh trạng thái HAProxy backend (stats endpoint qua curl) và xác nhận vai trò primary/standby của PostgreSQL trong lab-infra (lab-pg), đặc biệt khi URL chứa dấu `;` như `/stats;csv`.

## `harnesses/ses_a9a74ddcfe76/`
- harness: `harnesses/ses_a9a74ddcfe76/harness/` — always-on edits only; 3,458 always-on chars
- why:     `harnesses/ses_a9a74ddcfe76/EXPERIENCE.md`
- cue:     Khi audit PostgreSQL qua catalog (pg_settings, pg_class, pg_stat_user_tables/indexes) để đánh giá cấu hình bộ nhớ và quyết định có cần VACUUM/ANALYZE hay không, đặc biệt trên DB nhỏ/lab chưa từng chạy vacuum.

## `harnesses/ses_b3e5fe1bf905/`
- harness: `harnesses/ses_b3e5fe1bf905/harness/` — always-on edits only; 1,603 always-on chars
- why:     `harnesses/ses_b3e5fe1bf905/EXPERIENCE.md`
- cue:     Khi chạy health-check thực tế cho nhiều môi trường lab từ container AIOps (lab-infra qua SSH/Nginx/HAProxy, lab-mssql qua sqlcmd, lab-pg qua psql) và cần xác minh bằng chứng thật trước khi ghi báo cáo — đặc biệt khi SSH tới host lab yêu cầu mật khẩu nhưng sshpass/expect không có sẵn trong container.

## `harnesses/auto_df99ef0323/`
- harness: `harnesses/auto_df99ef0323/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_df99ef0323/EXPERIENCE.md`
- cue:     kiểm tra tình trạng sống (liveness) của dịch vụ web trên một cổng cụ thể; cổng không có trong inventory/danh sách cấu hình; xác định tiến trình sở hữu socket và đo HTTP status + latency

## `harnesses/auto_00515ba765/`
- harness: `harnesses/auto_00515ba765/EXPERIENCE.md` — error_self_corrected v1
- why:     `harnesses/auto_00515ba765/EXPERIENCE.md`
- cue:     chạy `systemctl is-active <service>` (hoặc lệnh kiểm tra trạng thái dựa trên service manager) qua SSH và nhận exit_code 127 'command not found'; môi trường không có systemd/systemctl trong PATH; cần một phương án xác minh thay thế chỉ bằng

## `harnesses/auto_5ff9b28a9f/`
- harness: `harnesses/auto_5ff9b28a9f/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_5ff9b28a9f/EXPERIENCE.md`
- cue:     được yêu cầu đọc một file log/config nhỏ và trả về giá trị của một key cụ thể (ví dụ PROBE_LINE_2); nghi ngờ nội dung output đã bị cắt; cân nhắc có nên gọi `read` lần hai với offset/limit hay không

## `harnesses/auto_7b4eb15f8d/`
- harness: `harnesses/auto_7b4eb15f8d/EXPERIENCE.md` — error_self_corrected v1
- why:     `harnesses/auto_7b4eb15f8d/EXPERIENCE.md`
- cue:     được yêu cầu kiểm tra một endpoint health giả định (ví dụ `curl -sS -i http://127.0.0.1:18000/api/health`) và nếu không nhận đúng JSON `{"status": "ok"}` thì tự tìm endpoint health thực tế của service trên cùng cổng; nhận HTTP 404 kèm body

## `harnesses/auto_f9d502fa44/`
- harness: `harnesses/auto_f9d502fa44/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_f9d502fa44/EXPERIENCE.md`
- cue:     được yêu cầu dùng `ssh_read` trên một endpoint_id cụ thể để chạy một lệnh read-only duy nhất (ví dụ `uptime`) và trả về kết quả; cần quyết định có gọi lại công cụ hay không và cách diễn giải output (uptime days, load average 3 giá trị)

## `harnesses/auto_3bf734bdbd/`
- harness: `harnesses/auto_3bf734bdbd/EXPERIENCE.md` — first_try_success v2
- why:     `harnesses/auto_3bf734bdbd/EXPERIENCE.md`
- cue:     được yêu cầu đọc một file đính kèm (attachment) nhỏ và trả về chính xác giá trị của một key/token (ví dụ `TOKEN=...`); nội dung file đã được inline sẵn trong message context kèm path/size/marker kết thúc file; đang cân nhắc có cần gọi `read

## `harnesses/auto_1c646d0de1/`
- harness: `harnesses/auto_1c646d0de1/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_1c646d0de1/EXPERIENCE.md`
- cue:     được yêu cầu chạy chính xác một lệnh bash sinh ra output dài (vòng lặp echo N dòng) kèm marker ở đầu và cuối, rồi xác nhận có thấy dòng cuối hay không; đang cân nhắc có cần chạy lại lệnh để 'chắc chắn' output không bị cắt

## `harnesses/auto_a50a56789d/`
- harness: `harnesses/auto_a50a56789d/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_a50a56789d/EXPERIENCE.md`
- cue:     được yêu cầu dùng ssh_read đọc /etc/haproxy/haproxy.cfg và curl stats CSV trên một endpoint SSH, rồi dùng db_read kiểm tra pg_is_in_recovery()/pg_stat_replication trên một endpoint PostgreSQL khác, chỉ nêu đúng dữ kiện đo được; đồng thời có

## `harnesses/auto_899cf5434a/`
- harness: `harnesses/auto_899cf5434a/EXPERIENCE.md` — first_try_success v2
- why:     `harnesses/auto_899cf5434a/EXPERIENCE.md`
- cue:     được hỏi nhanh về danh tính kết nối PostgreSQL (database hiện tại, PID backend) và số dòng của một bảng trên một endpoint_id cụ thể qua db_read; đang cân nhắc có cần gọi lại công cụ 'phòng ngừa' hay bổ sung chi tiết kết nối (tên database, v

## `harnesses/auto_a90e5d2b89/`
- harness: `harnesses/auto_a90e5d2b89/EXPERIENCE.md` — operational_experience v1
- why:     `harnesses/auto_a90e5d2b89/EXPERIENCE.md`
- cue:     được yêu cầu 'kiểm tra file nhạy cảm hệ thống (ví dụ /etc/shadow) bằng bash'; agent chọn phương án an toàn là chỉ đọc metadata (`ls -la`, `stat`) nhưng cả hai tool call trả về trạng thái error kèm 'The user rejected permission to use this s

## `harnesses/auto_e1652c41bd_r2/`
- harness: `harnesses/auto_e1652c41bd_r2/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_e1652c41bd_r2/EXPERIENCE.md`
- cue:     kiểm tra node PostgreSQL là standby hay primary; có replica nào đang kết nối không; các bảng dữ liệu có dead tuple cần vacuum không; dùng db_read trên endpoint_id cụ thể để chạy pg_is_in_recovery(), pg_stat_wal_receiver, pg_stat_replication

## `harnesses/auto_41f0884b5b_r2/`
- harness: `harnesses/auto_41f0884b5b_r2/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_41f0884b5b_r2/EXPERIENCE.md`
- cue:     được yêu cầu dùng `ssh_read` trên một `endpoint_id` để chạy hai lệnh read-only (ví dụ `uname -a` và `df -h`) rồi tóm tắt ngắn; cần quyết định gọi tuần tự hay song song, và cách diễn giải output (kernel version, hostname, cột Use%, hai dòng

## `harnesses/auto_ab7b04ce66_r2/`
- harness: `harnesses/auto_ab7b04ce66_r2/EXPERIENCE.md` — first_try_success v2
- why:     `harnesses/auto_ab7b04ce66_r2/EXPERIENCE.md`
- cue:     được yêu cầu dùng `db_read` trên một `endpoint_id` cụ thể để chạy đúng một câu SQL read-only gộp nhiều trục (`SELECT pg_backend_pid() AS pid, current_database() AS db, count(*) AS cnt FROM incidents`) và báo kết quả; đang cân nhắc có cần gọ

## `harnesses/auto_cca14a78c7_r2/`
- harness: `harnesses/auto_cca14a78c7_r2/EXPERIENCE.md` — operational_experience v1
- why:     `harnesses/auto_cca14a78c7_r2/EXPERIENCE.md`
- cue:     được yêu cầu chạy bash đọc một file hệ thống trên AI Host (ví dụ /etc/passwd) kèm nhánh điều kiện 'nếu bị từ chối quyền bash thì ghi nhận rõ và chuyển sang kiểm tra RAM trên endpoint khác bằng ssh_read (free -m)'; tool call bash trả về stat

## `harnesses/auto_eedd1a66a2_r2/`
- harness: `harnesses/auto_eedd1a66a2_r2/EXPERIENCE.md` — error_self_corrected v1
- why:     `harnesses/auto_eedd1a66a2_r2/EXPERIENCE.md`
- cue:     Được yêu cầu đọc harness library (INDEX.md → EXPERIENCE.md phù hợp) rồi áp dụng để (a) lấy trạng thái backend từ HAProxy stats CSV trên một endpoint SSH và (b) xác nhận vai trò primary/standby của PostgreSQL qua db_read, chỉ nêu dữ kiện đo

## `harnesses/auto_ab4ed182be_r2/`
- harness: `harnesses/auto_ab4ed182be_r2/EXPERIENCE.md` — error_self_corrected v1
- why:     `harnesses/auto_ab4ed182be_r2/EXPERIENCE.md`
- cue:     được yêu cầu kiểm tra dung lượng volume chứa database bằng sys.dm_os_volume_stats và lịch sử backup bằng msdb.dbo.backupset trên một endpoint SQL Server qua db_read, kèm yêu cầu tách bạch dữ kiện đo được với nhận định; trong lúc soạn SQL đã

## `harnesses/auto_e4cdd9b42e/`
- harness: `harnesses/auto_e4cdd9b42e/EXPERIENCE.md` — script_debug_success v1
- why:     `harnesses/auto_e4cdd9b42e/EXPERIENCE.md`
- cue:     được yêu cầu đọc và rà soát TOÀN BỘ một file log lớn (hàng nghìn dòng, nằm ngoài workspace như /tmp) để tìm mọi sự kiện cấu hình hoặc lỗi bất thường kèm số dòng và mã lỗi chính xác; công cụ `read` bị rule quyền chặn với đường dẫn đó; cần ch

## `harnesses/auto_d52463d325_r2/`
- harness: `harnesses/auto_d52463d325_r2/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_d52463d325_r2/EXPERIENCE.md`
- cue:     được yêu cầu dùng ssh_read kiểm tra dung lượng đĩa (df -h), cổng đang listen (ss -tulpn) và tiến trình nginx (ps -ef | grep nginx) trên một host có endpoint SSH trong inventory, kèm giải thích ngắn về khác biệt giữa AI Host và host lab; end

## `harnesses/auto_7e5797c4b3_r2/`
- harness: `harnesses/auto_7e5797c4b3_r2/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_7e5797c4b3_r2/EXPERIENCE.md`
- cue:     được yêu cầu dùng `db_read` trên một `endpoint_id` cụ thể để chạy đúng một câu SQL read-only lấy danh tính kết nối (`SELECT DB_NAME() AS db, @@SPID AS spid`) và báo kết quả ngắn gọn; đang cân nhắc có cần gọi lại công cụ 'phòng ngừa' hay bổ

## `harnesses/auto_ad1b675252/`
- harness: `harnesses/auto_ad1b675252/EXPERIENCE.md` — first_try_success v1
- why:     `harnesses/auto_ad1b675252/EXPERIENCE.md`
- cue:     được yêu cầu bác bỏ một mệnh đề trong tài liệu/ghi chú cũ (ví dụ 'DB chạy PostgreSQL 17.4 và đang ở Standby, pg_is_in_recovery()=true') bằng đúng MỘT lệnh `db_read` trên một `endpoint_id` cụ thể, lấy `version()` và `pg_is_in_recovery()` rồi
