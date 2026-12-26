# Memory theo môi trường — mô hình enterprise HA lịch sử

SCOPE: Teacher tổng hợp môi trường bệnh viện/doanh nghiệp đã ẩn danh. Không phải topology hiện hành, không mặc định Zero-Index hay giờ bảo trì cho mọi endpoint. Xác minh qua Inventory và dữ kiện được cấp quyền.

## Mô hình tham chiếu
- Primary OLTP của AG thường nhận ghi database thuộc AG; read/secondary routing tùy thiết kế. Rủi ro: long transactions, external calls, log growth, LOB storage. Đo role/DB membership thực.
- Readable secondary báo cáo/EMR có thể chịu memory grants, buffer churn, long snapshot, local disk jobs và redo blocking. Không suy tên node từ vai trò kinh doanh. Standalone/local DB trên secondary có thể ghi riêng.
- Portal/Identity/LIS/auxiliary có thể standalone hoặc AG riêng; backup/log retention, vendor audit table và capacity phải kiểm tra từng nơi. Không mặc định node/cụm case tồn tại production.

## Quy ước chỉ khi Owner xác nhận
- Zero-Index: nếu đúng chính sách đóng băng schema, ưu tiên rewrite giữ contract; không tự tạo index. Nếu khác, vẫn đánh giá chi phí/bằng chứng trước DDL.
- Non-AG drift: kiểm tra sys.databases/AG catalog, instance jobs/logins/linked servers cần quản trị riêng. Sửa Primary không đồng nghĩa mọi object trên nodes đồng bộ.
- Bảng sibling có thể index khác; kiểm tra schema/columns/index thực.
- Bảng app/vendor log khác file transaction log; giữ retention/phạm vi, không xóa bảng khi chỉ yêu cầu .ldf.
- Giờ backup/reindex, maintenance window/cutoff lấy từ schedule/Owner. 21:00–02:00/rạng sáng chủ nhật là ví dụ lịch sử.
- Báo cáo định kỳ chỉ theo canonical group đã xác định; target ad-hoc không tự nhập report. Xác minh thay đổi danh mục với Owner khi cần.
- Dữ kiện case là historical; đối chiếu version/topology, RPO/RTO, policy, workload, quyền. Chi tiết xem Skills chuyên biệt.

---
Nguồn: [Memory production 26/12/2026](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/memory/scoped_enterprise_ha_patterns.md). Bản gốc còn nguyên tại Git; bản này là research candidate, dùng on-demand, chưa kiểm chứng trực tiếp trên runtime.
