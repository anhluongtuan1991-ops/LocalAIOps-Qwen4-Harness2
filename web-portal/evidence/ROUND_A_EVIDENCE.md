# Bằng chứng Vòng A — `web-portal/` (All-in-One Web UI Prototype)

> **Trạng thái:** `QA_REVIEW_A / HOLD_B` (Chưa triển khai Vòng B, chưa nghiệm thu live, không merge `main`).

## 1. Nguồn gốc & Pin Dependencies (A-02)

- **Baseline UI:** `satnaing/shadcn-admin`
  - Upstream Commit SHA: `de00d9aecf83d50a2aba9770fdf25c4811b39281`
  - License: `MIT` (`web-portal/LICENSE`)
- **Pinned OpenCode & Assistant UI Packages:**
  - `@opencode-ai/sdk`: `1.14.18` (đồng bộ toàn bộ cây phụ thuộc qua `pnpm-workspace.yaml` `overrides`)
  - `@assistant-ui/react-opencode`: `0.2.39`
  - `@assistant-ui/react`: `0.15.44`
  - `@assistant-ui/react-markdown`: `0.14.29`
  - `@assistant-ui/tap`: `0.9.29`
  - `@assistant-ui/store`: `0.3.26`
  - `remark-gfm`: `4.0.1`
- **Lockfile:** `web-portal/pnpm-lock.yaml` (đã xác minh supply-chain policy pass).

## 2. Toàn vẹn `src/components/ui/` (A-03)

- Tất cả 30/30 tệp trong `web-portal/src/components/ui/` giữ nguyên SHA-256 so với baseline `satnaing/shadcn-admin@de00d9aecf83d50a2aba9770fdf25c4811b39281`.
- Không ghi đè bằng `shadcn` CLI; giữ nguyên cấu trúc sidebar cố định (`collapsible='icon'`, `variant='inset'`) và khóa Light Mode duy nhất (`src/context/theme-provider.tsx`, không có dark toggle).

## 3. Trích xuất `.d.ts` & Khởi tạo Client (A-04)

Từ `@assistant-ui/react-opencode@0.2.39/dist/types.d.ts` & `hooks.d.ts`:
- `useOpenCodeRuntime(options?: OpenCodeRuntimeOptions): AssistantRuntime`
  - Sử dụng `baseUrl?: string` (không dùng `apiUrl`) và `client?: OpencodeClient`.
- Hooks thực tế đã sử dụng:
  - `useOpenCodePermissions()`
  - `useOpenCodeQuestions()`
  - `useOpenCodeRuntimeExtras()`
  - `useOpenCodeSession()`
  - `useOpenCodeThreadState()`
- Client `opencodeClient` được khởi tạo **đúng một lần ngoài render** tại `src/lib/opencode-client.ts` bằng `createOpencodeClient` từ `@opencode-ai/sdk/v2/client`.
- Trong Vòng A, `fetch` được nối vào `mockOpenCodeFetch` (`src/mocks/opencode-mock-fetch.ts`) mô phỏng chuẩn HTTP + SSE của OpenCode v1.14.18 (`/event`, `/session`, `/experimental/session`, `/session/status`, `/session/:id/message`, `/session/:id/prompt_async`, `/session/:id/abort`, `/permission/:id/reply`, `/question/:id/reply`, `/question/:id/reject`).

## 4. Kết quả Build & Kiểm thử Trình duyệt (A-05..A-09)

- **Build:** `pnpm build` (`tsc -b && vite build`) trên Node `v22.24.0` — **PASS** (0 lỗi TypeScript, build 1.08s).
- **Playwright E2E Verification (`node scripts/verify-round-a.mjs`):** — **PASS** (exit code 0)
  - `CONSOLE_ERRORS: []`, `PAGE_ERRORS: []`
  - 4 routes (`/chat`, `/inventory`, `/ppc`, `/trajectories`) trên Desktop (`1440x900`) và Mobile (`390x844`): không tràn ngang (`scrollWidth <= innerWidth`), `lang="vi"`, `html.light` active, không có `.dark`.
  - Tương tác `/chat`: multi-tool calls (`ssh_exec`), `@` target picker, gửi tin nhắn kèm prefix `[Target được chọn từ danh mục: ...]`, Permission (`Cho phép 1 lần`), Question (`15 phút gần nhất` -> `Gửi câu trả lời`), Busy lock (`textarea[disabled]`).
  - Tương tác `/inventory`: tìm kiếm, lọc nhóm, CRUD nhóm/máy chủ/kết nối/tài khoản qua `Sheet`, tái sử dụng tài khoản, bí mật luôn che (`••••••••••••`, không lưu/hiển thị plaintext hay decrypted Fernet).
- **Ảnh chụp màn hình:** `web-portal/evidence/screenshots/{desktop,mobile}-{chat,inventory,ppc,trajectories}.png` (8 ảnh).

## 5. Redacted Manifest & Hướng dẫn Mở Bản Build Offline (A-10)

- **Cấu hình Nginx mẫu offline:** `web-portal/deploy/nginx/aiops-portal.conf.example` (chỉ dùng placeholder, không chứa IP nội bộ thật hay secret).
- **Cách mở preview offline trên máy phát triển (không cần AI Server):**
  ```bash
  cd web-portal
  pnpm install --frozen-lockfile
  pnpm build
  pnpm exec vite preview --port 4173
  ```
  Mở trình duyệt tới `http://127.0.0.1:4173` (mặc định tự điều hướng `/chat` ở chế độ Demo Vòng A Mock).
