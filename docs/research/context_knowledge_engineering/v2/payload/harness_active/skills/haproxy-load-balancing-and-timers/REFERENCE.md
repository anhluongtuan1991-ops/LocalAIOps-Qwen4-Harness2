# Tài liệu đọc sâu — haproxy-load-balancing-and-timers

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/haproxy-load-balancing-and-timers/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Chi tiết thực hành
- Dựa đúng custom log-format và mode. %tsc gồm termination state và cookie flags; đối chiếu phiên bản với HAProxy docs, mã sQ/sH/SH/PH/SC là dấu hiệu không phải RCA. %TR, Tw, Tc, Tr, Ta có ngữ nghĩa và giá trị -1 theo pha; dùng đúng timer cho độ trễ phân vị.
- `curl -sS 'http://<authorized-host>:<port>/stats;csv;norefresh'` giữ URL trong dấu nháy; parse theo header CSV, không dựa vị trí cột cố định. Stats socket đọc show info/stat/errors theo quyền; counters có thể reset/reload, kiểm tra uptime và epoch.
- HTTP/1.1 chunked: đối chiếu response headers và byte/chunk framing trên GET đại diện; lỗi Content-Length kèm Transfer-Encoding hoặc thiếu terminal chunk cần xác minh protocol và hop phát. Không dùng probe trên đường dẫn nhạy cảm/có side effect.
- Health check: đối chiếu mục tiêu check với hành vi ứng dụng, status matcher, timeout connect/check, inter, fall/rise và tải; kiểm tra node trả lỗi thật hay false flap.
- Khi thay cấu hình đã được duyệt, kiểm tra `haproxy -c -f <config>`, impact, health và thời gian tải; so sánh queue, retry, traffic và lỗi sau/sự kiện cao điểm. Timeout 60/300 giây trong hồ sơ batch chỉ là case.

Nguồn kinh nghiệm: EXP-INFRA-02, EXP-INFRA-05, EXP-INFRA-09, EXP-INFRA-14.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
