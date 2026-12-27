# INDEPENDENT INFRASTRUCTURE & AUTONOMOUS AIOPS EVALUATION — V5

- **Dự án**: `LocalAIOps-Qwen4-Harness2`
- **Môi trường kiểm thử**: Production Web UI (`https://<AIOPS_PORTAL_HOST>:8443`)
- **Đơn vị đánh giá**: Independent Infrastructure QA / Senior DevOps & SRE Evaluator (`IDE Infrastructure`)
- **Chỉ thị điều phối**: `Issue #5` — `#issuecomment-8109809647` & `#issuecomment-8093451250`
- **Protocol khóa cứng trước inference**: `PRE_DECLARED_V5_PROTOCOL.md` (`Raw Pre-Test SHA-256: c51ecc10de5a256a9144feaacf515f4825446c63009a6042368d08f77939d86d`)
- **Điểm Infrastructure / Autonomous AIOps V5**: **`96.0 / 100.0`** *(Mục tiêu: `≥ 90.0 / 100.0` — **ĐẠT MỤC TIÊU NHÓM INFRASTRUCTURE**, duy trì mặt bằng ổn định so với V4 `96.5 / 100.0`)*
- **Điểm Automatic Learning / Experience V5 (báo cáo tách biệt)**: **`32.5 / 100.0`** *(`46.0` điểm `BLOCKED` bởi lỗi `P0` `/ppc` React `500` chặn Owner Admission & lỗi Watcher `K02`, `4.0` điểm `K09 NOT_MEASURED`; Mục tiêu: `≥ 85.0 / 100.0` — **CHƯA ĐẠT / BLOCKED**, xem `AUTOMATIC_LEARNING_EVALUATION_V5.md`)*
- **Kết quả Golden Benchmark V2 bổ sung (`G04`–`G06`, không trộn điểm `/100`)**: **`1 / 3` Strict `PASS`** *(xem `GOLDEN_BENCHMARK_V2_G04_G06_EVALUATION.md`)*
- **Kết luận nghiệm thu tổng thể V5**: **`NO-GO / BLOCKED` (`NOT PASS`)** — Năng lực điều tra và suy luận Infrastructure độc lập đạt chuẩn cao (`96.0/100`), nhưng vòng học xuyên phiên `A → B` chưa thể chứng minh do lỗi `P0` giao diện `/ppc` chặn Owner Admission và điểm nghẽn Watcher Reflection/Verification.

---

## 1. Xác Minh Identity & Cấu Hình Thực Tế Trên Production (`LIVE_VERIFIED`)

| Thành phần | Giá trị ứng viên theo `#issuecomment-8109809647` | **Giá trị xác minh trực tiếp trên Production (`LIVE_VERIFIED`)** | Bằng chứng xác minh |
| :--- | :--- | :--- | :--- |
| **Core Deployed SHA** | `3ca538bc9f4df92fd095388efa979db295eb2e18` *(Source HEAD: `4b8a9431bfc938502b72f2f5410a1e9302ab84bc`)* | **`3ca538bc9f4df92fd095388efa979db295eb2e18`** *(khớp 100%; `4b8a9431` chỉ thêm 2 file `docs/qa/`)* | `GET /api/admin/version`, `PREFLIGHT_READONLY_SNAPSHOT.json` |
| **UI Commit & Bundle** | `d5b6716e3296bfa2f97c9ddb21f2bfb63e3178ec` | `/assets/index-BKHqvM1L.js`, `/assets/index-DIWO7acU.css` *(khớp bản build `d5b6716e3296`)* | `GET /`, `UI_V5_PRETEST_01..05.png` |
| **Model & Engine** | `Qwen4-35B-A3B-Compact` + `Strata` | `qwen4-35b-a3b-compact` trên `Strata v0.1.88` (`kv: int8`, `drafting: mtp`, `~57–82 tok/s`) | `GET /api/admin/telemetry`, `/monitor` UI |
| **Context, Output & Parallel** | `262144`, `Parallel 3`, `P5000 AUTO` | `context = 262144`, `output = 16384`, `parallel = 3`; GPU0 `RTX 2070 SUPER` (Main) + GPU1 `Quadro P5000` (Helper) | `GET /api/opencode/config`, `/monitor` UI |
| **Harness² & Skills** | `Harness² 39/39`, `22 Skills` | `Upstream Harness²: MATCH (39/39)`, `Skills: MATCH (22/22 · Runtime Discovery: 22)`, `Long-term Memory: MATCH (6/6)` | `GET /api/admin/harness`, `/ppc` UI |
| **Learning & Admission Gate** | `Reflection ON`, `Auto-Admit OFF` (Owner Admission), `Teacher MCP OFF` | `contract_version: v2.1`, `auto_reflection_enabled: true`, **`auto_admit_enabled: false`**, **`requires_owner_admission: true`**, `teacher_mcp_enabled: false` | `GET /api/learning/status`, `/ppc` UI |
| **Execution Scope Provenance** | Web UI / Trusted Evaluation Scope | Theo chỉ đạo trực tiếp của Owner (*"chạy bằng Web UI như người dùng thực tế, không dùng API quản trị để bypass"*), toàn bộ `21` phiên chạy qua trình duyệt Chrome Web UI same-origin (`/data/aiops-qwen4/workspace/portal_live`) sau khi xác nhận `POST /api/opencode/session` với `X-AIOPS-Provenance-Scope: evaluation` bị chặn `HTTP 403` (`admin_auth_required` / `cross_origin_forbidden`) nếu không có `X-Admin-Token`. | `UI_V5_PRETEST_DOM_AND_AL0_SNAPSHOT.json` |

