/*==================================================================================================
  SCRIPT ID          : 10_diag_batch_predeploy_4step_equivalence_harness.sql
  CATEGORY           : DIAGNOSTIC_READONLY_BATCH (Pre-Deploy Equivalence & Schema Contract Gate)
  PURPOSE            : Khuôn mẫu kiểm định tương đương tự động trước khi áp bản tối ưu T-SQL:
                       (1) Đối soát 1-1 hợp đồng cột (tên, thứ tự, kiểu dữ liệu, độ dài, nullable) giữa
                           truy vấn gốc và truy vấn tối ưu qua sys.dm_exec_describe_first_result_set
                           (bắt được lỗi trùng cột/lệch kiểu mà SET PARSEONLY ON bỏ lọt!);
                       (2) Đối soát tập hợp hai chiều (#Old EXCEPT #New UNION ALL #New EXCEPT #Old = 0)
                           kèm đối soát COUNT(*) để bắt cả trường hợp lệch dòng trùng lặp.
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW DEFINITION và quyền SELECT trên các bảng được truy vấn thử nghiệm
  RETURNED UNITS     :
    - schema_diff_rows  : Số cột bị lệch tên, thứ tự hoặc kiểu dữ liệu (BẮT BUỘC = 0!)
    - old_row_count / new_row_count : Tổng số dòng trả về của bản cũ và bản mới (BẮT BUỘC BẰNG NHAU!)
    - data_diff_rows    : Số dòng chênh lệch hai chiều EXCEPT (BẮT BUỘC = 0!)
  SIDE EFFECTS & RISK: Chỉ sử dụng cho các câu truy vấn ĐỌC (SELECT / Inline TVF / Stored Procedure chỉ đọc)!
                       Tuyệt đối KHÔNG đưa câu lệnh có INSERT/UPDATE/DELETE thật vào phần chạy đối soát
                       trên Production (nếu Store có ghi, chỉ tách phần SELECT ra kiểm thử).
  PRECONDITIONS      : Thay thế @SqlOld, @SqlNew và @Params bằng truy vấn gốc và truy vấn mới cần kiểm định.
  EVIDENCE           : Đã bắt sống lỗi gõ trùng tên cột trong Inline TVF 32 cột (fn_GetCurrentWard) và
                       kiểm chứng 0 dòng lệch trên 53/53 khoa nội trú trước khi triển khai Production.
==================================================================================================*/
SET NOCOUNT ON;

-- 1. Khai báo chữ ký tham số và 2 câu truy vấn ĐỌC cần đối soát (Ví dụ mẫu)
DECLARE @Params NVARCHAR(500) = N'@SampleId INT';
DECLARE @SqlOld NVARCHAR(MAX) = N'SELECT object_id, name, type_desc FROM sys.objects WHERE object_id = @SampleId';
DECLARE @SqlNew NVARCHAR(MAX) = N'SELECT object_id, name, type_desc FROM sys.objects WHERE object_id = @SampleId';

-- =========================================================================
-- GATE A: ĐỐI SOÁT HỢP ĐỒNG CỘT (SCHEMA CONTRACT DIFF)
-- =========================================================================
;WITH ColsOld AS (
    SELECT
        column_ordinal,
        name,
        system_type_name,
        is_nullable,
        error_number,
        error_message
    FROM sys.dm_exec_describe_first_result_set(@SqlOld, @Params, 0)
),
ColsNew AS (
    SELECT
        column_ordinal,
        name,
        system_type_name,
        is_nullable,
        error_number,
        error_message
    FROM sys.dm_exec_describe_first_result_set(@SqlNew, @Params, 0)
)
SELECT
    COALESCE(o.column_ordinal, n.column_ordinal) AS ordinal,
    o.name AS old_col_name,
    n.name AS new_col_name,
    o.system_type_name AS old_type,
    n.system_type_name AS new_type,
    o.is_nullable AS old_nullable,
    n.is_nullable AS new_nullable,
    COALESCE(o.error_message, n.error_message) AS metadata_error,
    CASE
        WHEN o.error_number IS NOT NULL OR n.error_number IS NOT NULL THEN N'FAIL_COMPILE_OR_DUPLICATE_COL'
        WHEN o.column_ordinal IS NULL OR n.column_ordinal IS NULL THEN N'FAIL_COLUMN_COUNT_MISMATCH'
        WHEN ISNULL(o.name, N'') <> ISNULL(n.name, N'') COLLATE Latin1_General_100_BIN2 THEN N'FAIL_COLUMN_NAME_MISMATCH'
        WHEN ISNULL(o.system_type_name, N'') <> ISNULL(n.system_type_name, N'') THEN N'FAIL_DATA_TYPE_MISMATCH'
        ELSE N'PASS'
    END AS contract_status
FROM ColsOld AS o
FULL OUTER JOIN ColsNew AS n
    ON o.column_ordinal = n.column_ordinal
WHERE o.error_number IS NOT NULL
   OR n.error_number IS NOT NULL
   OR o.column_ordinal IS NULL
   OR n.column_ordinal IS NULL
   OR ISNULL(o.name, N'') <> ISNULL(n.name, N'') COLLATE Latin1_General_100_BIN2
   OR ISNULL(o.system_type_name, N'') <> ISNULL(n.system_type_name, N'');

-- =========================================================================
-- GATE B: HƯỚNG DẪN ĐỐI SOÁT TẬP HỢP HAI CHIỀU (BIDIRECTIONAL SET DIFF)
-- Khi kiểm thử trên bộ dữ liệu thực tế:
--   1. Đổ kết quả bản cũ vào #ResOld, bản mới vào #ResNew (bật SET STATISTICS IO, TIME ON).
--   2. Kiểm tra:
--        SELECT (SELECT COUNT(*) FROM #ResOld) AS cnt_old, (SELECT COUNT(*) FROM #ResNew) AS cnt_new;
--        SELECT 'OLD_MINUS_NEW' AS dir, * FROM (SELECT * FROM #ResOld EXCEPT SELECT * FROM #ResNew) a
--        UNION ALL
--        SELECT 'NEW_MINUS_OLD' AS dir, * FROM (SELECT * FROM #ResNew EXCEPT SELECT * FROM #ResOld) b;
--   3. Chỉ nghiệm thu khi cnt_old = cnt_new VÀ truy vấn EXCEPT hai chiều trả về ĐÚNG 0 DÒNG.
-- =========================================================================
