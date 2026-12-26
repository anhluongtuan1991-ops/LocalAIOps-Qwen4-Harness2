# Tài liệu đọc sâu — sqlserver-index-and-statistics-architecture

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-index-and-statistics-architecture/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Khai thác dữ liệu
- sys.indexes, sys.index_columns, sys.columns, sys.partitions/sys.allocation_units: join đúng allocation_unit loại LOB/ROW_OVERFLOW/IN_ROW; tránh nhân số dòng khi sum. sys.dm_db_index_usage_stats và engine start_time / database lifecycle; xác minh scope replica, constraints/foreign key/unique, jobs hiếm trước đề xuất xóa.
- sys.stats + sys.dm_db_stats_properties nếu parser cho phép, histogram có thể dùng nguồn được cấp. sys.dm_db_index_physical_stats với object/index lọc, LIMITED/SAMPLED/DETAILED tùy nhu cầu. Trên readable secondary đọc DMV có lock và có thể ảnh hưởng REDO.
- Key order: equality trước range thường hữu ích nhưng không phổ quát; ORDER BY, phân phối, workload và index hiện có quyết định. Filtered index khả dụng phụ thuộc predicate implication, parameters, optimizer; không tuyên bố luôn phải RECOMPILE.
- Cân nhắc updates stats với sample phù hợp, không ép FULLSCAN khi không cần. Page density và scan workload quan trọng; maintenance làm log, lock, tempdb, AG queue. ONLINE, WAIT_AT_LOW_PRIORITY, RESUMABLE, MAXDOP, SORT_IN_TEMPDB phụ thuộc version/edition và thao tác; không áp ví dụ cũ.
- So sánh plan/counters trước sau theo cùng workload, cả reads/writes/locks, chi phí duy trì. Tránh rebuild/shrink định kỳ nếu không có lợi.

Nguồn kinh nghiệm: EXP-SQL-02, EXP-SQL-03, EXP-SQL-06, EXP-SQL-09, EXP-SQL-12.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
