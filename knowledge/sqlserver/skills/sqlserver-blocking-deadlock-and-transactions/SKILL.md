---
name: sqlserver-blocking-deadlock-and-transactions
description: "Điều tra blocking, sleeping root blocker, deadlock graphs, XACT_STATE và transaction ownership, tác động rollback."
---

# SQL Server: chờ khóa và giao dịch

Phân biệt blocking, deadlock victim, lock timeout và uncommittable transaction. Xác định DB/resource/phiên và graph theo snapshot, permissions; không chỉ sys.dm_exec_requests vì root blocker có thể sleeping giữ transaction.

- **Blocking:** sessions, requests, connections, waiting tasks, locks, transaction DMVs; gom thread/task đúng đơn vị, xử lý blocking_session_id đặc biệt/unknown, chu trình, graph không đầy đủ. SQL text lần gần nhất không luôn là câu gây khóa. Phân biệt KEY/PAGE/OBJECT resource.
- **Deadlock:** đọc graph system_health nếu còn/được phép, victim/process/resource và thứ tự cấp khóa; không đồng nhất victim với thủ phạm. Chọn thay đổi truy vấn/index/transaction order/isolation theo semantics, không dùng NOLOCK chữa mặc định.
- **Transaction:** XACT_STATE()=-1 không thể commit/ghi/rollback savepoint; giữ quyền sở hữu giao dịch cha và propagate lỗi, rollback toàn bộ tại đúng nơi. XACT_ABORT, TRY/CATCH và savepoint theo hợp đồng, không blanket template. Tránh external calls dài trong transaction nếu có thiết kế thay thế.

Không KILL khi chưa Owner duyệt và đánh giá rollback, log/locks và workload. Kiểm chứng error, blocking latency và kết quả nghiệp vụ sau xử lý; không coi không thấy blocker là hết lỗi.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-07, EXP-SQL-08, EXP-SQL-11, EXP-SQL-13 là nguồn tham khảo, không phải dữ kiện hiện tại.
