---
name: sqlserver-index-and-statistics-architecture
description: "Phân tích index, statistic/histogram, workload đọc/ghi, filtered/covering index và bảo trì dựa trên chứng cứ."
---

# Index và Statistics: đánh giá workload, không chạy theo ngưỡng

Xác minh policy Zero-Index, schema/table/index thực, key order/include/filter, distribution, plan và workload qua toàn bộ khoảng đại diện được cấp phép. Không giả định bảng anh em giống nhau.

- **Thiết kế:** equality/range/order, selectivity, coverage, lookup và write overhead; không mặc định thêm index từ missing-index hint hoặc ép Seek. Xem overlap, constraints/unique, filtered predicate/parameterization.
- **Usage:** DMV có lifetime/reset; đọc/ghi trên từng replica mỗi workload khác nhau. Không xóa index chỉ vì user_seeks=0, không dùng số liệu thiếu thời gian đại diện.
- **Statistics:** histogram, sample, modifications, ascending key, CE/version và regression; test plan/metric. Update stats có chi phí CPU/I/O, lock/recompile, không luôn tốt hơn rebuild.
- **Maintenance:** page density/fragmentation/page count, workload, edition/version, log/tempdb/AG. Ngưỡng 10/30% hoặc 1000 pages chỉ là tham số lịch sử. Online/reorganize vẫn có chi phí/locks.

Nếu policy cấm index mới, chọn zero-index theo evidence. Mọi DDL/bảo trì phải đúng quyền. Kiểm chứng tính đúng, hiệu năng, write latency/storage và tác động truy vấn khác.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-02, EXP-SQL-03, EXP-SQL-06, EXP-SQL-09, EXP-SQL-12 là nguồn tham khảo, không phải dữ kiện hiện tại.
