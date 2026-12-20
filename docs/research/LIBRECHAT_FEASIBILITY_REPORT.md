# Task B — LibreChat UI Feasibility Research (`0af733e19f5b92429e7295a8260a9c831773f47c`)

**Status**: `RESEARCH_REPORT / QA_REVIEW` (Research only — **NO installation, NO UI replacement, NO data migration**).

---

## 1. Tổng quan LibreChat (Official Docs & Architecture)

- **Repository / License**: `danny-avila/LibreChat` (**MIT License**).
- **Thành phần & Dependencies bắt buộc**:
  - **Backend API**: Node.js (Express).
  - **Database bắt buộc**: **MongoDB** (lưu user, conversation history, messages, presets, files metadata).
  - **Thành phần tùy chọn**: Meilisearch (full-text search), Redis (multi-instance cache/rate-limit), RAG API / pgvector (tài liệu).
- **Giao thức Custom Endpoints (`librechat.yaml`)**:
  - Hỗ trợ `endpoints.custom` kết nối tới mọi endpoint chuẩn OpenAI (`/v1/chat/completions`, `/v1/models`) với SSE streaming (`stream: true`), `includeReasoningContent`, `includeReasoningHistory`, `titleConvo`.
  - **Hạn chế cốt lõi đối với hệ thống hiện tại**: Nếu trỏ LibreChat trực tiếp tới Strata (`http://127.0.0.1:8080/v1`), LibreChat **bỏ qua hoàn toàn OpenCode v1.14.18 và Google Harness²** (hoặc phải bật LibreChat Agents/MCP runtime riêng — vi phạm chỉ thị không thay thế AI runtime bằng LibreChat Agents).

---

## 2. Đánh giá Tương thích theo 11 Tiêu chí Bắt buộc

| # | Tiêu chí | Hỗ trợ Native của LibreChat | Tương thích với OpenCode + Harness² + Inventory | Đánh giá |
|---|---|---|---|---|
| 1 | **Hội thoại, streaming, quản lý phiên** | Có sẵn (SSE + MongoDB) | Chỉ tương thích trực tiếp nếu backend nói chuẩn OpenAI `/v1/chat/completions` | **PARTIAL** (cần bridge tới OpenCode nếu không nối thẳng Strata) |
| 2 | **Hiển thị tiến trình AI thực tế** | Chỉ hiển thị text/reasoning/tool-call theo schema OpenAI hoặc LibreChat Agents | OpenCode phát event riêng (`step_start`, `tool_use`, `step_finish`); `schedule.run_task` có `base1/inv1/dom1/c1/selection` | **GAP** (không hiểu native stage của Harness²) |
| 3 | **Hiển thị nhiều lệnh thực thi, kết quả, lỗi, bằng chứng** | Hiển thị tool call blocks (nếu đi qua LibreChat Agents/MCP) | Khi chạy `opencode run --format json`, OpenCode tự thực thi `bash`/file bên trong subprocess chứ không trả `tool_calls` để client thực thi | **GAP** (cần map event `tool_use` sang OpenAI/LibreChat stream chunks) |
| 4 | **Thu gọn, mở rộng, sao chép nội dung** | Có sẵn đầy đủ trên UI React | Tương thích tốt | **KEEP / REUSE** |
| 5 | **File đính kèm, source code, bảng biểu, báo cáo** | Có sẵn Markdown, code highlight, copy, artifact viewer | Tương thích tốt | **KEEP / REUSE** |
| 6 | **Dừng và tiếp tục tác vụ** | Có nút Stop (abort HTTP stream) | Abort HTTP stream cần truyền signal xuống `subprocess.Popen` (`opencode`) đang chạy | **PARTIAL** |
| 7 | **Quản lý máy chủ, nhóm, tài khoản SSH/SQL** | **Không có** | Yêu cầu đặc thù của Owner (`InventoryStore` + Fernet) | **GAP (BLOCKED nếu bỏ backend hiện tại)** |
| 8 | **Hiển thị tiến trình & kết quả Harness² (`PPC`)** | **Không có** | `schedule.run_task` / `summary.json` / `proposer_audit` là đặc thù của Harness² | **GAP (BLOCKED nếu bỏ backend hiện tại)** |
| 9 | **Bảo toàn `Library` & tích lũy kinh nghiệm** | **Không có** (chỉ có Memory riêng của LibreChat) | `harness_library/` phải giữ nguyên theo chuẩn Harness² | **GAP** |
| 10 | **Sử dụng cá nhân không bắt buộc đăng nhập** | Mặc định yêu cầu Auth/JWT + MongoDB user | Có thể cấu hình single-user/auto-login nhưng phức tạp hơn Web nội bộ hiện tại | **PARTIAL** |
| 11 | **Dependency, tài nguyên, bảo mật, bảo toàn dữ liệu** | Thêm Node.js + **MongoDB** (+ tùy chọn Meilisearch/Redis); tách rời `sessions.db` hiện tại | Tăng RAM/vận hành trên `10.176.69.41` (đang dùng ~23/62.78 GiB); không đọc trực tiếp `sessions.db` | **COST / RISK** |

---

## 3. Kiểm toán từng thành phần Backend hiện tại

