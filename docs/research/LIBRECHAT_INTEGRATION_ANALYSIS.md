# Báo cáo Nghiên cứu Tích hợp LibreChat & OpenCode Native (Giai đoạn 3 — Read-Only)

**Trạng thái:** Chỉ đọc & phân tích (KHÔNG cài đặt, KHÔNG migrate DB/history, KHÔNG thay Web UI, KHÔNG mở port).  
**Baseline tham chiếu:** OpenCode v1.14.18 (`anomalyco/opencode@23fb5e0516c99ac04a1aa46c193efda2e1b9bb24`), Google Harness² (`google-research/harness2@6868817518876de8fd170c6a8354daca273b6191`), Strata `0.1.84` + Qwen4-35B-A3B-Compact (`--parallel 1`).

---

## 1. Phân tích Giao thức & API của OpenCode v1.14.18 Native

Kiểm tra trực tiếp source code pinned tại `dependencies/opencode/packages/opencode/src/server/`:

1. **Server Entrypoint (`server.ts`):**
   - Khởi chạy qua `opencode serve` (`listen({ port, hostname, mdns, cors })`), sử dụng Hono + `hono-openapi` (OpenAPI 3.1.1).
   - Mount `GlobalRoutes` (`/global`), `ControlPlaneRoutes`, `WorkspaceRoutes` (`/experimental/workspace`), `InstanceRoutes`, và `UIRoutes`.
2. **Instance & Session API (`routes/instance/index.ts`, `routes/instance/session.ts`):**
   - **Session lifecycle:** tạo phiên, liệt kê (`session.get`), xóa (`session.delete`), cập nhật (`PATCH`), fork/abort/resume, lịch sử message (`MessageV2.get`).
   - **Realtime Events & Streaming:** `routes/instance/event.ts` (SSE event stream cho `text`, `reasoning`, `tool_use`, `step_start`, `step_finish`, `session.status`, `session.error`, `permission`).
   - **Interactive Approval & Question:** `routes/instance/permission.ts` (`GET /permission`, `POST /permission/:requestID/reply`) và `routes/instance/question.ts` (`GET /question`, `POST /question/:requestID/reply`, `POST /question/:requestID/reject`).
   - **File, Trace & MCP:** `routes/instance/file.ts`, `routes/instance/trace.ts`, `routes/instance/mcp.ts`, `routes/instance/pty.ts`.
   - **SDK chính thức:** `@opencode/client` (kết nối HTTP/SSE tới `opencode serve`) và `@opencode/sdk` (in-memory).
3. **Phát hiện quan trọng về tương thích OpenAI:**
   - OpenCode Server v1.14.18 **KHÔNG cung cấp** endpoint OpenAI-compatible `/v1/chat/completions`.
   - Nếu cấu hình LibreChat `librechat.yaml` (`endpoints.custom`) trỏ thẳng tới Strata (`http://127.0.0.1:8080/v1`), LibreChat sẽ **bypass hoàn toàn OpenCode + Harness²** (mất terminal/file tools, mất `AGENTS.md`, mất `skills/`, mất `opencode.json`).
   - Nếu bật **LibreChat Agents** (`endpoints.agents`), LibreChat sẽ dùng Agent Loop riêng (LangGraph/MCP của LibreChat) thay thế OpenCode — **vi phạm nguyên tắc giữ nguyên OpenCode + Harness² nguyên bản**.

---

## 2. So sánh 4 Phương án Kiến trúc Giao diện

