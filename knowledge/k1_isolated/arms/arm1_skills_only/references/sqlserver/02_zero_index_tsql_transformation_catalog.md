# Reference 02 — Danh mục Mẫu Biến đổi T-SQL Zero-Index & Khuôn mẫu Code Chuẩn (Zero-Index Transformation Catalog)

Tài liệu này cung cấp các khuôn mẫu mã nguồn T-SQL tổng quát hóa (đã làm sạch hoàn toàn tên bảng/dữ liệu riêng) cho **7 mẫu tối ưu không cần tạo Index mới (`Z1` – `Z7`)**.

---

## Mẫu Z1 — Khử `CONVERT_IMPLICIT` Nội bộ Bảo toàn Chữ ký Store (Lossless Typed Local Variables)
**Tình huống**: Ứng dụng truyền `@SearchKey NVARCHAR(50)` hoặc `@EncounterIdBig BIGINT`, trong khi cột bảng có Index là `Code VARCHAR(20)` hoặc `EncounterId INT`.

```sql
-- 1. Với khóa số nguyên (chống cả CONVERT_IMPLICIT lẫn lỗi tràn số Arithmetic Overflow):
DECLARE @EncounterIdInt INT = TRY_CAST(@EncounterIdBig AS INT);
-- Trong WHERE: kiểm tra @EncounterIdBig = CAST(@EncounterIdInt AS BIGINT) AND t.EncounterId = @EncounterIdInt

-- 2. Với khóa chuỗi ASCII/VARCHAR dưới Collation CI_AS (đối chiếu khứ hồi nhị phân BIN2 chống biến dạng ký tự Unicode):
DECLARE @SafeAsciiKey VARCHAR(20) =
    CASE
        WHEN LEN(@SearchKey) <= 20
             AND CAST(CAST(@SearchKey AS VARCHAR(20)) AS NVARCHAR(50)) COLLATE Latin1_General_100_BIN2
                 = @SearchKey COLLATE Latin1_General_100_BIN2
        THEN CAST(@SearchKey AS VARCHAR(20))
        ELSE NULL
    END;
-- Nếu @SafeAsciiKey IS NOT NULL -> Index Seek sạch 3 trang trên cột VARCHAR(20)!
-- Nếu @SafeAsciiKey IS NULL (chuỗi có dấu tiếng Việt hoặc dài > 20 ký tự) -> chắc chắn không thể khớp cột VARCHAR(20), khỏi cần chạm bảng!
```

---

## Mẫu Z2 — Tìm kiếm Nhị phân Cận dưới trên Clustered PK Đơn điệu (Monotonic Clustered PK Binary Search)
**Tình huống**: Bảng `dbo.EventHistory` (`50 triệu` dòng) chỉ có duy nhất `PRIMARY KEY CLUSTERED (Id INT IDENTITY)`, không có Index trên cột `CreatedAt DATETIME`. Truy vấn cần lấy dữ liệu 3 ngày gần nhất (`CreatedAt >= @CutoffTime`).

```sql
DECLARE @CutoffTime DATETIME = DATEADD(DAY, -3, GETDATE());
-- Lùi thêm vùng đệm an toàn 6 giờ nếu ứng dụng có thể mở giao dịch trước rồi commit trễ vài phút
DECLARE @SafeTimeBound DATETIME = DATEADD(HOUR, -6, @CutoffTime);

DECLARE @Lo INT = ISNULL((SELECT MIN(Id) FROM dbo.EventHistory WITH (NOLOCK)), 0);
DECLARE @Hi INT = ISNULL((SELECT MAX(Id) FROM dbo.EventHistory WITH (NOLOCK)), 0);
DECLARE @Mid INT, @MidTime DATETIME;

-- Chỉ mất ~12-15 bước chia đôi (~40 trang đọc, < 1 ms) trên bảng 50 triệu dòng!
WHILE (@Hi - @Lo) > 1000
BEGIN
    SET @Mid = @Lo + (@Hi - @Lo) / 2;
    SET @MidTime = NULL;

    SELECT TOP (1) @MidTime = h.CreatedAt
    FROM dbo.EventHistory AS h WITH (NOLOCK)
    WHERE h.Id >= @Mid
    ORDER BY h.Id ASC;

    IF @MidTime IS NULL OR @MidTime >= @SafeTimeBound
        SET @Hi = @Mid;
    ELSE
        SET @Lo = @Mid;
END;

-- Truy vấn chính chỉ quét đúng lát cắt đuôi B-Tree [Id >= @Lo] thay vì quét toàn bảng 50 triệu dòng:
SELECT h.Id, h.EntityId, h.CreatedAt, h.Payload
FROM dbo.EventHistory AS h WITH (NOLOCK)
WHERE h.Id >= @Lo
  AND h.CreatedAt >= @CutoffTime;
```
> **Cấm chỉ định**: Tuyệt đối không dùng cho cột `UpdatedAt` (vì bản ghi `Id` cũ từ năm ngoái vẫn có thể được cập nhật `UpdatedAt` hôm nay).

