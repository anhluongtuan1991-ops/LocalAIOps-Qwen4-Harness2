---
name: sqlserver-tempdb-and-transaction-log
description: "Chẩn đoán nghẽn TempDB (Allocation Contention, Version Store, Sort/Hash Spills) và quản trị vòng đời Transaction Log (.ldf VLF Ring Buffer, log_reuse_wait_desc, cắt gọn VLF cuộn vòng) — dùng khi TempDB hoặc file .ldf phình to, đầy ổ đĩa hoặc kẹt LOG_BACKUP."
---

# sqlserver-tempdb-and-transaction-log — Quản trị TempDB & Vòng đời Transaction Log (`.ldf`)

## 1. Nhận diện vấn đề và tách bạch khái niệm
Trước hết, khi nhận yêu cầu *"Giảm dung lượng Log của database"*, DBA bắt buộc phải phân biệt rõ **2 thực thể hoàn toàn khác nhau**:
1. **File Nhật ký Giao dịch của SQL Engine (`.ldf` — Transaction Log)**: Dùng để bảo đảm tính toàn vẹn ACID, Rollback và đồng bộ AlwaysOn/Replication. Đây là phạm vi quản trị trực tiếp của DBA.
2. **Bảng Nhật ký Nghiệp vụ của Ứng dụng (`dbo.AuditLog`, `dbo.tbl_Logsystem` nằm trong `.mdf`/`.ndf`)**: Là bảng dữ liệu của phần mềm nghiệp vụ. **Tuyệt đối không tự ý xóa dữ liệu bảng nghiệp vụ** khi chưa có lệnh rõ ràng và sự thống nhất chính sách lưu giữ của Owner/Đội phần mềm!

Tương tự trên **`TempDB`**, phải phân biệt rõ 3 nguồn tiêu thụ không gian khác nhau để không chữa sai chỗ: **User Objects** (`#Temp`, `@TableVar`), **Internal Objects** (`Sort/Hash Spills`, `Worktables`, `LOB materialization`) và **Version Store** (`RCSI`, `Snapshot Isolation`, `AlwaysOn Readable Secondary`, `Online Index Rebuild`).

## 2. Chẩn đoán và xử lý sự cố `TempDB`
### 2.1. Kiểm tra nguồn gây đầy `TempDB`
- Truy vấn `sys.dm_db_file_space_usage` trong `tempdb`: so sánh `user_object_reserved_page_count`, `internal_object_reserved_page_count`, `version_store_reserved_page_count` và `unallocated_extent_page_count`.
- Tìm chính xác SPID đang ăn `TempDB`: kết hợp `sys.dm_db_session_space_usage` và `sys.dm_db_task_space_usage` (chú ý: truy vấn đang chạy giữa chừng ghi nhận ở `dm_db_task_space_usage`; chỉ khi task kết thúc mới dồn sang `dm_db_session_space_usage`!).
- Nếu **`Version Store` phình lớn**: kiểm tra `sys.dm_tran_active_snapshot_database_transactions` sắp theo `elapsed_time_seconds DESC` — chỉ cần **1 giao dịch mở bị treo hàng giờ** sẽ ghim toàn bộ chuỗi phiên bản dòng của cả máy chủ không cho dọn!

### 2.2. Tranh chấp trang cấp phát `TempDB` (`PAGELATCH_UP` / `PAGELATCH_EX`)
- Dấu hiệu: `wait_resource` dạng `2:1:1` (PFS), `2:1:2` (GAM), `2:1:3` (SGAM) hoặc trang metadata hệ thống `2:1:1xx` (TempDB Metadata Contention).
- Giải pháp chuẩn: đảm bảo `TempDB` có nhiều file dữ liệu (`.mdf` + các `.ndf`, thường `4` hoặc `8` file tùy số nhân CPU) có **kích thước khởi tạo và bước `FILEGROWTH` bằng nhau tuyệt đối đến từng MB** để thuật toán Proportional Fill phân tải đều; hạn chế `ALTER TABLE` / `CREATE INDEX` rời sau khi tạo `#Temp` để bảo toàn cơ chế Temp Table Caching.

## 3. Giải phẫu vòng tròn VLF của Transaction Log (`.ldf`) & Lý do `SHRINKFILE` không giảm
### 3.1. Cơ chế VLF Ring Buffer
File `.ldf` được chia thành các đoạn tuần tự gọi là **Virtual Log Files (VLFs)**. SQL Server ghi nối tiếp từ đầu file về cuối file rồi cuộn vòng (`wrap-around`) lại VLF đầu tiên nếu các VLF phía đầu đã chuyển sang trạng thái **Inactive (`vlf_active = 0`)**.

**Định luật sắt của `DBCC SHRINKFILE` trên `.ldf`**:
SQL Server **chỉ có thể cắt bỏ các VLF `Inactive` nằm phía sau VLF `Active` có vị trí offset cao nhất (`max_active_end_mb`)**!
- Nếu một file `.ldf` nặng `5,300 MB` mới dùng `25%` (`~1,300 MB`), nhưng VLF đang ghi hiện tại nằm đúng ở mép cuối file (`offset 5,200..5,333 MB`), thì lệnh `DBCC SHRINKFILE` ngay lúc đó sẽ **giảm `0 MB`**!

