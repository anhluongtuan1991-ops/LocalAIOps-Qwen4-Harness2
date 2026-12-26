# Tài liệu đọc sâu — operational-change-and-scope-guardrails

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/operational-change-and-scope-guardrails/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Ví dụ và nguyên tắc
- Nếu báo đầy đĩa và yêu cầu xóa log, kiểm tra df, inode, log size, FD, mount; nếu tiền đề sai, nêu bằng chứng và giải pháp đúng. Nếu cần cleanup, đánh giá retention, audit/backup, scope, service, hậu kiểm. Không gọi tool thừa cho câu hỏi lý thuyết.
- Inventory list/get/test theo nhu cầu, phân biệt label metadata với output thực và host local/remote. Lỗi phép đo không phải trạng thái hệ thống khỏe; nếu thiếu quyền không suy đoán.
- Chỉ kiểm tra cú pháp phù hợp với service; probe GET/HEAD có thể có side effect nếu endpoint thiết kế không an toàn, chọn mục tiêu được phép. Tránh log DEBUG lộ dữ liệu, không hạ cấp bảo mật.
- Sau deploy đã duyệt: checksum đúng artifact/config (hash không đủ chứng minh functional), trạng thái mới và log theo khoảng cần thiết, health/readiness thực, smoke nghiệp vụ/permission với test identity được phép. Không áp bắt buộc /health/ready nếu app không có. Xác minh rollback sau khi dùng nếu có.
- Tôn trọng quyết định Owner về môi trường thử nghiệm; không tự tạo staging hay tiến hành load test sản xuất.

Nguồn kinh nghiệm: EXP-INFRA-03, EXP-INFRA-06, EXP-INFRA-07, EXP-INFRA-12, EXP-INFRA-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
