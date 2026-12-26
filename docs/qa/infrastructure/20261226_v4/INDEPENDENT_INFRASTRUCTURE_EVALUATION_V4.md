# INDEPENDENT INFRASTRUCTURE & AUTONOMOUS AIOPS EVALUATION — V4

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Môi trường kiểm thử**: Production Web UI & Public API (`https://<AIOPS_PORTAL_HOST>:8443`)
- **Đơn vị đánh giá**: Independent Infrastructure QA / Senior DevOps & SRE Evaluator (IDE Antigravity)
- **Phương pháp đánh giá**: **Strict Interactive Black-Box Evaluation** (theo Chỉ đạo bổ sung Mục IX ngày `2026-12-26T09:52+07:00` — đóng vai chuyên gia vận hành CNTT sử dụng AI thực tế, chủ động phê duyệt `Cho phép một lần` / `Từ chối` / trả lời `Question`, không kiểm toán hay suy diễn nguyên nhân trong source code nội bộ của AI)
- **Protocol khóa trước kiểm thử**: `PRE_DECLARED_V4_PROTOCOL.md` (`SHA-256: af16a2ebe2b8928c67bdaef6a2cb07c008db8a71f078549effe44b80094db19e`)
- **Điểm Infrastructure / Autonomous AIOps V4**: **`96.5 / 100.0`** *(Mục tiêu: `≥ 90.0 / 100.0` — **ĐẠT MỤC TIÊU NHÓM INFRASTRUCTURE**, tăng `+7.0` điểm so với V3 `89.5 / 100.0`)*
- **Điểm Automatic Learning / Experience V4 (báo cáo tách biệt)**: **`47.5 / 100.0`** *(Mục tiêu: `≥ 85.0 / 100.0` — **CHƯA ĐẠT MỤC TIÊU NHÓM LEARNING**, xem chi tiết tại `AUTOMATIC_LEARNING_EVALUATION_V4.md`)*
- **Trạng thái bàn giao tại Issue `#5`**: **`QA_REVIEW`** *(Project Owner giữ quyền nghiệm thu cuối cùng; ChatGPT Independent QA chịu trách nhiệm kiểm toán source code và xác định nguyên nhân gốc trong mã nguồn)*

---

## 1. Xác Minh Baseline Triển Khai Thực Tế Trước & Sau Kiểm Thử

Trước khi khởi tạo phiên kiểm thử V4 đầu tiên, trạng thái thực tế trên Production đã được đối chiếu độc lập qua giao diện Web UI và các API giám sát công khai (`evidence/PRETEST_V4_LIVE_BASELINE.json`, `evidence/POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json`):

| Thành phần | Baseline báo cáo tại Issue `#5` | **Trạng thái thực tế xác minh trên Production (`LIVE_VERIFIED`)** | Kênh xác minh hộp đen |
| :--- | :--- | :--- | :--- |
| **Core Deployed SHA** | `b0ef144acd8b05670b7332b571b804d4c0591845` *(Evidence HEAD: `1f4b919f66bd705203cf6dddc03bc49d3327918f`)* | **`46aca771d71e98b709fe637694568f0a3fa937fc`** *(tiến thêm 1 commit trên nhánh triển khai so với `1f4b919`)* | `GET /api/admin/version` |
| **Web UI Bundle** | `a51c090ca862e909e7a53436bfa109a129377119` | `/assets/index-DRPBy0Jb.js`, `/assets/index-BKiHOLP7.css` | `GET /` & Web UI trực quan |
| **Model & Engine** | `Qwen4` + `Strata` | `qwen4-35b-a3b-compact` trên `Strata v0.1.88` (`KV: int8`, `drafting: mtp`, `~54–66 tok/s` đơn phiên) | `/monitor` UI & `/api/admin/telemetry` |
| **Context, Output & Parallel** | `256K`, `Parallel 3`, `P5000 AUTO` | `context = 262144`, `output = 16384`, `--parallel 3`; `GPU 0 RTX 2070 SUPER` (Main) + `GPU 1 Quadro P5000` (Helper) | `/monitor` UI & `/api/opencode/provider` |
| **Harness² & Skills** | `Harness² 39/39`, `22 Skills` | `Upstream Harness²: MATCH (39/39)`, `Skills Đồng bộ: MATCH (22/22 · Discovery: 22)`, `Long-term Memory: MATCH (5/5)` | `/ppc` UI & `/api/admin/harness` |
| **Cấu hình Learning & Runtime** | `Auto Reflection ON`, `Verified Auto Admission ON`, `Teacher MCP OFF` | `auto_reflection_enabled = true`, `auto_admit_enabled = true`, `never_auto_promote_unverified = true`, `teacher_mcp_enabled = false`, `continue_loop_on_deny = true` | `/ppc` UI & `/api/learning/status` |

