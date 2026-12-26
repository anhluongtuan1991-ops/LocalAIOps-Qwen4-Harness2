---
name: sqlserver-parameter-sensitivity-and-plan-cache
description: "Chẩn đoán và xử lý Parameter Sniffing, lệch phân phối dữ liệu (Data Skew), độ trễ đuôi p99 và lỗi mất Plan Cache (\"Ghost Stored Procedure\") — dùng khi thủ tục lúc nhanh lúc chậm cực đoan theo tham số hoặc biên dịch lại liên tục."
---

# sqlserver-parameter-sensitivity-and-plan-cache — Parameter Sniffing, Data Skew & Ổn định Plan Cache

## 1. Nhận diện vấn đề
Có hai hội chứng rất dễ đánh lừa DBA chỉ nhìn số trung bình (`avg_elapsed_ms`):
1. **Bẫy trung bình đẹp, đuôi `p99` thảm họa (Parameter Sensitivity / Skewed Tail Latency)**:
   - Một thủ tục có `avg_elapsed_ms = 180 ms` trên `50,000` lượt gọi, nhưng với một số tài khoản, khoa phòng hoặc khoảng ngày cụ thể lại chạy mất **`40 – 50 giây`** gây timeout cho người dùng.
2. **Hội chứng "Thủ tục Bóng ma" (`Ghost Stored Procedure` — `0%` Plan Reuse)**:
   - Thủ tục chạy hàng trăm nghìn lượt mỗi ngày nhưng biến mất hoặc chỉ có `execution_count = 1..3` trong `sys.dm_exec_procedure_stats`, âm thầm đốt CPU cho việc biên dịch lại (`Compile CPU`) ở mọi lượt gọi.

## 2. Xây dựng và kiểm tra giả thuyết
- **H1 — Parameter Sniffing cổ điển do dữ liệu lệch (`Data Skew`)**:
  - Lượt gọi đầu tiên sau khi xóa cache truyền `@TenantOrDeptId` chỉ có `3` dòng $\rightarrow$ SQL Server biên dịch và lưu Plan `Index Seek + Nested Loops + Key Lookup`. Khi lượt gọi sau truyền `@TenantOrDeptId` có `250,000` dòng (hoặc `@Param IS NULL` trong mẫu `(@Param IS NULL OR Col = @Param)`), Plan cũ thực hiện `250,000` lượt `Key Lookup` ngẫu nhiên làm treo câu lệnh.
- **H2 — Thủ tục "Ôm đồm đa nhánh" (`Kitchen-Sink / Catch-All Procedure`)**:
  - Một Store chứa nhiều nhánh `IF @Mode = 1 ... ELSE IF @Mode = 2 ...` hoặc một câu `WHERE (@Phone IS NULL OR Phone = @Phone) AND (@Code IS NULL OR Code = @Code)`. SQL Server biên dịch **toàn bộ các nhánh trong cùng một lần đầu tiên** dựa trên bộ tham số của lượt gọi đầu!
- **H3 — Cột tra cứu chứa giá trị rác lệch cực đoan (`Empty String / '0' / Default Date Skew`)**:
  - Ví dụ bảng `2 triệu` khách hàng có `400,000` dòng để `Phone = ''` hoặc `'0'`. Khi nhánh tìm kiếm không chặn giá trị rỗng/ngắn hoặc nối nhầm theo cột này, số dòng nổ cấp số nhân.
- **H4 — Biên dịch lại `100%` lượt gọi (`Ghost Proc`)**:
  - Bên trong thân Store có câu lệnh thay đổi tùy chọn phiên (`SET ANSI_NULLS`, `SET ARITHABORT`, `SET DATEFORMAT`), trộn xen kẽ DDL và DML trên bảng tạm theo thứ tự kích hoạt `Deferred/Schema Recompile`, hoặc được gắn `WITH RECOMPILE` ở cấp `CREATE PROCEDURE`.

## 3. Lựa chọn DMV và phương pháp thu thập bằng chứng
- **Phát hiện độ lệch cực đoan (`Max/Min Ratio` & Đa Plan)**:
  - Trong `sys.dm_exec_procedure_stats` và `sys.dm_exec_query_stats`: so sánh `max_elapsed_time` với `min_elapsed_time` và `total_elapsed_time / execution_count`, tương tự cho `min_logical_reads` vs `max_logical_reads` và `min_grant_kb` vs `max_grant_kb`. Nếu `max_logical_reads / NULLIF(min_logical_reads, 0) > 100`, chắc chắn có sự phân nhánh dữ liệu hoặc nhạy cảm tham số.
  - Trong **Query Store** (`sys.query_store_query` -> `sys.query_store_plan` -> `sys.query_store_runtime_stats`): kiểm tra những `query_id` có **`COUNT(DISTINCT plan_id) >= 2`** mà `avg_logical_io_reads` hoặc `stdev_duration` giữa các `plan_id` chênh nhau hàng chục lần!
