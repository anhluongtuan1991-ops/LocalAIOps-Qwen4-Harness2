---
name: sqlserver-alwayson-ha-and-replication
description: "Điều tra SQL Server Availability Groups, role/listener, send/redo queues, replica capacity và drift DB/instance ngoài AG."
---

# SQL Server HA: định vị pha đồng bộ và bảo vệ khả năng phục hồi

Xác minh instance, DB membership, role, mode commit, connected/synchronization state, listener, version và phạm vi được cấp. Standalone DB/instance metadata có thể khác giữa nodes; không giả định mọi DB trên Primary thuộc AG.

- **Send/harden:** đối chiếu log generation, queue/rate, HADR_SYNC_COMMIT, network/storage và trạng thái kết nối.
- **Redo:** nếu send/harden theo kịp nhưng redo lag, xem I/O/CPU, đọc dài/Sch-S có thể chặn DDL redo, và local workload. Tốc độ/queue biến động; ước lượng thời gian từ queue/rate chỉ khi phù hợp.
- **Suspend/failover:** xem nguyên nhân suspend, error/cluster/quorum, dung lượng file/đĩa trên replica liên quan. Tránh suy mọi lỗi resolving là failover hay mọi healthy là zero loss.
- **Change:** với DB AG, DDL/DML ở Primary theo quyền, redo bất đồng bộ với thời gian không đảm bảo. Với DB/Jobs/logins ngoài AG, xác minh riêng. Đánh giá backup và RPO/RTO trước thay đổi/failover.

Dùng DMV được phép và dữ liệu từ các replica cần thiết; không tự mở scope, failover, resume/reseed hoặc chạy batch. Theo dõi backlog/truncation/capacity trước/sau và yêu cầu Owner phê duyệt.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-01, EXP-SQL-09, EXP-SQL-10, EXP-SQL-12, EXP-SQL-15, EXP-SQL-16 là nguồn tham khảo, không phải dữ kiện hiện tại.
