---
name: sqlserver-blocking-deadlock-and-transactions
description: "Điều tra cây khóa Blocking (bao gồm cả Root Blocker đang sleeping giữ giao dịch mở), giải mã đồ thị Deadlock và gia cố quản lý giao dịch TRY...CATCH / XACT_STATE() — dùng khi phát sinh kẹt khóa LCK_M_*, deadlock 1205 hoặc lỗi giao dịch hỏng (Error 0 / Error 3930)."
---

# sqlserver-blocking-deadlock-and-transactions — Điều tra Blocking, Deadlock & Gia cố Giao dịch

## 1. Nhận diện vấn đề
Các sự cố tranh chấp khóa và hỏng trạng thái giao dịch là tác nhân nguy hiểm bậc nhất gây tê liệt dây chuyền ứng dụng OLTP. Trong thực tế có **3 bẫy kỹ thuật** khiến rất nhiều công cụ giám sát tự viết và lập trình viên thất bại:
1. **Điểm mù "Blocker ngủ đông" (`Sleeping / Dormant Root Blocker`)**: Phiên gây khóa gốc (`Head Blocker`) đã chạy xong câu lệnh `UPDATE/INSERT` trong một `BEGIN TRAN` nhưng ứng dụng chưa `COMMIT/ROLLBACK` (hoặc thoát hàm sớm, hoặc đang gọi HTTP ngoài ở tầng App). Lúc này phiên gốc ở trạng thái **`sleeping` (`AWAITING COMMAND`)**, **hoàn toàn không tồn tại dòng nào trong `sys.dm_exec_requests`**! Mọi câu truy vấn giám sát nối `INNER/LEFT JOIN sys.dm_exec_requests blocker` rồi `CROSS APPLY sys.dm_exec_sql_text(blocker.sql_handle)` sẽ trả về `NULL` hoặc làm biến mất hoàn toàn vụ khóa khỏi màn hình cảnh báo!
2. **Nhân bản dòng theo luồng song song (`ecid` Multiplication)**: Truy vấn nối vào `sys.sysprocesses` hoặc `sys.dm_os_waiting_tasks` mà quên gom theo `session_id` / lọc `ecid = 0` sẽ nhân bản 8–16 dòng cho một phiên chạy `DOP = 8`.
3. **Nổ lỗi dây chuyền do giao dịch không thể commit (`XACT_STATE() = -1` / `Severe Error 0` / `Error 3930`)**: Khi xảy ra lỗi bên trong `BEGIN TRY` làm giao dịch rơi vào trạng thái *Uncommittable (`XACT_STATE() = -1`)*, nhưng khối `BEGIN CATCH` không kiểm tra `XACT_STATE()` mà lập tức chạy `INSERT INTO ErrorLogTable ...`, SQL Server sẽ ném lỗi nghiêm trọng hủy bỏ luồng thực thi hoặc đóng đứt kết nối (`Severe Error 0` khi kết hợp callback động `sp_executesql` / bug biên dịch Scalar UDF).

## 2. Phương pháp truy vết cây Blocking chính xác 100%
Để không bao giờ bỏ lọt Head Blocker (dù đang `running`, `suspended` hay `sleeping`):
1. **Tập hạt giống (`Seed Sessions`)**: Lấy từ **`sys.dm_exec_sessions s`** (KHÔNG lấy gốc từ `sys.dm_exec_requests`!), bao gồm:
   - Mọi phiên có `r.blocking_session_id > 0`.
   - Mọi phiên có `s.session_id IN (SELECT blocking_session_id FROM sys.dm_exec_requests WHERE blocking_session_id > 0)`.
   - Mọi phiên người dùng có `s.open_transaction_count > 0` và `r.session_id IS NULL` (cảnh báo giao dịch mồ côi tiềm ẩn ngay cả trước khi kịp chặn người khác).
2. **Ba tầng thu thập câu lệnh SQL (`3-Layer SQL Text Fallback`)**:
   - Tầng 1 (nếu đang chạy): cắt đúng câu lệnh hiện tại từ `sys.dm_exec_requests.sql_handle` với công thức `SUBSTRING(st.text, (r.statement_start_offset / 2) + 1, ...)` *(lưu ý cộng `+ 1` vì `SUBSTRING` trong T-SQL đánh chỉ số từ `1`, quên `+ 1` sẽ mất ký tự đầu câu lệnh!)*.
   - Tầng 2 (bắt sống Blocker đang `sleeping`): nối `sys.dm_exec_connections c` (lọc kết nối mới nhất theo `session_id`) và đọc **`sys.dm_exec_sql_text(c.most_recent_sql_handle)`**!
   - Tầng 3 (lệnh RPC/Batch gốc từ Client): `OUTER APPLY sys.dm_exec_input_buffer(s.session_id, NULL)` (hỗ trợ từ SQL Server 2014 SP2 / 2016+).
3. **Dựng cây đệ quy (`Recursive CTE BlockChain`)**:
   - Nút gốc (`level = 0`): phiên có `ISNULL(r.blocking_session_id, 0) = 0` nhưng đang chặn ít nhất 1 phiên khác, kèm giới hạn độ sâu `level < 15` để chống lặp vô hạn khi có chu trình chờ trước lúc Deadlock Monitor cắt.
