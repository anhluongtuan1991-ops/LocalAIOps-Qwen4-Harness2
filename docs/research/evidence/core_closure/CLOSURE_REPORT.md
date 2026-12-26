# Targeted Core Closure Report (`C-FIX-01` .. `C-FIX-04`)

## 1. Before / After App-Owned Prompt & Workspace Surfaces (`10.176.69.41`)

| Surface | Baseline (`9ae164b` / trước đó) | After (`core_closure`) | Thay đổi & Bảo toàn |
|---|---|---|---|
| `harness_active/systemprompt.md` | `949 B` (`777 ch`, `fe85429b1725bc2e`) -> `1283 B` (`95dc91ad4c386dfb`) | **`848 B` (`695 ch`, `0d2a248e394e636e`)** | **Giảm 10.6% so với baseline (`-33.9%` so với `1283 B`)**, giữ đủ vai trò AIOps/SRE/DBA, tự chủ điều tra, chọn tool native, kiểm chứng bằng chứng, xin duyệt thao tác nhạy cảm, bảo toàn dữ liệu/bí mật, tiếng Việt súc tích. |
| `portal_live/AGENTS.md` | `5462 B` (`4864 ch`, `61ad27da2444d2e0`) -> `5794 B` (`2b74455ae3046d72`) | **`5359 B` (`4780 ch`, `2eab2e3460bc6a05`)** | **Giảm 1.9% so với baseline (`-7.5%` so với `5794 B`)**, bỏ placeholder, giữ nguyên guardrails, Memory, pointer `INDEX.md` và `# CONFIGURED INVENTORY` không secret. |
| `harness_active/guardrails.md` | `131 B` (`f66963b440af30d9`) | `131 B` (`f66963b440af30d9`) | **PRESERVED AS-IS** |
| `harness_active/LongTermMEMORY.md` | `2012 B` (`649aec539726e976`) | `2012 B` (`649aec539726e976`) | **PRESERVED AS-IS** |
| `portal_live/LongTermMEMORY.md` | `2543 B` (`1e4705b29f50e40a`) | `2543 B` (`1e4705b29f50e40a`) | **PRESERVED AS-IS** |
| `harness_library/aiops/INDEX.md` | `1644 B` (`9c35858cd9405653`) | `1644 B` (`9c35858cd9405653`) | **PRESERVED AS-IS** |
| `portal_live/.opencode/skills/` | `[]` | `[]` | **PRESERVED AS-IS** |

*(Ghi chú token measurement: `tokenizers` không cài sẵn trong env Python của Strata nên chưa đo token riêng từng file offline; tổng `input + cache.read` đo từ OpenCode turn 3 là `13,910` tokens gồm OpenCode built-in system + tool schemas + `AGENTS.md` + turn history).*

## 2. Strata Telemetry Projection & P5000 OFF Provenance
- `collect_strata_native_metrics` (`runtime/web_server.py:122-193`) áp dụng field projection chặt trên tất cả các nhánh (`engine`, `live`, `conversation_cache`, `totals`, `hardware`, `requests`, `history`) và bỏ gán cứng `api_monitor_off=True`.
- Provenance cấu hình `P5000 OFF`: xác minh trực tiếp trong `/home/anhlt/.local/state/strata/launch/compact-64k.json`: `"gpu": 0`, `"gpu_roles": {"0": "main", "1": "off"}`, `"gpu_cards": {"0": "RTX 2070 SUPER", "1": "Quadro P5000"}`.
