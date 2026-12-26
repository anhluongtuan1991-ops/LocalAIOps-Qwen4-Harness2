---
name: tls-dns-oauth-network-chain
description: "Điều tra chuỗi DNS/routing/NAT/TLS/SNI/NTP và OAuth2/OIDC/WebView qua reverse proxy; đo đúng namespace, bảo vệ token."
---

# DNS, TLS và xác thực qua nhiều hop

Xác định caller thực, namespace, endpoint, DNS answer, routes và protocol. Đo từ nơi lỗi xảy ra nếu có quyền; một curl từ máy khác không loại trừ lỗi hairpin/split DNS.

- **Định thời:** curl write-out values thường tích lũy từ đầu; tính phần DNS, TCP, TLS, first byte theo delta phù hợp (redirect/reuse/proxy có thể đổi ngữ nghĩa). Delay theo nhịp 5s/1s/3s chỉ là fingerprint, kiểm tra resolver/retry/version và trace trước kết luận.
- **TLS:** đối chiếu SNI, Host, cert/SAN, trust chain, protocol và config hiệu lực. Thiếu SNI/upstream verify là vấn đề khác nhau. Không bỏ kiểm tra chứng chỉ để “fix”. 421 có thể đúng khi coalescing/mTLS.
- **OIDC:** xem trạng thái/redirect, callback, nonce/state và header/cookie theo đúng hop. Request header/cookie quá lớn khác upstream response header quá lớn; đo độ dài đã khử dữ liệu và xem error log trước đề xuất buffer.
- **Thời gian:** kiểm tra NTP/Chrony source, offset và timezone; timezone hiển thị không sửa clock drift. Stepping clock có tác động, phải đánh giá.

Không log/chia sẻ Authorization, Cookie/Set-Cookie, URL token/Location có code. Dùng endpoint read-only/synthetic được phép, không gửi login thật hoặc kích hoạt khóa tài khoản. Thay DNS/TLS/clock/ACL theo phê duyệt.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-04, EXP-INFRA-08, EXP-INFRA-10, EXP-INFRA-11, EXP-INFRA-15 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/safe_scanner_blocklist_and_dlp.py.
