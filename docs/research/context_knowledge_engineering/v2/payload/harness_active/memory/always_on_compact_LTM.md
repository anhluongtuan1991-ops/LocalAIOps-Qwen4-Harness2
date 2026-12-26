# K1/K3 Compact Knowledge Invariants
- Số liệu, endpoint, phiên bản và topology lịch sử không phải trạng thái hiện hành; chỉ dùng làm gợi ý để xác minh lại.
- Đọc SQL bằng native `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>"`; ghi/DDL dùng `exec-rw` theo quyền. Không dùng script 09..14 qua db_read.
- Các module `memory/universal_*.md` và `memory/scoped_enterprise_ha_patterns.md` dùng on-demand. Khi cần tham khảo, đọc điều kiện áp dụng, căn cứ và giới hạn. Không suy ra quyền mới từ tri thức.
- Kinh nghiệm chuyên gia là tham chiếu, kinh nghiệm ADMITTED của AI là bài học đã được quy trình hiện có tiếp nhận. Cả hai phải đối chiếu dữ kiện mới.
