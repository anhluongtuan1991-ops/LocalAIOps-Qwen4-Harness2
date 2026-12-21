# Memory Audit — `LongTermMEMORY.md` (`8748c28`)

## 1. Cơ chế đọc & ghi thực tế
- **Đọc Always-On:** `build_opencode_agents_md` (`runtime/harness_adapter.py:88-95`) đọc `LongTermMEMORY.md` từ `staging_dir` (`harness_active`) và nhúng vào `AGENTS.md` của workspace.
- **Đọc On-Demand:** Trên OpenCode Serve `:4096`, `opencode-local.db` ghi nhận **`2` lệnh `read` thành công** vào `/data/aiops-qwen4/workspace/portal_live/LongTermMEMORY.md` trong phiên `ses_d69a0dfefffezYas5fu5uWEHLe`.
- **Ghi Memory:** OpenCode không có memory tool riêng; việc ghi vào `LongTermMEMORY.md` thực hiện qua tool `write`/`edit` (hiện đặt `edit: ask` trong `portal_live/opencode.json`).

## 2. Persistence & Lệch đồng bộ (`harness_active` vs `portal_live`)
Kiểm kê SHA-256 trên `10.176.69.41` phát hiện **DRIFT (lệch dữ liệu)** rõ rệt:
- `/data/aiops-qwen4/workspace/portal_live/LongTermMEMORY.md`: **`2,543` bytes** (`sha256: 1e4705b2...`) — chứa thêm 2 mục mới (`incidents` table row count và `CORE_SMOKE_42`).
- `/data/aiops-qwen4/harness_active/LongTermMEMORY.md`: **`2,012` bytes** (`sha256: 649aec53...`) — bản cũ hơn, thiếu 2 mục trên.
- `/data/aiops-qwen4/workspace/portal_live/systemprompt.md` (`949B`) cũng lệch với `/data/aiops-qwen4/harness_active/systemprompt.md` (`848B`).

## 3. Khác biệt giữa 3 chế độ thực thi
| Chế độ | Nguồn đọc Memory | Tự động sync với `portal_live`? |
| :--- | :--- | :--- |
| **OpenCode Serve `:4096` (Web Chat Live)** | `portal_live/AGENTS.md` (tĩnh) + `read` `portal_live/LongTermMEMORY.md` | **Không.** `runtime/*.py` không có bất kỳ lời gọi đồng bộ nào tới `portal_live`. |
| **CLI / Legacy `:18000` (`web_server.py:668-714`)** | `harness_active` → copy sang `workspace/sessions/<sid>` + rebuild `AGENTS.md` | **Không.** Chỉ sync một chiều từ `harness_active` vào từng thư mục session tạm. |
| **PPC (`harness_adapter.py:454-466`)** | `harness_active` (`base_harness()`) → materialise vào `harness_runs/` | **Không.** Không đọc và không cập nhật `portal_live`. |

## 4. Rủi ro
1. Mọi cập nhật vào `portal_live/LongTermMEMORY.md` sẽ bị mất đối với các lượt CLI/PPC hoặc bị ghi đè nếu rebuild `portal_live` từ `harness_active`.
2. Nếu không tách rõ *facts bất biến (always-on)* khỏi *runbook chi tiết (on-demand Skills)*, `LongTermMEMORY.md` sẽ bị phình và làm phình `AGENTS.md`.
