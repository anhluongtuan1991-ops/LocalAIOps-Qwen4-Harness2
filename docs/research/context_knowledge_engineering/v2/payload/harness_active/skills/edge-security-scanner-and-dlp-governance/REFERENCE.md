# Tài liệu đọc sâu — edge-security-scanner-and-dlp-governance

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/edge-security-scanner-and-dlp-governance/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Kiểm tra chi tiết
- CVE: phiên bản package, binary/path và module chạy, build flags, vendor security advisory, backport; xác định cổng/vhost exposed trước khi kết luận. Không gửi dữ liệu nội bộ vào search.
- Kiểm tra IP nguồn trong access log, chain trusted proxy và SNAT. `ipaddress` có khác biệt phiên bản cho special-use; không thay chính sách bằng `is_private`/ `is_global` một mình. Chuẩn hóa IPv4-mapped, đối chiếu registry IANA + protected CIDR thực. Ngưỡng 60%/min requests trong case là tham số phân tích lịch sử, không mặc định khóa nguồn.
- Đối chiếu cả tử số và mẫu số, cửa sổ quan sát/cohort, tỷ lệ false positive. Danh sách đề xuất có lý do, scope và khả năng khôi phục. Có thể kiểm tra danh sách candidate bằng script gốc sau khi đọc code và đối chiếu phạm vi/khả năng parser; không dùng script như policy engine mặc định.
- Rà soát artifact dự kiến xuất: Authorization, cookies, OAuth code/token trong query/Location, URL có chữ ký, connection string, IP nội bộ, định danh. Làm sạch cả context và dữ liệu liên kết; kiểm tra thủ công ngoài công cụ tự động. Không commit bí mật.

Nguồn kinh nghiệm: EXP-INFRA-03, EXP-INFRA-04, EXP-INFRA-16.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
