<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-01 — Giải cứu máy chủ Readable Secondary treo toàn cục dù CPU thấp do Bom RAM Grant `108.4 GB` (`RESOURCE_SEMAPHORE`)

- **Experience ID**: `EXP-SQL-01`
- **Status**: `CANDIDATE_FOR_QA_REVIEW` *(Hồ sơ ứng viên từ thực chiến DBA để QA kiểm duyệt; không giả mạo kết quả Selection/Reflection của Harness²)*
- **Domain**: Memory Grant / `RESOURCE_SEMAPHORE` / AlwaysOn Readable Secondary

## 1. Cue
- Ứng dụng đọc dữ liệu từ một SQL Server (đặc biệt là AlwaysOn Readable Secondary) bị treo quay vòng và timeout đồng loạt vào giờ cao điểm, **nhưng `% CPU` toàn máy chủ vẫn thấp (`20% – 45%`) và không có cây khóa `LCK_M_*` truyền thống**.

## 2. Context
- Giờ cao điểm sáng trên node `REPLICA-EMR-NODE` (Readable Secondary nhận tải đọc danh sách bệnh nhân và bệnh án điện tử). Hàng trăm bác sĩ/điều dưỡng không mở được màn hình danh sách khoa phòng. Vì node này là Read-Only Secondary trong cụm AlwaysOn AG, mọi thay đổi định nghĩa Stored Procedure không thể chạy trực tiếp tại chỗ mà phải áp trên `PRIMARY-HIS-NODE`.

## 3. Hypotheses
- **H1 (Lock Blocking / Redo Lock)**: Có truy vấn đọc giữ khóa `Sch-S` đụng độ luồng AlwaysOn Redo `Sch-M`. $\rightarrow$ *Kiểm tra `sys.dm_exec_requests`: `blocking_session_id = 0` ở đa số phiên, bác bỏ H1.*
- **H2 (Disk / Buffer Pool Stall)**: Ổ đĩa đọc bị treo `PAGEIOLATCH_SH`. $\rightarrow$ *Kiểm tra `wait_type`: không phải `PAGEIOLATCH`, bác bỏ H2.*
- **H3 (Workspace Memory Starvation — `RESOURCE_SEMAPHORE`)**: Một truy vấn có phép `Sort` / `Hash` ước lượng sai số dòng kèm cột rộng đang ôm trọn vùng nhớ cấp phát truy vấn. $\rightarrow$ *Kiểm tra `sys.dm_exec_requests` và `sys.dm_exec_query_memory_grants`: **XÁC NHẬN 100%** — `259+` phiên đang xếp hàng chờ `RESOURCE_SEMAPHORE` sau một thủ tục tìm kiếm danh sách bệnh nhân xin tới `111,044 MB` (`108.4 GB` RAM) cho mỗi lượt gọi!*

## 4. Lesson
1. **Không bao giờ đánh đồng "CPU thấp + Không Blocking = SQL Server khỏe"**: Phải luôn kiểm tra `waiter_count` trong `sys.dm_exec_query_resource_semaphores` và `wait_type = 'RESOURCE_SEMAPHORE'` ngay trong truy vấn chẩn đoán đầu tiên.
2. **Cơ chế nổ Memory Grant hàng trăm GB**: Khi một CTE đánh `ROW_NUMBER()` trên toàn bộ bảng lịch sử hàng triệu dòng (chưa đẩy điều kiện lọc `@DeptId` vào trong) rồi nối lặp 2 lần đi kèm các cột chuỗi rộng/`NVARCHAR(MAX)` với `DOP = 8`, SQL Optimizer nhân số dòng ước lượng với kích thước tối đa cột rộng và xin cấp phát tối đa trần `25%` RAM máy chủ cho một lượt gọi dù thực dùng chỉ `~15 MB`.
3. **Sửa lỗi tức thời trên AlwaysOn Secondary qua Primary**: Cô lập danh sách hồ sơ của `@DeptId` (chỉ vài chục/trăm dòng) vào bảng tạm `#DeptPatients (EncounterId INT PRIMARY KEY)` trước rồi dùng `CROSS APPLY (SELECT TOP (1) ... ORDER BY DetailId DESC)` đọc ngược Index sẵn có; áp `ALTER PROCEDURE` trên `PRIMARY-HIS-NODE` để AlwaysOn đẩy log sang `REPLICA-EMR-NODE` trong vài mili-giây, tự động hủy ngay Execution Plan lỗi và giải phóng toàn bộ hàng đợi `RESOURCE_SEMAPHORE` mà không cần khởi động lại dịch vụ.

## 5. Evidence (Verified & Sanitized)
- **Trước xử lý**: `259+` phiên kẹt cứng ở `RESOURCE_SEMAPHORE`; thủ tục tìm kiếm danh sách xin `requested_memory_kb = 113,709,056 KB` (`108.44 GB` RAM / lượt), trong khi bộ nhớ thực dùng chỉ `~15 MB`.
- **Sau xử lý (kiểm chứng qua `366,700+` lượt gọi thực tế trên Production)**: Memory Grant giảm từ **`111,044 MB` xuống `2.30 MB` (giảm `48,280 lần`)**; thời gian phản hồi ổn định ở **`104 – 144 ms`**; số phiên chờ `RESOURCE_SEMAPHORE` duy trì bằng **`0`** suốt các tuần tiếp theo.

## 6. Confidence
- **High (`VERIFIED`)**: Nhân quả được xác nhận trực tiếp từ DMV `dm_exec_query_memory_grants` lúc sự cố đang diễn ra và được kiểm chứng lặp lại qua hơn `366,700` lượt gọi thực tế sau khi vá.

## 7. Limitations
- Giải pháp lọc trước theo `@DeptId` chỉ thu hẹp tập dòng khi nghiệp vụ gọi theo từng đơn vị/khoa phòng hoặc khung ngày hẹp; nếu có chức năng tìm kiếm toàn cục không truyền `@DeptId` (`@DeptId IS NULL`), bắt buộc phải tách nhánh riêng có giới hạn `TOP (N)` + tìm kiếm theo khóa định danh SARGable để nhánh toàn cục không tái sinh phép Sort toàn bảng.
