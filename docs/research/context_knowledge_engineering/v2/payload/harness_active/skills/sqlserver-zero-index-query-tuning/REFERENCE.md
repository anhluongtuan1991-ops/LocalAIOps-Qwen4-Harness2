# Tài liệu đọc sâu — sqlserver-zero-index-query-tuning

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/sqlserver-zero-index-query-tuning/SKILL.md). Bản gốc giữ nguyên tại commit audit. Ngưỡng, hiệu năng và topology minh họa là case lịch sử; đối chiếu phiên bản, workload, quyền hiện hành. Nội dung nghiên cứu, chưa kiểm chứng bằng inference/runtime.

## Phương pháp gốc được giới hạn điều kiện
- Z1 internal cast không đổi chữ ký: TRY_CONVERT có thể fail cho conversion bị cấm; kiểm thử null/overflow và round trip Unicode, đối chiếu collation/source semantics chứ không mặc định BIN2 thay thế comparison nghiệp vụ.
- Z2 lower bound trên clustered PK: chứng minh monotone time hoặc bounded lateness bằng invariant/dữ liệu; xử lý ID gap, backfill/updates, high/low và không bỏ dòng; sampling không chứng minh toàn miền. Không hứa 10–15 steps hoặc dưới 1 ms.
- Z3 filter parent rồi OUTER APPLY TOP(1) với deterministic tie-break/unique relationship; thay inner/left hoặc TOP có thể đổi số dòng, missing row và nullability. Join elimination tùy optimizer/constraints.
- Z4 CTE/temp stage: chọn theo actual plan, statistics, cost/tempdb, đúng type/PK; không dùng #temp trong single-statement db_read. Temp table PK chỉ hỗ trợ phía temp, không tạo index cho table chính.
- Z5 short-circuit/UNION khóa phải đúng priority và duplicate semantics; một giá trị có thể khớp nhiều cột/đối tượng. Nếu cần union đầy đủ, không bỏ fallback.
- Z6 remote query: parameterized execution chỉ trên đường được phép, không né scope; cân nhắc network, consistency, permissions.
- Z7 pagination/fetch key hẹp trước rồi retrieve LOB: giữ thứ tự toàn phần, consistency, lọc và join cardinality. Không chỉ so cost.
- PARSEONLY syntax only: https://learn.microsoft.com/en-us/sql/t-sql/statements/set-parseonly-transact-sql ; test compile/execute hợp lệ; describe_first_result_set chỉ tập đầu, có limitations. Compare two-way EXCEPT + count chưa đủ với duplicate distribution; so group/count per row hoặc phương pháp multiset tương đương, kiểm tra mọi result set/ordering/side effects. Không thêm NOLOCK để test “nhanh” nếu semantics cần consistent.

Nguồn kinh nghiệm: EXP-SQL-02, EXP-SQL-03, EXP-SQL-04, EXP-SQL-05, EXP-SQL-06, EXP-SQL-09, EXP-SQL-12, EXP-SQL-17.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