| Phương án | Cơ chế hoạt động | Giữ nguyên OpenCode + Harness²? | Thành phần Backend cũ cần giữ | Thành phần Backend cũ KHÔNG cần | Độ phức tạp & Rủi ro |
|---|---|---|---|---|---|
| **(i) LibreChat Full Stack + Native Route** | LibreChat `endpoints.custom` gọi thẳng vào một route `/v1/chat/completions` native của OpenCode | **Không khả thi nguyên bản** (OpenCode v1.14.18 không có `/v1/chat/completions`) | N/A | N/A | Bị chặn ở tầng giao thức; nếu trỏ sang Strata là bypass runtime. |
| **(ii) Native OpenCode Interface (`opencode serve` + `@opencode/client` / UI)** | Dùng trực tiếp HTTP/SSE API hoặc UI của OpenCode | **100% Native** (session, abort, resume, permission, file, trace đều native) | `inventory.py` + `crypto_store.py` (quản lý máy chủ/mật khẩu Fernet) + `harness_adapter.py` (trigger PPC `schedule.run_task`) | `agent_loop.py` (`SessionStore` SQLite chat history), `web_server.py` SSE wrapper tự chế | Thấp nhất về AI runtime; nhưng OpenCode UI mặc định chưa có màn hình CRUD Inventory & PPC/Library. |
| **(iii) Giữ & Nâng cấp UI nhẹ hiện tại (`web/` + `runtime/web_server.py`)** | `web/index.html` + `web/app.js` gọi `web_server.py` -> OpenCode CLI/Server | **100% Native** (đã sửa CP1-01..08: `stdin`, `--session`, `3600s`, per-turn trajectory) | Toàn bộ `inventory.py`, `crypto_store.py`, `harness_adapter.py`, `web_server.py` | Có thể bỏ `agent_loop.py` vòng chat cũ (chỉ giữ `SessionStore` nếu muốn lưu metadata UI) | Thấp nhất, ~50 MB RAM, 0 phụ thuộc mới, rollback tức thì qua `git`. |
| **(iv) Adapter tối thiểu cho LibreChat (`LibreChat -> OpenAI-SSE Shim -> opencode serve`)** | LibreChat gửi `/v1/chat/completions` vào shim mỏng; shim ánh xạ `conversationId` <-> `opencode sessionID` qua `@opencode/client` và stream SSE `text` + `tool_use` | **Có** (OpenCode vẫn làm chủ Agent Loop, tools, `AGENTS.md`, `skills/`) | `inventory.py` + `crypto_store.py` + `harness_adapter.py` (PPC) + shim mỏng `/v1/chat/completions` | `SessionStore` (chuyển sang MongoDB của LibreChat), `strata_client.py` chat loop | Trung bình–Cao: cần đồng bộ 2 kho session (MongoDB vs OpenCode SQLite), mapping `tool_use` sang OpenAI delta không chuẩn bằng UI native. |

---

## 3. Phân tích Tài nguyên, Bảo mật, Dữ liệu & UX nếu dùng LibreChat

1. **Dependencies & RAM Footprint (trên `10.176.69.41`, tổng RAM 64 GiB, Strata đang giữ ~30 GiB buff/cache + 24 GiB conversation cache, trống khả dụng ~34.5 GiB):**
   - **LibreChat stack:** Node.js API + **MongoDB** (bắt buộc cho users, conversations, messages, presets, files) + optional Meilisearch/RAG/Redis. Tối thiểu **1.0 – 2.5 GiB RAM** khi idle và tăng khi có nhiều phiên/tìm kiếm.
   - **Auth & Security:** LibreChat yêu cầu cấu hình Auth (`JWT_SECRET`, `CREDS_KEY`, `CREDS_IV`, đăng ký/đăng nhập hoặc OAuth/auto-login) — khác với yêu cầu hiện tại là truy cập nội bộ không bắt buộc đăng nhập phức tạp; nếu mở port sai có nguy cơ lộ Inventory/Lab.
   - **Dữ liệu & Lịch sử:** Lịch sử chat hiện nằm trong SQLite `/data/aiops-qwen4/data/sessions.db` và trajectory JSONL `/data/aiops-qwen4/trajectories/`. Chuyển sang LibreChat sẽ tách đôi dữ liệu (MongoDB của LibreChat vs OpenCode native `.ocdata` + `sessions.db`), đòi hỏi migration nếu muốn giữ hội thoại cũ.
   - **Điểm thiếu UX của LibreChat cho AIOps:** LibreChat không có sẵn tab quản lý **Inventory (Groups / Systems / Endpoints / Fernet Credentials / Connection Test)** và không có màn hình **Harness² PPC / Experience Library (`INDEX.md`, `EXPERIENCE.md`, `selection.json`)**. Người vận hành vẫn cần một trang quản trị riêng hoặc tích hợp MCP/iframe.
   - **Cơ chế Rollback:** Nếu thử nghiệm phương án (iv) sau này, bắt buộc giữ nguyên `/data/aiops-qwen4/data/sessions.db`, `fernet.key`, `trajectories/`, `harness_library/` ở chế độ read-only/backup, chạy LibreChat + MongoDB ở port riêng (không đè `:18000` và không đè Nginx proxy nếu có) để có thể tắt Docker stack LibreChat và quay về `:18000` ngay lập tức.

---

## 4. Khuyến nghị Kỹ thuật (Chỉ đề xuất, chưa triển khai)

- **Ngắn hạn (ưu tiên ổn định & hiệu năng):** Giữ phương án **(iii)** hoặc nâng cấp dần `web_server.py` gọi trực tiếp `opencode serve` (OpenCode HTTP/SSE native thay vì spawn `bun run` mới mỗi lượt chat) để loại bỏ cold-start Bun (~1–2s/lượt) mà vẫn giữ nguyên 0 MongoDB, 100% Inventory & PPC UI.
- **Nếu Owner vẫn muốn giao diện ChatGPT-style của LibreChat:** Chỉ triển khai theo phương án **(iv)** (LibreChat + MongoDB + shim OpenAI-to-OpenCode-Server trên port thử nghiệm riêng), **tuyệt đối không** trỏ LibreChat trực tiếp vào Strata `:8080/v1` và **không** bật LibreChat Agents.
