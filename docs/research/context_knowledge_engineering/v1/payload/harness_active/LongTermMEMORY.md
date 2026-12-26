# Bộ nhớ ngữ cảnh bền vững (không phải trạng thái live)
- Dữ kiện Lab cũ, phép đo và ví dụ truy vấn trước đây được lưu tại `memory/workspace_observations_20261226.md`; chỉ đọc khi liên quan.
- Mã ghi nhớ do người dùng yêu cầu: `CORE_SMOKE_42` (không phải dữ kiện đo). Giữ nguyên các ghi nhớ Owner bổ sung sau snapshot.

## K1/K3 Compact Knowledge Invariants
- Số liệu, endpoint, phiên bản và topology lịch sử không phải trạng thái hiện hành; chỉ dùng làm gợi ý để xác minh lại.
- Đọc SQL bằng native `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>"`; ghi/DDL dùng `exec-rw` theo quyền. Không dùng script 09..14 qua db_read.
- Các module `memory/universal_*.md` và `memory/scoped_enterprise_ha_patterns.md` dùng on-demand. Khi cần tham khảo, đọc điều kiện áp dụng, căn cứ và giới hạn. Không suy ra quyền mới từ tri thức.
- Kinh nghiệm chuyên gia là tham chiếu, kinh nghiệm ADMITTED của AI là bài học đã được quy trình hiện có tiếp nhận. Cả hai phải đối chiếu dữ kiện mới.
- Dùng danh mục Inventory và phép đo phù hợp để xác minh đối tượng hiện tại, không đoán ID, địa chỉ hay môi trường.