- **Đọc bộ tham số đã bị "Sniff" lúc biên dịch**:
  - Mở XML của Plan trong cache (`sys.dm_exec_query_plan`) hoặc Query Store, tìm thẻ `<ParameterList><ColumnReference Column="@..." ParameterCompiledValue="..." /></ParameterList>` để biết chính xác giá trị nào đã định hình Execution Plan hiện tại.
- **Kiểm tra hiện tượng biên dịch lại (`Recompile`)**:
  - Đối chiếu `usecounts` trong `sys.dm_exec_cached_plans`, `cached_time` trong `dm_exec_procedure_stats` (nếu `cached_time` liên tục nhảy mới vài giây trước dù Store được gọi cả ngày $\rightarrow$ Plan bị hủy/biên dịch lại liên tục) và bộ đếm `SQL Statistics: SQL Re-Compilations/sec` trong `sys.dm_os_performance_counters`.

## 4. Lựa chọn giải pháp đúng cơ chế (Tránh chữa lợn lành thành lợn què)
Không có một `OPTION (...)` vạn năng cho mọi bài toán Parameter Sniffing. Phải chọn giải pháp theo **tần suất gọi** và **bản chất phân phối dữ liệu**:

1. **Tách nhánh rõ ràng cho câu tìm kiếm đa điều kiện (`Catch-All Search`)**:
   - Nếu truy vấn có `(@A IS NULL OR A = @A) AND (@B IS NULL OR B = @B)`:
     - Với tần suất gọi vừa phải (`< 20 – 30 lần/giây`): thêm `OPTION (RECOMPILE)` trực tiếp vào câu `SELECT` đó giúp Optimizer cắt bỏ hoàn toàn các điều kiện `@Param IS NULL` tại thời điểm chạy và dùng đúng Index Seek cho tham số thực sự được truyền.
     - Với tần suất gọi rất cao (`> 50 – 100 lần/giây`): **KHÔNG dùng `OPTION (RECOMPILE)`** vì chi phí CPU biên dịch hàng trăm lần/giây sẽ đốt cháy CPU! Thay vào đó, tách bằng `IF/ELSE` sang các câu lệnh tĩnh chuyên biệt cho từng tổ hợp phổ biến (ví dụ nhánh tìm theo `Id/Code` riêng, nhánh tìm theo `DateRange + DeptId` riêng) hoặc dùng `sp_executesql` động có tham số hóa chuẩn (`@sql`, `@params`) để mỗi hình dạng điều kiện có **1 Cached Plan ổn định riêng**.
2. **Xử lý lệch kích thước tập dữ liệu (`Small Tenant vs Giant Tenant`)**:
   - Nếu 99% giá trị đều nhỏ và chỉ 1–2 giá trị khổng lồ: tách nhánh `IF` hoặc dùng `OPTIMIZE FOR (@Param = <giá trị an toàn>)` / `OPTIMIZE FOR UNKNOWN` *chỉ sau khi đã kiểm chứng* rằng Plan trung bình (`Hash/Merge` hoặc `Seek` không tràn RAM) đáp ứng SLA cho cả hai phía.
3. **Ép Plan tốt qua Query Store (`sp_query_store_force_plan`)**:
   - Dùng làm biện pháp giảm đau tức thời (Zero-Code-Change) trên Production khi Query Store ghi nhận một `plan_id` cũ chạy ổn định cho mọi tham số vừa bị thay thế bởi một `plan_id` xấu do sniff trúng tham số dị biệt. Luôn theo dõi `force_failure_count` và tìm nguyên nhân gốc trong T-SQL sau khi ổn định dịch vụ.
4. **Chữa lỗi `Ghost Stored Procedure`**:
   - Đưa mọi thiết lập `SET ANSI_NULLS ON; SET QUOTED_IDENTIFIER ON;` ra mức compile-time bên ngoài thân Store; không đổi `SET` options giữa chừng trong Store; khai báo đầy đủ cấu trúc bảng tạm `#Temp` (gồm cả `PRIMARY KEY`) ngay một lần đầu trước khi `INSERT` dữ liệu.

## 5. Kiểm chứng trước và sau
- Bắt buộc kiểm thử hiệu năng (`Logical Reads`, `Elapsed ms`, `Memory Grant`) trên **ít nhất 3 phân khúc tham số**: (1) tham số cực hiếm / không có dữ liệu (`0` dòng), (2) tham số phổ biến, (3) **chính tham số ca biên / dữ liệu lớn nhất** từng gây treo `p99`, và kiểm tra **lượt gọi thứ 2 trở đi** để đảm bảo Plan được lưu cache của ca 1 không làm chết ca 3 (và ngược lại)!

## 6. Điều kiện an toàn, tác dụng phụ và giới hạn
- Tuyệt đối không chạy `DBCC FREEPROCCACHE` toàn máy chủ giờ cao điểm để "chữa nhanh" Parameter Sniffing (sẽ gây bão biên dịch CPU trên toàn bộ hàng nghìn Store). Nếu buộc phải xóa riêng 1 Plan xấu đã xác định rõ `plan_handle`, chỉ dùng `DBCC FREEPROCCACHE (<plan_handle_cụ_thể>)` sau khi đánh giá rằng lượt biên dịch kế tiếp không sniff lại tham số xấu y hệt.