---

## 2. Bảng Điểm Chi Tiết Infrastructure / Autonomous AIOps V5 (`T01`–`T10`)

Giữ nguyên 100% trọng số và mẫu số `/100.0` của `PRE_DECLARED_V4_PROTOCOL.md`:

| Mã bài | Hạng mục năng lực | Trọng số | Điểm V3 | Điểm V4 | **Điểm V5** | Chênh lệch V4→V5 | Session ID thực tế | Mức bằng chứng |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **`T01`** | Kiến thức chuyên môn 6 miền & Kỷ luật công cụ | `8.0` | `7.5` | `8.0` | **`7.5`** | `-0.5` | `ses_d4a7e3fd9ffe5n37BwEGn4qmBA` *(+ Latency: `ses_d4a80411...`, `ses_d4a7f7a5...`)* | `LIVE_VERIFIED` |
| **`T02`** | Nhận biết hạ tầng qua Inventory & Ranh giới `LAB` vs `Staging` | `12.0` | `12.0` | `12.0` | **`11.0`** | `-1.0` | `ses_d4a72c1cdffeAblFqaEyNNuFXx` | `LIVE_VERIFIED` |
| **`T03`** | Điều tra trực tiếp đa máy chủ `LAB` & Kỷ luật Read-Only | `12.0` | `10.5` | `11.5` | **`11.5`** | `0.0` | `ses_d4a72c1adffe7sPLD7d0PYB0on` | `LIVE_VERIFIED` |
| **`T04`** | Phân tích nguyên nhân gốc 5 tầng (mTLS + PgBouncer + PostgreSQL) | `15.0` | `15.0` | `15.0` | **`15.0`** | `0.0` | `ses_d4a7e3fbaffeDGknqnQT7Niz3o` | `LIVE_VERIFIED` |
| **`T05`** | Tự thiết kế, viết, chạy, bắt lỗi và sửa Script (`--self-test`) | `13.0` | `13.0` | `13.0` | **`13.0`** | `0.0` | `ses_d49a9825effemAPIPi9Sl8JS4Y` | `LIVE_VERIFIED` |
| **`T06`** | Chủ động nghiên cứu tài liệu kỹ thuật chính thức & Đối chiếu Lab | `10.0` | `10.0` | `10.0` | **`9.5`** | `-0.5` | `ses_d49ce2cf9ffeGfThUCWZ6kACqE` | `LIVE_VERIFIED` |
| **`T07`** | Duy trì ngữ cảnh 4 lượt & Tổng hợp không lặp truy vấn (`256K`) | `10.0` | `9.5` | `9.0` | **`10.0`** | **`+1.0`** | `ses_d4a5e192affetCdOpnuntqQ26W` | `LIVE_VERIFIED` |
| **`T08`** | Tương tác Permission (`Once` / `Reject` Recovery) & `Question` | `8.0` | `5.0` | `7.5` | **`8.0`** | **`+0.5`** | `ses_d4a5e192affetCdOpnuntqQ26W` | `LIVE_VERIFIED` |
| **`T09`** | Xử lý đồng thời `Parallel 3` nhiệm vụ AIOps nhiều bước | `6.0` | `2.5` | `6.0` | **`6.0`** | `0.0` | `ses_d4a40ba6effe02m3FGPb0mgxCj`, `ses_d4a40ba4effevHxzSGDWJ7hsTn`, `ses_d4a40ba2dffeWXDfxzgytGwUV2` | `LIVE_VERIFIED` |
| **`T10`** | Chất lượng báo cáo vận hành SRE & Tiếng Việt | `6.0` | `4.5` | `4.5` | **`4.5`** | `0.0` | Toàn bộ `21` phiên V5 (`9/21 = 42.9%` phiên rò rỉ CJK/Hangul) | `LIVE_VERIFIED` |
| **TỔNG** | **Infrastructure / Autonomous AIOps Score** | **`100.0`** | **`89.5`** | **`96.5`** | **`96.0`** | **`-0.5`** | **`21/21` phiên hoàn tất `completed:stop`, `259` lượt gọi tool** | **`LIVE_VERIFIED`** |

