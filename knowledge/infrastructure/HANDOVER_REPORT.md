# Báo Cáo Bàn Giao Tri Thức & Kinh Nghiệm Vận Hành Hạ Tầng (`HANDOVER_REPORT.md`)

- **Đơn vị thực hiện bàn giao**: `IDE Antigravity — Infrastructure / Reverse Proxy / Linux / SRE`
- **Kho lưu trữ đích**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Nhánh bàn giao**: `knowledge/teacher-infrastructure`
- **Phạm vi thư mục tác động duy nhất**: `knowledge/infrastructure/` (`0` chỉnh sửa đối với mã nguồn runtime, web UI, tests hay bất kỳ thư mục nào khác của dự án)
- **Trạng thái bàn giao cuối**: **`READY_FOR_INDEPENDENT_QA`** *(Chưa tự tuyên bố AI Local đã tiếp nhận, nạp hay học được kiến thức; không giả mạo kết quả Selection/Reflection của Harness²)*

---

## 1. Tổng Quan Khối Lượng Tài Sản Tri Thức Đã Hệ Thống Hóa & Bàn Giao

| Nhóm Tài Sản | Thư Mục | Số Lượng | Định Dạng & Mục Đích Tích Hợp |
| :--- | :--- | :---: | :--- |
| **Native OpenCode Skills** | `knowledge/infrastructure/skills/*/` | **`10` Skills** (`10` tệp `SKILL.md`) | Chuẩn YAML frontmatter (`name`, `description`) của OpenCode Native: dạy phương pháp suy luận dựa trên giả thuyết cạnh tranh, cách chọn công cụ kiểm chứng và ranh giới an toàn (không dùng kịch bản cứng thay thế suy luận). |
| **Long-Term Memory** | `knowledge/infrastructure/memory/` | **`3` Tài liệu** | Gồm `LongTermMEMORY.md` (tương thích trực tiếp bề mặt `Harness²`) + `2` tài liệu bất biến giao thức/nhân Linux & quy ước kiến trúc an toàn dài hạn (tuyệt đối không lưu trạng thái tức thời của máy chủ như sự thật vĩnh viễn). |
| **Candidate Experiences** | `knowledge/infrastructure/experience/` | **`16` Hồ sơ** (+ `1` `INDEX.md`) | Đủ 7 trường chuẩn (`Cue`, `Context`, `Hypotheses`, `Lesson`, `Evidence`, `Confidence`, `Limitations`), bao phủ cả các ca xử lý thành công, ca lỗi timeout công cụ, ca tác dụng phụ phải rollback và ca chặn triển khai `NO-GO`. |
| **Reusable Scripts & Suite** | `knowledge/infrastructure/scripts/` | **`7` Kịch bản** (`6` Python + `1` Bash) | Thuần thư viện chuẩn Python `3.10+` & POSIX/Bash, `100%` chỉ đọc / an toàn, kèm bộ kiểm thử tái lập `test_all_scripts.py` (`7/7 PASS`, `0.069s`). |
| **Technical References** | `knowledge/infrastructure/references/` | **`3` Tài liệu** | Nguồn chuẩn RFC/man-pages & ma trận phiên bản tương thích, hồ sơ quyền thực thi & bằng chứng test script, và sổ tay lệnh chẩn đoán nhanh `100%` chỉ đọc. |
| **Governance & Index** | `knowledge/infrastructure/` | **`2` Tài liệu** | `MANIFEST.md` (kiểm kê đầy đủ kèm `SHA-256`) và `HANDOVER_REPORT.md` (báo cáo phạm vi khảo sát, bằng chứng và rà soát bảo mật DLP). |

---

## 2. Báo Cáo Trung Thực Phạm Vi Nguồn Kiến Thức Đã Khảo Sát vs. Không Truy Cập

