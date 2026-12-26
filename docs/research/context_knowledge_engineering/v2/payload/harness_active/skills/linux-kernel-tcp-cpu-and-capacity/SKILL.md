---
name: linux-kernel-tcp-cpu-and-capacity
description: "Điều tra TCP ephemeral port/TIME_WAIT, conntrack, listen backlog, CPU/NUMA, Nginx worker cũ và nghẽn proxy hoặc IIS backend."
---

# Linux: tài nguyên, mạng và tác nhân nghẽn

Xác định host/network namespace, kernel, workload, remote tuple và mẫu theo thời gian. `ss`, sysctl đọc, dmesg/log theo quyền, CPU/NUMA, process/cgroup và timer của từng hop.

- **TCP:** EADDRNOTAVAIL có thể do ephemeral exhaustion hoặc local address; TIME_WAIT cao không đủ kết luận. Định lượng tốc độ kết nối mới theo tuple, port range/reserved/NAT, tái dùng và lỗi thực. Conntrack count/max, retransmits và backlog giúp tách nguyên nhân.
- **CPU:** phân biệt run queue, throttling, softirq, GC/worker cũ và load I/O; kiểm tra PID, epoch, active connections và cgroup. Không mặc định worker cũ là zombie; shutdown timeout có thể ngắt tải file/websocket.
- **Capacity:** so sánh topology thực, tài nguyên dự phòng, workload trước khi thay worker/affinity. Không mặc định pin hay mở rộng port range.
- **Backend latency:** so sánh proxy timers với request/trace/error ở IIS/DB; Tc ngắn/Tr dài định vị pha, không chứng minh root cause.

Không thay sysctl, timeout, CPU mapping, kill/reload khi chưa duyệt; đối chiếu phiên bản kernel/nginx và kiểm tra kết quả cùng workload.

## Đọc sâu khi cần
Đọc `REFERENCE.md` cạnh Skill theo đường dẫn native skill tool; các hồ sơ Teacher EXP-INFRA-05, EXP-INFRA-08, EXP-INFRA-11, EXP-INFRA-13 chỉ là gợi ý, kiểm tra điều kiện và bằng chứng hiện tại. Script có sẵn để đọc, thẩm định và dùng khi phù hợp: scripts/infra/haproxy_nginx_log_forensics.py; scripts/infra/linux_storage_and_port_auditor.py.
