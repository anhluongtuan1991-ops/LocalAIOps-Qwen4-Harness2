---
name: ha-failover-and-double-proxy-migration
description: "Điều tra HA nhiều hop, chuyển proxy có khả năng quay lui, bulkhead và kiểm chứng capacity gateway trạng thái khi upstream gián đoạn."
---

# HA: phân vùng lỗi và đánh giá khả năng chịu tải

Xác định topology thực, health/route/sticky/ACL, downstream dependencies và tài nguyên chia sẻ. Đo từng hop để chứng minh nó thừa hoặc gây nghẽn; không mặc định bỏ HAProxy hoặc tách CPU khi chưa có căn cứ.

- **Proxy migration:** so sánh tính năng L4/L7, health check chủ động/thụ động, retry, session affinity, timeout, TLS, ACL và phiên bản/edition. Chỉ đề xuất chuyển nhóm phù hợp, giữ tuyến cũ có thể khôi phục, thử xác minh tính tương đương nghiệp vụ và capacity.
- **Stateful gateway:** dung lượng journal/queue = tốc độ vào × thời gian outage × kích thước lưu thực + overhead/headroom; xem cả peak, retry, backpressure, recovery drain rate, disk quota, heap/RSS, fd, backlog, lease và tính idempotency.
- **Bulkhead:** tách queue/pool/connection budget theo workload nếu tác vụ nặng làm nghẽn tác vụ tương tác; đảm bảo failover không dịch nghẽn sang thành phần chung.

Đo host thực và tải quan sát, phân biệt readiness với unit test. Không hứa downtime/rollback cố định. Không mô phỏng tải lớn trên production khi chưa có Owner duyệt phạm vi; báo giới hạn nếu chưa đủ chứng cứ.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-08, EXP-INFRA-13, EXP-INFRA-14, EXP-INFRA-16 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/haproxy_nginx_log_forensics.py.
