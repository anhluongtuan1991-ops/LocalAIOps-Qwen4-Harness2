# Tài liệu đọc sâu — tls-dns-oauth-network-chain

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/tls-dns-oauth-network-chain/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Chi tiết truy vết
- `getent hosts <name>`, resolver config/service discovery, routes, curl `-sS -o /dev/null -w 'http=%{http_code} dns=%{time_namelookup}s tcp=%{time_connect}s tls=%{time_appconnect}s ttfb=%{time_starttransfer}s total=%{time_total}s\n'` URL đã được phép. Giữ mã thoát và stderr. time_connect bao gồm DNS, time_appconnect bao gồm TCP/TLS; redirect, reused connection, proxy và DNS-over-HTTPS ảnh hưởng.
- `openssl s_client -connect <host>:443 -servername <name>` dùng kiểm tra chain/name với CA phù hợp; xem subject/issuer/dates/SAN chưa đủ chứng minh trust. `proxy_ssl_server_name`, `proxy_ssl_name` và verify theo version config thực, không tắt verify.
- 400/431/502 xem error cụ thể. Không mặc định bộ đệm 4x32k hoặc proxy buffer 16k; đo header, giới hạn và ảnh hưởng memory/security. Các query tracking có thể làm lệch rule URI; không bỏ lọc giá trị nhạy cảm. 444 là chủ động đóng socket, cần xác minh rule/hop.
- `timedatectl status`, `chronyc tracking`, `chronyc sources -v`; source nội bộ được phép, kiểm chứng độ tin cậy. Nếu cài package offline, verify từ nguồn được cấp; clock step/slew và timezone theo chính sách hệ thống.
- Tái kiểm chứng toàn callback bằng tài khoản kiểm thử nếu được phép; không gửi token ra ngoài.

Nguồn kinh nghiệm: EXP-INFRA-04, EXP-INFRA-08, EXP-INFRA-10, EXP-INFRA-11, EXP-INFRA-15.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
