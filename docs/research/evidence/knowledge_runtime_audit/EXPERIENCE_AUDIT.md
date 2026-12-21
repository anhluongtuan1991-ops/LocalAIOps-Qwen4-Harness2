# Experience Library Audit — Harness² (`8748c28`)

## 1. Call Chain Lưu trữ & Truy xuất
- **Cấu trúc trên đĩa (`/data/aiops-qwen4/harness_library/aiops/`):**
  - `INDEX.md` (`1,644` bytes, `sha256: 9c35858c...`) liệt kê 3 entry:
    - `harnesses/ses_051a9acd7181/EXPERIENCE.md` (`2,373B`, `1b9010b7...`)
    - `harnesses/ses_a9a74ddcfe76/EXPERIENCE.md` (`2,424B`, `bc174bc4...`)
    - `harnesses/ses_b3e5fe1bf905/EXPERIENCE.md` (`2,981B`, `89100abf...`)
- **Luồng PPC (`runtime/harness_adapter.py:497-532`):**
  `run_propose_probe_compose()` khởi tạo `Library(data_dir / "harness_library", domain, OPENCODE_SURFACE)` (`harness2/core/library.py:58-89`) và truyền vào `harness2.core.schedule.run_task()`.
- **Luồng OpenCode Serve `:4096` (Web Chat Live):**
  `build_opencode_agents_md()` (`runtime/harness_adapter.py:96-102`) chèn mục `# EXPERIENCE LIBRARY (ON-DEMAND)` hướng dẫn AI dùng tool `read` đọc `/data/aiops-qwen4/harness_library/aiops/INDEX.md` và các `EXPERIENCE.md` liên quan.
- **Luồng Legacy Strata (`runtime/agent_loop.py:176-190`):**
  `build_system_prompt()` nhúng trực tiếp tối đa 5 file `EXPERIENCE.md` gần nhất vào system prompt (chỉ dùng cho loop legacy/reflect, không dùng cho `:4096`).

## 2. Bằng chứng thực tế trong `opencode-local.db`
- Trong `20` sessions / `140` tool calls của OpenCode Serve `:4096` (`raw_opencode_db_audit.json`):
  - Số lần gọi `read` tới `/data/aiops-qwen4/harness_library/aiops/INDEX.md`: **`0`**
  - Số lần gọi `read` tới bất kỳ `EXPERIENCE.md` nào: **`0`**
- **Kết luận:** Năng lực AI chủ động truy xuất `Harness² Experience Library` trong phiên OpenCode Serve `:4096` **CHƯA ĐƯỢC CHỨNG MINH (`NOT_VERIFIED`)**. Không được suy diễn từ việc `INDEX.md` có mặt trên đĩa hoặc được nhắc trong `AGENTS.md`.