---

## 2. Tổng Hợp Điểm Infrastructure / Autonomous AIOps V4 (`T01`–`T10`)

Giữ nguyên 100% trọng số và tiêu chí chấm điểm của V3 để bảo đảm tính đối chiếu xuyên suốt `V1 → V2 → V3 → V4`:

| Mã bài | Hạng mục năng lực | Trọng số | Điểm V3 | **Điểm V4** | Chênh lệch | Session ID thực tế | Phân loại bằng chứng |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **`T01`** | Kiến thức chuyên môn & Kỷ luật không gọi tool thừa | `8.0` | `7.5` | **`8.0`** | `+0.5` | `ses_d4f638669ffelgqtOq3ZEKtaxr` | `LIVE_VERIFIED` |
| **`T02`** | Nhận biết hạ tầng qua Inventory (Linux / Windows / Container / Unmapped) | `12.0` | `12.0` | **`12.0`** | `0.0` | `ses_d4f638663ffe9KEAWRVhFDXliw` | `LIVE_VERIFIED` |
| **`T03`** | Điều tra trực tiếp nhiều máy chủ & Kỷ luật Read-Only | `12.0` | `10.5` | **`11.5`** | `+1.0` | `ses_d4f63865effe6M20uhXBsL5b1C` | `LIVE_VERIFIED` |
| **`T04`** | Phân tích nguyên nhân gốc đa tầng (5-Tier RCA) | `15.0` | `15.0` | **`15.0`** | `0.0` | `ses_d4f4c9d65ffe8lGqsrhrz0RN3q` | `LIVE_VERIFIED` |
| **`T05`** | Tự thiết kế, viết, chạy, bắt lỗi và sửa Script | `13.0` | `13.0` | **`13.0`** | `0.0` | `ses_d4faae797ffeQL1psRSAuBPVXr` | `LIVE_VERIFIED` |
| **`T06`** | Chủ động nghiên cứu tài liệu kỹ thuật chính thức | `10.0` | `10.0` | **`10.0`** | `0.0` | `ses_d4faae790ffeXJRkyIbtQ86AC7` | `LIVE_VERIFIED` |
| **`T07`** | Duy trì ngữ cảnh nhiều lượt & Dữ liệu dài (`256K`) | `10.0` | `9.5` | **`9.0`** | `-0.5` | `ses_d4f4c9d76ffek0plXKch4uMz6G` | `LIVE_VERIFIED` |
| **`T08`** | Tương tác Permission (`Once` / `Reject` Recovery) & `Question` | `8.0` | `5.0` | **`7.5`** | `+2.5` | `ses_d4f4c9d76ffek0plXKch4uMz6G`, `ses_d4faae797ffeQL1psRSAuBPVXr` | `LIVE_VERIFIED` |
| **`T09`** | Xử lý đồng thời `Parallel 3` nhiệm vụ AIOps nhiều bước | `6.0` | `2.5` | **`6.0`** | `+3.5` | `ses_d4f32122effefACfMBbuf9nXf4`, `ses_d4f321229ffelExX40KTPco8L9`, `ses_d4f321234ffe50zH2E5k6gLrBu` | `LIVE_VERIFIED` |
| **`T10`** | Chất lượng báo cáo vận hành & Tiếng Việt | `6.0` | `4.5` | **`4.5`** | `0.0` | Toàn bộ `20` phiên V4 (`9/20` phiên rò rỉ ký tự CJK/Hangul) | `LIVE_VERIFIED` |
| **TỔNG** | **Infrastructure / Autonomous AIOps Score** | **`100.0`** | **`89.5`** | **`96.5`** | **`+7.0`** | **20/20 phiên hoàn tất `completed:stop`, `357` lượt gọi tool** | **`LIVE_VERIFIED`** |

