# Ma trận Năng lực Knowledge Runtime (`8748c28`)

| Năng lực | Trạng thái | Bằng chứng thực tế (`opencode-local.db` & Source) | Ghi chú |
| :--- | :--- | :--- | :--- |
| **AGENTS.md Always-On Injection (Serve `:4096`)** | **VERIFIED** | `instruction.ts:18,23,125-144`; `portal_live/AGENTS.md` (`5,567B`) | Tự động nạp mỗi lượt cho phiên `x-opencode-directory=portal_live`. |
| **Native `skill` Discovery (`SKILL.md`)** | **CODE_READY / BLOCKED (0 files)** | `skill/index.ts:21-24,154-161` & `tool/skill.ts:12,30` | Code upstream hỗ trợ `.opencode/skills/**/SKILL.md`, nhưng cả 3 thư mục skills hiện có **0 file**. |
| **Native `skill` Invocation** | **NOT_VERIFIED** | `raw_opencode_db_audit.json`: `skill` calls = `0` / `140` tool calls | Chưa thể kiểm chứng khi chưa có `SKILL.md`. |
| **LongTermMEMORY Always-On (via AGENTS.md)** | **VERIFIED** | `harness_adapter.py:88-95` ghép vào `AGENTS.md` | Có trong `portal_live/AGENTS.md` (`5,567B`). |
| **LongTermMEMORY On-Demand `read`** | **VERIFIED** | `opencode-local.db`: `2` lệnh `read` `portal_live/LongTermMEMORY.md` (`completed`, `ses_d69a0dfefffezYas5fu5uWEHLe`) | AI có khả năng chủ động đọc lại khi cần. |
| **LongTermMEMORY Write & Persistence** | **PARTIAL / DRIFT** | `portal_live/LongTermMEMORY.md` (`2,543B`) ≠ `harness_active/LongTermMEMORY.md` (`2,012B`) | Ghi vào file workspace bằng `write`/`edit` (cần ASK), nhưng **không tự sync** về `harness_active` hay rebuild `AGENTS.md`. |
| **Sync `harness_active` ↔ `portal_live`** | **UNSUPPORTED (GAP)** | `Select-String runtime/*.py` → `0` tham chiếu `portal_live` | Chỉ `CLI/legacy :18000` (`web_server.py:668-714`) và `PPC` (`harness_adapter.py:454-466`) đọc từ `harness_active`. |
| **Harness² Experience Library (PPC)** | **VERIFIED (PPC)** | `harness2/core/library.py:58-89`; `harness_library/aiops/` có `INDEX.md` + `3` `EXPERIENCE.md` | Hoạt động trong luồng `schedule.run_task` (PPC). |
| **Experience Library Retrieval (Serve `:4096`)** | **NOT_VERIFIED** | `opencode-local.db`: `0` lệnh `read` tới `INDEX.md` hoặc `EXPERIENCE.md` | `AGENTS.md` có dòng nhắc `INDEX.md`, nhưng chưa có bằng chứng AI gọi `read` trong `:4096`. |
| **Tiếp nhận từ 2 Teacher Branches** | **BLOCKED (EMPTY_BRANCHES)** | `git diff origin/main origin/knowledge/teacher-*` → rỗng (`8748c28`) | Hai nhánh đã tạo ở baseline `8748c28` nhưng chưa có commit tri thức từ Teacher. |
