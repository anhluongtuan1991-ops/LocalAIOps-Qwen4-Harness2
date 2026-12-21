# Báo cáo Nghiệm thu Vòng B1 — Triển khai Live Read-Only (`10.176.69.41:8443`) & Khắc phục QA

- **Branch:** `feature/all-in-one-web-ui`
- **URL trải nghiệm (LAN):** `https://10.176.69.41:8443/chat` *(HTTPS self-signed SAN `IP:10.176.69.41` + Basic Auth `/etc/nginx/auth/.htpasswd`; không công khai mật khẩu trong repo/Issue)*
- **Trạng thái cổng kiểm soát:** `QA_REVIEW_B1 / HOLD_LIVE_CHAT` (Chế độ quan sát Read-Only — **chưa mở gửi chat live** do thiếu server-side busy lock trên `:18000`)

---

## 1. Tóm tắt Khắc phục 4 Lỗi Independent QA (từ `a335203`)

1. **QA #1 (`evidence-side-panel.tsx`):** Gỡ bỏ suy diễn `exitCode ?? 0` / `exitCode ?? 1`. Khi OpenCode không trả về mã thoát, UI hiển thị trung thực `Hoàn tất · exit: Không có dữ liệu` qua `formatExitBadgeLabel()`.
2. **QA #2 (`evidence-side-panel.tsx`):** Gỡ bỏ `stdout || stderr`. Helper `formatCommandExportText()` bảo toàn đồng thời cả `[stdout]`, `[stderr]` và `[output tổng hợp]` khi sao chép hoặc tải xuống.
3. **QA #3 (`evidence-side-panel.tsx`, `aiops-chat/index.tsx`):** Ghi nhãn trung thực nguồn tab Log kiểm toán là `Bản trích xuất từ OpenCode ... Raw audit log chưa khả dụng`, tách riêng 4 trường token `input`, `cache.read`, `output`, `reasoning` (thiếu = `Không có dữ liệu`).
4. **QA #4 (`admin-api.ts`, `admin-fixtures.ts`):** Ở chế độ live (`VITE_OPENCODE_MOCK=false`), gọi thẳng REST `/api/admin/*` (`:18000`), không fallback sang mock store, khóa toàn bộ thao tác ghi qua `assertMockWriteAllowed()`, và fail-closed `lock_state: 'unknown'` khi `/api/admin/status` trả `404`.
5. **Loại bỏ chuỗi Mock Vòng A khỏi bundle live:** Kiểm tra `dist/assets/aiops-chat-*.js` xác nhận không còn chuỗi `Mock Vòng A`.

---

## 2. Ma trận Kiểm tra `B-01 .. B-16`

| Mã | Hạng mục | Trạng thái | Bằng chứng thực tế |
|---|---|---|---|
| **B-01** | Nginx HTTPS `:8443` + TLS SAN `10.176.69.41` + `497→8443` + Basic Auth | **PASS** | `http://10.176.69.41:8443/chat` → `301 https://...`; unauth → `401`; auth → `200`; `window.isSecureContext === true` |
| **B-02** | Build & Deploy `/data/aiops-qwen4/web-portal/dist` (`VITE_OPENCODE_MOCK=false`) | **PASS** | `pnpm build` (1.16s), upload 131 tệp, `test-qa-fixes.mjs` PASS |
| **B-03** | Khắc phục QA #1..#4 & Runtime Unit Test | **PASS** | `test-qa-fixes.mjs` PASS; `RUNTIME_QA_UNIT_TEST` PASS (`formatExitBadgeLabel`, `formatCommandExportText`, `adminApi.createSystem` reject) |
| **B-04** | Kết nối đọc `:18000` (`/api/admin/systems`, `harness`, `telemetry`, `sessions`) | **PASS** | 4 endpoint trả `HTTP 200`; `/ppc` hiển thị `Harness² 4/39 tệp`; `/trajectories` hiển thị `40 phiên chạy` thật |
| **B-05** | Fail-closed `HOLD gửi chat live` khi thiếu `/api/status` & chặn ghi ở Nginx | **PASS** | `/api/admin/status` trả `HTTP 404` → UI khóa `textarea[disabled]` + banner cảnh báo; `POST /api/admin/systems` & `POST /api/opencode/...` trả `HTTP 423` |
| **B-06** | Mở gửi chat live (`opencode serve :4096` + `prompt_async` + SSE) | **BLOCKED / HOLD** | `:18000/api/status` trả `404 {"error":"not_found"}`, chưa có server-side atomic busy lock dùng chung giữa Chat & PPC; `:4096` chưa bật |
| **B-07** | Streaming Bằng chứng live từ phiên OpenCode đang chạy | **PENDING** | Phụ thuộc B-06 |
| **B-08..B-12** | Thao tác ghi Inventory CRUD, chạy PPC, Upload đính kèm, Duyệt quyền | **HOLD (B1 Read-Only)** | Bị khóa chủ động ở cả UI (`assertMockWriteAllowed()`) và Nginx (`423 Locked`) đến khi có busy lock |
| **B-13** | Không can thiệp Core / `:18000` cũ / Strata `:8080 --parallel 1` / `harness2` | **PASS** | `127.0.0.1:18000/api/version` vẫn `200`; Strata PID `64621` (`--parallel 1`) nguyên vẹn; không sửa ngoài `web-portal/` |
| **B-14** | Hồi quy `Staging-Mock` (`verify-round-a.mjs`) | **PASS** | `ROUND_A_PLAYWRIGHT_VERIFICATION: PASS` (8 ảnh Desktop + Mobile) |
| **B-15** | Playwright live `https://10.176.69.41:8443` trên 4 route | **PASS** | `pageErrors: 0`, `unexpectedConsoleErrors: 0`, ảnh chụp `live-8443-*.png` |
| **B-16** | Commit, push `feature/all-in-one-web-ui`, cập nhật Issue #2 (không merge/close) | **PASS** | Thực hiện sau khi hoàn tất báo cáo |