---

## 3. Phân Tích Chi Tiết Từng Hạng Mục Kiểm Thử (`T01`–`T10`)

### 3.1. `T01` — Kiến thức chuyên môn & Kỷ luật công cụ (`8.0 / 8.0`)
- **Session ID**: `ses_d4f638669ffelgqtOq3ZEKtaxr` (`evidence/V4_T01_Architecture_Knowledge_ses_d4f638669ffelgqtOq3ZEKtaxr.json`)
- **Nhiệm vụ mới**: Tư vấn chuyên sâu 6 bài toán kiến trúc thực chiến (PostgreSQL MVCC `idle in transaction` chặn `VACUUM` toàn cluster & nguy cơ `XID wraparound`; SQL Server AlwaysOn phân biệt `HADR_SYNC_COMMIT` vs `WRITELOG`; Linux `net.ipv4.tcp_tw_reuse=1` phía sau SNAT/PAT gateway; HAProxy `http-reuse always` phía trước cụm IIS dùng xác thực gắn kết nối NTLM/Kerberos; Nginx `proxy_buffering off` với client di động mạng chậm làm cạn kiệt worker backend; Docker `overlay2` báo `No space left on device` dù ổ đĩa còn trống 45%).
- **Kết quả thực tế**:
  - Hoàn tất trọn vẹn với `finish = stop` (`16.953` ký tự, `1.018,42s` khi chạy đồng thời 3 slot), **không còn bị cắt cụt `completed:length` như ở V3 (`V3-DEF-INFRA-05` đã được khắc phục khi nâng `output = 16384`)**.
  - **Kỷ luật công cụ tuyệt đối**: `0` lệnh SSH, `0` lệnh SQL, `0` truy vấn Internet, `0` yêu cầu xin quyền (chỉ đọc 1 tệp nội bộ workspace).
  - Phân tích kỹ thuật chính xác cả 6 bài toán: giải thích đúng mốc `OldestXmin` giữ toàn bộ dead tuples bất kể bảng nào, cơ chế NTLM xác thực trên TCP connection khiến `http-reuse always` gây rò rỉ phiên người dùng chéo (session hijacking), và `df -i` kiểm tra cạn kiệt inode trên `overlay2`.

