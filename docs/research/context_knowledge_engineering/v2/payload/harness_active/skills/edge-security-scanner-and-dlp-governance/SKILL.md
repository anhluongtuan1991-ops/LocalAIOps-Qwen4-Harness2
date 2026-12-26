---
name: edge-security-scanner-and-dlp-governance
description: "Kiểm toán CVE chỉ đọc, phân tích scanner/WAF và false positive NAT/EDR, đối chiếu IP tin cậy và bảo vệ dữ liệu khi xuất báo cáo."
---

# Bảo mật biên: kiểm chứng khả năng phơi nhiễm và tránh chặn nhầm

Xác minh binary/package đang chạy, distribution backport, feature/config và nguồn CVE chính thức; đừng kết luận chỉ dựa tag image hay số version rút gọn. Không thử exploit trên đích vận hành. Đánh giá exposure thực, phạm vi, ảnh hưởng và kế hoạch nâng cấp được duyệt.

- **Scanner:** xác minh log source, real IP qua trusted proxy, NAT/CDN/shared egress và hành vi trong ngữ cảnh. Số hit/ratio là tín hiệu, không đủ chứng minh một IP là attacker. Phân loại IPv4/IPv6 (IPv4-mapped), IP đặc biệt theo IANA và CIDR Owner quản lý. IP dùng chung hoặc protected là nhóm cần đánh giá riêng, không deny tự động.
- **False positive:** so sánh lưu lượng nghiệp vụ, endpoint scanner/EDR, thời điểm, baseline; cân nhắc biện pháp hạn chế chính xác hơn chặn toàn nguồn, Owner quyết định.
- **DLP:** loại bỏ dữ liệu nội bộ nhạy cảm, xác thực, token và PHI/PII trong log/header/query/Location/body/ảnh và artifact trước khi truy xuất ra ngoài; dùng quyền tối thiểu và nguồn tài liệu được phép.

Chỉ đề xuất ứng viên chặn với bằng chứng và tác động, không tự thay WAF/firewall. Không hạ cấp TLS hoặc vô hiệu hóa bộ lọc để thử.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-03, EXP-INFRA-04, EXP-INFRA-16 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/safe_scanner_blocklist_and_dlp.py.
