# Tài liệu đọc sâu — sqlserver-lob-storage-compression-and-shrink

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-lob-storage-compression-and-shrink/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Chi tiết và phản ví dụ
- sys.allocation_units với sys.partitions/sys.indexes/sys.filegroups, mapping container_id theo type; sys.database_files/dm_db_file_space_usage và metadata phù hợp. Không nhầm allocated/free/used; DBCC PAGE/GAM là kỹ thuật internals phụ thuộc version/format, cần quyền và đánh giá riêng, không giả định nếu parser chặn hay lấy số log chính xác từ extent map.
- Nén: COMPRESS/DECOMPRESS có từ SQL Server 2016, thử encoding/collation/null, kiểu, độ dài, lookup/search, CPU, backup/AG; view giải nén có thể không updatable, không tạo hoặc đổi tên table trước đánh giá dependencies, transactional cutover, concurrent changes. Kiểm tra schema bằng sys.columns/describe result set; không dùng SQL_VARIANT_PROPERTY cho MAX.
- Giải phóng dữ liệu phải theo retention/Owner và backup phục hồi; batch theo key, log throughput, lock escalation, AG send/redo, snapshot; deadlock priority thấp chỉ ảnh hưởng victim selection, không bảo đảm không ảnh hưởng user.
- Ghost watermark/long snapshot có thể ghim page cleanup dù redo queue thấp; kiểm tra DMV và cơ chế version hiện hành. Cỡ bước 3–4 GB, log 1.3–1.6 GB/GB, queue 16 MB, 15–20% cushion trong case cũ không phải quy luật. Dùng số đo live và giới hạn dừng.
- Shrink gây overhead/fragmentation/regrowth; tránh maintenance định kỳ; validate OS free, actual file occupancy, SLA, replica health theo mode commit, không bắt mọi replica SYNCHRONIZED nếu async.
Nguồn: https://learn.microsoft.com/sql/relational-databases/logs/manage-the-size-of-the-transaction-log-file

Nguồn kinh nghiệm: EXP-SQL-09, EXP-SQL-10, EXP-SQL-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