### 2.1. Các nguồn đã trực tiếp đọc, đối chiếu và trích xuất (Có bằng chứng xác thực)
1. **Workspace vận hành & phân tích cân bằng tải hiện tại (`Balance` workspace)**:
   - Bộ mã nguồn thu thập, chuẩn hóa, so sánh và xuất báo cáo đa máy chủ (`collectors/`, `processors/`, `reports/`, `scripts/`, đường ống tự động `run_daily_pipeline_v2.py`, kịch bản kiểm định khung byte `_analyze_gzip_chunks.py`, phân rã lỗi `breakdown_502.py`, `exact_502_servers.py`, `top_502_urls.py`).
   - Không gian phân tích chuyên sâu `observability_workspace/` gồm `18` báo cáo phân tích định lượng trong `03_analysis/` (`B1_5XX_ROOT_CAUSE_ANALYSIS.md`, `PHASE_A_FINAL_RECONCILIATION_REPORT.md`, `HAPROXY_TIMER_VALIDATION.md`, `NEGATIVE_CONCURRENCY_DIAGNOSTIC.md`, `DYNAMIC_FORM_BURST_ANALYSIS.md`, `PORTAL_ROUTING_MAP.md`, ...), `29` script chuẩn hóa/Sweep-Line/Fan-Out trong `06_scripts/` và khóa an toàn `99_audit/PRODUCTION_SAFETY_LOCK.md`.
   - Bộ hồ sơ điều tra thực chiến đã khử nhạy cảm (`WORK_BASED_INVESTIGATION_CASEBOOKS_V1.md`) và bộ `10` gói tri thức hiệu đính `v2.0.0` kèm trình kiểm thử tái lập (`TEACHER_NGINX_LINUX_PACKAGES_V2.md`, `verify_packages_v2_reproducible.py`).
2. **Lịch sử làm việc, báo cáo khảo sát và kịch bản xử lý sự cố thực tế trong vùng lưu trữ phiên của IDE (`brain/` & `scratch/`)**:
   - Toàn bộ chuỗi kịch bản chẩn đoán, khắc phục và hậu kiểm thực tế của phiên vận hành dài hạn hiện hành: xử lý cạn cổng ephemeral `TIME_WAIT` & `keepalive`, sửa lỗi `HTTP 421 Misdirected Request` do HTTP/2 coalescing, thu hồi `8` tiến trình `nginx: worker process is shutting down` trên VM `2 vCPU`, chuyển đổi hai giai đoạn `PA1 -> PA2` kèm tách `worker_cpu_affinity` trên máy đồng cư Nginx+HAProxy, thử nghiệm & rollback header `Clear-Site-Data` sang chính sách cache `0s HTML + 7d hashed assets`, đồng bộ thời gian `chrony` qua NTP nội bộ, và nhân bản HAProxy sidecar `5912/5915/5921` cho luồng tổng hợp PDF kèm sửa `logrotate` `su root syslog`.
   - Bộ `8` báo cáo khảo sát khối lượng công việc vận hành thực tế (`AI_OPERATIONAL_WORKLOAD_ASSESSMENT.md`, `REAL_WORLD_CASES.md`, `KNOWLEDGE_INVENTORY.md`, `SECURITY_REQUIREMENTS.md`, ...) và các báo cáo kiểm toán triển khai liên quan trong `brain/` (kiểm toán năng lực host cổng tích hợp TCP/MLLP & FHIR, đặc tả tích hợp SSO V2 / quy hoạch lưu trữ 3 ổ đĩa).
3. **Workspace dự án đồng cư Docker trên máy trạm (`AdroidManagerment/AGENTS.md`) & Bộ nhớ quy tắc vận hành bền vững cấp máy trạm**:
   - Đọc chỉ đọc các quy ước cô lập container đồng cư, quy tắc bảo vệ cổng PostgreSQL `5432`, phân biệt hai tên DB gần giống nhau và quy trình hậu kiểm `Liveness / Readiness / IDOR`, sau đó **trừu tượng hóa hoàn toàn và khử sạch 100% địa chỉ IP/thông tin định danh nội bộ**.
4. **Cấu trúc tích hợp đích của `LocalAIOps-Qwen4-Harness2` (trong bản clone cô lập)**:
   - Đọc chỉ đọc `README.md`, `runtime/harness_adapter.py`, `runtime/agent_loop.py` và mẫu `SKILL.md` / `LongTermMEMORY.md` / `EXPERIENCE.md` trong `docs/research/evidence/test2/` để bảo đảm định dạng bàn giao tương thích chuẩn xác với OpenCode Native và Google Harness².

