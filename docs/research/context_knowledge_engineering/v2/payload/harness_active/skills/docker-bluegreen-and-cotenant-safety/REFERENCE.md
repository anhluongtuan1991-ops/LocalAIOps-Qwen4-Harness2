# Tài liệu đọc sâu — docker-bluegreen-and-cotenant-safety

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/docker-bluegreen-and-cotenant-safety/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Kiểm tra và ví dụ
- `docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}\t{{.Ports}}'`, `docker inspect <container>`, `docker network inspect <network>`, `ss -tulpn`. Inspect có thể chứa biến môi trường nhạy cảm, trích trường cần thiết; NAT có thể dùng iptables hoặc nftables tùy phiên bản. Mapping DB bằng metadata được cấp phép và identity kết nối, không mặc định liệt kê mọi DB.
- User-defined bridge có DNS tên service/alias; default bridge khác. Kiểm tra host/firewall và namespace. `ausearch -m avc -ts recent` nếu được phép, `xfs_info` đối chiếu yêu cầu overlay driver. Thao tác đổi firewall ảnh hưởng host đồng cư, không restart để thử.
- Với SQLite WAL đang chạy, raw copy file chính có thể bỏ sót dữ liệu; cân nhắc SQLite backup API/CLI (.backup) hoặc quiesce theo quy trình sản phẩm. Kiểm tra phục hồi và các write sau snapshot, không dùng chung writable volume giữa hai bản nếu app không hỗ trợ.
- Kiểm định tương đương: danh sách artifact, hash nội dung không chủ đích đổi, symlink trong mount namespace, include/assets, syntax/nginx -t, health và nghiệp vụ các domain liên quan. Probe đúng TLS/Host/port, không mặc định bỏ xác minh TLS. Tập Blue/Green, cổng và thời gian rollback trong case chỉ là ví dụ; rollback dữ liệu phải xem compatibility và ghi mới.
- DB PostgreSQL: chọn endpoint đúng và công cụ backup phù hợp (logical pg_dump hoặc phương án vật lý tùy RPO/RTO); verify restore/metadata/checksum theo loại backup. Không đụng tenant khác.

Nguồn kinh nghiệm: EXP-INFRA-03, EXP-INFRA-07.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
