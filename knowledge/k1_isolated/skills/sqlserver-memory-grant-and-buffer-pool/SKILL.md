---
name: sqlserver-memory-grant-and-buffer-pool
description: "Chẩn đoán và xử lý nghẽn cấp phát bộ nhớ truy vấn (RESOURCE_SEMAPHORE / Bom RAM Grant), sụt giảm Page Life Expectancy (PLE) và truy vấn giám sát tự gây nghẽn — dùng khi SQL Server thiếu RAM, PLE tụt thấp hoặc phát sinh Memory Grant hàng gigabyte."
---

# sqlserver-memory-grant-and-buffer-pool — Quản trị Memory Grant, RESOURCE_SEMAPHORE & Buffer Pool

## 1. Nhận diện vấn đề
Bộ nhớ của SQL Server chia làm hai vùng cạnh tranh trực tiếp với nhau:
1. **Buffer Pool (`Data Cache`)**: Lưu các trang dữ liệu `8 KB` trong RAM để tránh đọc đĩa vật lý (`PAGEIOLATCH`).
2. **Workspace Memory (`Query Memory Grants`)**: Bộ nhớ cấp tạm cho các toán tử `Sort`, `Hash Match` và `Bitmap` khi câu truy vấn đang chạy (tối đa thông thường khoảng `75%` vùng nhớ khả dụng cho toàn bộ truy vấn, và `25%` cho một truy vấn đơn lẻ theo cấu hình mặc định Resource Governor).

Khi xuất hiện một vài câu truy vấn "Bom RAM" xin khống `10 GB – 110 GB` Workspace Memory hoặc một cụm truy vấn tần suất cao quét hàng trăm terabyte trang dữ liệu mỗi ngày:
- **Nếu kẹt ở Workspace Memory**: Các truy vấn có `Sort/Hash` xếp hàng chờ `RESOURCE_SEMAPHORE` làm toàn bộ ứng dụng treo cứng dù CPU vẫn rảnh `70%`!
- **Nếu bị rút máu Buffer Pool**: Workspace Memory ép Buffer Pool phải xả trang dữ liệu hoặc vòng quét bảng lớn đẩy toàn bộ bảng nóng ra khỏi RAM, làm `Page Life Expectancy (PLE)` rơi thẳng đứng xuống `< 60 giây` và kéo toàn máy chủ vào bão đọc đĩa vật lý.

## 2. Xây dựng và kiểm tra giả thuyết
- **H1 — Xin khống Memory Grant do sắp xếp cột `NVARCHAR(MAX)` / tập cột rộng**:
  - SQL Server ước lượng kích thước trung bình của một cột `NVARCHAR(MAX)` là **`50%` kích thước tối đa hoặc hàng nghìn byte mỗi dòng** khi đi qua toán tử `Sort`! Kết hợp với sai số ước lượng số dòng (ví dụ CTE `ROW_NUMBER()` toàn bảng không lọc trước), một truy vấn thực dùng `3 MB` có thể xin cấp phát **`20 GB – 111 GB` RAM**!
- **H2 — Nghịch lý "Bác sĩ Giám sát tự gây Bệnh" (`Observer Memory Bomb`)**:
  - Các Stored Procedure giám sát chạy mỗi `5 giây` nối nhiều DMV hệ thống (`sys.dm_exec_requests`, `sys.sysprocesses`, `sys.dm_os_waiting_tasks`) kèm `CROSS APPLY sys.dm_exec_sql_text` (`NVARCHAR(MAX)`) và `ORDER BY`. Vì DMV không có Histogram thống kê thực và `sysprocesses` nhân bản dòng theo luồng `ecid`, câu lệnh giám sát xin `3 GB – 23 GB` RAM mỗi 5 giây và tràn hàng chục GB xuống `TempDB`!
- **H3 — Bão quét Buffer Pool (`Buffer Pool Pollution`) từ màn hình tự động làm mới**:
  - Các màn hình LCD sảnh chờ, Dashboard tivi hoặc tiến trình đồng bộ chạy mỗi `3 – 30 giây` quét bảng giao dịch lớn (`1 – 5 GB`/lượt), liên tục thay máu toàn bộ Buffer Pool.
- **H4 — Memory Grant Feedback bị dao động (`Oscillating Grant`) hoặc cấu hình `max server memory` sai**:
  - `max server memory (MB)` để mặc định `2147483647` khiến SQL Server tranh giành RAM với HĐH Windows (gây paging OS), hoặc một truy vấn có tham số lệch khiến cơ chế Memory Grant Feedback (SQL 2017/2019/2022) liên tục nâng/hạ mức cấp phát thất thường.

