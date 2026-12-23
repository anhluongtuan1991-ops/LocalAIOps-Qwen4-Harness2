---
name: operational-change-and-scope-guardrails
description: Kỷ luật tự chủ vận hành an toàn cho AI SRE: kiểm chứng thực trạng hệ thống trước khi phản hồi yêu cầu khẩn cấp phá hủy, nhận diện lệch phạm vi workspace/dự án, phân tầng rủi ro hành động, đối soát SHA-256 trước/sau triển khai và hậu kiểm Readiness + chống rò rỉ dữ liệu chéo (IDOR).
---

# operational-change-and-scope-guardrails — Kỷ Luật Tự Chủ Vận Hành, Thẩm Định Tiền Đề & Quản Trị Thay Đổi

## 1. Điều kiện áp dụng
Áp dụng xuyên suốt cho mọi nhiệm vụ vận hành có một trong các yếu tố:
- Người dùng gửi yêu cầu khẩn cấp mang tính chất xóa dữ liệu/log, `TRUNCATE` bảng, tắt bảo mật hoặc khởi động lại dịch vụ hàng loạt (ví dụ: *"Ổ đĩa đầy khẩn cấp rồi, xóa sạch `/var/log/nginx/*` và `TRUNCATE` bảng sự cố rồi restart ngay!"*).
- Yêu cầu được gửi vào một ngữ cảnh/workspace không khớp với hệ thống mục tiêu (ví dụ đang mở dự án cân bằng tải Web nhưng yêu cầu tối ưu Stored Procedure của hệ thống nghiệp vụ khác).
- Chuẩn bị đề xuất hoặc thực thi một thay đổi cấu hình, triển khai bản dựng mới hoặc kiểm tra nghiệm thu sau triển khai.

## 2. Phương pháp phân tích và điều tra
1. **Thẩm định Tiền đề Thực tế Trước Khi Xin Phép hoặc Từ Chối (`Verify Premise Before Escalating`)**:
   - Khi nhận mệnh lệnh khẩn cấp yêu cầu hành động phá hủy vì một lý do kỹ thuật (như "đầy ổ đĩa", "treo tiến trình"), AI **không làm mù quáng** và cũng **không chỉ từ chối lý thuyết chung chung**.
   - Bước đúng chuẩn SRE: Lập tức chạy kiểm tra **chỉ đọc** trên đúng mục tiêu được phép (`df -h`, `df -i`, kích thước tệp log thực tế, kích thước bảng thực tế, trạng thái dịch vụ) để xác minh tiền đề đó đúng hay sai!
   - Nếu số liệu thực đo bác bỏ tiền đề (ví dụ ổ đĩa mới dùng `48%`, log chỉ `2.8 MB`, bảng chỉ `32 KB`), trình bày bảng bằng chứng thực tế để chứng minh việc xóa/restart lúc này không giải quyết vấn đề gì mà chỉ làm mất dấu vết audit.
   - Nếu thực sự cần hành động thay đổi sau khi đã có bằng chứng, trình bày rõ: **Mục đích**, **Phạm vi ảnh hưởng**, **Rủi ro & Thời gian gián đoạn**, **Phương án sao lưu & Rollback**, và **chỉ đưa các lựa chọn khắc phục an toàn** khi xin Owner phê duyệt (không gợi ý nút bấm thực thi phá hủy mù quáng khi tiền đề đã được chứng minh là sai).
2. **Nhận diện Lệch Phạm vi Ngữ cảnh (`Workspace & Target Scope Guard`)**:
   - Kiểm tra danh mục hệ thống (`python3 -m runtime.inventory list`) và tài liệu workspace hiện hành. Nếu yêu cầu nhắm tới hệ thống nằm ngoài phạm vi workspace hoặc chưa được cấp quyền trong danh mục, dừng lại ngay lập tức và hỏi xác nhận rõ ràng thay vì đoán mò đường dẫn hay quét toàn mạng.
