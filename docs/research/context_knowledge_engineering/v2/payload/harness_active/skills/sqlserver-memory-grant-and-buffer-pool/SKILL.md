---
name: sqlserver-memory-grant-and-buffer-pool
description: "Điều tra RESOURCE_SEMAPHORE, memory grants, PLE/NUMA, buffer churn, observer overhead, spills và memory pressure."
---

# SQL Server memory: tìm phần tiêu thụ và nạn nhân

Phân biệt workspace grant, buffer cache, OS/cgroup pressure, non-buffer allocations và I/O. CPU thấp có thể đang chờ grant. Xem waiter, requested/granted/max_used, plan estimate/row size và active sessions; xác nhận đơn vị.

- **Overgrant:** wide columns/LOB, sort/hash, CE/parameter, concurrency và Resource Governor. Không mặc định phần trăm memory grant hoặc kích thước LOB estimate.
- **Observer:** monitoring query có thể tạo grant/spill, nhân task rows; thu hẹp metadata, lấy text ở cuối khi hữu ích. Fast-exit có thể giảm chi phí nhưng phải chắc không bỏ sót tín hiệu cần quan sát.
- **Buffer churn:** đối chiếu PLE theo NUMA và xu hướng, I/O latency, frequent scans và total logical reads theo khoảng. Không lấy PLE 60/300s hoặc số MB/GB case làm ngưỡng chung.
- **Giải pháp:** giảm rows/width, materialize theo key, tận dụng index, adjust grant feedback/hint/resource config khi có bằng chứng; giảm grant quá mức có thể gây spill.

Đo grant/used, waiters, throughput/tail và I/O trước sau. Không tự sửa instance memory, hint/plan hay kill; truy vấn monitor cũng phải có overhead phù hợp.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-01, EXP-SQL-03, EXP-SQL-07, EXP-SQL-09, EXP-SQL-12 là nguồn tham khảo, không phải dữ kiện hiện tại.
