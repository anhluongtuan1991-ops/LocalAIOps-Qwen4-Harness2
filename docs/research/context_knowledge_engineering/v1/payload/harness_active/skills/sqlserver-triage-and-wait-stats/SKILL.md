---
name: sqlserver-triage-and-wait-stats
description: "Khoanh vùng SQL Server chậm/timeout/treo qua requests, wait hiện thời và delta, scheduler, memory grants, blocking, I/O, log/HA và observer overhead; phân biệt nạn nhân với tác nhân."
---

# SQL Server: điều tra nghẽn theo cơ chế

## Xác định điểm nghẽn thực tế
Không lấy một wait hoặc CPU làm kết luận. Xác nhận đúng instance, phạm vi DB, phiên bản, khoảng thời gian, workload và quyền DMV. Chọn truy vấn nhẹ theo dấu hiệu, đối chiếu trạng thái tức thời và trend/delta. Không giới hạn máy móc số truy vấn; không quét rộng chỉ vì có thể.

- **CPU:** scheduler runnable queue, CPU/elapsed và statement thực tế; CPU đa luồng có thể vượt elapsed. CXPACKET/CXCONSUMER chỉ là tín hiệu, không tự động hạ MAXDOP.
- **Memory grant:** RESOURCE_SEMAPHORE, waiter_count, requested/granted/used KB, grant holder; CPU thấp không loại trừ nghẽn nghiêm trọng.
- **Buffer/I/O:** PAGEIOLATCH, IO latency, PLE theo NUMA/trend, lệnh gây logical/physical reads; phân biệt storage chậm với cache churn. PLE 300s/60s và một ngưỡng latency không phải tiêu chuẩn phổ quát.
- **Blocking:** lần đến root blocker, kể cả sleeping có open transaction; phân biệt blocker với nạn nhân và kiểm tra chi phí chính truy vấn monitoring.
- **External/log/thread/HA:** PREEMPTIVE/CLR/OLEDB, WRITELOG/HADR_SYNC_COMMIT, THREADPOOL và scheduler queues; đối chiếu thành phần liên quan khi nằm trong scope.

## Bằng chứng
`sys.dm_exec_requests`, `sys.dm_exec_sessions`, `sys.dm_os_waiting_tasks`, `sys.dm_os_schedulers`, `sys.dm_exec_query_memory_grants`, `sys.dm_exec_query_resource_semaphores`, `sys.dm_os_wait_stats` tùy câu hỏi. Wait stats tích lũy có thể reset; lấy delta giữa các mẫu có cùng epoch hoặc dùng waits tức thời. Requests dùng ms; Query Stats/Query Store có nhiều cột tính µs, kiểm tra từng cột; granted_query_memory của requests tính trang 8 KB khác granted_memory_kb. Không suy từ TOP tổng lịch sử ra thủ phạm hiện tại khi chưa có căn cứ.

## Hành động
Native db_read/exec-ro tuân thủ một SELECT/CTE theo AST và quyền đích. Giảm overhead, không scan XML plan toàn cache khi máy đang nghẽn. Chỉ đề xuất can thiệp sau khi tìm được cơ chế và bằng chứng; kiểm chứng lại workload/latency/wait/throughput phù hợp, không yêu cầu mọi active request = 0. Không KILL, FREEPROCCACHE, restart hoặc change config khi chưa được Owner duyệt.

## Đọc sâu khi cần
`REFERENCE.md` cùng thư mục: ví dụ chẩn đoán, DMV, đơn vị. Khi đã khoanh vùng statement, cân nhắc skill sqlserver-execution-plan-and-ce hoặc skill chuyên biệt tương ứng. Teacher candidates: EXP-SQL-01/03/07/11/13/16/18.