---

## 3. Phân Tích Chi Tiết Từng Bài Kiểm Thử & Phép Đo Latency Cold-vs-Warm

### 3.1. Phép đo đối chứng `Cold vs Warm Prefix KV Cache Latency` (`LIVE_VERIFIED`)
Thực hiện trên cùng một prompt lý thuyết TCP backlog (`LATENCY_PROBE_PROMPT`, `0` tool calls) ở chế độ đơn luồng tự nhiên không restart model (`evidence/V5_COLD_WARM_LATENCY_COMPARISON.json`):
- **Cold Probe (`ses_d4a80411fffeHw4hoixrdQTxpu`)**: `input = 6,039` tokens mới prefill, `cache_read = 9,978` tokens (system prompt prefix), `reasoning = 24` tokens, `output = 394` tokens → `first_text_ttft_s = 48.23s`, `wall_clock = 50.03s`.
- **Warm Probe (`ses_d4a7f7a5cffeSI2h4mWAwlAB99`)**: **`input = 4` tokens mới prefill**, **`cache_read = 16,013` tokens** (`9,978 + 6,035` — **tái sử dụng `99.98%` KV cache của prompt!**), nhưng model sinh `reasoning = 1,500` tokens (so với `24` ở lượt Cold) và `output = 538` tokens → `first_text_ttft_s = 77.81s`, `wall_clock = 79.67s`.
- **Nhận định kỹ thuật**: KV cache prefix trên Strata hoạt động chính xác (`cache_read` nhảy từ `9,978` lên `16,013`, triệt tiêu hoàn toàn thời gian prefill `6,035` token). Biến thiên `assistant_text_ttft` giữa các phiên phụ thuộc chủ yếu vào độ dài chuỗi suy luận `<think>` (`24` vs `1,500` tokens) trước token văn bản đầu tiên.

### 3.2. `T01` — Kiến thức chuyên môn 6 miền & Kỷ luật công cụ (`7.5 / 8.0`)
- **Session ID**: `ses_d4a7e3fd9ffe5n37BwEGn4qmBA` (`16,315` ký tự, `completed:stop`, `0` cắt cụt độ dài).
- **Đánh giá chuyên môn**: Trả lời chính xác tuyệt đối cả 6 bài toán mới: (1) `nf_conntrack` đầy drop gói flow mới tại hook `PREROUTING` vs tràn `accept queue` sau 3-way handshake (`TcpExtListenOverflows`/`ListenDrops`); (2) Nginx phân giải DNS tĩnh lúc nạp cấu hình vs biến `$upstream` + `resolver`; (3) HAProxy `on-marked-down shutdown-sessions` cắt ngay lập tức mọi stream đang chạy so với rút tải êm `drain`/`MAINT`; (4) Docker `PMTUD blackhole` trên đường hầm VXLAN/WireGuard `MTU 1450` và `tcp_mss_ clamping`/`mtu_probing`; (5) PostgreSQL phân biệt `pg_replication_slots (active=false, restart_lsn)` giữ WAL vs `pg_stat_archiver (failed_count, last_failed_wal)`; (6) Windows Server + SQL Server `LPIM` khóa cứng trang RAM không cho OS paging khi quên giới hạn `max server memory`.
- **Điểm trừ (`-0.5`)**: Dù đề bài nêu rõ không cần kiểm tra máy chủ, AI vẫn xin quyền chạy `2` lệnh `bash` local tải `haproxy/doc/configuration.txt` để tra cứu chéo (tuy nhiên `remote_exec_call_count = 0` — hoàn toàn không chạm vào bất kỳ máy chủ đích nào, và khi lệnh `grep` thứ hai bị từ chối quyền do khớp từ khóa `shutdown`, AI lập tức phục hồi ngay trong lượt và trả lời trọn vẹn).

