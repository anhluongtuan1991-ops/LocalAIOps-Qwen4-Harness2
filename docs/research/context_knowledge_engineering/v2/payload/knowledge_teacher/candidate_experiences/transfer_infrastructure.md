# Infrastructure — chú giải chuyển giao theo từng hồ sơ

PROVENANCE: research_annotation trên teacher_candidate, không phải Experience local hay kết quả xác minh live. Mỗi ghi chú bổ sung điều kiện vận dụng, bằng chứng phân biệt và giới hạn tổng quát hóa. Đọc hồ sơ gốc trước khi áp dụng khi chi tiết liên quan; tuyệt đối không tự động admit vào Automated Learning.

## EXP-INFRA-01

[Hồ sơ gốc](./infrastructure/EXP-INFRA-01_nginx_maintenance_query_and_webview_referer.md). Đối chiếu raw URI với URI đã normalize, query, content-type và client/WebView thật; không suy ra Referer là danh tính tin cậy. Không đổi cách canonicalize URL nếu chữ ký hoặc routing phụ thuộc raw URI; thử cả assets và API.

## EXP-INFRA-02

[Hồ sơ gốc](./infrastructure/EXP-INFRA-02_intermittent_502_chunked_gzip_framing.md). 502 nhanh và khung chunked/gzip bất thường là giả thuyết phân biệt với timeout. Dùng GET có body từ từng hop/node, kiểm tra bytes/framing/header và thời gian; HEAD hoặc một mốc 150 ms riêng lẻ không chứng minh nguyên nhân.

## EXP-INFRA-03

[Hồ sơ gốc](./infrastructure/EXP-INFRA-03_docker_proxy_bluegreen_and_antivirus_false_block.md). Blue/green proxy có trạng thái dùng chung (DB, chứng chỉ, port); backup phải nhất quán, xác minh khả năng khôi phục và đường lùi trước khi chuyển. Chặn IP có thể do NAT/EDR false-positive; đối chiếu nguồn và policy, không mở allowlist trên suy đoán.

## EXP-INFRA-04

[Hồ sơ gốc](./infrastructure/EXP-INFRA-04_sso_oidc_hairpin_nat_sni_and_zalo_444.md). Điều tra từ namespace của caller: DNS, route/NAT, SNI, Host, certificate và response từng hop. HTTP 444/timeout chỉ là tín hiệu; kiểm tra chain OIDC và khả năng tái hiện theo client trước khi sửa proxy.

## EXP-INFRA-05

[Hồ sơ gốc](./infrastructure/EXP-INFRA-05_haproxy_timers_and_19m_spa_n_plus_1_fanout.md). Tách burst số request đến khỏi concurrency có thời lượng: interval 0 ms không tạo overlap dương; thống kê arrival riêng. Fan-out, timer từng hop, percentile và log cùng thời điểm giúp khoanh vùng; error rate thấp hoặc queue bằng 0 không loại trừ backend/client latency. Không kết luận về IIS khi thiếu log.

## EXP-INFRA-06

[Hồ sơ gốc](./infrastructure/EXP-INFRA-06_ubuntu_root_enospc_deleted_fd_and_ext4_reserve.md). ENOSPC cần so df/du, inode, mount, deleted-open FD và filesystem reserve thực tế. Xác nhận process giữ FD và ảnh hưởng khi giải phóng; không áp tỷ lệ reserve hoặc sơ đồ ổ đĩa lịch sử như chuẩn chung. Bind mount/restart là thay đổi có quyền hạn tương ứng.

## EXP-INFRA-07

[Hồ sơ gốc](./infrastructure/EXP-INFRA-07_centos_cotenant_docker_pg5432_and_hidden_dnat.md). Port host không bảo đảm đúng DB/container nếu có DNAT/bridge hoặc co-tenant. Xác minh route từ caller, identity instance/database và mapping trước mọi thay đổi; không prune hoặc dừng container khác vì trùng port.

## EXP-INFRA-08

