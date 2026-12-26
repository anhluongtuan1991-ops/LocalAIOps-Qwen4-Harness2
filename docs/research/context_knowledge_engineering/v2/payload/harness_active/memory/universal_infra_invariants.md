# Memory Infrastructure — cơ chế, điều kiện, đơn vị

Tri thức dùng khi cần; không phải state live, không cấp quyền. Đối chiếu config/version/đo đạc, không biến case thành quy luật.

## Proxy và giao thức
- Nginx: $request_uri URI gốc + args, $uri URI chuẩn hóa có thể đổi qua redirect. upstream connect/header/response time theo attempt; giá trị thiếu, nhiều attempt (comma/colon), retry/redirect và buffering cần tách khỏi request time tổng. Không suy retry count là client request count. proxy_set_header kế thừa all-or-none ở cấp phù hợp; đặt header theo trust/protocol. HTTP/2 coalescing có thể tạo 421 hợp lý với mTLS/vhost không tương thích. Đừng hạ bảo mật để đồng nhất vhost.
- Nginx upstream từ 1.29.7 chuyển default HTTP proxy sang HTTP/1.1 + keepalive mặc định; trước đó thường cần upstream keepalive pool, proxy_http_version 1.1 và Connection header phù hợp. Xác minh version/fork/effective config; proxy_set_header tại cấp con chỉ kế thừa toàn bộ cấp cha nếu không khai báo dòng nào tại cấp con. Worker/FD capacity khác việc bật reuse; upgrade WebSocket phải theo route/protocol. https://nginx.org/en/docs/http/ngx_http_upstream_module.html ; https://blog.nginx.org/blog/keep-alive-to-upstreams-is-now-default-in-nginx-1-29-7
- HAProxy: TR/Tw/Tc/Tr/Ta theo mode/version/log format; -1 là pha không đo hoàn thành, +Ta là logasap, termination state và node chỉ là evidence định vị pha. Queue thấp không loại trừ network/backend issue. Parse CSV theo header, counters theo epoch.
- curl time_namelookup/connect/appconnect/starttransfer thường tích lũy; dùng delta đúng phase, xem redirect, proxy, reuse. DNS 5s, TCP 1/3/7s là tín hiệu phụ thuộc resolver/kernel, không bằng chứng nguyên nhân. TLS SNI/Host/CA/clock riêng; clock offset khác timezone.

## Linux và lưu trữ
- VFS: unlink không bảo đảm block free nếu còn references; mount khác, quota, reserve, inode và accounting ảnh hưởng df/du. Ext4 reserve cấu hình được, không mặc định 5%. Xem filesystem và user thực.
- flock gắn open file description; child có thể giữ FD sau parent exit; đóng FD/CLOEXEC đúng thiết kế, không unlink file khóa đang dùng. Replace nguyên tử không đồng nghĩa bền vững khi mất điện; fsync file/directory nếu cần durability.
- TCP capacity theo tuple, namespace/range/NAT/reuse/backlog. TIME_WAIT hợp lệ; cạn ephemeral ports cần chứng cứ EADDRNOTAVAIL/port budget, conntrack/drops đo riêng. tcp_tw_reuse tùy version: https://docs.kernel.org/networking/ip-sysctl.html .

## Đo lường
- nearest_rank index ceil(q*N)-1 với 0<q<=1; linear_type7 h=(N-1)*q, nội suy; nêu mẫu, method, missing/retry. Max không phải p99.
- Sweep-line intervals [start,end): end trước start cùng timestamp; 0ms không duration, nếu tính instant arrivals thì định nghĩa 3-priority riêng; kiểm tra count/coverage. Streaming đầu vào không bảo đảm O(1) toàn thuật toán nếu sort hoặc nhóm.
- Giữ nguồn, time range, clock, parsing validity và reconciliation. Scope/endpoint/số liệu lịch sử phải xác minh live; log proxy không thay APM/DB trace.

---
Nguồn: [Memory production 26/12/2026](https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/blob/2f6a6df1069994aa075a07d4237c138474216c81/docs/audit/prompt_skills_snapshot/snapshots/raw/harness_active/memory/universal_infra_invariants.md). Bản gốc giữ nguyên tại Git.
