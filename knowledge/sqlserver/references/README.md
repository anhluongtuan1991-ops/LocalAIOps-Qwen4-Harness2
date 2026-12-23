# SQL Server DBA Technical References Index

Thư mục `references/` cung cấp các tài liệu tra cứu kỹ thuật nền tảng phục vụ kiểm chứng số liệu, biến đổi T-SQL và hiểu sâu cơ chế nội tại của SQL Server Engine:

| Tệp Reference | Nội dung Tra cứu Cốt lõi |
| :--- | :--- |
| `01_dmv_units_and_wait_type_dictionary.md` | Bảng chuẩn hóa đơn vị đo của 14 DMV cốt lõi (`µs` vs `ms`, `8-KB pages` vs `KB` vs `bytes`) và cây quyết định chẩn đoán cho 16 nhóm Wait Types trọng yếu. |
| `02_zero_index_tsql_transformation_catalog.md` | Khuôn mẫu mã nguồn T-SQL tổng quát hóa và điều kiện biên cho 7 kỹ thuật tối ưu không tạo Index (`Z1` – `Z7`: Local Typed Cast + `BIN2`, Monotonic PK Binary Search, Filter-First `APPLY TOP (1)` + Join Elimination, `#Stage` PK, Index-First Short-Circuit, Remote `sp_executesql`, Late LOB Materialization). |
| `03_execution_plan_operators_and_warnings_guide.md` | 5 cạm bẫy đọc nhầm Execution Plan (`% Cost`, Residual Predicate dưới vỏ bọc `Seek`, `MemoryGrantInfo`, `ORDERED BACKWARD`, bug Scalar UDF Inlining RTM) và giải mã các thẻ `Plan Warnings` trong Showplan XML. |
| `04_sqlserver_ha_storage_and_recovery_internals.md` | Cơ chế bản đồ trang cấp phát `PFS/GAM` (`< 300 KB` X-Ray), tương tác giữa `LOB_DATA` với `low_water_mark_for_ghosts` trên AlwaysOn Readable Secondary, và sơ đồ cuộn vòng 2 nhịp VLF trên `.ldf`. |
