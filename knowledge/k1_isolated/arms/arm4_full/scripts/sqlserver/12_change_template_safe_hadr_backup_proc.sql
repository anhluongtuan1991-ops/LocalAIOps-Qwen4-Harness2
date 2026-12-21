/*==================================================================================================
  SCRIPT ID          : 12_change_template_safe_hadr_backup_proc.sql
  CATEGORY           : CONTROLLED_CHANGE_TEMPLATE (Tạo/Cập nhật Stored Procedure Quản trị Backup — CẦN OWNER PHÊ DUYỆT!)
  PURPOSE            : Thủ tục Backup chuẩn hóa đa năng (FULL & LOG) cài đặt tại [master], khắc phục triệt để:
                       - Tự động quét động sys.databases (không bao giờ bỏ sót DB mới tạo như Maintenance Plan tĩnh);
                       - Tự động bỏ qua DB ở trạng thái RESTORING / OFFLINE / SUSPECT và Database Snapshot;
                       - Với @BackupType = 'LOG': tự động bỏ qua DB hệ thống <= 4 (model/master/msdb), DB SIMPLE,
                         và DB chưa từng có Full Backup khởi tạo chuỗi LSN (last_log_backup_lsn IS NULL);
                       - Tôn trọng AlwaysOn Preferred Backup Replica và tự động thêm COPY_ONLY khi chạy FULL
                         trên AlwaysOn Secondary Replica;
                       - Bật sẵn COMPRESSION, CHECKSUM và tự động dọn file quá hạn @CleanupHours.
  COMPATIBILITY      : SQL Server 2016, 2017, 2019, 2022
  PERMISSIONS        : sysadmin (do sử dụng xp_create_subdir, xp_delete_file và BACKUP trên toàn Instance)
  RETURNED UNITS     : Tạo file .bak / .trn theo thư mục từng DB; ném ngoại lệ tổng hợp (THROW 51021) nếu có DB lỗi.
  SIDE EFFECTS & RISK:
    - Đây là LỆNH THAY ĐỔI DATABASE (CREATE OR ALTER PROCEDURE trong [master]) và sinh I/O ghi file backup.
    - Trước khi bật @CleanupHours > 0 trên thư mục sẵn có, PHẢI kiểm tra kỹ thư mục @BackupRoot không chứa
      các bản backup lưu trữ vĩnh viễn khác cùng đuôi .bak/.trn!
    - Kiểm tra dung lượng trống ổ đĩa đích (@BackupRoot) đủ lớn trước khi chạy @BackupType = 'FULL'.
  PRECONDITIONS      : Đã được Owner phê duyệt đường dẫn @BackupRoot và chính sách lưu giữ @CleanupHours.
  EVIDENCE           : Đã triển khai khắc phục lỗi bỏ sót DB, lỗi OS Error 53 và lỗi ứ 97.5% Transaction Log.
==================================================================================================*/
USE [master];
GO

CREATE OR ALTER PROCEDURE [dbo].[usp_DBA_SafeBackup]
    @BackupType             VARCHAR(10)   = 'LOG',              -- 'FULL' hoặc 'LOG'
    @BackupRoot             NVARCHAR(512) = N'E:\SQL_Backups\', -- Thay bằng ổ đĩa backup được phê duyệt
    @MinLogUsedPct          FLOAT         = 30.0,               -- Ngưỡng % Log cắt định kỳ (kết hợp kiểm tra LOG_BACKUP)
    @IncludeSystemDBs       BIT           = 0,                  -- 1 = Sao lưu cả master, model, msdb khi chạy FULL
    @OnlyPreferredReplica   BIT           = 1,                  -- 1 = Tôn trọng sys.fn_hadr_backup_is_preferred_replica
    @UseCopyOnlyOnSecondary BIT           = 1,                  -- 1 = Gắn COPY_ONLY khi FULL backup trên AG Secondary
    @CleanupHours           INT           = NULL                -- Ví dụ: 72 (3 ngày .trn), 168 (7 ngày .bak); NULL = không xóa
