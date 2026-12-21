# Báo cáo Khắc phục Core Runtime — Issue #3 (`QA_REVIEW`)

> **Baseline & Provenance:**
> - **Code Commit:** `9490f8c86109b2c88676e618bc12fdab2d4ca883`
> - **Harness² Upstream:** `39/39` file nguyên vẹn (`harness2/` không sửa)
> - **Strata & Model:** `0.1.84`, `qwen4-35b-a3b-compact`, `--parallel 1`, `RTX 2070 SUPER` + `Quadro P5000 OFF`, `compact-64k.json` (không đổi reasoning/model/engine)
> - **OpenCode:** `v1.14.18` (`23fb5e0516c99ac04a1aa46c193efda2e1b9bb24`)
> - **Regression:** `39/39` PASS local ([local_unittest_39.log](local_unittest_39.log)) & `39/39` PASS server ([server_unittest_39.log](server_unittest_39.log))

---

## 1. Tổng hợp trạng thái P0 / P1

| Hạng mục | Trạng thái | Nguyên nhân gốc & Kết quả kiểm chứng |
| :--- | :--- | :--- |
| **P0.1 — OS/Service Execution Boundary** | **BLOCKED (OS Isolation) / PARTIAL (Native Gate)** | **Tái lập thật:** `opencode serve` (PID `79095`) và `web_server` (PID `132926`) cùng chạy dưới OS user `anhlt` (`uid=1000`, thuộc nhóm `sudo(27)`, `docker(999)`, `lxd(110)`) và sở hữu `/data/aiops-qwen4/secrets/` (`admin.token`, `fernet.key` `0600 anhlt`). OpenCode `bash`/`edit` vẫn đi qua native `ask` (đã chứng minh `secret_read_rejected` bật `ask` và bị `reject` trong `live_canary_verify.json`), **nhưng** việc tách OS user không thuộc `docker`/`sudo` cần quyền `sudo`/Owner (chưa được cấp). |
| **P0.2 — Workspace / `cwd` & `scratch/`** | **PASS (Canary) / NOTE (`:4096` `--cwd`)** | **Tái lập từ IDE T2/T4:** `:4096` chạy `--cwd .../dependencies/opencode/packages/opencode`, `OPENCODE_PERMISSION` chặn mọi `external_directory` ngoài `portal_live`/`app`/`data`, và `/data/aiops-qwen4/workspace/portal_live/scratch` chưa tồn tại. **Đã khắc phục:** tạo `portal_live/scratch/` (`0755`) và kiểm chứng canary `ses_d68a172feffeHGkaUUUbDuckRg` viết/chạy/xóa `scratch/canary_verify.py` thành công với `0` lỗi `external_directory`. *(Khuyến nghị Owner cho phép khởi động lại `:4096` với `--cwd /data/aiops-qwen4/workspace/portal_live` khi bảo trì để mặc định không rơi về `packages/opencode`.)* |
| **P0.3 — Reasoning / Timeout / T3 & T5 `0 output`** | **DIAGNOSED (Client Deadline vs Strata)** | **Đối chứng raw `summary_8443.json`:** Nginx `:8443` và Core đều cấu hình `3600s`. T2 (`210.15s`), T3 (`210.18s`, `9,331` tokens), T4 (`181.68s`), T5 (`181.28s`, `8,339` tokens) đều kết thúc với `stop_reason: "timeout_aborted"` và Strata `finish: "disconnect"` — tức **IDE client tự ngắt ở ~180s–210s** khi model đang decode thinking (`45.9–47.8 tok/s`), không phải Core/Nginx làm mất output. T6 (`121.68s`, Strata `finish: "stop"`) đang chờ `question` thì bị client ngắt ở `~120s`. Theo chỉ thị, **không** cắt reasoning hay hạ variant. |
| **P1.1 — SSH `lab-infra :2222` & Validators** | **PASS** | **Tái lập:** Thiếu `/data/aiops-qwen4/secrets/ssh_known_hosts` gây `HOST_KEY_VERIFICATION_FAILED`. **Khắc phục:** Đối chiếu public key trực tiếp từ `docker exec lab-infra cat /etc/ssh/ssh_host_*_key.pub` khớp `ssh-keyscan -p 2222 127.0.0.1`, pin vào `ssh_known_hosts` (`0644`). Kết quả: `ep_42d07b7a` `test` → `ONLINE`, `exec "uname -a"` → `exit_code=0` (`0.267s`). **Validators trên AI Server:** `/usr/sbin/nginx` có sẵn (`nginx -t`); `haproxy` không cài trên host (chạy trong container `lab-infra`). |
| **P1.2 — `runtime/inventory.py:589-623` DB Scope & `inspect-sql`** | **PASS** | **Sửa tại `9490f8c`:** `get_endpoint_policy` (`runtime/inventory.py:610-635`) không còn fallback `[default_db]` khi `allowed_databases[eid]` thiếu/rỗng, và kiểm tra `default_db` thuộc `allowed_databases` (chặn config drift với `0` connector calls). `_parse_inventory_sql_command` (`runtime/web_server.py:96-119`) dùng `shlex` từ chối mọi lệnh shell ghép/mơ hồ (`&&`, `;`, `\|`, `>`, `\n`, extra args) với `HTTP 400`. |
| **P1.3 — Inventory Test Groups** | **REPORTED (Không tự xóa)** | Danh sách group thử nghiệm hiện có trong `sessions.db`: `grp_be52b129` (`QA_E2E_Group`, `Lab`), `grp_b7e8b3f4` (`_SmokeTestGroup`, `LAB`), `grp_de349532` (`_SmokeTestGroup_3ff046`, `LAB`). Chưa xóa theo đúng quy tắc chờ Owner duyệt. |

---

## 2. Đề xuất cô lập OS Boundary (Chờ Owner phê duyệt `sudo`)
Để tách hoàn toàn `opencode serve :4096` khỏi quyền `docker`/`sudo` và `/data/aiops-qwen4/secrets/`:
1. Tạo user hệ thống không đặc quyền `aiops-oc` (không thuộc `docker`, `sudo`, `lxd`).
2. Chạy `opencode serve :4096` dưới `aiops-oc` với `WorkingDirectory=/data/aiops-qwen4/workspace/portal_live`.
3. Giữ `/data/aiops-qwen4/secrets/` (`0700 anhlt:anhlt`) để chỉ `web_server :18000` / `inventory.py` đọc được, `aiops-oc` hoàn toàn không có quyền đọc file `admin.token` / `fernet.key` ở mức OS.

---

## 3. Phân công liên Issue
- **Chuyển Issue #1 (Knowledge):** Hành vi AI tự viết/chạy script xử lý file log phức tạp (T4) và tối ưu chiến lược suy luận theo domain.
- **Chuyển Issue #2 (Frontend):** Nối popup phê duyệt `opencode-interactions.tsx` vào `POST /api/admin/sql/inspect` theo contract đã gửi tại `#7903297386`, và đảm bảo header `x-opencode-directory: /data/aiops-qwen4/workspace/portal_live` nhất quán ở sidebar Nav.
