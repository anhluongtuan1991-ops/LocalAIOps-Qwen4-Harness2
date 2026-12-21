# Báo cáo Quan sát Vòng B1 (`Staging-Mock` Default / `HOLD LIVE`)

- **Branch:** `feature/all-in-one-web-ui`
- **Ngày kiểm tra:** `2026-12-21`
- **Trạng thái tổng thể:** **Giữ `Staging-Mock` mặc định · `BLOCKED / HOLD LIVE`** (chưa mở staging endpoint `10.176.69.41:8443` từ máy phát triển; không tự ý cài/restart dịch vụ, không cutover, không merge `main`).

## 1. Kiểm tra Readiness Endpoint Staging (Thực tế)

- Kiểm tra TCP tới `10.176.69.41:8443` (read-only, timeout `2500ms`):
  - Kết quả: **`PORT_8443: CLOSED_OR_TIMEOUT`**
- **Điều kiện cần để chuyển sang `Staging-Live` (`VITE_OPENCODE_MOCK=false`):**
  1. Owner/Infra mở cấu hình Nginx HTTPS `:8443` trên `10.176.69.41` trỏ `/api/opencode/` → `http://127.0.0.1:4096/` (Basic Auth snippet `600`, `proxy_buffering off`, `proxy_cache off`, `proxy_read_timeout 3600s`).
  2. OpenCode Serve `v1.14.18` chạy sẵn trên loopback `:4096` với `harness_active` (`39/39`), `XDG_DATA_HOME`/`XDG_STATE_HOME`, `AIOPS_DB_PATH`, và không có workload Core tranh slot inference (`--parallel 1`).
  3. Cung cấp `/api/admin/status` hỗ trợ busy lock server-side thực tế.

## 2. Nối dữ liệu Native cho 4 Tab Bằng chứng (`evidence-side-panel.tsx`)

Đã tách hoàn toàn chế độ `Staging-Mock` (`VITE_OPENCODE_MOCK !== 'false'`) và chế độ `Staging-Live` (`VITE_OPENCODE_MOCK=false`), **không fallback fixture trong mode live**:
1. **`Log kiểm toán (JSONL)` (ưu tiên):** Dựng dòng JSONL trực tiếp từ `threadState.messagesById` / `messageOrder` + phân tách token `input` / `cache.read` / `output` / `reasoning` (thiếu hiển thị `Không có dữ liệu`, không suy diễn); ghi rõ nguồn là `OpenCode native session/event stream` (không tự gọi là raw server audit log khi chưa nối tệp `trajectory.jsonl` phía server).
2. **`Lệnh đã chạy` (ưu tiên):** Đọc `ToolPart` từ `threadState` sắp xếp theo thời gian (`startedAt`), hiển thị `command`, `status` (`exitCode`), `durationMs`, `stdout`, `stderr`; không dùng `FALLBACK_COMMANDS` tĩnh.
3. **`Báo cáo (JSON)`:** Đọc `FilePart` thật từ `threadState` kèm `/api/admin/telemetry` (trả `Không khả dụng` nếu live chưa có).
4. **`Thay đổi (Diff)`:** Gọi `opencodeClient.session.diff({ sessionID })` theo đúng schema `SnapshotFileDiff` (`file`, `patch`, `additions`, `deletions`, `status`) của `@opencode-ai/sdk@1.14.18`.

## 3. Bảng trạng thái Gate Vòng B (`B-01..B-16`)

| ID | Trạng thái | Ghi chú thực tế (không fake live PASS) |
|---|---|---|
| **B-01** | **HOLD** | Chờ xác minh hoàn tất Issue #1 / `task-28749` & không có workload tranh inference. |
| **B-02** | **PASS (Schema/Mock)** / **BLOCKED (Live)** | Đã đối chiếu SDK `v1.14.18` (`SnapshotFileDiff`, `Event`, `Session`) và `@assistant-ui/react-opencode@0.2.39`; live `:8443` chưa mở. |
| **B-03** | **BLOCKED (Live)** | Chưa có phiên live trên `10.176.69.41`; `harness2/` giữ nguyên `39/39`. |
| **B-04** | **BLOCKED (Live)** | `10.176.69.41:8443` đang `CLOSED_OR_TIMEOUT`; đã chuẩn bị mẫu Nginx offline trong `web-portal/deploy/nginx/aiops-portal.conf.example`. |
| **B-05** | **BLOCKED (Live)** | SSE native đã kiểm chứng trên `Staging-Mock`; chưa có endpoint live `:8443` để test SSE thực. |
| **B-06** | **BLOCKED (Live)** | Tạo/chuyển/xóa session hoạt động trên `Staging-Mock` (30 phiên); chờ live endpoint. |
| **B-07** | **BLOCKED (Live)** | Permission/Question native hoạt động trên `Staging-Mock` (không auto-allow); chờ live endpoint. |
| **B-08** | **BLOCKED (Live)** | Abort hoạt động trên `Staging-Mock`; chờ live endpoint. |
| **B-09** | **BLOCKED (Live)** | Inventory/Credentials giữ chế độ mock an toàn (che bí mật); chưa mở write live. |
| **B-10** | **BLOCKED (Live)** | `39/39` Harness² nguyên vẹn; chưa nối REST `:18000` live. |
| **B-11** | **BLOCKED (Live)** | 4 tab Bằng chứng đã nối native `threadState` + `session.diff` (không fallback tĩnh); chờ live data. |
| **B-12** | **HOLD** | Frontend đã khóa gửi khi `lock_state === 'busy'` hoặc `unknown` ở mode live; server-side busy lock cần backend `:18000` xác minh ở B1. |
| **B-13** | **BLOCKED (Live)** | Chờ HTTPS `:8443` SAN trusted trên Chrome. |
| **B-14** | **PASS (Static/Mock)** / **PENDING (Live)** | Không chứa secret/key/auth header trong source hay build artifact. |
| **B-15** | **PENDING / HOLD** | Cutover B2 chưa được phép thực hiện. |
| **B-16** | **PASS (Baseline)** / **HOLD (B2)** | `harness2/` còn nguyên `39/39` tệp; `web/` cũ nguyên vẹn. |
