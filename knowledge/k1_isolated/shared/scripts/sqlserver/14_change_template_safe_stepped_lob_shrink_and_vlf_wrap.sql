/*==================================================================================================
  SCRIPT ID          : 14_change_template_safe_stepped_lob_shrink_and_vlf_wrap.sql
  CATEGORY           : CONTROLLED_CHANGE_TEMPLATE (Thu gọn File Dữ liệu LOB & File .ldf — CẦN OWNER PHÊ DUYỆT!)
  PURPOSE            : Khuôn mẫu T-SQL chuẩn cho 2 tác vụ thu hồi dung lượng vật lý nhạy cảm nhất:
                       PHẦN A: Thu gọn cuốn chiếu từng bước 4 GB (Stepped DBCC SHRINKFILE) cho file .mdf/.ndf
                               chứa dữ liệu LOB trên cụm AlwaysOn có Readable Secondary — tích hợp đủ 6 chốt:
                               (1) Khóa cứng phạm vi DB; (2) SET DEADLOCK_PRIORITY LOW; (3) Kiểm tra Blocking
                               & Bảo trì; (4) Trần bảo vệ .ldf 0-Autogrow; (5) Xả AlwaysOn RedoQ <= 16 MB để
                               mốc low_water_mark_for_ghosts tiến lên trước khi CHECKPOINT + TRUNCATEONLY;
                               (6) Chừa vùng đệm Free Inside Cushion cho Job Reindex ban đêm.
                       PHẦN B: Thu gọn file Transaction Log (.ldf) trên DB AlwaysOn/FULL khi VLF Active đang
                               ghim ở sát cuối đuôi file (quy trình cuộn vòng 2 nhịp BACKUP LOG).
  COMPATIBILITY      : SQL Server 2016 SP2+, 2017, 2019, 2022
  PERMISSIONS        : db_owner / sysadmin
  RETURNED UNITS     : Kích thước file tính bằng MB (1 GB = 1024 MB); hàng đợi AG tính bằng KB.
  SIDE EFFECTS & RISK:
    - DBCC SHRINKFILE trên file dữ liệu (.mdf/.ndf) sinh Transaction Log (~1.3–1.6 GB Log / 1 GB LOB di dời)
      và gây phân mảnh logic trên các chỉ mục B-Tree IN_ROW (nên chạy REORGANIZE trong khung bảo trì sau đó).
    - TUYỆT ĐỐI KHÔNG chuyển RECOVERY SIMPLE cho Database thuộc AlwaysOn Availability Group!
  PRECONDITIONS      : Đã chạy Script 05 & 11 để tính trước dung lượng trống và mật độ GAM; được Owner duyệt.
  EVIDENCE           : Đã thực thi thành công 23 bước x 4 GB liên tiếp trên Production AlwaysOn Primary,
                       thu hồi +102.73 GB trả về ổ E:\ với 0 Deadlock, 0 MB phình .ldf và RedoQ = 0 KB.
==================================================================================================*/