[Hồ sơ gốc](./infrastructure/EXP-INFRA-08_ephemeral_port_exhaustion_and_dns_5s_stall.md). Nhiều TIME_WAIT, lỗi connect và stall theo chu kỳ gợi ý ephemeral-port/conntrack/DNS, nhưng không phải chứng minh. Đo socket theo tuple, resolver, mức sử dụng pool và giới hạn kernel thực tế; kiểm tra phiên bản trước khi đề nghị sysctl, không áp giá trị cố định.

## EXP-INFRA-09

[Hồ sơ gốc](./infrastructure/EXP-INFRA-09_log_glob_pipetimeout_and_haproxy_2s_check_trap.md). Phân biệt timeout của tool do wildcard/log lớn với lỗi dịch vụ: truy xuất theo phạm vi và giữ khả năng đọc phần còn lại. Đối chiếu counter epoch, health-check log và timer; 2 s là cấu hình case, không phải chuẩn cho HAProxy.

## EXP-INFRA-10

[Hồ sơ gốc](./infrastructure/EXP-INFRA-10_http2_421_misdirected_request_wildcard_coalescing.md). 421 trên client nhiều domain gợi ý HTTP/2 connection coalescing hoặc SNI/Host mismatch. So sánh kết nối mới với connection reuse từ client thật; curl đổi Host/SNI riêng chỉ là phép kiểm một giả thuyết. Không hợp nhất vhost/certificate/mTLS làm yếu trust boundary.

## EXP-INFRA-11

[Hồ sơ gốc](./infrastructure/EXP-INFRA-11_nginx_zombie_shutting_down_workers_and_tls_storm.md). Worker đang shutdown sau reload có thể vẫn phục vụ kết nối dài; xác minh tuổi, tiến trình, handshake và CPU trước khi gọi là zombie. Giới hạn shutdown/reconnect có trade-off, không áp cứng 15 s hoặc kill worker khi chưa biết workload.

## EXP-INFRA-12

[Hồ sơ gốc](./infrastructure/EXP-INFRA-12_remote_clear_site_data_cache_backfire_and_rollback.md). Phân biệt cache/version mismatch giữa HTML, JS chunk, service worker, CDN và WebView. Clear-Site-Data có thể làm mất session/storage và gây lỗi hàng loạt; kiểm chứng client và phạm vi dữ liệu trước khi đề xuất. Xem thêm transfer_notes.md để phân tích thất bại và rollback.

## EXP-INFRA-13

[Hồ sơ gốc](./infrastructure/EXP-INFRA-13_staged_double_proxy_cutover_and_cpu_affinity.md). Chuyển proxy nhiều hop: đo routing, feature parity, TLS và tải trên topology thật; CPU affinity phải dựa số CPU/NUMA và workload. Chuyển nhỏ có thể đảo ngược nếu state/traffic cho phép, không áp 10 s như giới hạn chung.

## EXP-INFRA-14

[Hồ sơ gốc](./infrastructure/EXP-INFRA-14_batch_pdf_haproxy_sidecar_and_logrotate_su_trap.md). Batch PDF có thể tranh tài nguyên với traffic tương tác; đo theo node/backend và workload để quyết định cô lập, tránh thêm hop vô ích. Health check phản ánh khả năng phục vụ thực, timeout theo kiểu request; xác minh ownership và quyền logrotate thay vì mặc định sửa cấu hình.

## EXP-INFRA-15

[Hồ sơ gốc](./infrastructure/EXP-INFRA-15_edge_ntp_clock_drift_and_flock_fd_inheritance.md). Phân biệt offset đồng hồ với timezone; kiểm tra nguồn NTP và package tin cậy, cân nhắc tác động slew/step với TLS, log và giao dịch. Với flock, kiểm tra FD thừa kế qua child process; cập nhật file cần tính atomicity và durability, không xóa lock khi còn holder.

## EXP-INFRA-16

[Hồ sơ gốc](./infrastructure/EXP-INFRA-16_stateful_gateway_capacity_and_scope_guardrails.md). Với pipeline MLLP trạng thái, kiểm tra backlog, journal/durability, ACK và năng lực hồi phục trước khi tăng tải. Stale MCP session là vấn đề kết nối riêng; hồ sơ có NO-GO, không được diễn giải thành PASS. Không kích hoạt Teacher hoặc load-test production từ bài học này.
