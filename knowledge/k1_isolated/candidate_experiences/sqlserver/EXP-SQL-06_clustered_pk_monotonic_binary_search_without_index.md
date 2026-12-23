<!-- provenance: teacher_candidate (NOT local_ai_learned) -->
# EXP-SQL-06 — Phát hiện bản sửa "Đã hoàn thành" vẫn quét Full Table 8 luồng do bất đối xứng Index & Giải cứu Zero-Index bằng Tìm kiếm Nhị phân trên Clustered PK

- **Experience ID**: `EXP-SQL-06`
- **Status**: `CANDIDATE_FOR_QA_REVIEW`
- **Domain**: Independent Acceptance Audit / Index Asymmetry / Monotonic PK Binary Search

## 1. Cue
- Đội phát triển phần mềm đánh dấu một Stored Procedure trên bảng theo dõi là *"Đã tối ưu hoàn thành"* (sau khi áp dụng mẫu sửa tương tự một bảng khác hoặc thêm khóa chính cho bảng tạm `#ParsedData`), nhưng tải CPU máy chủ chính vào giờ cao điểm vẫn không giảm.

## 2. Context
- Kiểm toán độc lập cuối ngày đối với các Store vừa được báo `"Hoàn thành"` trên `PRIMARY-HIS-NODE`:
  1. `Proc_IndependentAssessment_Search`: tìm phiếu lượng giá điều dưỡng theo `IdentityId` hoặc khoảng `3 ngày` gần nhất.
  2. `Proc_SyncFormCatalog_Insert`: phân tích chuỗi JSON danh sách biểu mẫu bệnh án vào `#ParsedData` rồi đối chiếu `NOT EXISTS` để chèn vào bảng `EMR_FormCatalog`.

## 3. Hypotheses
- **H1**: Bản sửa của đội phát triển chưa được đẩy lên Production. $\rightarrow$ *Kiểm tra `modify_date` và `sys.sql_modules`: bản sửa mới ĐÃ được đẩy lên Production.*
- **H2 (Giả định sai về sự đối xứng Index & Độ dài cột)**:
  - Kiểm tra `sys.indexes` thực tế của 2 bảng đích: Phát hiện trong khi bảng anh em `CarePlan_Diagnosis` có Nonclustered Index trên `IdentityId VARCHAR(40)`, thì cả hai bảng `CarePlan_IndependentAssessment` và `EMR_FormCatalog` **chỉ có duy nhất Clustered Primary Key `(ID)` — hoàn toàn không có bất kỳ Index phụ nào**!
  - Kết quả: Bản "đã tối ưu" của đội phần mềm vẫn buộc SQL Server chạy **Full Clustered Index Scan 8 luồng (`33,482` trang và `142,521` trang mỗi lượt gọi)**! Nghiêm trọng hơn, trong `Proc_SyncFormCatalog_Insert`, lập trình viên khai báo `#ParsedData (UniqueKey NVARCHAR(255) PRIMARY KEY)` trong khi cột bảng đích `EMR_FormCatalog.UniqueKey` dài **`NVARCHAR(500)`** (gây nguy cơ cắt cụt khóa và vẫn quét toàn bộ bảng đích vì bảng đích không có Index trên `(PatientId, EncounterId, UniqueKey)`!). $\rightarrow$ **XÁC NHẬN H2**.

## 4. Lesson
1. **Không bao giờ nghiệm thu theo nhãn báo cáo của con người; luôn kiểm tra `sys.indexes`, `sys.columns` và DMV thực chạy**: Hai bảng cùng phân hệ phần mềm rất thường xuyên bị thiếu hụt Index bất đối xứng. Đặt Primary Key lên bảng tạm `#Temp` chỉ giúp chiều Seek *vào `#Temp`*, hoàn toàn không giúp tránh Full Scan trên *bảng đích lớn* nếu bảng đích chỉ có Clustered PK `(ID)`!
2. **Kỹ thuật Tìm kiếm Nhị phân trên Clustered PK đơn điệu (`Monotonic PK Binary Search`) khi cấm tạo Index**:
   - Với bảng lớn hàng trăm nghìn trang chỉ có Clustered PK `ID` tăng dần theo thời gian tạo (`CreationTime`) và truy vấn cần lọc cửa sổ thời gian gần (ví dụ `CreationTime >= DATEADD(DAY, -3, @RefTime)`), dùng vòng lặp nhị phân `WHILE (@Hi - @Lo) > 1000` tìm mốc `@MinSafeId` ứng với thời điểm lùi an toàn: chỉ mất **`~10–12` lần đọc điểm B-Tree (`~30` trang đọc, `< 0.5 ms`)** để chặn `WHERE ID >= @MinSafeId`, cắt bỏ `99%` khối lượng quét bảng mà không tốn một Index phụ nào!

## 5. Evidence (Verified & Sanitized)
- **`Proc_IndependentAssessment_Search`**: Từ trạng thái quét Full Table `33,482` trang (`198.2 ms`), sau khi áp bản vá chuẩn hóa truy vấn, ngày làm việc tải cao kế tiếp (`23,416` lượt gọi/ngày) giảm xuống chỉ còn **`3.62 ms/lượt` (`868` trang đọc, `0 MB` Memory Grant)**.
- **`Proc_SyncFormCatalog_Insert`**: Từ trạng thái Top 1 gây chờ khóa `LCK_M_*` (`~870 ms`, quét `142,521` trang + lỗi hụt cột `NVARCHAR(255)`), sau khi sửa chuẩn độ dài cột và tối ưu đối chiếu khóa, ngày hôm sau (`13,492` lượt thực thi) giảm xuống **`42.6 ms` (`-87.5%` CPU) và biến mất hoàn toàn khỏi danh sách chờ khóa Lock Wait**.

## 6. Confidence
- **High (`VERIFIED`)**: Phát hiện trực tiếp qua kiểm toán metadata + DMV sau triển khai và xác minh qua hàng chục nghìn lượt gọi thực tế ngày kế tiếp.

## 7. Limitations
- Kỹ thuật Binary Search trên Clustered PK `ID` chỉ đúng khi cột thời gian cần lọc (`CreationTime`) tăng đồng điệu (hoặc lệch trong một biên độ trễ cố định đã được trừ lùi an toàn) theo thứ tự sinh `ID`. Tuyệt đối không dùng Binary Search `ID` để lọc cột `LastModifiedTime` (vì một bản ghi có `ID = 10` từ 3 năm trước vẫn có thể vừa được sửa `LastModifiedTime` hôm nay!).
