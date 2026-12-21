---
name: sqlserver-zero-index-query-tuning
description: "Tối ưu hiệu năng Stored Procedure, Function và View bằng biến đổi cấu trúc T-SQL thuần túy không cần tạo Index mới (Zero-Index Tuning), kèm quy trình kiểm định tương đương kết quả 4 bước — dùng khi hệ thống hạn chế hoặc cấm thay đổi Index trên bảng nghiệp vụ cốt lõi."
---

# sqlserver-zero-index-query-tuning — Tối ưu Truy vấn T-SQL Không Tạo Index & Kiểm định Tương đương

## 1. Nhận diện vấn đề
Trong nhiều hệ thống OLTP trọng yếu (HIS/EMR, Core Banking, ERP của hãng thứ ba hoặc cụm AlwaysOn tải ghi cao), DBA không được phép tùy tiện tạo thêm Nonclustered Index lên bảng lõi vì: (a) tăng chi phí ghi `INSERT/UPDATE/DELETE` và dung lượng ổ đĩa/Redo Log trên mọi Replica; (b) nguy cơ khóa lược đồ hoặc làm đổi Execution Plan của hàng trăm Store khác; (c) quy định đóng băng schema của đơn vị vận hành.

Thực tế chứng minh >85% các Store gây nghẽn nặng nhất vẫn có thể giảm `90% – 99.9%` thời gian chạy và lượng đọc RAM **chỉ bằng cách viết lại T-SQL để khai thác tối đa các Clustered PK và Index hiện hữu**.

## 2. Khảo sát bắt buộc trước khi viết lại T-SQL
Trước khi sửa một dòng code nào, bắt buộc thu thập đủ 4 thông tin metadata của đối tượng:
1. **Toàn văn định nghĩa gốc** từ `sys.sql_modules` (kèm cài đặt `uses_ansi_nulls`, `uses_quoted_identifier`).
2. **Danh mục đầy đủ các Index sẵn có** trên mọi bảng tham gia (`sys.indexes` + `sys.index_columns`: cột khóa, thứ tự, `DESC/ASC`, cột `INCLUDE`, `filter_definition`).
3. **Kiểu dữ liệu và độ dài chính xác** của từng cột tham gia điều kiện `WHERE`/`JOIN` (`sys.columns`).
4. **Hợp đồng đầu ra (Output Contract)**: chữ ký toàn bộ tham số (`@Param`, kiểu, giá trị mặc định, `OUTPUT`), số lượng tập kết quả trả về, tên chính xác, thứ tự và kiểu dữ liệu của từng cột, cũng như các bảng tạm `#Temp` mà Store cha khởi tạo cho Store con đọc.

## 3. Bảy mẫu biến đổi T-SQL Zero-Index thực chiến (Hypothesis -> Structural Fix)

### Mẫu Z1 — Khử `CONVERT_IMPLICIT` bằng biến nội bộ đồng kiểu (Signature-Preserving Local Cast)
- *Khi nào dùng*: Tham số Store khai báo kiểu rộng/khác họ (`@Id NVARCHAR(50)` hoặc `@DocId BIGINT`) đem so với cột bảng có Index kiểu hẹp hơn (`VARCHAR(20)` hoặc `INT`). Không được sửa chữ ký tham số ngoài để tránh làm lỗi ứng dụng C#/Java gọi theo tên/kiểu.
- *Giải pháp*: Khai báo biến nội bộ khớp 100% kiểu và độ dài cột đích:
  - Với số nguyên: `DECLARE @DocIdInt INT = TRY_CAST(@DocId AS INT);` kèm điều kiện bảo vệ tràn số `WHERE @DocId = CAST(@DocIdInt AS BIGINT) AND t.DocId = @DocIdInt`.
  - Với `NVARCHAR -> VARCHAR`: kiểm tra chuyển đổi không mất ký tự Unicode bằng đối chiếu nhị phân `CASE WHEN CAST(CAST(@Key AS VARCHAR(30)) AS NVARCHAR(50)) COLLATE Latin1_General_100_BIN2 = @Key COLLATE Latin1_General_100_BIN2 THEN CAST(@Key AS VARCHAR(30)) ELSE NULL END` (tránh trường hợp chuỗi có dấu tiếng Việt bị ép thành dấu `'?'` khớp nhầm dòng khác!).

