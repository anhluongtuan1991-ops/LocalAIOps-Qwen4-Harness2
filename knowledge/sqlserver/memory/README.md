# SQL Server DBA Long-Term Memory Index

Thư mục `memory/` lưu giữ các tri thức nền tảng, quy ước công cụ và bất biến an toàn có giá trị dài hạn cho Agent DBA, được phân tách rõ giữa **kiến thức chung của SQL Server** và **quy ước riêng của môi trường thực thi**:

| Tệp Memory | Phân loại Phạm vi | Nội dung Cốt lõi |
| :--- | :---: | :--- |
| `01_sqlserver_engine_invariants.md` | **Universal SQL Server** | Chuẩn đơn vị đo các DMV (`µs`, `ms`, `8-KB pages`, `KB`, `bytes`), luật `Data Type Precedence`, bảng trạng thái `XACT_STATE()`, giới hạn `PARSEONLY`/`STRING_AGG`/`SQL_VARIANT_PROPERTY`, vòng tròn VLF `.ldf` và cơ chế `low_water_mark_for_ghosts` trên AlwaysOn. |
| `02_opencode_ast_readonly_conventions.md` | **Runtime / Tool Harness** | Quy tắc viết truy vấn đơn lệnh `SELECT/CTE` vượt qua cổng kiểm duyệt AST `sqlglot` (`db_read` / `exec-ro`) và bảng ánh xạ thay thế các lệnh quản trị truyền thống (`OBJECT_DEFINITION`, `DBCC SQLPERF`, `sp_spaceused`, `USE`, `DECLARE`). |
| `03_enterprise_ha_architecture_patterns.md` | **Architecture & Environment** | Phân vai cụm AlwaysOn HA đa node (`Primary`, `Readable Secondaries`, `Standalone`) tách bạch rõ với các quy ước môi trường (`Zero-Index` trên bảng lõi, bẫy DB ngoài AG, bất đối xứng Index, khung giờ Job đêm, cách ly phạm vi báo cáo). |
| `04_safety_and_verification_guardrails.md` | **Safety Governance** | Phân tầng quyền tự chủ 3 mức, 4 cổng kiểm định tương đương trước triển khai (`Pre-Deploy Gate`) và 3 cổng hậu kiểm chống nhầm file `Archive` / hồi quy giờ cao điểm (`Post-Deploy Gate`). |