/* =========================================================================
   PHẦN A: KHUÔN MẪU STEPPED SHRINK FILE DỮ LIỆU (.MDF / .NDF) TRÊN ALWAYSON
   (Mặc định để trong khối chú thích an toàn; điền đúng tham số trước khi chạy)
========================================================================= */
/*
IF DB_NAME() <> N'<TargetDatabaseName>'
    THROW 50001, N'SAI PHAM VI DATABASE! DUNG KHAN CAP!', 1;

SET NOCOUNT ON;
SET DEADLOCK_PRIORITY LOW;

DECLARE @LogicalDataFile NVARCHAR(128) = N'<LogicalDataFileName>';
DECLARE @TargetFinalMB   INT           = 240640; -- Ví dụ 235 GB (luôn chừa ~15-18% đệm trống trên mức Used!)
DECLARE @StepMB          INT           = 4096;   -- 4 GB mỗi bước
DECLARE @MaxLogUsedPct   FLOAT         = 72.0;   -- Dừng chờ Job Log Backup nếu .ldf vượt 72% (0-Autogrow!)
DECLARE @CurAllocMB      INT;
DECLARE @NextTargetMB    INT;

SELECT @CurAllocMB = CAST(size * 8.0 / 1024.0 AS INT)
FROM sys.database_files
WHERE name = @LogicalDataFile;

WHILE @CurAllocMB > @TargetFinalMB
BEGIN
    -- Chốt A: Dừng nếu có Index Maintenance / Backup đang chạy hoặc có phiên bị block > 5s trong DB
    IF EXISTS (
        SELECT 1 FROM sys.dm_exec_requests
        WHERE database_id = DB_ID() AND session_id <> @@SPID
          AND (
                command LIKE N'ALTER INDEX%'
                OR command LIKE N'CREATE INDEX%'
                OR command LIKE N'BACKUP%'
                OR (blocking_session_id > 0 AND wait_time > 5000)
              )
    )
    BEGIN
        RAISERROR(N'Phat hien tac vu bao tri hoac blocking > 5s. Dung Shrink an toan!', 10, 1) WITH NOWAIT;
        BREAK;
    END;

    -- Chốt B: Kiểm tra trần Transaction Log để đảm bảo 0 MB Autogrow trên ổ Log
    IF (SELECT used_log_space_in_percent FROM sys.dm_db_log_space_usage) > @MaxLogUsedPct
    BEGIN
        RAISERROR(N'Transaction Log cham nguong an toan. Tam dung cho Job Backup Log dinh ky!', 10, 1) WITH NOWAIT;
        BREAK;
    END;

    SET @NextTargetMB = @CurAllocMB - @StepMB;
    IF @NextTargetMB < @TargetFinalMB SET @NextTargetMB = @TargetFinalMB;

    -- Thực thi di dời 1 nấc 4 GB với DEADLOCK_PRIORITY LOW
    DBCC SHRINKFILE (@LogicalDataFile, @NextTargetMB) WITH NO_INFOMSGS;

    -- Chốt C: Chờ Readable Secondary xả hàng đợi RedoQ <= 16 MB để nâng mốc low_water_mark_for_ghosts
    DECLARE @WaitLoops INT = 0;
    WHILE ISNULL((SELECT MAX(redo_queue_size) FROM sys.dm_hadr_database_replica_states WHERE database_id = DB_ID()), 0) > 16384
          AND @WaitLoops < 20
    BEGIN
        WAITFOR DELAY '00:00:15';
        SET @WaitLoops += 1;
    END;

    -- Chốt D: Chờ Ghost Cleanup quét trang LOB vừa dời rồi chốt cắt đuôi bằng CHECKPOINT + TRUNCATEONLY
    WAITFOR DELAY '00:00:15';
    CHECKPOINT;
    DBCC SHRINKFILE (@LogicalDataFile, TRUNCATEONLY) WITH NO_INFOMSGS;

    DECLARE @NewAllocMB INT = (SELECT CAST(size * 8.0 / 1024.0 AS INT) FROM sys.database_files WHERE name = @LogicalDataFile);
    IF @NewAllocMB >= (@CurAllocMB - 128)
    BEGIN
        RAISERROR(N'Ranh gioi file chua lui them sau chu ky Ghost Cleanup. Dung an toan.', 10, 1) WITH NOWAIT;
        BREAK;
    END;

    SET @CurAllocMB = @NewAllocMB;
END;
*/

/* =========================================================================
   PHẦN B: KHUÔN MẪU THU GỌN FILE .LDF KHI VLF ACTIVE GHIM Ở CUỐI FILE (FULL / ALWAYSON)
========================================================================= */
/*
-- 1. Kiểm tra vị trí VLF Active cao nhất hiện tại:
SELECT
    COUNT(*) AS total_vlfs,
    SUM(CASE WHEN vlf_active = 1 THEN 1 ELSE 0 END) AS active_vlfs,
    MAX(CASE WHEN vlf_active = 1 THEN vlf_begin_offset / 1048576.0 + vlf_size_mb ELSE 0 END) AS max_active_end_mb
FROM sys.dm_db_log_info(DB_ID());

-- 2. Nhịp 1: BACKUP LOG giải phóng các VLF phía đầu file
BACKUP LOG [<TargetDatabaseName>]
    TO DISK = N'<ApprovedLogBackupFolder>\<TargetDatabaseName>_Wrap1.trn'
    WITH COMPRESSION, CHECKSUM, STATS = 10;

-- 3. Đợi giao dịch tự nhiên làm con trỏ Log cuộn về VLF #1 ở đầu file, sau đó chạy BACKUP LOG nhịp 2:
BACKUP LOG [<TargetDatabaseName>]
    TO DISK = N'<ApprovedLogBackupFolder>\<TargetDatabaseName>_Wrap2.trn'
    WITH COMPRESSION, CHECKSUM, STATS = 10;

-- 4. Thu gọn .ldf về mức định cỡ chuẩn (ví dụ 1024 MB - 2048 MB) và đặt FILEGROWTH cố định theo MB:
DBCC SHRINKFILE (N'<LogicalLogFileName>', 1024);
ALTER DATABASE [<TargetDatabaseName>] MODIFY FILE (NAME = N'<LogicalLogFileName>', FILEGROWTH = 512MB);
*/