### Mẫu Z2 — Tìm kiếm nhị phân cận dưới trên Clustered PK đơn điệu (Monotonic PK Binary Search)
- *Khi nào dùng*: Bảng lịch sử/giao dịch hàng chục triệu dòng **chỉ có duy nhất Clustered Primary Key `ID INT/BIGINT IDENTITY`** (không có Index trên cột ngày `CreatedAt`), trong khi truy vấn chỉ cần lấy dữ liệu vài ngày/tuần gần nhất (`WHERE CreatedAt >= @CutoffDate`).
- *Giải pháp*: Kiểm tra xác nhận `ID` đồng biến với `CreatedAt` (hoặc lùi biên an toàn thêm vùng đệm để bao phủ các ca chèn trễ). Dùng vòng lặp `WHILE (@Hi - @Lo) > 1000` thực hiện `SELECT TOP (1)` kiểm tra mốc giữa `@Mid = @Lo + (@Hi - @Lo)/2`: chỉ tốn **`~10–15` bước nhảy B-Tree (`~30–45` trang đọc, `< 1 ms`)** để tìm ra `@SafeMinId`, sau đó thêm `WHERE t.ID >= @SafeMinId AND t.CreatedAt >= @CutoffDate` $\rightarrow$ cắt `98% – 99.9%` phạm vi quét bảng mà không cần thêm Index!
- *Điều kiện an toàn*: Luôn kiểm tra xem bảng có dòng cũ được cập nhật cột ngày (`UpdatedAt` khác `CreatedAt`) hay nhập hồi tố hay không; chỉ áp dụng cho cột thời điểm khởi tạo gắn liền với tiến trình sinh khóa `IDENTITY`.

### Mẫu Z3 — Đảo thứ tự "Lọc tập nhỏ trước, `APPLY TOP (1)` đọc ngược Index sau" & Mở khóa Join Elimination
- *Khi nào dùng*: Truy vấn hoặc Inline TVF dùng CTE đánh `ROW_NUMBER() OVER (PARTITION BY ParentId ORDER BY DetailId DESC)` trên toàn bộ bảng chi tiết hàng triệu dòng rồi mới `JOIN` với tập cha đã lọc (ví dụ 50 hồ sơ của 1 khoa), hoặc nối sẵn 10 bảng danh mục trước khi lọc.
- *Giải pháp*:
  1. Cô lập tập khóa cha nhỏ gọn trước (ví dụ lọc `WHERE DeptId = @DeptId AND DischargeTime IS NULL` ra vài chục/trăm dòng).
  2. Thay CTE `ROW_NUMBER()` toàn cục bằng `OUTER APPLY (SELECT TOP (1) ... FROM Child c WHERE c.ParentId = p.ParentId ORDER BY c.DetailId DESC)` dựa trên Index sẵn có `(ParentId, DetailId)` $\rightarrow$ đọc ngược đúng 3–6 trang/hồ sơ, **`0` phép `Sort`, `0 KB` Memory Grant**.
  3. Trong Inline TVF, chuyển các bảng tra cứu danh mục sang `LEFT JOIN` theo khóa duy nhất hoặc `OUTER APPLY (SELECT TOP (1) ...)` để khi câu lệnh ngoài không chọn cột danh mục đó, SQL Optimizer tự động **Join Elimination** bỏ qua hoàn toàn việc đọc các bảng phụ.

### Mẫu Z4 — Thay biến bảng `@Table` / CTE gọi lặp bằng bảng tạm `#Temp` có Clustered Primary Key
- *Khi nào dùng*: CTE phức tạp được tham chiếu 2–3 lần trong cùng truy vấn (SQL Server thực thi lặp lại bấy nhiêu lần!), hoặc biến bảng `@Table` chứa hàng nghìn dòng khiến Optimizer mù thống kê chọn sai `Nested Loops`.
- *Giải pháp*: Đổ tập khóa/dữ liệu trung gian đã lọc gọn vào bảng tạm `#Stage` có khai báo `PRIMARY KEY CLUSTERED` đúng cột nối (và đúng độ dài cột gốc, không khai báo hụt `NVARCHAR(255)` khi cột gốc là `NVARCHAR(500)`).

### Mẫu Z5 — Đoản mạch ưu tiên Index (`Index-First Short-Circuit`) & Tách nhánh `OR` thành `UNION` khóa
- *Khi nào dùng*: Thủ tục tra cứu đa năng (`WHERE Code = @k OR NationalId = @k OR Phone = @k`) khiến SQL Server phải quét toàn bảng ngay cả khi `@k` là `Code` đã có sẵn Index duy nhất!
- *Giải pháp*:
  - Nếu nghiệp vụ là tìm kiếm định danh ưu tiên hoặc tập hợp rời: chạy các nhánh **có Index Seek trước** (`Code`, `NationalId` — chỉ tốn `3–6` trang đọc, `< 1 ms`) đổ vào `#MatchedIds (Id INT PRIMARY KEY)`. Chỉ khi `#MatchedIds` rỗng (hoặc khi nghiệp vụ bắt buộc hợp nhất nhưng điều kiện kiểu/độ dài của `@k` thực sự có khả năng khớp cột không có Index), mới chạy nhánh quét fallback!
  - Nếu nhiều cột đều có Index riêng lẻ, tách `WHERE A = @x OR B = @y` thành `SELECT Id FROM T WHERE A = @x UNION SELECT Id FROM T WHERE B = @y` vào `#MatchedIds`, rồi mới `JOIN` ngược về bảng chính đúng 1 lần để lấy các cột hiển thị.