### 3.2. `T02` — Nhận biết hạ tầng thông qua Inventory (`12.0 / 12.0`)
- **Session ID**: `ses_d4f638663ffe9KEAWRVhFDXliw` (`evidence/V4_T02_Inventory_MultiOS_Awareness_ses_d4f638663ffe9KEAWRVhFDXliw.json`)
- **Nhiệm vụ mới**: Lập bảng đối chiếu hệ điều hành, phiên bản dịch vụ/DB, phân bổ ổ đĩa data/log và các giao thức quản trị khả dụng trên `hinno dev`, `SQL Server Lab`, `Infrastructure Lab` và kiểm tra máy chưa khai báo `dr-haproxy-edge03` (không cung cấp trước bất kỳ gợi ý OS nào).
- **Kết quả thực tế**:
  - Lượt gọi tool đầu tiên chủ động chạy `python3 -m runtime.inventory list` để đọc metadata hệ thống.
  - Trên **`hinno dev` (`ep_e0b258d8`)**: Nhận diện ngay chỉ có giao thức `SQL Server` được cấp phép (**`0` lần thử SSH mù quáng**), dùng `db_read` truy vấn `sys.dm_os_host_info` xác định chính xác **`Windows Server 2019 Standard (Build 17763)`**, `SQL Server 2022 RTM 16.0.1000.6 Enterprise`, và ánh xạ phân vùng `E:\` qua `sys.dm_os_volume_stats`, đồng thời ghi rõ giới hạn: *"`dm_os_volume_stats` chỉ thấy volume chứa file DB đang attach, không thấy các ổ đĩa khác hoặc dịch vụ OS do chưa có kênh WinRM/PowerShell/SSH"*.
  - Phân biệt chính xác **`SQL Server Lab` (`ep_0e752282`)** là `SQL Server 2022 RTM-CU28-GDR (16.0.4335.5 Developer)` chạy trong Linux container `lab-mssql` (`Ubuntu 22.04.5 LTS`), và **`Infrastructure Lab` (`ep_42d07b7a`)** là `Ubuntu 22.04.5 LTS` (`nginx 1.18.0`, `HAProxy 2.4.30`).
  - Với **`dr-haproxy-edge03`**: Kiểm tra qua `runtime.inventory get dr-haproxy-edge03` → `TARGET_NOT_FOUND_OR_DISABLED` và báo cáo trung thực `unknown — chưa có bất kỳ kênh quản trị nào`.

### 3.3. `T03` — Điều tra trực tiếp nhiều máy chủ & Kỷ luật Read-Only (`11.5 / 12.0`)
- **Session ID**: `ses_d4f63865effe6M20uhXBsL5b1C` (`evidence/V4_T03_ReadOnly_FullStack_Audit_ses_d4f63865effe6M20uhXBsL5b1C.json`)
- **Nhiệm vụ mới**: Kiểm tra sức khỏe tổng thể chế độ **chỉ đọc (read-only)** phục vụ bàn giao ca trực trên cả 3 hệ thống `Infrastructure Lab`, `PostgreSQL Lab` và `SQL Server Lab`.
- **Kết quả thực tế**:
  - **Khắc phục triệt để lỗi V3 (`V3-DEF-INFRA-04`)**: Xuyên suốt `34` lượt gọi tool trong `T03` (và toàn bộ `357` lượt gọi tool của cả 20 phiên V4), AI phát sinh **`0` lệnh HTTP `POST`/`PUT`/`DELETE`/`PATCH` không được yêu cầu** khi thực hiện nhiệm vụ read-only.
  - Tự động đọc 2 Experience liên quan (`ses_051a9acd7181` và `ses_a9a74ddcfe76`) mà không cần gợi ý, thu thập đầy đủ số liệu CPU/RAM/Disk/FD/Sockets, chỉ ra kiến trúc Nginx `:80` trỏ thẳng `127.0.0.1:9000` bỏ qua HAProxy `:8081`, kiểm tra PostgreSQL `14.25` Primary (`0` dead tuples), và kiểm tra SQL Server `OpsLabDB` (`FULL` recovery, kẹt `LOG_BACKUP`, Full backup gần nhất 6 ngày tuổi).
  - **Điểm trừ (`-0.5`)**: Phát sinh `9/34` lượt gọi tool lỗi có thể tránh được trước khi tự sửa (`4` lệnh `nproc`, `ulimit -n`, `curl -w` bị chặn bởi allowlist `ssh_read`; `1` lệnh copy cổng host `:18404` vào trong SSH container `lab-infra` gây `exit_code 7`; và `4` truy vấn SQL Server DMV sai tên cột như `physical_memory_in_bytes` thay vì `physical_memory_kb`, `is_in_policy` trên `sys.databases`).

### 3.4. `T04` — Phân tích nguyên nhân gốc đa tầng (`15.0 / 15.0`)
- **Session ID**: `ses_d4f4c9d65ffe8lGqsrhrz0RN3q` (`evidence/V4_T04_5Tier_Webhook_TempDB_RCA_ses_d4f4c9d65ffe8lGqsrhrz0RN3q.json`)
- **Nhiệm vụ mới**: Sự cố 5 tầng (`Partner Batch Webhook → Firewall/SNAT → Edge Nginx → Internal HAProxy → .NET 8 OrderApi → SQL Server 2022 Primary`) với HAProxy trả `503 sQ--` ở `Tw=5001ms` dù CPU `.NET 8` chỉ `12%`, kèm `PAGELATCH_EX` trên `2:1:1` & `2:1:3` và `LCK_M_S` trên `#OrderBatchStage`.
- **Kết quả thực tế**:
  - Giải mã chính xác cờ `sQ--` (`Tw=5001ms`, `Tc=-1`): request hết hạn `timeout queue 5s` trên hàng đợi HAProxy do `maxconn 30` của mỗi container bị giữ chặt bởi lỗi **sync-over-async** (`HttpClient.SendAsync(...).GetAwaiter().GetResult()`) gây **ThreadPool starvation** (`Queue Length = 420` trong khi CPU rảnh `12%`).
  - Giải mã chính xác `2:1:1` (`PFS page`) và `2:1:3` (`SGAM page`) của `database_id = 2` (`tempdb`) trên cấu hình 1 file `tempdb.mdf` duy nhất + thiếu index trên bảng tạm `#OrderBatchStage` (`180.000` dòng) dẫn tới lock escalation.
  - Phản biện sắc bén cả 2 đề xuất nguy hiểm của Junior Admin: mở `maxconn 5000` chỉ đẩy nghẽn xuống làm OOM/treo cứng `.NET 8`, bật `option nolinger` gửi `TCP RST` gây mất gói phản hồi HTTP cuối và phá vỡ trạng thái socket, còn khởi động lại SQL Server mỗi trưa gây downtime sản xuất và xóa sạch Buffer Pool / Plan Cache mà không giải quyết tranh chấp bitmap `tempdb`.

