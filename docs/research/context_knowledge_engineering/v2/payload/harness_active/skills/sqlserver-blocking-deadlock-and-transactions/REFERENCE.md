# Tài liệu đọc sâu — sqlserver-blocking-deadlock-and-transactions

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-blocking-deadlock-and-transactions/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## Cách đo sâu
- sys.dm_exec_sessions left join requests, sys.dm_exec_connections most_recent_sql_handle, OUTER APPLY sys.dm_exec_sql_text / input_buffer nếu version/runtime cho phép. Offset byte của statement text chia 2 đối với nvarchar khi dùng SUBSTRING; dùng đúng last/active statement. Không claim text cuối cùng là statement giữ lock nếu chưa đủ evidence.
- Xây chain và cycle detection theo graph, tránh nhân bản task song song; đừng cắt ở level=15 rồi kết luận root nếu còn nhánh. blocking_session_id <=0 có nghĩa đặc biệt tùy version. sys.dm_tran_locks cùng DB/resource mapping, permissions; query metadata đúng DB.
- system_health ring_buffer hoặc event_file (retention, quyền và cost), xml_deadlock_report nếu còn; không bật trace toàn cục. Kiểm tra process-list, resource-list, victim; xử lý retry chỉ khi operation idempotent và semantics phù hợp.
- XACT_STATE 1 commit được, 0 không transaction, -1 chỉ rollback toàn bộ; read vẫn có thể được phép. Catch lưu lỗi, không ghi audit trong doomed transaction. Nếu procedure không sở hữu outer transaction, không tự commit/rollback toàn bộ khi chưa đúng contract; THROW để owner xử lý khi savepoint không khả thi.
- KILL có thể tốn rollback đáng kể tùy engine/ADR/workload; xem database_transaction_log_bytes_used và khả năng recovery, không hứa thời gian. NOLOCK có dirty/duplicate/missing reads, RCSI thay đổi isolation và version store; không default.

Nguồn kinh nghiệm: EXP-SQL-07, EXP-SQL-08, EXP-SQL-11, EXP-SQL-13.

## Mẫu read-only: chuỗi blocking, kể cả sleeping

Chạy ở DB đích đã được cấp quyền, cần quyền DMV tương ứng (SQL Server 2022+ có thể yêu cầu VIEW SERVER PERFORMANCE STATE). CTE lấy các cạnh chờ đang quan sát ở DB đích, rồi lấy cả session bị chặn lẫn blocker; LEFT JOIN requests giữ sleeping session. Đọc cột blocker theo từng request để lần tất cả nhánh đến SPID không còn cạnh dương. Không suy active request khác DB là root; nếu thiếu quyền, cạnh vượt scope, cycle, blocker âm hoặc kết quả bị cắt, báo chain chưa đầy đủ. Một mẫu chỉ là ảnh tức thời; đọc lại mục tiêu nếu biến động. Text chỉ lấy cho request ở DB đích, không khẳng định last batch của sleeping session là lệnh giữ lock. Chú ý SQL offsets tính byte UTF-16; collation BIN2 không SC giúp SUBSTRING đếm code units; không dùng kết quả đã rút gọn làm byte offset mới.

```sql
WITH wait_edges AS (
    SELECT session_id, request_id, blocking_session_id
    FROM sys.dm_exec_requests
    WHERE database_id = DB_ID() AND blocking_session_id > 0
), related AS (
    SELECT session_id FROM wait_edges
    UNION
    SELECT blocking_session_id FROM wait_edges
)
SELECT s.session_id, s.status AS session_status,
       s.open_transaction_count, s.database_id AS session_database_id,
       r.request_id, r.database_id AS request_database_id,
       r.blocking_session_id, r.wait_type, r.wait_time AS wait_ms,
       r.statement_start_offset, r.statement_end_offset,
       CASE WHEN r.database_id = DB_ID() AND r.statement_start_offset >= 0
            THEN SUBSTRING(t.text COLLATE Latin1_General_100_BIN2,
                r.statement_start_offset / 2 + 1,
                (CASE WHEN r.statement_end_offset = -1 THEN DATALENGTH(t.text)
                      ELSE r.statement_end_offset END - r.statement_start_offset) / 2 + 1)
       END AS current_statement
FROM related AS a
JOIN sys.dm_exec_sessions AS s ON s.session_id = a.session_id
LEFT JOIN sys.dm_exec_requests AS r ON r.session_id = s.session_id
OUTER APPLY sys.dm_exec_sql_text(
    CASE WHEN r.database_id = DB_ID() THEN r.sql_handle END
) AS t
ORDER BY s.session_id, r.request_id;
```

## Mẫu read-only: deadlock mới nhất từ system_health

Chỉ sử dụng khi quyền hiện tại cho phép quan sát XE **cấp instance**, không mặc định quyền đọc một DB cho phép lấy ring buffer toàn instance. Giữ target_data nguyên vẹn trong workspace được cấp quyền, không đưa graph/SQL text ngoài scope ra phản hồi. AST hiện tại chặn XML methods nodes/value/query và fn_xe_file_target_read_file; không đổi whitelist. Đọc đúng một target ring_buffer:

```sql
SELECT TOP (1) t.target_data
FROM sys.dm_xe_session_targets AS t
JOIN sys.dm_xe_sessions AS s ON s.address = t.event_session_address
WHERE s.name = N'system_health' AND t.target_name = N'ring_buffer';
```

TOP(1) giới hạn số target trả về, không giới hạn kích thước XML hoặc số event trong target; không poll liên tục. Sau khi lưu riêng giá trị XML target_data (không phải toàn JSON tool output) vào file UTF-8 trong workspace, ví dụ deadlocks.xml, thực hiện offline trên dữ liệu đã được phép quan sát. Mẫu Python sau lấy tối đa 5 event mới nhất theo UTC (chỉ xuất graph trong phạm vi được phép; khi DB-only hoặc graph cross-scope, dừng/che thông tin trước khi xuất). Nếu XML truncated/không đủ retention, không kết luận không có deadlock; báo coverage, dùng evidence đã được cấp quyền, không chuyển kênh để né AST.

```python
import sys
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

# Input: XML target_data nguyên vẹn đã lưu từ lần đọc được cấp phép.
root = ET.fromstring(Path(sys.argv[1]).read_bytes())
events = [e for e in root.findall("./event")
          if e.get("name") == "xml_deadlock_report" and e.get("timestamp")]
events.sort(key=lambda e: datetime.fromisoformat(e.get("timestamp").replace("Z", "+00:00")),
            reverse=True)
print("retained_deadlocks=", len(events), "ring_truncated=", root.get("truncated", "unknown"))
for e in events[:5]:
    print(e.get("timestamp"), ET.tostring(e, encoding="unicode"))
```

Nguồn: https://learn.microsoft.com/sql/relational-databases/sql-server-deadlocks-guide ; https://learn.microsoft.com/sql/relational-databases/extended-events/use-the-system-health-session

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
