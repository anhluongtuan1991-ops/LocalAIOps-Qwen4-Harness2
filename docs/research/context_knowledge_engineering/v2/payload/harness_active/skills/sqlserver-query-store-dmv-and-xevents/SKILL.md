---
name: sqlserver-query-store-dmv-and-xevents
description: "Điều tra hồi cứu bằng Query Store, DMV delta/reset, XEvents và AST single-statement; xác minh số liệu thời gian, scope và overhead."
---

# SQL Server telemetry: thời gian, epoch và độ bao phủ

Chọn nguồn theo câu hỏi: requests/waits hiện thời, cache stats tích lũy, Query Store theo interval, XEvents hoặc collector theo sự kiện. Đối chiếu DB/instance/plan/statement, thời gian/offset UTC, version, reset và permission.

- **Delta:** so sánh cùng identity và cache epoch; nếu reset/recompile/row mất, new totals là phần sau reset (lower bound của kỳ), không phải đủ kỳ. Ghi coverage/missing, không báo chính xác khi dữ liệu bay hơi.
- **Query Store:** check capture mode/state/retention, execution type, intervals và active interval nhiều rows; dùng SUM(count_executions), weighted average, không cộng trung bình hay suy p99 từ max.
- **XEvents:** ưu tiên session sẵn có và filter phù hợp; đọc có giới hạn. Bật session mới thay đổi hệ thống, đánh giá overhead và duyệt. Không bật actual plan toàn cục.
- **AST:** native db_read/exec-ro single SELECT/CTE/set-op, dùng endpoint đúng; catalog/DMV thay batch/EXEC/DBCC. Một SELECT có thể vẫn đắt, parser không bảo đảm mọi chức năng được hỗ trợ. Không lách lỗi từ chối.

Đánh giá hậu kiểm release theo workload đại diện, child/parent attribution và thời gian, tránh double count. Không claim số liệu đủ khi chưa đọc toàn phạm vi.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-05, EXP-SQL-07, EXP-SQL-12, EXP-SQL-15, EXP-SQL-18 là nguồn tham khảo, không phải dữ kiện hiện tại.
