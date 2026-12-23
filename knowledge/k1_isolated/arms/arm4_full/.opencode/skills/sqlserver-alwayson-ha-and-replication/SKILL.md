---
name: sqlserver-alwayson-ha-and-replication
description: "Quản trị và xử lý sự cố AlwaysOn Availability Groups, Failover Cluster, nghẽn hàng đợi Send/Redo Queue và kiểm soát lệch cấu hình các Database ngoài cụm AG — dùng cho môi trường SQL Server High Availability đa node và Read-Scale Replicas."
---

# sqlserver-alwayson-ha-and-replication — Quản trị AlwaysOn Availability Groups & Độ trễ Đồng bộ Đa Node

## 1. Nhận diện vấn đề
Trong kiến trúc cụm nhiều máy chủ SQL Server sử dụng **AlwaysOn Availability Groups (AG)** (1 Primary chịu tải ghi + các Readable Secondary chịu tải đọc bệnh án, màn hình QMS, báo cáo và trích xuất FHIR/ETL), sự cố hiếm khi nằm cô lập trên một node:
- Một truy vấn xin `108 GB` RAM trên **Readable Secondary** làm treo toàn bộ phân hệ đọc, nhưng bạn **không thể `ALTER PROCEDURE` trực tiếp trên Secondary** vì DB ở chế độ Read-Only!
- Ngược lại, một Stored Procedure nằm trong **Database độc lập ngoài cụm AG (`Standalone DB`)** được sửa trên Primary sẽ **không bao giờ tự đồng bộ sang các node còn lại**, gây ra hiện tượng "lệch phiên bản âm thầm" (`Cross-Node Schema Drift`).
- Một tiến trình đồng bộ/nén dữ liệu cục bộ trên Secondary đốt `100%` I/O ổ đĩa sẽ bóp nghẹt luồng **Redo Thread**, làm hàng đợi `redo_queue_size` phình hàng gigabyte, kéo lùi mốc `low_water_mark_for_ghosts` trên cả Primary và đe dọa làm đầy Transaction Log toàn cụm!

## 2. Xây dựng và kiểm tra giả thuyết khi AlwaysOn bất thường
Khi phát hiện chậm đồng bộ, cảnh báo AG không `HEALTHY` hoặc lỗi kết nối `Unable to access availability database because the database replica is not in the PRIMARY or SECONDARY role`:

1. **H1 — Nghẽn mạng / Luồng gửi từ Primary (`High Log Send Queue`)**:
   - `log_send_queue_size` (KB) tăng liên tục, `log_send_rate` thấp hoặc Primary chờ `HADR_SYNC_COMMIT` (nếu ở chế độ Synchronous Commit). Nguyên nhân: nghẽn băng thông mạng giữa các node, bão ghi Log đột biến trên Primary (Rebuild Index lớn / Batch Delete khổng lồ), hoặc Secondary bị quá tải không kịp ghi nhận khối log vào đĩa (Hardening).
2. **H2 — Nghẽn luồng phát lại trên Secondary (`High Redo Queue / Redo Blocking`)**:
   - `log_send_queue_size` nhỏ (`< 100 KB`) nhưng **`redo_queue_size` (KB)** trên một Secondary vọt lên hàng trăm MB hoặc nhiều GB!
   - *Nguyên nhân gốc thực chiến*:
     - (a) Ổ đĩa trên Secondary bị một Job cục bộ (ví dụ Job đồng bộ Cache / Backup / Báo cáo quét hàng triệu trang vật lý) chiếm hết IOPS khiến luồng Redo bị đói đĩa;
     - (b) Một truy vấn báo cáo chạy dài hàng chục phút trên Readable Secondary giữ khóa `Sch-S` (Schema Stability) chặn luồng Redo khi luồng Redo cần áp một lệnh DDL (`ALTER PROCEDURE`/`ALTER INDEX` cần `Sch-M`), làm **đóng băng toàn bộ quá trình Redo của Database đó**!
3. **H3 — Cạn kiệt ổ đĩa trên một Replica dẫn tới `SUSPENDED`**:
   - Nếu ổ đĩa chứa `.mdf`/`.ndf` trên một Secondary còn trống `< 1 – 2%`, khi Primary mở rộng file (Autogrow), Secondary không còn chỗ cấp phát sẽ lập tức chuyển DB đó sang trạng thái **`SUSPENDED` (`is_suspended = 1`)**, đồng thời khiến Primary **không thể cắt bỏ Transaction Log (`log_reuse_wait_desc = 'AVAILABILITY_REPLICA'`)**, gây nguy cơ chết chùm cả Primary nếu `.ldf` đầy!
