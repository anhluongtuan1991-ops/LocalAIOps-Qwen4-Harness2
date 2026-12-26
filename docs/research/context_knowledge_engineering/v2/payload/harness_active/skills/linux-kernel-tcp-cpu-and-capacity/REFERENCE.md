# Tài liệu đọc sâu — linux-kernel-tcp-cpu-and-capacity

Chuyển thể từ [Skill production gốc](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/skills/linux-kernel-tcp-cpu-and-capacity/SKILL.md). Bản gốc bảo toàn trong commit audit; các con số, ví dụ môi trường và biện pháp trong đó là lịch sử, không mặc định áp dụng. Tài liệu này chỉ hướng dẫn kỹ thuật; không cấp quyền mới. Nghiên cứu nội dung, chưa chạy thử Qwen4.

## Điều tra sâu
- `ss -s`, `ss -tan state time-wait` nhóm đúng local/remote, `sysctl net.ipv4.ip_local_port_range net.ipv4.ip_local_reserved_ports net.ipv4.tcp_tw_reuse net.ipv4.tcp_timestamps` đọc; namespace và địa chỉ nguồn ảnh hưởng capacity. Ước lượng port budget / tuổi TIME_WAIT chỉ là mô hình đơn giản, không phải ngưỡng RPS cứng.
- `tcp_tw_reuse` có giá trị/behavior khác theo kernel; documentation kernel hiện hành ghi default 2 (loopback only). Không bật 1 mặc định; kiểm tra timestamp/PAWS và protocol. `tcp_tw_recycle` đã bị loại khỏi Linux 4.12. Nginx upstream keepalive defaults thay đổi từ 1.29.7.
- `sysctl net.netfilter.nf_conntrack_count net.netfilter.nf_conntrack_max net.core.somaxconn`, kernel messages/metrics (nếu module có). SYN retry thời điểm phụ thuộc kernel và trạng thái; đừng suy nguyên nhân chỉ từ đúng 1/3/7s.
- `lscpu`, `nproc`, `uptime`, `ps -eo pid,ppid,pcpu,pmem,etime,args --sort=-pcpu` và metrics scheduler/cgroup. Kiểm tra số worker, cgroup quota, affinity/topology và softirq; validate CPU masks sau thay đổi VM.
- Trên proxy, tách DNS/TCP/TLS/TTFB với cùng đường đi; IIS app pool/queue/CLR/DB cần log/metric riêng. Không hứa sysctl không downtime hay worker reconnect trong mọi client.
Nguồn phiên bản: https://docs.kernel.org/networking/ip-sysctl.html ; https://nginx.org/en/docs/http/ngx_http_upstream_module.html

Nguồn kinh nghiệm: EXP-INFRA-05, EXP-INFRA-08, EXP-INFRA-11, EXP-INFRA-13.

**Bảo toàn nguồn:** khi tích hợp, bản gốc nguyên văn được lưu cạnh Skill dưới `SOURCE_ORIGINAL.md` (historical reference, đọc on-demand khi cần chi tiết chưa có ở đây; không phải chỉ dẫn mới hoặc quyền mới).