4. **Giải mã `wait_resource`**:
   - `KEY: db_id:hobt_id (hash)` hoặc `PAGE: db_id:file_id:page_id` hoặc `OBJECT: db_id:object_id`: tra `sys.partitions` theo `hobt_id` / `object_id` trong DB tương ứng để chỉ đích danh **bảng nào và Index nào** đang bị tranh chấp khóa.

## 3. Phương pháp điều tra Deadlock (Error 1205) từ `system_health`
Không cần bật Trace Flag 1222 thủ công nếu chưa có từ trước: SQL Server luôn ghi sẵn sự kiện `xml_deadlock_report` trong phiên Extended Events mặc định `system_health`:
- Đọc từ target `ring_buffer` (nhanh, trong RAM) hoặc `event_file` của `system_health` (lọc `object_name = 'xml_deadlock_report'` với `TOP (10)` gần nhất).
- Trong đồ thị XML Deadlock, phân tích 3 phần:
  1. `<victim-list>`: phiên nào bị chọn hy sinh.
  2. `<process-list>`: từng tiến trình tham gia, mức cô lập giao dịch (`isolationlevel` — kiểm tra xem có bị nâng ngầm lên `Serializable` bởi `TransactionScope` của .NET hay `HOLDLOCK` không!), câu lệnh trong `<executionStack>` và `inputbuf`.
  3. `<resource-list>`: chế độ khóa đang giữ (`owner-list mode="..."`) và chế độ khóa đang xin (`waiter-list mode="..."`) trên từng Index/Page/Object.
- **Nguyên nhân gốc phổ biến của Deadlock**:
  - Hai thủ tục cập nhật bảng `A` và `B` theo thứ tự ngược nhau (`A -> B` vs `B -> A`).
  - **Bookmark/Key Lookup Deadlock**: Tiến trình Đọc quét Nonclustered Index (giữ khóa `S`) rồi nhảy về Clustered Index xin khóa `S`, đúng lúc Tiến trình Ghi vừa cập nhật Clustered Index (giữ khóa `X`) và quay sang cập nhật Nonclustered Index xin khóa `X`! Giải pháp: làm cho truy vấn Đọc sử dụng Index phủ (hoặc `RCSI` / `NOLOCK` nếu nghiệp vụ cho phép) hoặc tối ưu truy vấn Ghi chỉ chạm các cột thực sự thay đổi.

## 4. Khuôn mẫu gia cố giao dịch chuẩn trong Stored Procedure
Khi viết hoặc sửa các Stored Procedure có giao dịch ghi dữ liệu hoặc gọi `sp_executesql` động:
1. **Giữ giao dịch ngắn nhất có thể**: Chuẩn bị, tính toán, kiểm tra hợp lệ và đổ bảng tạm `#Temp` **bên ngoài `BEGIN TRAN`**; tuyệt đối **không bao giờ gọi HTTP API ngoài, gửi email hay chờ người dùng bên trong một giao dịch đang mở**!
2. **Bật `SET XACT_ABORT ON`** cho các giao dịch đa câu lệnh để tránh trường hợp một câu lệnh giữa chừng gặp lỗi timeout/ràng buộc mà các câu lệnh sau vẫn tiếp tục chạy dở dang để lại khóa mồ côi.
3. **Xử lý chuẩn mực `XACT_STATE()` trong `BEGIN CATCH`**:
   - Trước tiên gom thông tin lỗi (`ERROR_NUMBER()`, `ERROR_LINE()`, `ERROR_PROCEDURE()`, `ERROR_MESSAGE()`) vào biến `@ErrMsg`.
   - Kiểm tra:
     - Nếu `XACT_STATE() = -1` (giao dịch đã hỏng không thể commit — *doomed*) hoặc (`XACT_STATE() = 1` và thủ tục này là nơi mở giao dịch gốc): thực hiện `ROLLBACK TRANSACTION;` **TRƯỚC KHI** thực hiện bất kỳ lệnh `INSERT INTO ErrorAuditLog` nào!
     - Nếu thủ tục có thể được gọi lồng bên trong giao dịch của thủ tục cha (`@StartTranCount = @@TRANCOUNT > 0`): dùng Savepoint nếu `XACT_STATE() = 1`, còn nếu `XACT_STATE() = -1` thì chỉ được phép `ROLLBACK` toàn bộ và `THROW` lỗi lên cha, **tuyệt đối không chạy `INSERT/UPDATE` khi `XACT_STATE() = -1`**.

## 5. Kiểm chứng và điều kiện an toàn
- Khi xử lý sự cố kẹt khóa trực tiếp: trước khi đề xuất `KILL <Head_Blocker_SPID>`, phải kiểm tra `sys.dm_tran_database_transactions` (`database_transaction_log_bytes_used`) và `cmd` của SPID đó — nếu SPID đã ghi hàng chục GB Log, lệnh `KILL` sẽ kích hoạt pha `ROLLBACK` đơn luồng có thể kéo dài hàng chục phút! Phải báo rõ dung lượng log đã ghi và rủi ro thời gian rollback cho Owner quyết định.
