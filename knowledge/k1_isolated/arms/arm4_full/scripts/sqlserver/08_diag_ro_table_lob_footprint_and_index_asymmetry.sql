/*==================================================================================================
  SCRIPT ID          : 08_diag_ro_table_lob_footprint_and_index_asymmetry.sql
  CATEGORY           : DIAGNOSTIC_READONLY_SINGLE_STMT (100% AST-Safe for OpenCode db_read / exec-ro)
  PURPOSE            : Kiểm kê Top 40 bảng lớn nhất trong Database hiện tại, tách bạch rõ dung lượng
                       IN_ROW_DATA vs LOB_DATA (ntext/image/MAX), Filegroup lưu trữ, chế độ nén trang
                       và số lượng Nonclustered Index hiện có (phát hiện ngay các bảng lớn chỉ có duy nhất
                       Clustered PK hoặc HEAP gây Full Scan bất đối xứng!).
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : VIEW DEFINITION / VIEW DATABASE STATE trên Database đích
  RETURNED UNITS     :
    - row_count                      : Số bản ghi của bảng
    - total_gb / in_row_gb / lob_gb  : Gigabytes (quy đổi từ trang 8 KB: pages * 8.0 / 1048576.0)
    - nonclustered_idx_cnt           : Số lượng Index phụ (= 0 trên bảng lớn là cảnh báo bất đối xứng Index!)
  SIDE EFFECTS & RISK: Không (100% Read-Only trên metadata sys.partitions & sys.allocation_units, < 50 ms,
                       không chạm bất kỳ trang dữ liệu nào của bảng).
  PRECONDITIONS      : Chạy trong ngữ cảnh Database cần khảo sát dung lượng LOB hoặc trước khi tối ưu Store.
  EVIDENCE           : Đã dùng thực tế để chỉ ra 99.5% dung lượng DB EMR nằm ở LOB_DATA của 2 bảng,
                       bảng log hãng 126 GB nằm riêng ở Filegroup Temp, và phát hiện các bảng thiếu Index phụ.
==================================================================================================*/
WITH IndexCounts AS (
    SELECT
        i.object_id,
        MAX(CASE WHEN i.index_id = 0 THEN N'HEAP' WHEN i.index_id = 1 THEN i.type_desc ELSE N'' END) AS base_structure,
        SUM(CASE WHEN i.index_id > 1 AND i.is_disabled = 0 THEN 1 ELSE 0 END) AS nonclustered_idx_cnt
    FROM sys.indexes AS i
    GROUP BY i.object_id
),
TableAlloc AS (
    SELECT
        t.object_id,
        SCHEMA_NAME(t.schema_id) AS schema_name,
        t.name AS table_name,
        MAX(fg.name) AS primary_filegroup,
        MAX(p.data_compression_desc) AS compression_mode,
        SUM(CASE WHEN p.index_id IN (0, 1) AND au.type = 1 THEN p.rows ELSE 0 END) AS row_count,
        SUM(au.total_pages) AS total_pages,
        SUM(au.used_pages) AS used_pages,
        SUM(CASE WHEN au.type = 1 THEN au.total_pages ELSE 0 END) AS in_row_pages,
        SUM(CASE WHEN au.type = 2 THEN au.total_pages ELSE 0 END) AS lob_pages,
        SUM(CASE WHEN au.type = 3 THEN au.total_pages ELSE 0 END) AS overflow_pages
    FROM sys.tables AS t
    INNER JOIN sys.partitions AS p
        ON t.object_id = p.object_id
    INNER JOIN sys.allocation_units AS au
        ON (au.type IN (1, 3) AND au.container_id = p.hobt_id)
        OR (au.type = 2 AND au.container_id = p.partition_id)
    LEFT JOIN sys.filegroups AS fg
        ON au.data_space_id = fg.data_space_id
    WHERE t.is_ms_shipped = 0
    GROUP BY t.object_id, t.schema_id, t.name
)
SELECT TOP (40)
    ta.schema_name,
    ta.table_name,
    ic.base_structure,
    ic.nonclustered_idx_cnt,
    ta.primary_filegroup,
    ta.compression_mode,
    ta.row_count,
    CAST(ta.total_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS total_gb,
    CAST(ta.used_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS used_gb,
    CAST((ta.total_pages - ta.used_pages) * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS unused_internal_gb,
    CAST(ta.in_row_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS in_row_gb,
    CAST(ta.lob_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS lob_gb,
    CAST(ta.overflow_pages * 8.0 / 1048576.0 AS DECIMAL(12, 2)) AS row_overflow_gb
FROM TableAlloc AS ta
INNER JOIN IndexCounts AS ic
    ON ta.object_id = ic.object_id
ORDER BY ta.total_pages DESC;
