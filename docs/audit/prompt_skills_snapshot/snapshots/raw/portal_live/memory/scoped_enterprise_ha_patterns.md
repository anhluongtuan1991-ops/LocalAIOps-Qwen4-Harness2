> **SCOPE NOTICE (QA Gate #4):** Quy tắc `Zero-Index` và cấu trúc cụm HA trong tài liệu này chỉ áp dụng cho môi trường doanh nghiệp kế thừa khi được Owner xác nhận phạm vi — KHÔNG phải quy luật phổ quát và KHÔNG thay thế đo đạc hiện trạng qua `inventory`.

# Long-Term Memory — Phần 3: Mô hình Kiến trúc Hạ tầng HA Đa Node & Đặc thù Môi trường Thực tế (Environment vs General Facts)

> **Phân loại Memory**: Tài liệu này **phân tách tường minh** giữa **(A) Quy luật kiến trúc chung của các cụm SQL Server Enterprise HA** và **(B) Các quy ước/đặc thù môi trường vận hành thực tế đã được kiểm chứng** (đã ẩn hóa toàn bộ IP và định danh nội bộ; AI Local phải luôn đo xác nhận lại qua danh mục `inventory` thực tế trước khi hành động).

## A. Mô hình Phân vai Điển hình trong Cụm SQL Server Y tế / Doanh nghiệp Lớn
1. **Primary OLTP Node (`PRIMARY-HIS-NODE`)**:
   - Chịu `100%` giao dịch ghi (`INSERT/UPDATE/DELETE`) của toàn bộ các Database thuộc cụm AlwaysOn Availability Group và một phần lớn lưu lượng đọc trực tiếp của phân hệ khám chữa bệnh lõi.
   - Rủi ro nhạy cảm nhất: khóa giao dịch dây chuyền (`LCK_M_*`), các thủ tục gọi HTTP đồng bộ ngay trong SQL chiếm giữ Worker Threads, và dung lượng ổ đĩa dữ liệu của các DB lưu bệnh án điện tử / chữ ký số (`LOB_DATA` chiếm `>95%` dung lượng).
2. **Readable Secondary — Phân hệ Nghiệp vụ Đọc Nặng (`REPLICA-EMR-NODE`)**:
   - Phục vụ truy vấn đọc danh sách bệnh nhân, cây hồ sơ bệnh án, dashboard khoa lâm sàng (`ApplicationIntent=ReadOnly`).
   - Rủi ro nhạy cảm nhất: nghẽn `RESOURCE_SEMAPHORE` do các truy vấn tìm kiếm/sắp xếp cột rộng xin khống hàng chục GB RAM, và dung lượng trống ổ đĩa dữ liệu thấp (nếu đầy đĩa sẽ làm DB trên Replica rơi vào `SUSPENDED` và chặn cắt Log trên Primary).
3. **Readable Secondary — Phân hệ Màn hình Hàng đợi, Báo cáo & Đệm Tích hợp (`REPLICA-REPORT-NODE` + VIP phụ)**:
   - Vừa nhận đồng bộ AlwaysOn AG để phục vụ màn hình gọi số LCD/QMS, vừa chứa các **Database đệm cục bộ ngoài cụm AG** (như kho đệm JSON/FHIR đồng bộ 5 phút/lần).
   - Rủi ro nhạy cảm nhất: các truy vấn LCD tần suất vài giây/lần quét bảng lớn đánh sập `PLE` xuống vài chục giây, và Job đồng bộ DB đệm cục bộ đốt đĩa I/O làm nghẹt luồng `Redo` của AlwaysOn (kéo lùi cả mốc `low_water_mark_for_ghosts` khi Primary cần thu hồi trang Ghost LOB!).
4. **Standalone Portal / Auxiliary Nodes (`STANDALONE-PORTAL-NODE`, `LIS-PRIMARY-NODE`, `IDENTITY-HOST`)**:
   - Chạy độc lập hoặc thuộc cụm AlwaysOn riêng của phân hệ Xét nghiệm (LIS) / Cổng thông tin.
   - Rủi ro nhạy cảm nhất: bị bỏ quên lịch `BACKUP LOG` định kỳ làm `.ldf` đầy `80% – 97%`, hoặc tích tụ hàng trăm GB log ứng dụng của hãng thứ ba trong các filegroup phụ (`Temp.NDF` / `Histo.NDF`).

## B. Các Quy ước Vận hành & Bẫy Thực tế Bắt buộc Ghi nhớ (Environment-Specific Operational Rules)
1. **Chính sách `Zero-Index` trên Bảng Nghiệp vụ Lõi**:
   - Mặc định **không tạo thêm Index mới** trên các bảng giao dịch nghiệp vụ cốt lõi của phần mềm chính (trừ các bảng/filegroup đệm do chính đội DBA thiết kế riêng và được Owner duyệt rõ ràng). Mọi đề xuất tối ưu Store nghiệp vụ phải ưu tiên giải pháp biến đổi T-SQL Zero-Index trước.
2. **Cảnh giác Bẫy "Database Ngoài Cụm AlwaysOn AG" (`Non-AG Schema Drift`)**:
   - Không phải mọi Database nằm trên máy chủ Primary đều thuộc AlwaysOn AG! Các DB cấu hình/tiêu thụ API/giám sát/master/msdb thường là **Standalone (`replica_id IS NULL`)**. Trước khi sửa Store hoặc kiểm toán sau triển khai, luôn kiểm tra `replica_id` trong `sys.databases` để biết thay đổi có tự chảy sang các Replica hay phải cập nhật riêng trên từng node.
3. **Bất đối xứng Index giữa các Bảng Anh em cùng Phân hệ**:
   - Nhiều bảng chi tiết được sinh sau trong các phân hệ phần mềm **chỉ có duy nhất Clustered Primary Key `(ID)`**, hoàn toàn không có Index phụ trên cột khóa ngoại logic (`IdentityId`, `PatientId`, `EncounterId`) dù các bảng cũ cùng nhóm lại có. Luôn kiểm tra `sys.indexes` thực tế cho từng bảng trước khi viết truy vấn hoặc nghiệm thu bản sửa của đội phần mềm.
4. **Tôn trọng Ranh giới Dữ liệu của Hãng Phần mềm Nghiệp vụ**:
   - Các bảng nhật ký nghiệp vụ nằm bên trong DB ứng dụng (ví dụ `tbl_Logsystem` của phần mềm xét nghiệm) thuộc phạm vi quản lý dữ liệu của bên nghiệp vụ/hãng phần mềm; DBA **không tự ý can thiệp xóa dữ liệu bảng nghiệp vụ** nếu Owner chỉ yêu cầu thu gọn file hệ thống `.ldf`.
5. **Khung Giờ Các Tác vụ Hệ thống Chạy Ngầm Cần Tránh Xung đột**:
   - Cuối buổi tối và nửa đêm (`~21:00 – 02:00` sáng, đặc biệt rạng sáng Chủ nhật) thường là khung giờ chạy các Job Backup Full/Log lớn, kiểm toán `00:00` và bảo trì `Reindex`. Mọi kế hoạch dọn dẹp dữ liệu lớn hoặc `DBCC SHRINKFILE` phải thiết lập mốc cắt dừng an toàn (`Cutoff Time`) trước giờ các Job đêm khởi chạy và chừa sẵn vùng đệm trống bên trong `.mdf`.
6. **Chống Nhiễm Chéo Phạm vi Báo cáo (`Scope Isolation`)**:
   - Báo cáo sức khỏe định kỳ hằng tuần của cụm máy chủ lõi chỉ bao gồm đúng danh sách máy chủ chuẩn của cụm đó; tuyệt đối không gộp các máy chủ ngoại vi (như máy chủ Identity/Log riêng lẻ hoặc máy chủ LIS riêng) từng kết nối điều tra sự cố lẻ vào chung bảng tổng hợp của cụm chính.
