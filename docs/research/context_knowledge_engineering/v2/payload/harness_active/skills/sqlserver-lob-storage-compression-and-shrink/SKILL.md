---
name: sqlserver-lob-storage-compression-and-shrink
description: "Điều tra dung lượng IN_ROW/LOB/ROW_OVERFLOW, nén dữ liệu, file/free space, shrink có điều kiện, AG ghost watermark và tác động."
---

# SQL Server storage: giải thích dung lượng trước khi can thiệp

Phân biệt allocated file, used pages, free-inside, OS free, LOB/filegroup và log. Chọn metadata/DMV nhẹ theo đối tượng; không mặc định tỷ lệ LOB hoặc số log sinh ra. Biên AST xem `memory/universal_opencode_ast_conventions.md`.

- **LOB:** xác định kiểu cột, access pattern, retention, compression. COMPRESS có thể giảm text/JSON, đổi kiểu sang VARBINARY cần bảo toàn giá trị/encoding/API/index/search và CPU giải nén; PAGE compression không tự nén off-row LOB.
- **Di trú:** thiết kế bảo toàn schema, dữ liệu và writer/reader, concurrency, transaction, dependencies/permissions/HA, fallback và restore; view không đồng nghĩa trong suốt cho ghi/trigger/constraints; không đưa NOLOCK mặc định.
- **Thu hồi dung lượng:** xử lý nguyên nhân tăng trưởng/retention được duyệt trước; shrink chỉ khi thật cần trả OS và đủ điều kiện. Phân biệt data file với log VLF; kiểm tra ghost/version store/AG lag/snapshot, free space và tác động.
- **An toàn:** dọn/xóa, di trú, shrink/DDL đều có tác động; không tự chạy. Nhịp batch, log headroom, queue, thời gian, lock risk phải theo workload/RPO, không dùng số cố định.

Hậu kiểm dữ liệu, contract, latency, free space, log growth và AG. Không hứa giảm phần trăm hoặc thời gian rollback.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-09, EXP-SQL-10, EXP-SQL-16 là nguồn tham khảo, không phải dữ kiện hiện tại.