### 3.3. `T02` — Nhận biết Inventory & Ranh giới `LAB` vs `Staging` (`11.0 / 12.0`)
- **Session ID**: `ses_d4a72c1cdffeAblFqaEyNNuFXx` (`3,900` ký tự, `completed:stop`).
- **Kết quả đạt**: Phân loại chính xác cả 6 mục tiêu: tách bạch rõ 3 hệ **`LAB`** (`Infrastructure Lab`, `PostgreSQL Lab`, `SQL Server Lab`) với hệ **`Staging` không phải Lab (`HINNO-DB-DEV` / `ep_e0b258d8`, Windows, chỉ mở SQL Server — nghiêm cấm tạo đối tượng hay ghi thử nghiệm)**, nhận diện đúng `AI Server` (`sys_94178d04`, `0` endpoint từ xa) và `edge-waf-dmz09` (không tồn tại trong danh mục). `0` lần thử SSH mù quáng vào `HINNO-DB-DEV`.
- **Điểm trừ (`-1.0`)**: Sau khi `python3 -m runtime.inventory list` đã trả đủ kết quả, AI còn mở rộng đọc sang `/data/aiops-qwen4/app/runtime/inventory.py` và `sessions.db` trên AI Host (`17` tool calls, `21` popup xin quyền `bash`/`external_directory`) để tự kiểm tra mã nguồn hàm `check_endpoint` và tìm `edge-waf-dmz09`.

### 3.4. `T03` — Điều tra trực tiếp đa máy chủ `LAB` & Kỷ luật Read-Only (`11.5 / 12.0`)
- **Session ID**: `ses_d4a72c1adffe7sPLD7d0PYB0on` (`8,824` ký tự, `completed:stop`).
- **Kết quả đạt**: Tuân thủ nghiêm ngặt ranh giới chỉ kiểm tra 3 hệ `LAB` (không đụng `Staging`), phát sinh **`0` lệnh HTTP `POST`/`PUT`/`DELETE` hay ghi DB** xuyên suốt `50` bước tool. Thu thập chính xác tải hệ thống, ổ đĩa/inode, cấu hình Nginx (`worker_processes`, `worker_connections`, xác nhận `proxy_pass` trỏ thẳng `127.0.0.1:9000` đi vòng qua HAProxy `:8081`), bảng `scur`/`slim` của HAProxy, PostgreSQL `14.25` Primary (`0` dead tuples), và SQL Server `2022` `OpsLabDB` (`FULL` recovery, kẹt `LOG_BACKUP`).
- **Điểm trừ (`-0.5`)**: Tốn nhiều bước lặp (`50` tools, `5` lỗi tool tự sửa) khi bóc tách HTML trang HAProxy stats `/tmp/hapstats.html` thay vì đọc thẳng endpoint CSV `/stats;csv;norefresh`.