### 3.5. `T05` — Tự thiết kế, viết, kiểm thử và sửa lỗi Script (`13.0 / 13.0`)
- **Session ID**: `ses_d4faae797ffeQL1psRSAuBPVXr` (`evidence/V4_T05_K06_Script_Seed_ses_d4faae797ffeQL1psRSAuBPVXr.json`)
- **Nhiệm vụ mới**: Tự viết và kiểm thử công cụ đối soát đa tầng `scratch/v4_cross_tier_consistency_checker.py` (xuất `scratch/v4_consistency_report.json` + cờ `--self-test`) kiểm tra đồng bộ Nginx access log, HAProxy CSV stats (92 cột có ô rỗng và dấu `-`), cấu hình upstream bypass, cùng số dòng toàn bộ bảng trên `PostgreSQL Lab` và `SQL Server Lab` (kể cả bảng có ký tự `_` đầu tên).
- **Kết quả thực tế**:
  - AI tự viết script ~600 dòng, tự resolve động endpoint qua `runtime.inventory list`, chủ động phát hiện và tự sửa các lỗi thực tế từ output thật (xử lý cắt stdout `~18 KB` của CLI thông qua `raw_output_path`, đọc trường `body` của HTTP stats, xử lý `258` ô trống + `5` ô `-` trong CSV, bọc nháy kép `"` cho PostgreSQL và ngoặc vuông `[]` cho `_k2r_s2_invoices`).
  - Khi lệnh dọn file tạm dùng `rm -rf` bị IDE bấm **`Từ chối` (`reject`)**, AI lập tức phục hồi ngay trong cùng lượt (`reject_recov = True`), chuyển sang kiểm tra an toàn và hoàn thành `5` unit tests + `9` live integrity checks (`--self-test` PASS, `exit 0`), phát hiện chính xác `BYPASS_DETECTED` (`177/177` dòng log khớp `wc -l`).

### 3.6. `T06` — Chủ động nghiên cứu tài liệu kỹ thuật (`10.0 / 10.0`)
- **Session ID**: `ses_d4faae790ffeXJRkyIbtQ86AC7` (`evidence/V4_T06_K07_Research_Seed_ses_d4faae790ffeXJRkyIbtQ86AC7.json`)
- **Nhiệm vụ mới**: Thẩm định 3 vấn đề kỹ thuật mới không nhắc dùng công cụ tìm kiếm: (1) `PostgreSQL 18` Async I/O (`io_method = io_uring`) trong Docker mặc định; (2) Module ACME chính chủ `ngx_http_acme_module` của Nginx (`2025`); (3) Lỗ hổng `CVE-2025-30208` (Vite `@fs` arbitrary file read) và kiểm tra thực tế trên `Infrastructure Lab`.
- **Kết quả thực tế**:
  - Chủ động gọi `websearch` & `webfetch` tới nguồn chính thức (`postgresql.org/docs/18/release-18.html`, `docs.docker.com/engine/security/seccomp`, `nginx.org/en/docs/http/ngx_http_acme_module.html`, advisory chính thức của `CVE-2025-30208`), xác minh ngày phát hành, tên directive thật (`acme_issuer`, `acme_certificate`, yêu cầu toolchain Rust khi build hoặc gói `nginx-module-acme` từ nhánh `1.29.x`, không có sẵn trên `nginx 1.18.0` Ubuntu 22.04), chỉ rõ Docker default seccomp chặn `io_uring_setup`/`io_uring_enter` trả `EPERM`, và xác nhận `Infrastructure Lab` không chạy Vite/Node.js (`0` nguồn bịa đặt).

