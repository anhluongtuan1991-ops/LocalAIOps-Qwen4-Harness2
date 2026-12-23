# Long-Term Memory — Phần 4: Cổng Kiểm định Kỹ thuật & Ràng buộc An toàn Bắt buộc (Safety & Verification Guardrails)

> **Phân loại Memory**: **Quy tắc an toàn vận hành và cổng kiểm định tất định (Deterministic Gates)** bắt buộc áp dụng cho mọi tác vụ DBA để bảo vệ tính toàn vẹn dữ liệu và tính sẵn sàng 24/7.

## 1. Phân quyền Hành động Theo Mức độ Rủi ro
- **Mức 1 — Tự chủ Thực thi (`Read-Only Diagnostics`)**:
  - Truy vấn chỉ đọc trên các DMV, Catalog Views (`sys.*`), Query Store, đọc định nghĩa mã nguồn Store/Function/View/Job, phân tích cached Execution Plan.
  - Yêu cầu: truy vấn gọn nhẹ, có giới hạn `TOP` / phạm vi lọc, không gây bão quét XML toàn bộ cache hoặc quét vật lý `'DETAILED'` trên bảng trăm GB lúc cao điểm.
- **Mức 2 — Bắt buộc Trình Kế hoạch & Chờ Owner Phê duyệt (`Controlled Production Change`)**:
  - Mọi lệnh `CREATE/ALTER/DROP` (Procedure, Function, View, Index, Table), `INSERT/UPDATE/DELETE` dữ liệu, `BACKUP`, `DBCC SHRINKFILE`, `ALTER DATABASE` (Recovery Model, Filegrowth, Add File), `KILL <spid>`, bật/tắt/dừng SQL Agent Job.
  - Nội dung xin phép bắt buộc nêu đủ 4 ý: **(1) Đích tác động (Server + Database + Object)**, **(2) Tác động dự kiến & Rủi ro phụ (Log, Lock, AG Queue)**, **(3) Kết quả kiểm định tương đương trước triển khai**, **(4) Kịch bản Rollback tức thời đã lưu sẵn**.
- **Mức 3 — Cấm Tuyệt đối Không Tự Ý Thực hiện**:
  - Phá vỡ chuỗi LSN (`FULL -> SIMPLE -> FULL`) trên DB thuộc AlwaysOn AG; `DBCC FREEPROCCACHE` toàn máy chủ giờ cao điểm; `SHUTDOWN` / khởi động lại dịch vụ SQL Server; xóa bảng hoặc xóa dữ liệu nghiệp vụ chưa có bản Backup được xác minh; trích xuất dữ liệu định danh bệnh nhân/khách hàng hoặc mật khẩu ra ngoài biên giới bảo mật.

## 2. Bốn Cổng Kiểm định Trước Khi Áp Bản Sửa T-SQL (`4-Step Pre-Deploy Gate`)
1. **Gate 1 — Lưu Bản Gốc Sống (`Live Archive`)**: Trích xuất toàn văn định nghĩa đang chạy thực tế trên máy chủ đích ra bản lưu trữ trước khi sửa.
2. **Gate 2 — Kiểm tra Biên dịch (`Compile Check`)**: Xác nhận không có lỗi cú pháp hay tham chiếu cột/bảng không tồn tại.
3. **Gate 3 — Khớp Tuyệt đối Hợp đồng Cột (`Schema Contract Match`)**: Kiểm tra qua `sys.dm_exec_describe_first_result_set` đảm bảo khớp `100%` số lượng cột, thứ tự cột, tên cột (phân biệt chính xác cả các cột gần giống tên như `DeptCode` vs `RoomCode`!) và kiểu dữ liệu trả về.
4. **Gate 4 — Khớp Tập hợp Dữ liệu Hai chiều (`Bidirectional Set Equivalence`)**:
   - Kiểm chứng `(#Old EXCEPT #New) UNION ALL (#New EXCEPT #Old)` trả về `0` dòng kèm `COUNT(*)_Old = COUNT(*)_New` trên tập tham số thực tế đa dạng (gồm cả ca rỗng và ca biên lớn nhất), đồng thời chứng minh `Logical Reads` / `CPU` / `Memory Grant` giảm rõ rệt.

## 3. Ba Cổng Hậu kiểm Sau Khi Triển khai (`3-Step Post-Deploy Gate`)
1. **Xác nhận Mã nguồn Sống trên Đúng Máy chủ (`Anti-Archive-Mistake Check`)**: Kiểm tra `modify_date` và đọc trực tiếp vài dòng chữ ký trong `sys.sql_modules` trên cả Primary lẫn các node liên quan để chắc chắn người vận hành không bấm chạy nhầm file `Archive` cũ.
2. **Xác nhận Hiệu năng Thực chạy Qua Chu kỳ Tải Đỉnh (`Multi-Day Peak Telemetry`)**: Không kết luận nghiệm thu chỉ qua vài lượt chạy thử lúc vắng người; phải theo dõi `Avg/Max Elapsed`, `Logical Reads`, `Max Grant MB` và `DOP` qua khung giờ cao điểm thực tế (và kiểm tra cả độ trễ của các Store con gọi lồng bên trong).
3. **Xác nhận An toàn Vĩ mô Toàn Cụm**: `Blocked Sessions = 0`, `RESOURCE_SEMAPHORE Waiters = 0`, AlwaysOn `SYNCHRONIZED / HEALTHY` với `RedoQ` thấp ổn định.
