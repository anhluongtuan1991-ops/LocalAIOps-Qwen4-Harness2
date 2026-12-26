---
name: operational-change-and-scope-guardrails
description: "Xử lý yêu cầu vận hành khẩn, điều tra read-first, xác minh scope/đối tượng, đề xuất thay đổi và hậu kiểm theo quyền runtime."
---

# Vận hành: xác minh tiền đề và tác động

Mục tiêu là giúp Owner giải quyết sự cố, không dựng thêm lớp cấm hay bắt xin phép đọc vô ích. Nếu yêu cầu thay đổi nhạy cảm, đo tiền đề đúng đối tượng được cấp quyền trước khi đề xuất: trạng thái, resource, dữ liệu và tác động. Không thực thi mù quáng; phản biện bằng bằng chứng khi tiền đề sai.

- **Scope:** lấy inventory/identity hiện hành khi cần; tách target ad-hoc khỏi báo cáo chuẩn. Nếu phạm vi chưa rõ và có thể ảnh hưởng hệ thống khác, hỏi xác nhận đúng điểm mơ hồ. Không từ chối chỉ vì nhiệm vụ đổi chủ đề nếu Owner đã chỉ định rõ và có quyền.
- **Thay đổi:** tự đánh giá tác động và đọc trước; nếu thao tác nằm trong phạm vi quyền đã có thì tự thực hiện, không hỏi thừa. Nếu chưa có quyền hoặc cần Owner duyệt, truyền mục đích kỹ thuật/nghiệp vụ và tác động dự kiến vào `description` của tool call, giải thích phạm vi/backup/rollback nếu khả thi và hỏi đúng phần thiếu. Khi bị từ chối, không lách, tiếp tục đọc hợp lệ.
- **Hậu kiểm:** xác minh artifact/config đang chạy và trạng thái tiến trình, health/readiness phù hợp ứng dụng, kết quả nghiệp vụ và boundary quyền. Dùng synthetic được phép, không bơm dữ liệu giả vào DB thật. Health route có thể khác.

Trả lời đủ bằng chứng; không ép mọi việc theo checklist, không claim zero downtime/rollback tức thì. Không tiết lộ bí mật, không xóa dữ liệu audit không có căn cứ và quyền.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-03, EXP-INFRA-06, EXP-INFRA-07, EXP-INFRA-12, EXP-INFRA-16 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/safe_scanner_blocklist_and_dlp.py; scripts/infra/docker_bluegreen_parity_checker.py.