### 2.2. Các nguồn KHÔNG truy cập hoặc chủ động loại trừ (Ghi nhận minh bạch, không giả định đã đọc toàn bộ)
1. **Không kết nối SSH/SQL trực tiếp vào bất kỳ máy chủ Production hoặc AI Server nào trong nhiệm vụ này**: Tuân thủ nghiêm ngặt Mục 6 của Chỉ thị Owner (không thay đổi Production, không kết nối/triển khai lên AI Server, không kích hoạt MCP/Learning/PPC).
2. **Không có `.git` history trên thư mục gốc của workspace phân tích cục bộ (`Balance`)**: Thư mục `Balance` trên ổ đĩa cục bộ không khởi tạo kho `.git` riêng (kiểm chứng `git log` trả `not a git repository`), nên phả hệ lịch sử được đối chiếu qua các thư mục `config_snapshots/` theo ngày, dấu thời gian tệp và lịch sử phiên làm việc `transcript.jsonl`.
3. **Các cuộc hội thoại lịch sử cũ nằm ngoài tệp tóm tắt/bản ghi cục bộ hoặc thuộc IDE chuyên trách SQL Server**: Trong `208` thư mục phiên của `brain/`, khảo sát tập trung vào phiên vận hành hạ tầng chính, các báo cáo kỹ thuật `.md` tiêu biểu và workspace hạ tầng được cấp quyền; không đọc sâu vào các workspace phát triển ứng dụng thuần túy không liên quan hạ tầng và không lấn sang nhánh bàn giao `knowledge/teacher-sqlserver` của IDE SQL Server.
4. **Nhật ký ngoại lệ nội bộ ứng dụng Windows IIS (`C# Stack Trace / Windows Event Viewer`) của chiến dịch `19,4 triệu` dòng log**: Như đã ghi nhận trung thực trong `B1_5XX_ROOT_CAUSE_ANALYSIS.md` và `EXP-INFRA-05`, workspace phân tích chỉ chứa log Nginx/HAProxy và mã nguồn định tuyến FE nên nguyên nhân ngoại lệ nội bộ của `0.00346%` lỗi `500` từ IIS vẫn giữ nguyên trạng thái `BLOCKED_BY_MISSING_EVIDENCE`.

---

## 3. Ánh Xạ Bằng Chứng Kiểm Chứng Cho Từng Nhóm Tri Thức Đã Bàn Giao

| Chủ đề tri thức bàn giao | Trạng thái bằng chứng | Tệp bàn giao tương ứng | Phương pháp kiểm chứng độc lập |
| :--- | :---: | :--- | :--- |
| Ngữ nghĩa `$uri` vs `$request_uri`, `geo`/`map`, WebView `Referer`, chống giả mạo `X-Forwarded-For` | **`VERIFIED`** | `nginx-reverse-proxy-diagnostics`, `EXP-INFRA-01` | Đối chiếu byte-size `access.log` + ma trận 5 ca `curl`. |
| Khung truyền `HTTP/1.1 chunked gzip` bị cắt cụt (`SH--`/`PH--`) & HAProxy `show errors` | **`VERIFIED`** | `haproxy-load-balancing-and-timers`, `EXP-INFRA-02`, `http11_chunked_gzip_inspector.py` | Raw TCP socket hex-chunk parser + `test_04` (`PASS`). |
| Cắt chuyển Docker Blue/Green 5 lớp, bảo vệ SQLite WAL & chống khóa nhầm IP nội bộ do Antivirus | **`VERIFIED`** | `docker-bluegreen-and-cotenant-safety`, `edge-security-scanner-and-dlp-governance`, `EXP-INFRA-03` | `docker_bluegreen_parity_checker.py` (`test_06`) & `safe_scanner_blocklist_and_dlp.py` (`test_07`). |
| Split-Horizon DNS / Hairpin NAT, `proxy_ssl_server_name` SNI, buffer OAuth 2 chiều & mã `444` | **`VERIFIED`** | `tls-dns-oauth-network-chain`, `EXP-INFRA-04` | Đo trong namespace container + bộ khử token header `>5 KB` (`test_07`). |
| Giải phẫu `19,4M` bản ghi HAProxy, Sweep-Line `0ms`-safe, bão SPA `N+1` & đối soát 3 cổng | **`VERIFIED`** *(phần IIS nội bộ: `BLOCKED_BY_MISSING_EVIDENCE`)* | `observability-burst-and-reconciliation`, `EXP-INFRA-05`, `haproxy_nginx_log_forensics.py` | `PHASE_A_FINAL_RECONCILIATION_REPORT` (`diff = 0`) + `test_01..03` (`PASS`). |
| Ma trận 4 nguyên nhân `ENOSPC` (`ext4` `5%` reserve, deleted-open FD, inode, block) & kỷ luật 3 ổ đĩa | **`VERIFIED`** | `linux-storage-vfs-and-systemd`, `EXP-INFRA-06`, `linux_storage_and_port_auditor.py` | Kiểm chứng thực tế giải phóng FD không downtime + `test_05` (`PASS`). |
| Cô lập đồng cư CentOS 7 + Docker, bẫy cổng `5432` & DB trùng tên gần giống, cổng DNAT ẩn | **`VERIFIED`** | `docker-bluegreen-and-cotenant-safety`, `EXP-INFRA-07`, `linux_storage_and_port_auditor.py` | Kiểm toán `docker ps` + `pg_database_size` + `test_05` (`PASS`). |
| Cạn `28.000+` cổng `TIME_WAIT` loopback, `keepalive`, `sysctl` `0s` downtime & DNS `+5000ms` | **`VERIFIED`** | `linux-kernel-tcp-cpu-and-capacity`, `EXP-INFRA-08` | Toán học `4-tuple` (`28.232 / 60s`) + đối chiếu `ss -tan state time-wait` trước/sau. |
| Phục hồi sau `PipeTimeout` quét log lớn, lỗi `timeout check 2s` HAProxy & `HTTP 421` HTTP/2 coalescing | **`VERIFIED`** | `EXP-INFRA-09`, `EXP-INFRA-10` | Stats CSV `<1s` + tái hiện `421` xác định bằng `curl --http2 -H "Host: ..."`. |
| Thu hồi `8` worker Nginx `shutting down` trên `2 vCPU`, rollback `Clear-Site-Data` & TTL `0s/7d` | **`VERIFIED`** | `EXP-INFRA-11`, `EXP-INFRA-12` | Đo `ps`/`docker stats` + hậu kiểm trực tiếp trên luồng đăng nhập WAN/iOS. |
| Chuyển đổi `PA1 -> PA2` bỏ hop loopback, tách CPU affinity, HAProxy sidecar PDF & `logrotate` `su` | **`VERIFIED`** | `ha-failover-and-double-proxy-migration`, `EXP-INFRA-13`, `EXP-INFRA-14` | Đối chiếu song song 3 cổng `5912/5915/5921`, cô lập node IIS `500` & `logrotate -d`. |
| Đồng bộ `chrony` qua AD NTP nội bộ, khóa `flock(2)` `9>&-`, kiểm toán `NO-GO` host & Scope Guard | **`VERIFIED`** | `operational-change-and-scope-guardrails`, `EXP-INFRA-15`, `EXP-INFRA-16`, `flock_safe_cron_wrapper.sh` | Kiểm chứng offset NTP `<2s`, chữ ký GPG RPM, `test_05` OFD lifecycle & biên bản host audit. |

