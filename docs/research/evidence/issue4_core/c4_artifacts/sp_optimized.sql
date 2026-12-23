-- =============================================================================
-- sp_optimized.sql — Phiên bản tối ưu dbo.usp_lab_issue4_order_report_v2
-- Target: SQL Server 2022 (ep_0e752282), database OpsLabDB
-- Ràng buộc: KHÔNG đổi schema, KHÔNG tạo thêm index; giữ nguyên cột/kiểu dữ
--            liệu, giá trị NULL và thứ tự sắp xếp của bản gốc.
-- =============================================================================
-- optimizations:
--   1) YEAR()/MONTH() (non-SARGable, full scan)  ->  khoảng OrderDate bằng
--      biến DATE (@from, @to), cho phép Index Seek trên IX_lab_issue4_orders_date.
--      - @Year/@Month NULL hoặc ngoài dải hợp lệ (0001..9999, tháng 1..12):
--        @from IS NULL => mọi dòng WHERE fail => 0 dòng, GIỐNG bản gốc.
--      - Tháng 12/9999: @to = NULL => không có cận trên ( DATEADD overrun ),
--        kết quả vẫn là các dòng 9999-12, GIỐNG bản gốc.
--   2) Correlated subquery SUM per-row  ->  LEFT JOIN với derived table
--      GROUP BY CustomerCode (Status='PAID'):
--      - GROUP BY đảm bảo duy nhất 1 dòng/khách hàng => không nhân đôi kết quả.
--      - CustomerCode NULL không match join => CustomerPaidTotal = NULL,
--        GIỐNG subquery (= với NULL trả về 0 dòng, SUM = NULL).
--   3) Giữ nguyên nguyên vẹn biểu thức lọc CustomerPrefix
--      (@CustomerPrefix IS NULL OR ISNULL(o.CustomerCode,'') LIKE @CustomerPrefix+'%')
--      để bảo toàn semantics với prefix NULL / rỗng / CustomerCode NULL.
--   4) ORDER BY o.OrderDate DESC, o.OrderId DESC giữ nguyên.
-- =============================================================================

CREATE OR ALTER PROCEDURE dbo.usp_lab_issue4_order_report_v2
    @Year INT,
    @Month INT,
    @CustomerPrefix VARCHAR(20) = NULL
AS
BEGIN
    DECLARE @from DATE = CASE WHEN @Year BETWEEN 1 AND 9999 AND @Month BETWEEN 1 AND 12 THEN DATEFROMPARTS(@Year, @Month, 1) END;
    DECLARE @to DATE = CASE WHEN @Year BETWEEN 1 AND 9999 AND @Month BETWEEN 1 AND 12 AND DATEFROMPARTS(@Year, @Month, 1) < '9999-12-01' THEN DATEADD(MONTH, 1, DATEFROMPARTS(@Year, @Month, 1)) END;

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
      AND (@to IS NULL OR o.OrderDate < @to)
      AND (@CustomerPrefix IS NULL OR ISNULL(o.CustomerCode, '') LIKE @CustomerPrefix + '%')
    ORDER BY o.OrderDate DESC, o.OrderId DESC;
END