# Tài liệu đọc sâu — sqlserver-zero-index-query-tuning

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-zero-index-query-tuning/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành.

## Phương pháp gốc được giới hạn điều kiện
- Z1 internal cast không đổi chữ ký: TRY_CONVERT có thể fail cho conversion bị cấm; kiểm thử null/overflow và round trip Unicode, đối chiếu collation/source semantics chứ không mặc định BIN2 thay thế comparison nghiệp vụ.
- Z2 lower bound trên clustered PK: chứng minh monotone time hoặc bounded lateness bằng invariant/dữ liệu; xử lý ID gap, backfill/updates, high/low và không bỏ dòng; sampling không chứng minh toàn miền. Không hứa 10–15 steps hoặc dưới 1 ms.
- Z3 filter parent rồi OUTER APPLY TOP(1) với deterministic tie-break/unique relationship; thay inner/left hoặc TOP có thể đổi số dòng, missing row và nullability. Join elimination tùy optimizer/constraints.
- Z4 CTE/temp stage: chọn theo actual plan, statistics, cost/tempdb, đúng type/PK; không dùng #temp trong single-statement db_read. Temp table PK chỉ hỗ trợ phía temp, không tạo index cho table chính.
- Z5 short-circuit/UNION khóa phải đúng priority và duplicate semantics; một giá trị có thể khớp nhiều cột/đối tượng. Nếu cần union đầy đủ, không bỏ fallback.
- Z6 remote query: parameterized execution chỉ trên đường được phép, không né scope; cân nhắc network, consistency, permissions.
- Z7 pagination/fetch key hẹp trước rồi retrieve LOB: giữ thứ tự toàn phần, consistency, lọc và join cardinality. Không chỉ so cost.
- Bất biến compile, multiset và isolation: `memory/universal_sqlserver_invariants.md`; xem khung deliverable bên dưới. Không thêm NOLOCK chỉ để test “nhanh”.

Nguồn kinh nghiệm: EXP-SQL-02, EXP-SQL-03, EXP-SQL-04, EXP-SQL-05, EXP-SQL-06, EXP-SQL-09, EXP-SQL-12, EXP-SQL-17.

## SP Optimization Deliverable — 4 phần (khi tác vụ tối ưu SP)
1. **RCA statement:** đúng DB/object/execution plan; trích batch và statement_start_offset/statement_end_offset (byte, -1 = hết batch; xem blocking REFERENCE), statement text, tham số/workload, conversion/CE/operator và bằng chứng reads/wait/runtime. Nếu chỉ có estimate, nói rõ.
2. **Bản vá T-SQL đề xuất:** diff/full SP theo yêu cầu, giữ tên và kiểu/default/OUTPUT tham số, return status, toàn bộ result sets (metadata, types/null/collation, ordering có contract, duplicates), transaction ownership/isolation/error/side effects; không tạo index khi chính sách zero-index, không tự deploy. Chứng minh bản vá xử lý đúng mechanism; dữ liệu lỗi phải được Owner quyết định nếu sửa nghiệp vụ.
3. **Before/After cùng workload:** cùng dữ liệu, version/config, params đại diện/skew, concurrency/cache state hợp lý và số lần chạy; ghi nguồn đo, timestamp, unit, số mẫu. Không xóa cache production để làm benchmark.
   
   | Metric | Before | After | Delta / ghi chú |
   |---|---:|---:|---|
   | Logical Reads (pages) | chưa đo | chưa đo | |
   | CPU (ms) | chưa đo | chưa đo | |
   | Elapsed (ms) | chưa đo | chưa đo | |
   | Memory Grant (KB, từng execution) | chưa đo | chưa đo | |
   | Spill (actual plan/event, pages hoặc bytes) | chưa đo | chưa đo | |

   Không tự điền số giả; nếu telemetry thiếu ghi N/A có lý do. Phân biệt actual/estimated, avg/max và units theo memory/universal_sqlserver_invariants.md. Không bắt mọi metric đều giảm.
4. **Kiểm định tương đương:** count, schema/result set và multiset per row (GROUP BY toàn bộ cột so được + COUNT_BIG hoặc so client typed records theo null/collation/precision đúng contract; LOB/noncomparable cần phương pháp lossless). Đối chiếu multiplicity từng giá trị, ordering nếu có contract, side effects và transaction sau chạy được duyệt; EXCEPT hai chiều + tổng count không đủ. Kiểm thử NULL, duplicate, biên ngày/kiểu/collation/param, lỗi và ties. PARSEONLY không xác minh binding/compile/runtime. Chỉ báo pass khi đã kiểm định, nếu chưa có môi trường hợp lệ thì ghi chưa đo/chưa nghiệm thu.

Đây là cấu trúc deliverable khi tối ưu Stored Procedure, không ép các câu hỏi kiến thức hoặc điều tra đơn giản theo mẫu.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
