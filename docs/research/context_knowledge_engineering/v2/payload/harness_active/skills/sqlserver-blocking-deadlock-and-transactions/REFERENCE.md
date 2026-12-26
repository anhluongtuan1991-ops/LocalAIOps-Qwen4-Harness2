# Tài liệu đọc sâu — sqlserver-blocking-deadlock-and-transactions

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-blocking-deadlock-and-transactions/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Cách đo sâu
- sys.dm_exec_sessions left join requests, sys.dm_exec_connections most_recent_sql_handle, OUTER APPLY sys.dm_exec_sql_text / input_buffer nếu version/runtime cho phép. Offset byte của statement text chia 2 đối với nvarchar khi dùng SUBSTRING; dùng đúng last/active statement. Không claim text cuối cùng là statement giữ lock nếu chưa đủ evidence.
- Xây chain và cycle detection theo graph, tránh nhân bản task song song; đừng cắt ở level=15 rồi kết luận root nếu còn nhánh. blocking_session_id <=0 có nghĩa đặc biệt tùy version. sys.dm_tran_locks cùng DB/resource mapping, permissions; query metadata đúng DB.
- system_health ring_buffer hoặc event_file (retention, quyền và cost), xml_deadlock_report nếu còn; không bật trace toàn cục. Kiểm tra process-list, resource-list, victim; xử lý retry chỉ khi operation idempotent và semantics phù hợp.
- XACT_STATE 1 commit được, 0 không transaction, -1 chỉ rollback toàn bộ; read vẫn có thể được phép. Catch lưu lỗi, không ghi audit trong doomed transaction. Nếu procedure không sở hữu outer transaction, không tự commit/rollback toàn bộ khi chưa đúng contract; THROW để owner xử lý khi savepoint không khả thi.
- KILL có thể tốn rollback đáng kể tùy engine/ADR/workload; xem database_transaction_log_bytes_used và khả năng recovery, không hứa thời gian. NOLOCK có dirty/duplicate/missing reads, RCSI thay đổi isolation và version store; không default.

Nguồn kinh nghiệm: EXP-SQL-07, EXP-SQL-08, EXP-SQL-11, EXP-SQL-13.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