| File hiện tại (`runtime/`) | Vai trò hiện tại | Phân loại | Lý do kỹ thuật |
|---|---|---|---|
| `runtime/inventory.py` | CRUD Nhóm/Máy chủ/Endpoint/Credentials, `InventoryStore` CLI, check kết nối | **KEEP** | Chức năng bắt buộc của Owner; LibreChat hoàn toàn không có. |
| `runtime/crypto_store.py` | Mã hóa Fernet & atomic key rotation | **KEEP** | Bảo mật credential ngoài Git/DB; LibreChat không quản lý SSH/SQL credentials. |
| `runtime/harness_adapter.py` | `NativeHarnessAdapter` nối `schedule.run_task` + `OpencodeSubstrate` + `run_opencode_native` | **KEEP** | Cầu nối tối thiểu giữa Web/Harness² và OpenCode v1.14.18 CLI. |
| `runtime/web_server.py` | HTTP/SSE server (`:18000`), phục vụ Web UI + API Inventory + Chat/PPC | **KEEP (hoặc REUSE làm API backend)** | Nếu giữ UI hiện tại: KEEP. Nếu dùng LibreChat làm frontend: giữ phần API Inventory/OpenCode/Harness² (bỏ static HTML). |
| `runtime/strata_client.py` | HTTP SSE client tới Strata | **REUSE / REPLACE** | Hiện chỉ dùng `get_active_model()`; OpenCode nói chuyện trực tiếp với Strata. |
| `runtime/agent_loop.py` | `SessionStore`, `ensure_default_harness` (vẫn dùng) + `run_tool_loop` / `reflect_and_record` / `verify_*` (đã tắt) | **REUSE (SessionStore/harness) + REDUNDANT (custom loop/reflect)** | `run_tool_loop`, `reflect_and_record`, `verify_evidence_with_model`, `verify_goal_with_model` là dư thừa sau khi dùng OpenCode + Harness² native. |
| `runtime/tools.py` | Tool loop wrapper cũ | **REDUNDANT** | Đã thay bằng OpenCode native tools + `python3 -m runtime.inventory`. |
| `runtime/strata_substrate.py` | Substrate custom cũ | **REDUNDANT** | Đã thay bằng `harness2.substrate.opencode.OpencodeSubstrate`. |

---

## 4. Các phương án tích hợp & Kiến trúc đề xuất

### Phương án 1 — Không thay sang LibreChat; giữ Web UI hiện tại (ĐƠN GIẢN NHẤT, KHUYẾN NGHỊ)
- **Lý do**: Zero dependency mới (không cần MongoDB/Node.js LibreChat), giữ nguyên 100% Inventory CRUD, Fernet key rotation, `harness_library`, OpenCode native streaming và Harness² PPC trên cùng 1 process Python nhẹ (`:18000`). Nếu muốn cải thiện UX, chỉ cần tinh chỉnh trực tiếp HTML/JS/CSS trong `web/` (sau khi được Owner duyệt riêng).

### Phương án 2 — LibreChat làm Frontend thuần + Backend hiện tại làm OpenAI-compatible Bridge (Nếu Owner muốn dùng UI LibreChat)
```mermaid
flowchart LR
    U["Owner Browser"] --> LC["LibreChat UI + API (Node.js + MongoDB)"]
    LC -->|"OpenAI /v1/chat/completions (customEndpoints)"| BE["Existing Python Backend (:18000)"]
    BE -->|"run_opencode_native (CLI)"| OC["OpenCode v1.14.18 (Bun)"]
    BE -->|"schedule.run_task"| H2["Harness² (39/39 upstream)"]
    OC -->|"OpenAI /v1 + tool_calls"| ST["Strata (qwen4-35b-a3b-compact)"]
    OC -->|"bash -> runtime.inventory"| INV["InventoryStore + Fernet (sessions.db)"]
    U -.->|"Quản lý Máy chủ / Tài khoản / PPC"| BE
```
- **Gaps phải chấp nhận hoặc bổ sung nếu chọn Phương án 2**:
  1. Phải thêm **1 endpoint chuyển đổi giao thức mỏng** (`/v1/chat/completions` + `/v1/models`) trên backend Python hiện tại để dịch SSE event của OpenCode (`text`, `tool_use`, `step_finish`) sang chuẩn OpenAI SSE mà LibreChat đọc được (cần Owner phê duyệt riêng).
  2. LibreChat **không thay thế được** màn hình quản trị *Hệ thống / Tài khoản kết nối / Harness² Library* — vẫn phải giữ các trang/API quản trị đó ở backend hiện tại hoặc link sang.
  3. Phát sinh **MongoDB** + **Node.js LibreChat** (tốn thêm ~1–2 GiB RAM và cần backup thêm MongoDB bên cạnh `sessions.db`).
  4. **Rollback**: Tắt container LibreChat, giữ nguyên `:18000` và `sessions.db` là quay lại ngay trạng thái cũ không mất dữ liệu.

### Phương án 3 — Tái sử dụng component UI mã nguồn mở thay vì chạy cả LibreChat
- Chỉ tham khảo/lấy các pattern/component Markdown + Code Block + Copy + Collapsible Tool Trace của mã nguồn mở (MIT) đưa vào `web/` hiện tại mà không cần cài MongoDB hay Node.js server của LibreChat.

---

## 5. Kết luận & Đề xuất
1. **LibreChat không thể thay thế trực tiếp backend hiện tại** (vì nối thẳng LibreChat → Strata sẽ mất OpenCode + Harness², còn bật LibreChat Agents sẽ vi phạm nguyên tắc không thay AI runtime).
2. **Đơn giản & an toàn nhất**: Giữ kiến trúc hiện tại (`web/` + Python backend + OpenCode v1.14.18 + Harness² + Strata), loại bỏ các hàm `REDUNDANT` cũ (`agent_loop.run_tool_loop`, `tools.py`, `strata_substrate.py`) khi Owner duyệt dọn mã.
3. **Nếu Owner vẫn muốn dùng giao diện LibreChat**: Chọn **Phương án 2** (LibreChat làm frontend nối qua OpenAI-compatible bridge tới OpenCode, giữ nguyên Inventory/Fernet/Harness² ở backend hiện tại, không bật LibreChat Agents/RAG/Memory).