AS
BEGIN
    SET NOCOUNT ON;

    SET @BackupType = UPPER(LTRIM(RTRIM(@BackupType)));
    IF @BackupType NOT IN ('FULL', 'LOG')
    BEGIN
        THROW 51020, N'@BackupType khong hop le. Chi chap nhan ''FULL'' hoac ''LOG''.', 1;
    END;

    IF RIGHT(@BackupRoot, 1) <> N'\'
        SET @BackupRoot = @BackupRoot + N'\';

    EXEC master.dbo.xp_create_subdir @BackupRoot;

    DECLARE @LogSpace TABLE (
        DatabaseName NVARCHAR(128),
        LogSize      FLOAT,
        LogSpaceUsed FLOAT,
        [Status]     INT
    );

    IF @BackupType = 'LOG'
    BEGIN
        INSERT INTO @LogSpace
        EXEC ('DBCC SQLPERF(logspace) WITH NO_INFOMSGS');
    END;

    DECLARE @Targets TABLE (
        SeqNo       INT IDENTITY(1, 1) PRIMARY KEY,
        DbName      SYSNAME,
        IsSecondary BIT
    );

    IF @BackupType = 'FULL'
    BEGIN
        INSERT INTO @Targets (DbName, IsSecondary)
        SELECT
            d.name,
            CASE WHEN ars.role = 2 THEN 1 ELSE 0 END AS IsSecondary
        FROM sys.databases AS d
        LEFT JOIN sys.dm_hadr_database_replica_states AS hdrs
            ON hdrs.database_id = d.database_id AND hdrs.is_local = 1
        LEFT JOIN sys.dm_hadr_availability_replica_states AS ars
            ON ars.replica_id = hdrs.replica_id
        WHERE d.name <> N'tempdb'
          AND (@IncludeSystemDBs = 1 OR d.database_id > 4)
          AND d.state = 0
          AND d.is_in_standby = 0
          AND d.source_database_id IS NULL
          AND (
                @OnlyPreferredReplica = 0
                OR hdrs.database_id IS NULL
                OR sys.fn_hadr_backup_is_preferred_replica(d.name) = 1
              )
        ORDER BY d.database_id;
    END
    ELSE
    BEGIN
        INSERT INTO @Targets (DbName, IsSecondary)
        SELECT
            d.name,
            CASE WHEN ars.role = 2 THEN 1 ELSE 0 END AS IsSecondary
        FROM @LogSpace AS ls
        INNER JOIN sys.databases AS d
            ON d.name = ls.DatabaseName
        INNER JOIN sys.database_recovery_status AS drs
            ON drs.database_id = d.database_id
        LEFT JOIN sys.dm_hadr_database_replica_states AS hdrs
            ON hdrs.database_id = d.database_id AND hdrs.is_local = 1
        LEFT JOIN sys.dm_hadr_availability_replica_states AS ars
            ON ars.replica_id = hdrs.replica_id
        WHERE d.database_id > 4
          AND d.state = 0
          AND d.is_read_only = 0
          AND d.is_in_standby = 0
          AND d.recovery_model IN (1, 2)
          AND drs.last_log_backup_lsn IS NOT NULL
          AND (
                hdrs.database_id IS NULL
                OR (
                     hdrs.synchronization_health = 2
                     AND (
                           (@OnlyPreferredReplica = 1 AND sys.fn_hadr_backup_is_preferred_replica(d.name) = 1)
                           OR (@OnlyPreferredReplica = 0 AND ars.role = 1)
                         )
                   )
              )
          AND (
                ls.LogSpaceUsed > @MinLogUsedPct
                OR d.log_reuse_wait_desc = N'LOG_BACKUP'
              )
        ORDER BY ls.LogSpaceUsed DESC;
    END;

    DECLARE @Seq         INT            = 1;
    DECLARE @MaxSeq      INT            = (SELECT ISNULL(MAX(SeqNo), 0) FROM @Targets);
    DECLARE @DBName      SYSNAME;
    DECLARE @IsSecondary BIT;
    DECLARE @DbFolder    NVARCHAR(512);
    DECLARE @Ext         NVARCHAR(10)   = CASE WHEN @BackupType = 'FULL' THEN N'bak' ELSE N'trn' END;
    DECLARE @Stamp       NVARCHAR(32);
    DECLARE @FileName    NVARCHAR(512);
    DECLARE @WithOpts    NVARCHAR(256);
    DECLARE @SQL         NVARCHAR(MAX);
    DECLARE @ErrCount    INT            = 0;
    DECLARE @LastErrMsg  NVARCHAR(2048) = N'';

    WHILE @Seq <= @MaxSeq
    BEGIN
        SELECT @DBName = DbName, @IsSecondary = IsSecondary
        FROM @Targets
        WHERE SeqNo = @Seq;

        BEGIN TRY
            SET @DbFolder = @BackupRoot + @DBName + N'\';
            EXEC master.dbo.xp_create_subdir @DbFolder;

            SET @Stamp    = REPLACE(CONVERT(NVARCHAR(19), GETDATE(), 120), N':', N'-');
            SET @FileName = @DbFolder + @DBName + N'_' + @BackupType + N'_' + @Stamp + N'.' + @Ext;

            SET @WithOpts = N'COMPRESSION, CHECKSUM, STATS = 25';
            IF @BackupType = 'FULL' AND @IsSecondary = 1 AND @UseCopyOnlyOnSecondary = 1
                SET @WithOpts = @WithOpts + N', COPY_ONLY';

            IF @BackupType = 'FULL'
                SET @SQL = N'BACKUP DATABASE ' + QUOTENAME(@DBName)
                         + N' TO DISK = N''' + REPLACE(@FileName, N'''', N'''''') + N''''
                         + N' WITH ' + @WithOpts + N';';
            ELSE
                SET @SQL = N'BACKUP LOG ' + QUOTENAME(@DBName)
                         + N' TO DISK = N''' + REPLACE(@FileName, N'''', N'''''') + N''''
                         + N' WITH ' + @WithOpts + N';';

            EXEC sys.sp_executesql @SQL;
        END TRY
        BEGIN CATCH
            SET @ErrCount  += 1;
            SET @LastErrMsg = N'DB [' + @DBName + N'] Error ' + CAST(ERROR_NUMBER() AS NVARCHAR(20))
                            + N': ' + ERROR_MESSAGE();
            PRINT N'[ERROR][usp_DBA_SafeBackup] ' + @LastErrMsg;
        END CATCH;

        SET @Seq += 1;
    END;

    IF @CleanupHours IS NOT NULL AND @CleanupHours > 0
    BEGIN
        DECLARE @CutoffDate DATETIME = DATEADD(HOUR, -@CleanupHours, GETDATE());
        EXEC master.dbo.xp_delete_file 0, @BackupRoot, @Ext, @CutoffDate, 1;
    END;

    IF @ErrCount > 0
    BEGIN
        DECLARE @SummaryErr NVARCHAR(2048) = N'usp_DBA_SafeBackup (' + @BackupType + N') gap '
                                           + CAST(@ErrCount AS NVARCHAR(10)) + N' DB loi. Loi cuoi: ' + @LastErrMsg;
        THROW 51021, @SummaryErr, 1;
    END;
END;
GO
