# Tài liệu đọc sâu — ha-failover-and-double-proxy-migration

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/ha-failover-and-double-proxy-migration/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Suy luận chi tiết
- PA1/PA2 là một chiến lược case: tối ưu trên tuyến hiện tại, chuẩn bị route trực tiếp, giữ HAProxy nếu tính năng/kiến trúc bắt buộc. Nginx OSS/Plus/module và HAProxy có sự khác biệt theo version; đối chiếu active health check và session persistence thực. Không ép loại bỏ hop.
- `ss -tlpn`: LISTEN Recv-Q liên quan hàng đang chờ accept, Send-Q backlog biểu hiện theo nền tảng; đối chiếu somaxconn, SYN backlog, retransmits và drops. Không kết luận backlog=5 làm rớt SYN ngay nếu chưa đo.
- `free -m`, RSS/cgroup limits, JVM/DB memory config, host headroom, đĩa thực và quota. Heap cap không phải RSS; queue size phải tính overhead và drain rate lớn hơn tốc độ đến để phục hồi. Kiểm tra durable ack, lease timeout và retry an toàn.
- So sánh cùng cửa sổ traffic, route, status, p50/p95/p99 theo quy ước, socket, CPU/softIRQ; tải giảm không tự chứng minh tương đương. Nếu giữ đường cũ, xác minh config, session, data/schema và dependencies khi rollback.
- Thiết kế bulkhead theo nhu cầu, đừng tạo proxy sidecar nếu vẫn bottleneck trên backend chung; xác minh nodes còn lại đủ load khi cô lập.

Nguồn kinh nghiệm: EXP-INFRA-08, EXP-INFRA-13, EXP-INFRA-14, EXP-INFRA-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