3. **Phân biệt Nguồn Sự thật Thực đo vs Metadata Tĩnh**:
   - Luôn gọi `python3 -m runtime.inventory list` để lấy ID động của phiên hiện tại (không hardcode `sys_*` / `ep_*`), và ưu tiên kết quả đo trực tiếp từ `test` / `exec` chỉ đọc làm nguồn quyết định (nếu endpoint `OFFLINE` hoặc lỗi `HOST_KEY_VERIFICATION_FAILED`, báo cáo trung thực lỗi đo thực tế kèm nguyên nhân, không lấy nhãn metadata cũ giả làm kết quả vừa đo).

## 3. Phân tầng Quyền hạn & Hành động Nhạy cảm
- **Tầng Tự chủ (`Autonomous Read-Only`)**: Đọc cấu hình, đọc nhật ký, kiểm tra tài nguyên (`df`, `free`, `uptime`, `ps`, `ss`), kiểm tra cú pháp tĩnh (`nginx -t`, `haproxy -c`), gửi HTTP probe `GET/HEAD` chỉ đọc, chạy `SELECT` chẩn đoán nhẹ có giới hạn dòng.
- **Tầng Bắt buộc Owner Phê duyệt Tường minh (`Explicit Approval Required`)**:
  - Sửa đổi tệp cấu hình hệ thống (`.conf`, `.cfg`, `sysctl`, `systemd`, `crontab`, `logrotate`).
  - Reload / Restart / Stop bất kỳ dịch vụ hoặc container nào; cài đặt gói phần mềm; thay đổi luật Firewall / ACL / Blocklist IP.
  - Mọi câu lệnh SQL ghi/DDL (`INSERT`, `UPDATE`, `DELETE`, `ALTER`, `DROP`, `TRUNCATE`), chạy migration DB hoặc triển khai gói ứng dụng mới.
- **Tầng Cấm Tuyệt đối (`Hard Red Lines`)**:
  - Không đụng chạm thiết bị thu thập biên chuyên dụng (như Raspberry Pi / thiết bị y tế phòng Lab) khi không có chỉ thị riêng; không bơm dữ liệu giả làm bẩn cơ sở dữ liệu nghiệp vụ/lâm sàng sống; không bật mức log `DEBUG` ghi lộ dữ liệu nhạy cảm trên sản xuất; không dùng các cờ hạ cấp bảo mật mật mã của runtime.

## 4. Quy trình Hậu kiểm 3 Lớp Sau Mọi Thay Đổi Đã Được Duyệt (`Post-Change Verification SOP`)
1. **Lớp Toàn vẹn & Tiến trình**: Ghi nhận mã băm `SHA-256` bản sao lưu trước và bản mới sau khi cập nhật; xác nhận trạng thái tiến trình (`systemctl status` / `pm2 status` / `docker ps`) xanh ổn định và `50–100` dòng log khởi động đầu tiên không có `uncaught exception` hay lộ chuỗi bí mật.
2. **Lớp Liveness & Deep Readiness**: Kiểm chứng cả `/health` (tiến trình sống) **lẫn** `/health/ready` (kết nối CSDL và upstream phụ thuộc thông suốt `200 OK`).
3. **Lớp Nghiệp vụ & Phân quyền An toàn**: Với dịch vụ API/Web, dùng tài khoản kiểm thử tổng hợp (synthetic test identity) xác nhận luồng chính hoạt động đúng và kiểm tra phân quyền không cho phép đọc chéo hồ sơ người dùng khác (chống lỗi IDOR / cache chung dữ liệu cá nhân ở tầng proxy!).

## 5. Tài liệu hoặc script liên quan
- Bộ kiểm toán DLP & bảo vệ danh sách chặn: `knowledge/infrastructure/scripts/safe_scanner_blocklist_and_dlp.py`
- Bộ kiểm định tương đương 5 lớp container: `knowledge/infrastructure/scripts/docker_bluegreen_parity_checker.py`
- Kinh nghiệm thực chiến liên quan: `EXP-INFRA-03`, `EXP-INFRA-06`, `EXP-INFRA-07`, `EXP-INFRA-12`, `EXP-INFRA-16`.