## 3. Lựa chọn DMV và đọc đúng số liệu
- **Kiểm tra tức thời hàng đợi `RESOURCE_SEMAPHORE`**:
  - `sys.dm_exec_query_resource_semaphores`: phân biệt `resource_semaphore_id = 0` (truy vấn lớn) và `1` (truy vấn nhỏ `< 5 MB`). Nếu `waiter_count > 0` hoặc `available_memory_kb` chạm đáy, hệ thống đang nghẽn cấp phát RAM.
  - `sys.dm_exec_query_memory_grants`: kiểm tra `session_id`, `grant_time` (`NULL` nghĩa là đang xếp hàng chờ!), `requested_memory_kb`, `granted_memory_kb`, `ideal_memory_kb` (mức truy vấn thực sự muốn xin nếu không bị trần `25%` chặn lại) và **`max_used_memory_kb`** (mức thực tế đã dùng!).
- **Truy tìm các thủ tục "Bom RAM" lịch sử**:
  - Trong `sys.dm_exec_query_stats`: lọc và sắp xếp theo **`max_grant_kb DESC`** và **`(max_grant_kb - max_used_grant_kb) DESC`**! Những câu lệnh có `max_grant_kb > 512000` (`> 500 MB`) nhưng `max_used_grant_kb < 20480` (`< 20 MB`) là mỏ vàng tối ưu giảm áp lực RAM ngay lập tức.
- **Đánh giá sức khỏe Buffer Pool**:
  - `sys.dm_os_performance_counters` (`Page life expectancy` theo từng NUMA node nếu máy nhiều socket — không chỉ nhìn tổng nếu 1 NUMA node bị sập `PLE`!).
  - `sys.dm_os_buffer_descriptors` *(cẩn trọng: DMV này quét toàn bộ khung trang RAM, trên máy `256 – 512 GB RAM` có thể mất vài giây CPU; chỉ chạy khi thực sự cần biết DB nào chiếm bao nhiêu GB Buffer Pool và ngoài lúc nghẽn cứng)*.

## 4. Phương pháp giải quyết dựa trên bằng chứng
1. **Triệt tiêu phép `Sort` trên tập rộng**:
   - Đọc ngược B-Tree Index sẵn có (`TOP (N) ... ORDER BY IndexedCol DESC`) để xóa hoàn toàn toán tử `Sort` (`Grant = 0 KB`).
   - Hoặc áp dụng kỹ thuật **Late Materialization**: chỉ sắp xếp/gom nhóm trên bảng khóa hẹp `(Id INT, SortDate DATETIME)`, lấy ra vài chục dòng cuối rồi mới `JOIN` lấy các cột `NVARCHAR(MAX)` / HTML / JSON.
2. **Thiết kế mẫu `Fast-Exit + Metadata Staging` cho các thủ tục giám sát chạy định kỳ**:
   - Bước 1 (`Fast-Exit`): Kiểm tra `IF NOT EXISTS (SELECT 1 FROM sys.dm_exec_requests WHERE blocking_session_id > 0 AND wait_time > ...)` $\rightarrow$ trả về ngay khung rỗng `SELECT TOP (0) ...` trong `< 0.1 ms` với **`0 KB` Memory Grant** cho `99.9%` chu kỳ bình thường!
   - Bước 2 (Khi có sự cố thật): Đổ riêng các cột định danh số (`session_id`, `sql_handle`, `statement_start_offset`) vào bảng tạm `#Snap (RowId INT PRIMARY KEY)` trước, rồi mới `OUTER APPLY sys.dm_exec_sql_text` ở bước xuất cuối cùng (không bao giờ `ORDER BY` phía sau khi đã nối văn bản SQL lớn!), kèm chốt chặn an toàn `OPTION (MAX_GRANT_PERCENT = 1)`.
3. **Khôi phục `PLE` bằng cắt giảm Logical Reads của nhóm tần suất cao**:
   - Tìm Top 5–10 thủ tục có `total_logical_reads` cao nhất toàn máy chủ (`execution_count * avg_logical_reads`); chỉ cần hạ `Logical Reads` của nhóm này đi `90%`, `PLE` toàn máy chủ sẽ tự tăng vọt từ vài chục giây lên hàng chục nghìn giây mà không cần nâng cấp thêm thanh RAM vật lý nào.

## 5. Kiểm chứng và giới hạn an toàn
- Sau khi áp bản sửa: xác nhận `max_grant_kb` của câu lệnh mới giảm về đúng mức thực dùng (`< 5 – 20 MB`), `waiter_count = 0` trên `dm_exec_query_resource_semaphores`, và không phát sinh `SpillToTempDb` ngược lại do ép `MAX_GRANT_PERCENT` quá thấp cho truy vấn thực sự cần sắp xếp tập lớn.
- Khi điều chỉnh `max server memory (MB)` cấp instance: luôn chừa đủ RAM cho HĐH Windows, tiến trình Failover Cluster, Antivirus/EDR và bộ nhớ ngoài Buffer Pool (SQLCLR, Thread Stack `max_workers * 2 MB`, Linked Server OLEDB providers).