### 3.2. Bộ DMV chẩn đoán `.ldf` không cần đoán mò
1. `sys.databases`: đọc `recovery_model_desc` (`SIMPLE`, `FULL`, `BULK_LOGGED`) và **`log_reuse_wait_desc`** — cột này trả lời trực tiếp vì sao SQL Server chưa cho tái sử dụng VLF:
   - `NOTHING`: Log đã trống hoặc sẵn sàng tái sử dụng.
   - `LOG_BACKUP`: Đang ở `FULL`/`BULK_LOGGED` chờ chạy `BACKUP LOG` (nguyên nhân phổ biến số 1!).
   - `ACTIVE_TRANSACTION`: Đang có giao dịch mở chưa kết thúc (kiểm tra `DBCC OPENTRAN` hoặc `sys.dm_tran_database_transactions`).
   - `AVAILABILITY_REPLICA` / `DATABASE_MIRRORING`: Có một Replica trong cụm AlwaysOn bị đứt kết nối, `SUSPENDED` hoặc nghẽn `Send Queue` khiến Primary phải giữ lại toàn bộ Log chưa gửi xong!
   - `REPLICATION`: Log Reader Agent của Transactional Replication/CDC bị dừng hoặc lỗi.
   - `CHECKPOINT`: Chưa chạy Checkpoint (hoặc DB ở `FULL` nhưng chưa từng chạy Full Backup khởi tạo chuỗi LSN — trạng thái *Pseudo-Simple*).
2. `sys.dm_db_log_space_usage` (tương thích AST chỉ đọc, thay thế an toàn cho `DBCC SQLPERF(LOGSPACE)`): đo `total_log_size_in_bytes`, `used_log_space_in_bytes`, `used_log_space_in_percent`, `log_space_in_bytes_since_last_backup`.
3. `sys.dm_db_log_info(DB_ID())` (từ SQL Server 2016 SP2 / 2017+): đếm tổng số VLF (`COUNT(*)` — nếu `> 1,000` VLF sẽ làm chậm quá trình Crash Recovery và đồng bộ AG!), số VLF đang active (`vlf_active = 1`), và vị trí mép cuối của VLF active cao nhất:
   `MAX(CASE WHEN vlf_active = 1 THEN vlf_begin_offset + vlf_size_mb * 1048576.0 ELSE 0 END) / 1048576.0 AS max_active_end_mb`.

## 4. Quy trình chuẩn thu gọn `.ldf` và chống phình tái phát
### Trường hợp A — Database phụ / độc lập KHÔNG thuộc AlwaysOn AG và KHÔNG yêu cầu khôi phục theo thời điểm (Point-in-Time Recovery)
- Chuyển về `SIMPLE` -> `CHECKPOINT` -> `DBCC SHRINKFILE` về kích thước hợp lý (`64 – 512 MB`) + đặt `FILEGROWTH` cố định theo MB.
- **Cấm tuyệt đối** chuyển `RECOVERY SIMPLE` cho bất kỳ Database nào đang tham gia AlwaysOn Availability Group, Mirroring hoặc Log Shipping!

### Trường hợp B — Database sản xuất ở chế độ `FULL` / thuộc AlwaysOn Availability Group
1. Kiểm tra `log_reuse_wait_desc`: nếu là `AVAILABILITY_REPLICA`, phải khắc phục kết nối/dung lượng ổ đĩa trên Secondary trước; chạy `BACKUP LOG` lúc này cũng không thể giải phóng VLF chưa gửi sang Secondary!
2. Nếu `log_reuse_wait_desc` là `LOG_BACKUP` (hoặc `NOTHING` nhưng `max_active_end_mb` nằm sát cuối file):
   - **Nhịp 1**: Chạy `BACKUP LOG [DB] TO DISK = '...' WITH COMPRESSION, CHECKSUM;` để giải phóng các VLF cũ ở đầu file (`VLF #1..k` chuyển sang `vlf_active = 0`).
   - **Nhịp 2 (Cuộn con trỏ VLF)**: Đợi 1–2 phút cho các giao dịch tự nhiên của hệ thống làm đầy nốt VLF cuối cùng để SQL Server tự nhảy con trỏ ghi vòng về `VLF #1` ở đầu file, sau đó chạy **`BACKUP LOG` lần thứ 2** $\rightarrow$ VLF cuối đuôi file chuyển thành `vlf_active = 0` (`max_active_end_mb` tụt về gần đầu file).
   - **Nhịp 3**: Thực thi `DBCC SHRINKFILE (N'LogicalLogName', <TargetMB>)`.
3. **Định cỡ `<TargetMB>` thực tế, không ép cực đoan về `1 MB`**:
   - Khảo sát lượng Log lớn nhất phát sinh trong một chu kỳ bảo trì (ví dụ Job Reindex cuối tuần sinh `2 GB` log). Đặt kích thước `.ldf` đủ chứa chu kỳ đó (`1 – 4 GB`) kèm `FILEGROWTH = 512MB` (thay vì `10%`), và đảm bảo Job `BACKUP LOG` chạy đều đặn mỗi `15 – 30 phút` (không đặt ngưỡng cứng nhắc kiểu `LogSpaceUsed > 70%` khiến log bị ngâm lâu).

## 5. Điều kiện an toàn, tác dụng phụ và giới hạn
- Tuyệt đối **không bao giờ dùng `BACKUP LOG ... WITH TRUNCATE_ONLY` / `NO_LOG`** (đã bị Microsoft khai tử) hoặc chuyển `FULL -> SIMPLE -> FULL` trên Database sản xuất để "lách" thu gọn `.ldf`, vì hành động đó **chặt đứt hoàn toàn chuỗi LSN khôi phục thảm họa (`Log Chain`)** và làm hỏng AlwaysOn AG, buộc phải chạy lại Full Backup hàng trăm GB để nối lại chuỗi!