4. **H4 — Chuyển trạng thái thoáng qua `RESOLVING` do WSFC Heartbeat**:
   - Kết nối báo lỗi DB không ở vai trò `PRIMARY` hoặc `SECONDARY` trong vài giây: kiểm tra ngay Error Log (`DbMgrPartnerCommitPolicy::SetSyncState` / lease timeout / cluster quorum heartbeat) để xác nhận chỉ là nhịp đồng bộ lại thoáng qua hay vừa xảy ra Failover thật sang node khác (cùng kiểm tra xem VIP/Listener phụ có đang trỏ chồng về chung một máy vật lý hay không!).

## 3. Lựa chọn DMV kiểm tra chuẩn xác
- `sys.availability_groups` nối `sys.availability_replicas` và `sys.dm_hadr_availability_replica_states`: xác định chính xác máy nào đang là `PRIMARY` (`role_desc`), máy nào là `SECONDARY`, chế độ `SYNCHRONOUS_COMMIT` vs `ASYNCHRONOUS_COMMIT`, `connected_state_desc`, `synchronization_health_desc`.
- `sys.dm_hadr_database_replica_states`: kiểm tra từng Database về `synchronization_state_desc` (`SYNCHRONIZED` / `SYNCHRONIZING`), `is_suspended`, `suspend_reason_desc`, `log_send_queue_size` (**đơn vị: `KB`**), `log_send_rate` (`KB/sec`), `redo_queue_size` (**đơn vị: `KB`**), `redo_rate` (`KB/sec`), `last_commit_time` và **`low_water_mark_for_ghosts`**.
- **Kiểm kê bắt buộc các DB nằm ngoài AG**:
  - Truy vấn `sys.databases WHERE database_id > 4 AND replica_id IS NULL` trên từng máy chủ để lập danh sách chính xác các Database độc lập (`Standalone` hoặc `RESTORING` từ Log Shipping cũ) — đây là những DB **phải quản trị Backup, Shrink và đồng bộ Store riêng biệt trên từng node**!

## 4. Quy tắc can thiệp an toàn trong môi trường AlwaysOn
1. **Định tuyến thay đổi DDL/DML đúng nơi**:
   - Với Database thuộc AG (`replica_id IS NOT NULL`): mọi thay đổi Store/Function/Schema bắt buộc áp trên **`PRIMARY`** (sau vài mili-giây sẽ tự chảy sang toàn bộ Secondary và tự hủy Execution Plan lỗi trên Secondary).
   - Với Database ngoài AG (`replica_id IS NULL`, bao gồm cả `[master]` và `[msdb]` chứa SQL Agent Jobs / Linked Servers / Logins!): phải kiểm tra và cập nhật nhất quán trên từng node liên quan.
2. **Kiểm tra dung lượng trống trên TẤT CẢ các Replicas trước khi thêm File/Filegroup hoặc Autogrow lớn**:
   - Trước khi `ALTER DATABASE ADD FILE` hoặc di trú nén dữ liệu lớn trên một DB thuộc AG, bắt buộc kiểm tra đường dẫn thư mục vật lý và dung lượng trống tương ứng trên **mọi Secondary Replica**; nếu thư mục đó không tồn tại trên Secondary, việc tạo file trên Primary sẽ làm Secondary rớt vào lỗi đồng bộ ngay lập tức!
3. **Điều tiết tác vụ nền theo `redo_queue_size`**:
   - Mọi tác vụ dọn dữ liệu lô lớn, di trú nén hay `DBCC SHRINKFILE` chạy trên Primary (hoặc chạy trên DB đệm cùng chung ổ đĩa vật lý với Secondary) đều phải gắn vòng kiểm tra: nếu `MAX(redo_queue_size) > 16384` (`16 MB` — hoặc ngưỡng an toàn đã định), tự động `WAITFOR DELAY` nhường đĩa/mạng cho AlwaysOn rút sạch hàng đợi về gần `0 KB` rồi mới chạy lô kế tiếp.