---

## Mẫu Z3 — Lọc Tập Nhỏ Trước + `OUTER APPLY TOP (1)` Đọc Ngược Index & Mở Khóa Join Elimination
**Tình huống**: Tránh tuyệt đối viết `WITH cte AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY StayId ORDER BY DetailId DESC) rn FROM dbo.StayDetail)` trên toàn bảng triệu dòng!

```sql
-- Chống mẫu (ANTI-PATTERN): Quét + Sort toàn bảng StayDetail triệu dòng -> xin hàng chục GB RAM Grant!
-- Chuẩn tối ưu Zero-Index: Lọc đúng ~50 hồ sơ đang nằm tại @WardId trước, rồi nhảy B-Tree ngược 3 trang/hồ sơ:
SELECT
    s.EncounterId,
    s.StayId,
    d.RoomId,
    d.BedId,
    rm.RoomName
FROM dbo.InpatientStay AS s WITH (NOLOCK)
OUTER APPLY (
    SELECT TOP (1)
        sd.DetailId,
        sd.RoomId,
        sd.BedId
    FROM dbo.InpatientStayDetail AS sd WITH (NOLOCK)
    WHERE sd.StayId = s.StayId
    ORDER BY sd.DetailId DESC -- Đọc ngược trên Index sẵn có (StayId, DetailId), 0 Sort, 0 Memory Grant!
) AS d
LEFT JOIN dbo.RefRoom AS rm WITH (NOLOCK)
    ON rm.RoomId = d.RoomId   -- Nếu bọc trong Inline TVF và câu ngoài không lấy RoomName -> Join Elimination bỏ qua RefRoom!
WHERE s.WardId = @WardId
  AND s.DischargeTime IS NULL;
```

---

## Mẫu Z4 — Bảng tạm `#Stage` có Clustered PK Chuẩn Độ dài Thay Biến bảng `@Table` / CTE Lặp
- Khi tập trung gian có `> 100` dòng hoặc được nối từ 2 lần trở lên: tạo `CREATE TABLE #Stage (EntityId INT NOT NULL PRIMARY KEY CLUSTERED, UniqueKey NVARCHAR(500) NOT NULL)` (khai báo `PRIMARY KEY` inline ngay trong `CREATE TABLE` để giữ Temp Table Caching và kiểm tra `sys.columns` để không bao giờ khai báo hụt `NVARCHAR(255)` khi bảng đích là `NVARCHAR(500)`).

---

## Mẫu Z5 — Đoản mạch Ưu tiên Index (`Index-First Short-Circuit`) Cho Tìm Kiếm Đa Định Danh
- Tách riêng **Stage 1** gồm toàn bộ các phép tìm kiếm điểm có Index (`Code`, `NationalId`, `EmployeeCode` — tốn `< 10` trang đọc).
- Chỉ khi `NOT EXISTS (SELECT 1 FROM #MatchedIds)` mới cho phép chạy **Stage 2** quét trên các cột phụ chưa có Index (`Phone`, `LegacyCode`).

---

## Mẫu Z6 — Gom Truy vấn Linked Server Thành 1 Lượt `sp_executesql` Từ Xa
- Thay vì `SELECT ... FROM LocalTbl l INNER JOIN [RemoteNode].[RemoteDB].dbo.BigTbl r ON ...` kéo hàng trăm nghìn dòng qua mạng, đẩy điều kiện lọc sang chạy nội bộ trên `RemoteNode` qua `INSERT INTO #RemoteSub EXEC [RemoteNode].[RemoteDB].sys.sp_executesql N'...', N'@From DATETIME', @From = @From;`.

---

## Mẫu Z7 — Trì hoãn Đọc Cột Rộng / LOB (`Late LOB Materialization`) Khi Phân Trang
```sql
-- Pha 1: Sắp xếp và phân trang CHỈ trên khóa chính gọn nhẹ (Index phủ hẹp, < 1 MB Memory Grant)
WITH PageKeys AS (
    SELECT t.RecordId, ROW_NUMBER() OVER (ORDER BY t.CreatedAt DESC, t.RecordId DESC) AS rn
    FROM dbo.ClinicalNotes AS t WITH (NOLOCK)
    WHERE t.PatientId = @PatientId AND t.IsDeleted = 0
    ORDER BY t.CreatedAt DESC, t.RecordId DESC
    OFFSET @Skip ROWS FETCH NEXT @Take ROWS ONLY
)
-- Pha 2: Chỉ đọc các cột NVARCHAR(MAX) / HTML nặng cho đúng 20 dòng của trang hiện tại!
SELECT n.RecordId, n.CreatedAt, n.RichHtmlContent, n.AttachmentJson
FROM PageKeys AS pk
INNER JOIN dbo.ClinicalNotes AS n WITH (NOLOCK)
    ON n.RecordId = pk.RecordId
ORDER BY pk.rn ASC;
```