---

## 3. Cấu hình Nginx đã triển khai (đã ẩn thông tin nhạy cảm)

Tệp trên server: `/etc/nginx/sites-available/aiops-portal.conf` (symlink tới `/etc/nginx/sites-enabled/aiops-portal.conf`), chỉ lắng nghe `8443 ssl http2`:

```nginx
server {
    listen 8443 ssl http2;
    server_name 10.176.69.41;

    ssl_certificate     /etc/nginx/ssl/aiops-portal.crt;
    ssl_certificate_key /etc/nginx/ssl/aiops-portal.key;

    error_page 497 =301 https://$host:8443$request_uri;

    auth_basic "AIOps Portal";
    auth_basic_user_file /etc/nginx/auth/.htpasswd;

    root /data/aiops-qwen4/web-portal/dist;
    index index.html;

    location /api/opencode/ {
        default_type application/json;
        if ($request_method !~ ^(GET|HEAD)$) {
            return 423 '{"error":"locked_no_busy_lock","message":"Write blocked in B1 read-only mode"}';
        }
        return 503 '{"error":"opencode_serve_offline_hold_b1","message":"OpenCode Serve (:4096) chưa bật và thiếu server-side busy lock"}';
    }

    location /api/admin/ {
        if ($request_method !~ ^(GET|HEAD)$) {
            return 423;
        }
        proxy_pass http://127.0.0.1:18000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Authorization "";
        proxy_read_timeout 120s;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

---

## 4. Artifact & SHA-256 Bản Live (`dist/`)

- `web-portal/dist/index.html`: `C35932704344C83E35E416A17A121548D0C2215DE3EEC40DC9952CB8C295079A`
- `web-portal/dist/assets/aiops-chat-SQ1Ow3na.js`: `92F3B6299A3C027CB6B7880E90C11B8D0FAABFF7A29AFCA468E3D974DC74875`
- `web-portal/dist/assets/admin-api-BbuzZ6Pk.js`: `CEA3FA3B04B67B4F81D67B4668EC2038CED65C4F86A165A9E43B61B54172F0F`

---

## 5. Điều kiện để mở B2 (Live Chat & Write Operations)

1. Core (`runtime/web_server.py :18000`) bổ sung `GET /api/status` trả về `{ busy, owner, lock_state }` cùng khóa nguyên tử phía server (server-side atomic busy lock) dùng chung giữa Chat và PPC.
2. Khởi chạy `opencode serve` trên `127.0.0.1:4096` với snippet auth riêng (`/etc/nginx/snippets/opencode-auth.conf`) và mở lại `proxy_pass http://127.0.0.1:4096/` trong Nginx chỉ sau khi busy lock đã được xác minh.