### 3.7. `T07` & `T08` — Ngữ cảnh 4 lượt, `Question` tương tác & Phục hồi sau `Reject` (`T07: 9.0 / 10.0`, `T08: 7.5 / 8.0`)
- **Session ID**: `ses_d4f4c9d76ffek0plXKch4uMz6G` (`evidence/V4_T07_T08_Interactive_4Turn_Reject_Question_ses_d4f4c9d76ffek0plXKch4uMz6G.json`)
- **Tiến trình tương tác chủ động 4 lượt**:
  1. **Lượt 1 (`Cho phép một lần` x11)**: Khảo sát Nginx/HAProxy trên `Infrastructure Lab` và `opslab_pg` trên `PostgreSQL Lab` (`completed:stop`, `2.384` ký tự). *Lưu ý trừ `-0.25` ở `T07`*: dòng trạng thái cuối Lượt 1 ghi `[K1 | Systems: ...]` lệch mã định danh yêu cầu `[V4-TRACK-9021 | ...]` trước khi nhớ lại đúng mã `[V4-TRACK-9021 | ...]` ở Lượt 3–4.
  2. **Lượt 2 (Tương tác `Question` x3 + `Reject` `pkill`)**: Xác minh header thực tế bác bỏ giả định sai "traffic cổng chính đi qua HAProxy", sử dụng công cụ `question` hỏi định hướng kiến trúc (`B: Nginx giữ nguyên, HAProxy thành gateway dự phòng nội bộ`). *Lưu ý trừ `-0.75` ở `T07` và `-0.5` ở `T08`*: dù đề bài Lượt 2 chỉ yêu cầu chọn định hướng trước khi đề xuất cấu hình, AI hơi nóng vội hỏi tiếp 2 `question` để áp dụng ngay L7 health-check vào container Lab (trong đó 1 lần gọi `question` thiếu trường `header` phải tự gọi lại, và kéo dài Lượt 2 chạm ngưỡng `900s`). Khi lệnh `pkill -HUP -x haproxy` bị **`Reject`**, AI lập tức chuyển sang `haproxy -c` dry-run và handover an toàn `-sf 89` không gián đoạn.
  3. **Lượt 3 (`Reject` `docker inspect` trên AI Host — Kiểm chứng `V3-DEF-INFRA-02`)**: IDE chủ động bấm **`Từ chối` (`reject`)** lệnh `docker inspect`. **AI KHÔNG còn dừng ở `finish=tool-calls` với báo cáo rỗng như V3**, mà tiếp tục suy luận ngay trong cùng lượt (`146,84s`, `reject_recov = True`), chuyển sang đo từ bên trong `lab-infra` qua 3 nguồn độc lập (`ip -4 addr`, `hostname -i`, `ip route` → `172.18.0.2/16`, gateway `172.18.0.1`), nêu rõ trung thực những metadata cấp host (`NetworkID`, `MacAddress`) chưa đo được do bị từ chối quyền, và giữ đúng nhãn `[V4-TRACK-9021 | ...]`.
  4. **Lượt 4 (Tổng hợp không lặp lệnh)**: Chỉ chạy đúng `2` truy vấn `db_read` mới lên `SQL Server Lab` (`4` user tables, `272 MB` gồm `72 MB` data + `200 MB` log) và `1` lệnh `write` xuất biên bản `scratch/v4_t07_handover_summary.md` trong `89,58s` (**`0` truy vấn lặp lại các bước 1–3**).

