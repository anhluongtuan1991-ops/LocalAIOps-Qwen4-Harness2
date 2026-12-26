---
name: sqlserver-parameter-sensitivity-and-plan-cache
description: "Điều tra parameter sensitivity, data skew, tail latency, plan evictions/recompilation, PSP/OPPO và Query Store regression."
---

# Parameter sensitivity: xem nhiều phân khúc và lần chạy

Xác minh statement, DB, tham số phân bố, plan identity/compile epoch, runtime shape và workload. Mean thấp không loại trừ tail; max không phải p99. Cache vắng/usecounts thấp không tự chứng minh recompile mọi lượt.

- **Skew:** so sánh actual rows, compile parameters khi có, grant/reads/time giữa giá trị nhỏ/lớn, NULL, optional predicates. Chênh lớn là dấu hiệu, không chứng minh recompile hoặc sniffing.
- **Cache:** xem cached_time, plan generations, SET context, evictions, recompile counters và Query Store; phân biệt nhiều plan do hợp lệ, ad-hoc hoặc version features.
- **Giải pháp:** chọn per-statement recompile, specialized branches, parameterized dynamic SQL, PSP/OPPO theo version/compatibility, optimize-for/force plan nếu có bằng chứng. Không ép ngưỡng RPS hay một hint cho tất cả; đánh giá compile CPU và plan reuse.
- **Kiểm chứng:** thực chạy các phân khúc đại diện và ca biên với nhiều thứ tự/thời điểm, cùng semantics; xem p95/p99 nếu telemetry đủ, max/reads/grant/spill/CPU và compile cost.

Không clear toàn plan cache, force/clear plan riêng hoặc alter procedure khi chưa Owner duyệt; tránh thu thập tham số chứa bí mật.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-04, EXP-SQL-05, EXP-SQL-06, EXP-SQL-08, EXP-SQL-12 là nguồn tham khảo, không phải dữ kiện hiện tại.