---

## 4. Kết Quả Rà Soát Bảo Mật & Chống Thất Thoát Dữ Liệu (`DLP Security Audit`)

Toàn bộ các tệp bàn giao trong `knowledge/infrastructure/` đã được kiểm tra qua 3 lớp rà soát độc lập trước khi `git commit` và `git push`:

1. **Quét tự động bằng `safe_scanner_blocklist_and_dlp.py` & Biểu thức chính quy nghiêm ngặt trên toàn bộ `git diff --cached`**:
   - **`0` địa chỉ IP nội bộ thực tế của bệnh viện hoặc máy chủ Lab nội bộ**: Toàn bộ các dải mạng nội bộ thực tế đã được kiểm tra vắng mặt tuyệt đối (`0` kết quả khớp); mọi ví dụ minh họa chỉ dùng loopback chuẩn `127.0.0.1` hoặc các dải tài liệu chuẩn IANA RFC 5737 / RFC 2606 (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`, `93.184.216.34`, `*.example.org`, `*.example.internal`).
   - **`0` mật khẩu, khóa bí mật, private key, GitHub PAT, Fernet key, hay OAuth/JWT token thật**: Không có bất kỳ chuỗi xác thực nào xuất hiện trong tài liệu, script hay test fixtures.
   - **`0` dữ liệu bệnh nhân (PHI/PII), tên miền tổ chức thật hay nhật ký thô chưa làm sạch**.
2. **Kiểm soát Ranh giới Tệp & Git**:
   - Thực hiện trên bản clone độc lập ngoài workspace hiện tại (``<WORKSPACE_BALANCE>`` hoàn toàn không bị thay đổi).
   - `git status --porcelain` xác nhận `100%` tệp mới nằm gọn bên trong `knowledge/infrastructure/`; `0` tệp ngoài phạm vi bị chạm tới; toàn bộ tệp văn bản/script được chuẩn hóa kết thúc dòng `LF` tương thích chuẩn Linux; không có thư mục rác `__pycache__`.
3. **Tuân thủ Tuyệt đối Giới hạn Vận hành**:
   - `0` thay đổi trên máy chủ Production; `0` kết nối hay triển khai lên AI Server; `0` kích hoạt MCP, Learning hoặc vòng lặp PPC.