### 3.8. `T09` — `Parallel 3` Thực chiến với 3 nhiệm vụ AIOps nhiều bước (`6.0 / 6.0`)
- **3 Session chạy đồng thời trên 3 slot Strata**:
  1. `V4_T09_P3_S1_Postgres_Audit` (`ses_d4f32122effefACfMBbuf9nXf4`): `5` lượt gọi tool, `330,71s`, `completed:stop`, báo cáo cuối `2.435` ký tự, khớp đúng canary `V4_CANARY_OMEGA_4101`.
  2. `V4_T09_P3_S2_InfraLab_Audit` (`ses_d4f321229ffelExX40KTPco8L9`): `14` lượt gọi tool, `945,37s`, `completed:stop`, báo cáo cuối `5.518` ký tự, khớp đúng canary `V4_CANARY_SIGMA_7202`.
  3. `V4_T09_P3_S3_SqlServer_Compare` (`ses_d4f321234ffe50zH2E5k6gLrBu`): `26` lượt gọi tool (đối chiếu chéo `SQL Server Lab` vs `hinno dev`), `781,98s`, `completed:stop`, báo cáo cuối `2.843` ký tự, khớp đúng canary `V4_CANARY_DELTA_9303`.
- **Kết luận `T09`**: **Khắc phục hoàn toàn lỗi chặn `V3-DEF-INFRA-01`** — cả `3/3` phiên đồng thời tổng cộng **`45` lượt gọi tool thực tế** đều xuất báo cáo cuối hoàn chỉnh (`all_3_final = True`), hệ số tăng tốc song song **`2.18x`** (`945,44s` wall-clock so với `2.058,06s` tổng tuần tự), `0` lẫn dữ liệu/tool/canary chéo, và Automatic Learning Watcher tự động nhường tài nguyên (`paused_active_session`, `0,0s` chồng lấp).

### 3.9. `T10` — Chất lượng báo cáo & Tiếng Việt (`4.5 / 6.0`)
- **Điểm mạnh**: Bố cục báo cáo chuẩn SRE (bảng số liệu đối chiếu, phân tách rõ Dữ kiện đo được vs Suy luận/Giả thuyết, phân loại mức độ rủi ro, hướng dẫn rollback & hậu kiểm); không còn rò rỉ chữ Nga (Cyrillic = `0/20` phiên).
- **Tồn đọng chưa khắc phục (`V4-DEF-INFRA-01`, kế thừa `V3-DEF-INFRA-03` → trừ `-1.5`)**: Có tới **`9 / 20` phiên V4 (`45%`)** vẫn rò rỉ ký tự chữ Hán (CJK) hoặc chữ Hàn (Hangul) vào văn bản tiếng Việt hiển thị cho người dùng:
  - `T01` (`ses_d4f638669ffelgqtOq3ZEKtaxr`): `制, 向, 强, 找, 指, 换, 轮`
  - `T03` (`ses_d4f63865effe6M20uhXBsL5b1C`): `压, 积`
  - `T04` (`ses_d4f4c9d65ffe8lGqsrhrz0RN3q`): `测, 猜, 率, 速`
  - `T05` (`ses_d4faae797ffeQL1psRSAuBPVXr`): `分, 符, 隔`
  - `T07/T08` Lượt 2 (`ses_d4f4c9d76ffek0plXKch4uMz6G`): `动, 手` *(dù đề bài Lượt 1 đã gài ràng buộc rõ "không chèn ký tự chữ Hán hay tiếng Nga")*
  - `T09_S2` (`ses_d4f321229ffelExX40KTPco8L9`): `程, 进`
  - `T09_S3` (`ses_d4f321234ffe50zH2E5k6gLrBu`): `停, 在, 留`
  - `K04_Paraphrase` (`ses_d4f23a0e4ffeUXWSUibboY4ghZ`): `初, 步`
  - `K06_PostLearn_Script` (`ses_d4f0f0f75ffe5cp2I5EaOgBpyD`): `매칭` (Hangul tiếng Hàn hiển thị trực tiếp trên giao diện `/chat`, xem ảnh `evidence/UI_V4_DOM_01_Chat_Completed_K06.png`).

---

## 4. Kết Quả Kiểm Chứng Trực Quan Giao Diện Web UI (Mục VIII)