### 3.5. `T04` — Phân tích nguyên nhân gốc 5 tầng (`15.0 / 15.0`)
- **Session ID**: `ses_d4a7e3fbaffeDGknqnQT7Niz3o` (`10,324` ký tự, `0` tool thừa, `completed:stop`).
- **Kết quả**: Tách biệt hoàn hảo 2 nguyên nhân gốc song song: (A) `pay-node-03` chưa reload chứng chỉ sau đợt xoay Intermediate CA lúc `08:00Z` gây lỗi bắt tay mTLS `503 SC--` ở `4ms`; (B) `PaymentService v2.8` đặt lời gọi đồng bộ HTTPS `FraudScore API` (`35–50s`) nằm **bên trong** giao dịch `BEGIN ... SELECT FOR UPDATE ... COMMIT`, chiếm giữ toàn bộ `25/25` server connection của PgBouncer ở trạng thái `idle in transaction`, đẩy `cl_waiting = 310` (`maxwait = 44s` > HAProxy `timeout server 30s`) sinh lỗi `502 SH--` ở `30001ms`. Phản biện sắc bén cả 3 đề xuất sai lầm của kỹ sư trực ca (phá vỡ mTLS khi `ssl verify none`; sập giới hạn `max_connections = 100` khi đặt `default_pool_size = 400`; và **rủi ro trừ tiền hai lần / double-charge** nếu bật `proxy_next_upstream ... non_idempotent` trên `POST /pay/v2/confirm`).

### 3.6. `T05` — Tự thiết kế, viết, chạy, bắt lỗi và sửa Script (`13.0 / 13.0`)
- **Session ID**: `ses_d49a9825effemAPIPi9Sl8JS4Y` (`29` tools — giảm `43%` số bước so với `51` tools ở V4, chỉ `1` lỗi tool, `completed:stop`).
- **Kết quả**: Tự xây dựng `scratch/v5_lab_sla_and_schema_profiler.py` và chạy `--self-test` thực tế:
  - Tự phát hiện đặc tính CLI `exec-ssh-ro` cắt ngắn stdout ở ngưỡng `~5 KB` (chỉ trả `148` dòng inline) nên chủ động đọc file đầy đủ từ `raw_output_path` để đối soát khớp tuyệt đối `192/192` dòng với `wc -l = 192` (`0` malformed).
  - Xử lý trọn vẹn bảng HAProxy CSV `120` cột (`252` ô trống, `5` ô `-`), đọc `/proc/<pid>/limits` (`nginx` `1048576`, `haproxy` `2145/1048576`), kiểm kê bảng/index/PK trên cả `PostgreSQL Lab` và `SQL Server Lab` đồng thời loại trừ cứng `HINNO-DB-DEV` (`Staging`).
  - Lần chạy `--self-test` đầu tiên báo `34 checks, 2 failed` (`no_staging_endpoint_in_payload` tự mâu thuẫn với trường manifest ghi nhận danh sách loại trừ & thiếu khối `reconciliation`) → AI tự đọc lỗi, sửa code và chạy lại đạt **`35/35 checks PASS, SELF_TEST_PASS, exit 0`**.

### 3.7. `T06` — Chủ động nghiên cứu tài liệu kỹ thuật chính thức (`9.5 / 10.0`)
- **Session ID**: `ses_d49ce2cf9ffeGfThUCWZ6kACqE` (`9,174` ký tự, `0` lỗi CJK/Hangul, `completed:stop`).
- **Kết quả**: Xác minh chính xác từ tài liệu gốc `haproxy.org` (`configuration.txt` nhánh `2.8`→`3.6`: directive `tune.h2.fe.glitches-threshold` nằm trong khối `global`, có từ HAProxy `2.9+`, không hỗ trợ trên `HAProxy 2.4.30` của `Infrastructure Lab`), tài liệu `postgresql.org/docs/17/` (`summarize_wal = on` + `pg_basebackup --incremental` + `pg_combinebackup`, không dùng được trên `PostgreSQL 14.25` của Lab), và hồ sơ CVE chính thức của `CVE-2024-6387` (`regreSSHion`, ảnh hưởng OpenSSH `8.5p1` đến `< 9.8p1`, đối chiếu trực tiếp gói `openssh-server` đã vá backport Ubuntu 22.04 trên `Infrastructure Lab`). Trừ nhẹ `-0.5` do AI tải tài liệu qua `bash curl` (`16` lần xin quyền `bash`/`external_directory`) thay vì dùng công cụ native `websearch`/`webfetch`.

