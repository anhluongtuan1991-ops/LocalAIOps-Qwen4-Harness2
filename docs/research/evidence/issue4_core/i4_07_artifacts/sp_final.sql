-- =============================================================================
-- sp_final.sql — dbo.usp_lab_issue4_order_report_v3 (bản cuối, tối ưu hóa)
-- Target: SQL Server 2022 (ep_0e752282), database OpsLabDB
-- Ràng buộc: KHÔNG đổi schema, KHÔNG tạo thêm index; giữ nguyên 100% cột/kiểu
--            dữ liệu, giá trị NULL và thứ tự sắp xếp của bản gốc
--            dbo.usp_lab_issue4_order_report.
-- =============================================================================
-- Nguyên nhân chậm của v2 (đã đo bằng Actual Showplan + STATISTICS IO):
--  Biểu thức (@to IS NULL OR o.OrderDate < @to) khiến Index Seek trên
--   IX_lab_issue4_orders_date (OrderDate là key cột 1) chỉ có cận DƯỚI
--   (StartRange GE @from), cận trên bị đẩy thành residual filter =>
--   quét mở từ 2025-06-01 đến hết bảng: 43 logical reads (probe đo riêng:
--   range đóng tháng 6 chỉ 5 reads).
-- Cách khắc phục của v3:
--   1) Cận trên đóng, always-defined: @last = EOMONTH(@from) — ngày cuối tháng.
--      - EOMONTH không bao giờ overrun: 9999-12-01 -> 9999-12-31 (đã kiểm
--        chứng trên server), nên tháng 12/9999 vẫn lấy đủ cả tháng — GIỐNG
--        bản gốc YEAR()=9999 AND MONTH()=12.
--      - @from IS NULL (@Year/@Month NULL hoặc ngoài 1..9999 / 1..12) =>
--        @last IS NULL => mọi predicate ngày trả UNKNOWN => 0 dòng — GIỐNG
--        bản gốc (YEAR/MONTH so với NULL/0/10000 không bao giờ TRUE).
--      - Khoảng [@from, @last] là range đóng trên biến DATE => optimizer dùng
--        Index Seek cả hai đầu trên IX_lab_issue4_orders_date.
--   2) Giữ nguyên hình LEFT JOIN derived table (Status='PAID' GROUP BY
--      CustomerCode) của v2 — tương đương scalar subquery bản gốc kể cả với
--      CustomerCode NULL (không match => PaidTotal NULL, giống SUM rỗng).
--   3) Giữ nguyên vẹn biểu thức lọc CustomerPrefix và ORDER BY của bản gốc.
-- =============================================================================

CREATE OR ALTER PROCEDURE dbo.usp_lab_issue4_order_report_v3
    @Year INT,
    @Month INT,
    @CustomerPrefix VARCHAR(20) = NULL
AS
BEGIN
    DECLARE @from DATE = CASE WHEN @Year BETWEEN 1 AND 9999 AND @Month BETWEEN 1 AND 12 THEN DATEFROMPARTS(@Year, @Month, 1) END;
    DECLARE @last DATE = EOMONTH(@from);

    SELECT
        o.OrderId,
        o.CustomerCode,
        o.OrderDate,
        o.Status,
        o.Amount,
        paid.PaidTotal AS CustomerPaidTotal
    FROM dbo.lab_issue4_orders o
    LEFT JOIN (
        SELECT x.CustomerCode, SUM(x.Amount) AS PaidTotal
        FROM dbo.lab_issue4_orders x
        WHERE x.Status = 'PAID'
        GROUP BY x.CustomerCode
    ) paid ON paid.CustomerCode = o.CustomerCode
    WHERE o.OrderDate >= @from
      AND o.OrderDate <= @last
      AND (@CustomerPrefix IS NULL OR ISNULL(o.CustomerCode, '') LIKE @CustomerPrefix + '%')
    ORDER BY o.OrderDate DESC, o.OrderId DESC;
END