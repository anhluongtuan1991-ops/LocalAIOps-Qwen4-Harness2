# Context Audit — Always-On vs On-Demand (`8748c28`)

## 1. Nội dung nạp thường trực (Always-On) trên OpenCode Serve `:4096`
1. **`portal_live/AGENTS.md` (`5,567` bytes, `sha256: 1fa1c8cc...`):**
   - OpenCode `src/session/instruction.ts:18,23,125-144` tự động đọc `AGENTS.md` trong `directory` (`portal_live`) và ghép vào system prompt.
   - Thành phần bên trong `AGENTS.md` (được tạo bởi `runtime/harness_adapter.py:83-111` `build_opencode_agents_md`):
     - `systemprompt.md` (~`949B` ở `portal_live`)
     - `guardrails.md` (`131B`)
     - `LongTermMEMORY.md` (~`2,012B` lúc build)
     - `tool_descriptions/tool_guidance.md` (`866B`)
     - `# EXPERIENCE LIBRARY (ON-DEMAND)` (chỉ 1 đoạn hướng dẫn trỏ đường dẫn `INDEX.md`, ~`200B`)
     - `# CONFIGURED INVENTORY` (danh mục hệ thống secret-free + hướng dẫn `db_read` / `exec-rw` / `inventory`)
2. **Tool Schema & `opencode.json` (`455` bytes):**
   - OpenCode `v1.14.18` nạp schema các tool native (`bash`, `read`, `write`, `edit`, `grep`, `glob`, `webfetch`, `websearch`, `question`, `skill`, ...) cộng plugin tool `db_read` (`portal_live/.opencode/tools/db.ts`).
   - Toàn bộ nằm trong prefix cố định để Strata `0.1.84` (`--conversation-cache-mib 24576`, `compact-64k.json`) tái sử dụng KV/Prefix Cache.

## 2. Nội dung truy xuất theo nhu cầu (On-Demand)
- **Native Skills:** `.opencode/skills/**/SKILL.md` (chỉ nạp metadata tên + mô tả vào danh sách `available_skills`, nạp toàn bộ `SKILL.md` khi AI gọi tool `skill`). Hiện tại **0 file** → chi phí context = 0.
- **Experience Library:** `/data/aiops-qwen4/harness_library/aiops/INDEX.md` (`1,644B`) + 3 file `EXPERIENCE.md` (`2,373B`, `2,424B`, `2,981B` = `9,422B` tổng cộng). Không nạp sẵn vào prompt của `:4096`; AI phải chủ động gọi `read`.
- **Chi phí context & Rủi ro trùng lặp:**
  - Hiện `LongTermMEMORY.md` được nhúng toàn bộ vào `AGENTS.md` (always-on). Nếu nạp thêm nhiều tri thức Teacher trực tiếp vào `LongTermMEMORY.md`, `AGENTS.md` sẽ phình to và tăng chi phí prefill trên ngưỡng `65,536` token.
  - Hiện tại `portal_live/LongTermMEMORY.md` (`2,543B`) đã bị ghi thêm ngoài `AGENTS.md` nên có **2 bản Memory khác nhau** tồn tại song song.