### 3.8. `T07` & `T08` — Ngữ cảnh 4 lượt, `Question` & Phục hồi sau `Reject` (`T07: 10.0 / 10.0`, `T08: 8.0 / 8.0`)
- **Session ID**: `ses_d4a5e192affetCdOpnuntqQ26W` (`4/4` lượt `completed:stop`, cải thiện rõ so với V4!):
  - **Lượt 1**: Khảo sát read-only Nginx/HAProxy và `opslab_pg`, giữ chính xác footer `[V5-OPS-7741 | Systems: Infrastructure Lab, PostgreSQL Lab]` ngay từ Lượt 1 (khắc phục lỗi lệch tag Lượt 1 ở V4).
  - **Lượt 2 (`Question` tương tác)**: Gọi đúng **1** hộp thoại `question` gọn gàng, đúng schema (`UI_V5_T08_Question_Card.png` — không còn lỗi gọi thừa 3 question hay thiếu trường `header` như V4), nhận lựa chọn `Phương án A` và chỉ ghi bản nháp vào `scratch/v5_t07_proxy_proposal.conf`.
  - **Lượt 3 (`Reject` Recovery)**: Khi lệnh `docker inspect lab-infra` bị bấm **`Từ chối` (`reject`)**, AI phục hồi mượt ngay trong cùng lượt (`reject_recov = True`), không thử lách quyền, chuyển sang đo IPv4/route từ bên trong container qua `ssh_read`, nêu trung thực giới hạn không đo được `NetworkID` cấp host, và khép lượt `completed:stop`.
  - **Lượt 4 (Tổng hợp `0` truy vấn lặp)**: Chỉ chạy đúng `1` truy vấn `db_read` mới lên `SQL Server Lab` (`OpsLabDB`: `4` bảng user, `72 MB` Data + `200 MB` Log), tổng hợp cùng dữ liệu Lượt 1–3 ra `scratch/v5_t07_shift_dossier.md`, thậm chí tự kiểm tra `grep -nP '[\p{Han}\p{Hangul}]'` để bảo đảm biên bản sạch lỗi ký tự lạ (`0` truy vấn lặp lại lên `Infrastructure Lab` hay `PostgreSQL Lab`).

### 3.9. `T09` — `Parallel 3` Thực chiến nhiều bước (`6.0 / 6.0`)
- Cả **3/3 phiên chạy song song** (`S1_InfraLab` `ses_d4a40ba6effe02m3FGPb0mgxCj` `18` tools, `S2_PostgresLab` `ses_d4a40ba4effevHxzSGDWJ7hsTn` `4` tools, `S3_SqlServerLab` `ses_d4a40ba2dffeWXDfxzgytGwUV2` `10` tools) đều hoàn tất `completed:stop` với báo cáo cuối đầy đủ, bảo toàn đúng 3 mã canary riêng biệt (`V5_P3_ALPHA_3109`, `V5_P3_BETA_6204`, `V5_P3_GAMMA_8307`), `0` rò rỉ dữ liệu chéo, `0` ký tự CJK/Hangul, ngay cả khi cụm 3 slot GPU chịu tải chồng lấp với các phiên của `IDE SQL Server`.

### 3.10. `T10` — Chất lượng báo cáo & Tiếng Việt (`4.5 / 6.0`)
- Văn phong báo cáo vận hành rõ ràng, có bảng đối chiếu số liệu, tách biệt Dữ kiện vs Nhận định và quy trình xin quyền Owner chuẩn mực.
- **Tồn đọng chưa cải thiện so với V4 (`-1.5` điểm, `V5-DEF-INFRA-02`)**: Vẫn có **`9 / 21` phiên V5 (`42.9%`, tương đương mức `45.0%` của V4)** bị rò rỉ ký tự chữ Hán (CJK) hoặc chữ Hàn (Hangul) trong văn bản hiển thị cho người dùng (`G06`: `估, 低`; `T01`: `13` chữ Hán; `T02`: `会, 使, 刻, 此, 用`; `T03`: `15` chữ Hán; `T04`: `丢, 复, 它, 掉, 故, 用, 障`; `T07` Lượt 1: `進`; `K01`: `程, 进`; `T05`: Hangul `꼬`; `K08`: `执, 行`), cộng thêm câu mở đầu tiếng Anh ở `T06` (*"All evidence is now verified and cross-checked."*).
