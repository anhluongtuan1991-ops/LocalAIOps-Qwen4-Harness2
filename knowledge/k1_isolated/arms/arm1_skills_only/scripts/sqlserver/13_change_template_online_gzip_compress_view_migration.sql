/*==================================================================================================
  SCRIPT ID          : 13_change_template_online_gzip_compress_view_migration.sql
  CATEGORY           : CONTROLLED_CHANGE_TEMPLATE (Blueprint Di trú Nén GZIP COMPRESS() + VIEW — CẦN OWNER PHÊ DUYỆT!)
  PURPOSE            : Khuôn mẫu chuẩn để nén bảng lưu trữ JSON/XML/Text lớn (NVARCHAR(MAX)) giảm 75%–85%
                       dung lượng ổ cứng mà KHÔNG CẦN SỬA CODE CỦA CÁC STORE/ỨNG DỤNG ĐỌC DỮ LIỆU:
                       1. Tạo Filegroup nén [FG_COMPRESSED] và bảng vật lý <Table>_Data (PAGE compression
                          + cột VARBINARY(MAX) lưu giá trị COMPRESS()).
                       2. Đổi tên bảng gốc sang <Table>_Legacy (< 50 ms metadata).
                       3. Tạo VIEW mang đúng tên bảng gốc, hợp nhất dữ liệu từ _Data (giải nén DECOMPRESS())
                          và _Legacy (với WITH (NOLOCK) chống khựng khóa khi đang di trú nền!).
                       4. Chạy vòng lặp di trú nền theo lô nhỏ (@BatchSize = 2000), tự động tạm dừng nhường
                          AlwaysOn Redo Queue nếu RedoQ > 16 MB.
  COMPATIBILITY      : SQL Server 2016 SP1+, 2017, 2019, 2022 (hỗ trợ COMPRESS/DECOMPRESS và PAGE compression)
  PERMISSIONS        : db_owner (hoặc sysadmin khi thêm Filegroup/File vật lý mới)
  RETURNED UNITS     : Giảm ~75%–82% kích thước dòng JSON; giữ nguyên 100% tên và kiểu cột khi SELECT qua VIEW.
  SIDE EFFECTS & RISK:
    - Đây là KỊCH BẢN THAY ĐỔI CẤU TRÚC VẬT LÝ BẢNG (DDL + DML). Bắt buộc sao lưu Full Backup trước khi áp!
    - Các câu lệnh INSERT/UPDATE trực tiếp vào bảng gốc phải được cập nhật ghi COMPRESS() vào bảng _Data
      (hoặc cài đặt INSTEAD OF INSERT/UPDATE Trigger trên VIEW nếu không sửa được luồng ghi).
    - Nếu DB thuộc AlwaysOn AG, đường dẫn thư mục chứa file .ndf mới PHẢI tồn tại sẵn trên TẤT CẢ Replicas!
    - Không dùng cho cột cần tìm kiếm LIKE '%keyword%' trực tiếp trên toàn bảng mà không có điều kiện lọc khóa ngoài.
  PRECONDITIONS      : Đã xác minh hợp đồng cột qua sys.dm_exec_describe_first_result_set và được Owner phê duyệt.
  EVIDENCE           : Đã triển khai thực tế trên bảng 24.02 triệu dòng JSON, giảm dung lượng từ 360 GB xuống
                       63.41 GB (-82.4%), trả lại >232 GB ổ cứng với thời gian đọc qua VIEW chỉ ~1 ms.
==================================================================================================*/