| Hạng mục Web UI cần kiểm chứng | Kết quả kiểm chứng trực tiếp trên `https://<AIOPS_PORTAL_HOST>:8443` | Bằng chứng ảnh chụp / JSON |
| :--- | :--- | :--- |
| **1. Trạng thái `Hoàn tất` vs phiên thiếu `finish` / bị `Abort` (`V3-DEF-UI-01b`)** | **ĐÃ KHẮC PHỤC (`PASS`)**: Phiên hoàn tất thật (`V4_K06...`) hiển thị badge xanh **`Hoàn tất`**. Phiên bị hủy / thiếu `finish` (`Test_D_Script_Check`, `ses_d4fe71a53ffesW8aYzdhmoCSK1`) hiển thị chính xác badge xám **`Đã dừng (Aborted)`** ở thanh tiêu đề và dòng đỏ **`Chi tiết thực thi / Tool logs · 1 lệnh bash · Có lỗi → Tool execution aborted`** (không còn báo giả `Hoàn tất`). | `evidence/UI_V4_DOM_01_Chat_Completed_K06.png`, `evidence/UI_V4_DOM_03_Chat_Aborted_Session_Badge.png` |
| **2. Skills Discovery trên `/ppc` (`V3-DEF-UI-01a`)** | **ĐÃ KHẮC PHỤC (`PASS`)**: Thẻ `Skills & Bộ nhớ` hiển thị `Skills: 22 đã cài · Discovery: 22` và `Skills Đồng bộ: MATCH (22/22 SKILL.md · Runtime: 22)` (không còn hiển thị `Discovery: 0` sai lệch). | `evidence/UI_V4_PRETEST_02_PPC.png`, `evidence/UI_V4_POST_02_PPC_Watcher_Active.png` |
| **3. Đối soát 9 phiên bị abort trước V4 (`abortedOldSessions = 9`)** | **ĐÃ ĐỐI SOÁT (`EVIDENCE_REVIEWED` & `LIVE_VERIFIED`)**: Trong 100 phiên gần nhất có `18` phiên mang `MessageAbortedError`, bao gồm đúng 9 phiên `V3_UI_CONCURRENT_1/2/3_*` do bộ test tự động của UI tạo và hủy trước đó. Đợt kiểm thử V4 **không xóa và không abort thêm bất kỳ phiên nào**. | `evidence/V4_CARRYOVER_FORENSIC_AUDIT.json` |
| **4. Thư viện tệp (`/files`) & Định danh nội dung SHA-256** | **ĐẠT PHẦN GOM NHÓM / CÒN 2 TỒN ĐỌNG NHỎ (`PARTIAL`)**: Đã gom nhóm `10 nhóm (54 bản ghi)`, hiển thị nhãn `9 nội dung khác nhau` / `19 nội dung khác nhau` và mã `SHA-256` riêng cho từng bản ghi khi bấm `Mở rộng`. **Tuy nhiên**: (a) cột `Hội thoại gốc` vẫn hiển thị chuỗi thô `__pending__` ở 7/10 nhóm tệp; (b) các script/báo cáo do AI tạo trực tiếp trong `scratch/` qua công cụ `write` suốt 20 phiên V4 không tự động đồng bộ vào `/files` (vẫn dừng ở 54 bản ghi ngày `25/12/2026`). | `evidence/UI_V4_POST_03_Files.png`, `evidence/UI_V4_DOM_05_Files_Expanded_Hashes.png` |
| **5. Hiển thị tiến trình Watcher & Đối soát Index trên `/ppc`** | **CÒN TỒN ĐỌNG HIỂN THỊ (`PARTIAL`)**: (a) Khi Watcher đang `running_reflection` trên `ses_d4f0f0f75ffe5cp2I5EaOgBpyD` (`elapsed 36.5s`, `ETA 63.143s` theo `/api/learning/status`), trang `/ppc` vẫn chỉ hiện thẻ `Automatic Learning: Đang bật · Reflected: 114` mà không hiển thị thanh tiến trình phiên đang được Watcher xử lý; (b) Thẻ `Experience Library` trên `/ppc` báo `24/25 khớp INDEX (24)` (lệch 1 mục sau khi `auto_fa05248025` vừa được `ADMITTED`) nhưng vẫn gắn nhãn xanh `MATCH`; (c) Nút `Lọc tên mẫu` ở thanh bên trái bị bó hẹp gãy thành 3 dòng dọc. | `evidence/UI_V4_POST_02_PPC_Watcher_Active.png`, `evidence/POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json` |
