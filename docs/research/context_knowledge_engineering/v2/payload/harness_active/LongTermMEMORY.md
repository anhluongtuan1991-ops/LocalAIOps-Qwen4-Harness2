# Bộ nhớ ngữ cảnh bền vững (không phải trạng thái live)
- Dữ kiện Lab cũ, phép đo và ví dụ truy vấn trước đây được lưu tại `memory/workspace_observations_20261226.md`; chỉ đọc khi liên quan.
- Mã ghi nhớ do người dùng yêu cầu: `CORE_SMOKE_42` (không phải dữ kiện đo). Giữ nguyên các ghi nhớ Owner bổ sung sau snapshot.

## K1/K3 Compact Knowledge Invariants
- Số liệu, endpoint, phiên bản và topology lịch sử không phải trạng thái hiện hành; chỉ dùng làm gợi ý để xác minh lại.
- Đọc SQL bằng native `db_read(endpoint_id, sql)` hoặc CLI `python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>"`; ghi/DDL dùng `exec-rw` theo quyền. Không dùng script 09..14 qua db_read.
- Các module `memory/universal_*.md` và `memory/scoped_enterprise_ha_patterns.md` dùng on-demand. Khi cần tham khảo, đọc điều kiện áp dụng, căn cứ và giới hạn. Không suy ra quyền mới từ tri thức.
- Kinh nghiệm chuyên gia là tham chiếu, kinh nghiệm ADMITTED của AI là bài học đã được quy trình hiện có tiếp nhận. Cả hai phải đối chiếu dữ kiện mới.
- Dùng danh mục Inventory và phép đo phù hợp để xác minh đối tượng hiện tại, không đoán ID, địa chỉ hay môi trường.

**Tra cứu nhanh Skill (gợi ý, không phải routing bắt buộc):** chọn theo bằng chứng; ở hàng có nhiều Skill, chọn tương ứng triệu chứng theo thứ tự hai cột, không bắt buộc đọc cả nhóm. Tác vụ đơn giản không cần gọi Skill.
| Triệu chứng / yêu cầu | Skill đọc đầu tiên |
|---|---|
| HTTP 502/504/421/444, rewrite, keepalive, JSON/upload, SPA | nginx-reverse-proxy-diagnostics |
| Tw/queue, timer, health check, batch proxy | haproxy-load-balancing-and-timers |
| DNS/NAT/TLS/OIDC/clock | tls-dns-oauth-network-chain |
| TCP port/conntrack/CPU/NUMA | linux-kernel-tcp-cpu-and-capacity |
| ENOSPC, df/du, deleted FD, systemd/flock | linux-storage-vfs-and-systemd |
| Container/NAT/volume, blue-green | docker-bluegreen-and-cotenant-safety |
| Failover, double proxy, capacity gateway | ha-failover-and-double-proxy-migration |
| CVE/WAF/scanner/DLP | edge-security-scanner-and-dlp-governance |
| Log burst/fan-out, percentile, đối soát | observability-burst-and-reconciliation |
| Scope, yêu cầu thay đổi khẩn, rollback | operational-change-and-scope-guardrails |
| SQL chậm chưa rõ / khóa / grant | sqlserver-triage-and-wait-stats / sqlserver-blocking-deadlock-and-transactions / sqlserver-memory-grant-and-buffer-pool |
| Plan/CE / index-stat / parameter skew | sqlserver-execution-plan-and-ce / sqlserver-index-and-statistics-architecture / sqlserver-parameter-sensitivity-and-plan-cache |
| Rewrite SP zero-index / lịch sử DMV-QS-XE | sqlserver-zero-index-query-tuning / sqlserver-query-store-dmv-and-xevents |
| TempDB/log/VLF / LOB/file/shrink | sqlserver-tempdb-and-transaction-log / sqlserver-lob-storage-compression-and-shrink |
| AG/replication / backup-restore/lỗi ghi | sqlserver-alwayson-ha-and-replication / sqlserver-backup-recovery-and-operational-safety |
