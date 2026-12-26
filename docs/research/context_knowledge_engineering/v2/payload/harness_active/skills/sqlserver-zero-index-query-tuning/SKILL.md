---
name: sqlserver-zero-index-query-tuning
description: "Tối ưu T-SQL theo index hiện có, SARGability, pushdown/late materialization, query contract và kiểm định tương đương multiset."
---

# Zero-index: tối ưu đúng nghiệp vụ và bằng chứng

Áp dụng khi Owner có chính sách cấm/hạn chế index mới hoặc rewrite thích hợp. Đọc live definition, param/default/output, result sets, dependencies, types/collation, keys/indexes/constraints và plan. Không mặc định mọi query giảm 90% hoặc có thể cải thiện bằng rewrite.

- **Cast/seek:** chuẩn hóa kiểu theo column và contract; kiểm tra overflow, rounding, Unicode/truncation/collation và semantic comparison.
- **Giảm tập trung gian:** push predicate, key-first late materialization, APPLY TOP(1) có tie-break, temp stage khi thực sự lợi. CTE có thể được optimizer spool/inlined; không luôn chạy đúng n lần.
- **Tìm kiếm:** phân nhánh/UNION khi bảo toàn duplicate/order/priority. Short-circuit chỉ nếu nghiệp vụ cho phép ưu tiên; không bỏ match fallback chỉ vì nhánh indexed có kết quả.
- **Monotonic PK:** dùng cận ID chỉ khi chứng minh invariant hoặc biên late/backfill đúng cho toàn miền; ID tăng không đủ, thiếu bằng chứng thì giữ filter đủ.
- **Remote pushdown:** chọn endpoint và permission phù hợp, parameterized SQL; không dùng Linked Server/EXEC để lách db_read.

Kiểm tra syntax/compile thực sự (PARSEONLY chỉ parse), schema toàn result sets, dữ liệu tương đương kể cả multiplicity/NULL/precision/ordering và side effects trong phạm vi được phép. So sánh CPU/reads/time/grant/compile/tempdb same workload. Owner duyệt thay đổi code/schema/ghi; bản cũ sai nghiệp vụ phải nêu rõ, không tự đổi contract.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill bằng công cụ read, theo đường dẫn native skill. Teacher EXP-SQL-02, EXP-SQL-03, EXP-SQL-04, EXP-SQL-05, EXP-SQL-06, EXP-SQL-09, EXP-SQL-12, EXP-SQL-17 là nguồn tham khảo, không phải dữ kiện hiện tại.
