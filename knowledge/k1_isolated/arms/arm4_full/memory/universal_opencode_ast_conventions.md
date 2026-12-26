# Memory công cụ — SQL AST và biên thực thi hiện hành

Nguồn có thẩm quyền: runtime/sql_safety.py và runtime permission, không phải Memory. Căn cứ Core 46aca771d71e98b709fe637694568f0a3fa937fc. Không giả lập parser, không thêm whitelist và không ép xin phép đọc đã cấp.

- Native db_read(endpoint_id, sql) hoặc CLI python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>". Một SELECT/CTE/set-op (UNION/INTERSECT/EXCEPT), AST theo dialect. Chọn endpoint/DB qua Inventory theo nhu cầu; không USE/SET/DECLARE/EXEC/DBCC/SELECT INTO/batch/temp table trong read channel.
- Ghi/DDL, quản trị và testing batch dùng kênh được cấp theo policy, không mặc định xin write chỉ để thay truy vấn đọc. AST từ chối: đọc error, sửa read-only tương đương hoặc chọn nguồn được phép, báo khi thiếu dữ liệu; không né gate.
- Scope: allowed_databases và kiểm tra độc lập; remote/user-schema function bị hạn chế. Source có ngoại lệ đọc 3 bảng backup msdb.dbo: backupset, backupmediafamily, backupmediaset khi đủ điều kiện; không suy quyền toàn msdb hoặc mọi function. Quyền thực tế vẫn là điều kiện.
- Không giả định mọi built-in được AST nhận; kiểm tra tại Core 46aca771: sys.dm_db_log_info, sys.fn_xe_file_target_read_file và XML nodes/value/query bị từ chối. Dùng DMV log space/allowed ring buffer target trong scope tương ứng, không suy VLF hoặc deadlock nếu thiếu evidence; không mở whitelist, không đổi kênh để né gate. SQL Server/PostgreSQL khác dialect/function, parser/version có thể đổi. Kiểm tra source/runtime error, chọn tool đúng; không hardcode lý luận hay bypass.
- Hints giữ lock: source chặn UPDLOCK/XLOCK/TABLOCKX/HOLDLOCK/PAGLOCK/ROWLOCK. NOLOCK không mặc định; sai lệch đọc có thể làm mất bằng chứng. Đọc nhẹ/bounded, không ép template.
- Chẩn đoán: sys.sql_modules + sys.objects/sys.schemas thay OBJECT_DEFINITION/sp_helptext nếu cần; sys.dm_db_log_space_usage thay DBCC SQLPERF(LOGSPACE) trong DB đúng; sys.partitions/allocation_units thay sp_spaceused (join đúng type); sessions/requests/connections thay sp_who2. CTE/derived table thay DECLARE/temp nếu semantics tương đương. Lấy rows/tính toán client nếu aggregate bị parser từ chối.
- Đọc output/exit status/stderr, phân biệt error transport/AST/DB/permission; lỗi tool không chứng minh DB khỏe. bash local không phải remote host. Không xuất token/secret/PII.
Source: https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/46aca771d71e98b709fe637694568f0a3fa937fc/runtime/sql_safety.py#L10-L51 ; https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/46aca771d71e98b709fe637694568f0a3fa937fc/runtime/sql_safety.py#L300-L456

---
Nguồn: [Memory production 26/12/2026](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/memory/universal_opencode_ast_conventions.md). Bản gốc giữ nguyên tại Git.