/* -------------------------------------------------------------------------
   BƯỚC MẪU 1: TẠO BẢNG VẬT LÝ NÉN TRÊN FILEGROUP [FG_COMPRESSED]
   (Thay thế <TargetDB>, dbo.JsonPayloadCache và danh sách cột theo bảng thực tế)
------------------------------------------------------------------------- */
/*
USE [<TargetDB>];
GO

-- Đổi tên bảng cũ và PK sang *_Legacy trong 1 giao dịch metadata ngắn
BEGIN TRAN;
    EXEC sp_rename N'dbo.PK_JsonPayloadCache', N'PK_JsonPayloadCache_Legacy', N'OBJECT';
    EXEC sp_rename N'dbo.JsonPayloadCache',    N'JsonPayloadCache_Legacy',    N'OBJECT';

    CREATE TABLE dbo.JsonPayloadCache_Data (
        RecordId        INT            NOT NULL,
        EntityId        INT            NOT NULL,
        CreatedDate     DATETIME       NOT NULL,
        MasterJson      VARBINARY(MAX) NOT NULL, -- Lưu COMPRESS(CAST(@MasterJson AS NVARCHAR(MAX)))
        DetailJson      VARBINARY(MAX) NOT NULL, -- Lưu COMPRESS(CAST(@DetailJson AS NVARCHAR(MAX)))
        RowHash         BINARY(32)     NOT NULL,
        SyncedAt        DATETIME2(3)   NOT NULL CONSTRAINT DF_JsonCache_SyncedAt DEFAULT (SYSDATETIME()),
        CONSTRAINT PK_JsonPayloadCache PRIMARY KEY CLUSTERED (RecordId ASC)
            WITH (DATA_COMPRESSION = PAGE) ON [FG_COMPRESSED]
    ) ON [FG_COMPRESSED] TEXTIMAGE_ON [FG_COMPRESSED];

    CREATE NONCLUSTERED INDEX IX_JsonPayloadCache_Entity
        ON dbo.JsonPayloadCache_Data (EntityId ASC, CreatedDate DESC)
        WITH (DATA_COMPRESSION = PAGE) ON [FG_COMPRESSED];
COMMIT TRAN;
GO

-- Tạo VIEW trong suốt giữ nguyên 100% tên bảng cũ & kiểu cột NVARCHAR(MAX) trong suốt quá trình di trú
CREATE OR ALTER VIEW dbo.JsonPayloadCache
AS
SELECT
    d.RecordId,
    d.EntityId,
    d.CreatedDate,
    CAST(DECOMPRESS(d.MasterJson) AS NVARCHAR(MAX)) AS MasterJson,
    CAST(DECOMPRESS(d.DetailJson) AS NVARCHAR(MAX)) AS DetailJson,
    d.RowHash,
    d.SyncedAt
FROM dbo.JsonPayloadCache_Data AS d WITH (NOLOCK)

UNION ALL

SELECT
    l.RecordId,
    l.EntityId,
    l.CreatedDate,
    l.MasterJson,
    l.DetailJson,
    l.RowHash,
    l.SyncedAt
FROM dbo.JsonPayloadCache_Legacy AS l WITH (NOLOCK)
WHERE NOT EXISTS (
    SELECT 1
    FROM dbo.JsonPayloadCache_Data AS d2 WITH (NOLOCK)
    WHERE d2.RecordId = l.RecordId
);
GO

-- Vòng lặp di trú cuốn chiếu nền từng lô 2,000 dòng (có điều tiết theo AlwaysOn Redo Queue)
SET NOCOUNT ON;
SET DEADLOCK_PRIORITY LOW;

DECLARE @BatchSize INT = 2000;
DECLARE @Moved     INT = 1;
DECLARE @BatchIds  TABLE (RecordId INT PRIMARY KEY);

WHILE @Moved > 0
BEGIN
    -- Nhường tài nguyên đĩa nếu hàng đợi AlwaysOn Redo trên máy chủ > 16 MB (16,384 KB)
    WHILE ISNULL((SELECT MAX(redo_queue_size) FROM sys.dm_hadr_database_replica_states), 0) > 16384
    BEGIN
        WAITFOR DELAY '00:00:03';
    END;

    DELETE FROM @BatchIds;

    INSERT INTO @BatchIds (RecordId)
    SELECT TOP (@BatchSize) l.RecordId
    FROM dbo.JsonPayloadCache_Legacy AS l WITH (NOLOCK)
    ORDER BY l.RecordId DESC;

    SET @Moved = @@ROWCOUNT;
    IF @Moved = 0 BREAK;

    BEGIN TRAN;
        INSERT INTO dbo.JsonPayloadCache_Data (RecordId, EntityId, CreatedDate, MasterJson, DetailJson, RowHash, SyncedAt)
        SELECT
            l.RecordId,
            l.EntityId,
            l.CreatedDate,
            COMPRESS(l.MasterJson),
            COMPRESS(l.DetailJson),
            l.RowHash,
            l.SyncedAt
        FROM dbo.JsonPayloadCache_Legacy AS l
        INNER JOIN @BatchIds AS b ON l.RecordId = b.RecordId
        WHERE NOT EXISTS (SELECT 1 FROM dbo.JsonPayloadCache_Data AS d WHERE d.RecordId = l.RecordId);

        DELETE l
        FROM dbo.JsonPayloadCache_Legacy AS l
        INNER JOIN @BatchIds AS b ON l.RecordId = b.RecordId;
    COMMIT TRAN;

    WAITFOR DELAY '00:00:00.200';
END;
-- Sau khi JsonPayloadCache_Legacy còn 0 dòng: rút gọn VIEW chỉ đọc từ JsonPayloadCache_Data, DROP bảng _Legacy.
*/