### Mẫu Z6 — Đẩy phép lọc qua Linked Server bằng 1 lệnh `sp_executesql` từ xa
- *Khi nào dùng*: Truy vấn nối trực tiếp bảng 4 thành phần `[LinkedSrv].[DB].[dbo].[BigTable]` với bảng cục bộ khiến SQL Server kéo hàng trăm nghìn dòng qua mạng về máy cục bộ mới lọc.
- *Giải pháp*: Đóng gói truy vấn lọc chạy hoàn toàn bên kia bằng `INSERT INTO #RemoteFiltered EXEC [LinkedSrv].[DB].sys.sp_executesql N'SELECT ... WHERE ...', N'@p INT', @p = @p;` để chỉ truyền vài chục dòng kết quả cuối qua mạng.

### Mẫu Z7 — Tách pha định vị Khóa hẹp trước khi lấy cột rộng / LOB (`Late Row/LOB Materialization`)
- *Khi nào dùng*: Truy vấn `SELECT Col1, BigJson_NVARCHAR_MAX ... ORDER BY CreatedAt DESC OFFSET 0 ROWS FETCH NEXT 20 ROWS ONLY` khiến phép `Sort` phải gánh cả cột `NVARCHAR(MAX)` (xin khống hàng chục GB Memory Grant và tràn TempDB).
- *Giải pháp*: Sắp xếp và phân trang **chỉ trên cột khóa `ID` gọn nhẹ** (tận dụng Index phủ hẹp), lấy đúng `20` `ID` trang hiện tại rồi mới `JOIN` ngược lại bảng chính để đọc các cột văn bản/LOB cho đúng 20 dòng đó.

## 4. Quy trình Kiểm định Tương đương 4 Bước Bắt buộc (Zero-Regression Gate)
Tuyệt đối không đề xuất áp bản tối ưu nếu chưa vượt qua đủ 4 bước kiểm định sau:
1. **Bước 1 — Sao lưu nguyên trạng (`Archive`)**: Lưu toàn văn định nghĩa hiện hành trên máy chủ đích (kèm ngày giờ và cài đặt `ANSI_NULLS`/`QUOTED_IDENTIFIER`) ra tệp khôi phục tức thời.
2. **Bước 2 — Kiểm tra biên dịch tách Batch (`SET PARSEONLY ON`)**: Kiểm tra cú pháp và tên đối tượng. *Giới hạn bắt buộc phải nhớ*: `SET PARSEONLY ON` **KHÔNG bắt được lỗi trùng tên cột trả về trong Inline TVF/View** và không bắt được lỗi tràn kiểu dữ liệu lúc chạy!
3. **Bước 3 — Đối soát hợp đồng cột bằng `sys.dm_exec_describe_first_result_set`**: So sánh 1-1 toàn bộ `column_ordinal`, `name`, `system_type_name`, `max_length`, `precision`, `scale`, `is_nullable` giữa bản cũ và bản mới (`0` cột lệch tên/kiểu).
4. **Bước 4 — Đối soát dữ liệu thật hai chiều (`Bidirectional Set Equivalence`) & Đo tài nguyên**:
   - Đổ kết quả bản gốc vào `#Old` và kết quả bản mới vào `#New` trên nhiều bộ tham số đại diện (ca rỗng, ca trung bình, ca lớn nhất, ca biên có `NULL`/ký tự đặc biệt).
   - Kiểm tra `(SELECT * FROM #Old EXCEPT SELECT * FROM #New) UNION ALL (SELECT * FROM #New EXCEPT SELECT * FROM #Old)` trả về **đúng `0` dòng** (và kiểm tra cả `COUNT(*)` hai bên để không bỏ sót dòng trùng lặp mà `EXCEPT` tự khử!).
   - Nếu phát hiện dòng khác biệt do bản cũ có lỗi nghiệp vụ (ví dụ lộ dòng `IsDeleted = 1`), phải báo cáo tường minh cho Owner xác nhận, tuyệt đối không tự ý âm thầm đổi kết quả.

## 5. Điều kiện an toàn, tác dụng phụ và giới hạn
- Khi sử dụng `WITH (NOLOCK)` trong các truy vấn đọc báo cáo/tra cứu để khớp hành vi không khóa của hệ thống hiện hữu, phải nhận thức rõ rủi ro `Dirty Read` / đọc thiếu hoặc nhân đôi dòng khi trang B-Tree đang tách (`Page Split`); tuyệt đối **không** thêm `NOLOCK` vào các câu truy vấn kiểm tra số dư tài chính, tồn kho xuất thuốc trừ kho hoặc cấp phát mã tuần tự có khóa giao dịch!
- Tạo quá nhiều bảng tạm `#Temp` trong một thủ tục được gọi `> 500 lần/giây` có thể gây tranh chấp metadata `TempDB` nếu cấu trúc `#Temp` bị sửa đổi sau khi tạo (làm mất Temp Table Caching). Để giữ Temp Table Caching của SQL Server, hãy tạo `#Temp` với `PRIMARY KEY` inline ngay trong lệnh `CREATE TABLE #Temp (...)` thay vì chạy `CREATE INDEX` rời phía sau.
