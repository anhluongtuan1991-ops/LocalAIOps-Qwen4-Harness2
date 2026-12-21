# Core Stabilization, System Prompt Consolidation & Strata Native Monitor Report

## 1. Before / After System Prompt & Workspace Surfaces (`10.176.69.41`)

| Surface | Before (bytes / chars / sha256) | After (bytes / chars / sha256) | Thay đổi & Lý do |
|---|---|---|---|
| `harness_active/systemprompt.md` | `949 B` / `777 ch` / `fe85429b1725bc2e` | `1283 B` / `1012 ch` / `95dc91ad4c386dfbdfef53f743240eaee30b6c482c0ed6c7ce10e55ab2f11d60` | Bỏ giới thiệu model/framework (`Qwen4-35B-A3B-Compact + Strata + Harness²`), bỏ tên tool legacy (`read_file`, `write_file`, `web_fetch`, `inventory_list`, `endpoint_exec`), thay bằng System Prompt mục tiêu AIOps/SRE/DBA do Owner duyệt + tool native (`bash`, `read`, `write`, `edit`, `webfetch`, `websearch`, `python3 -m runtime.inventory ...`). |
| `portal_live/AGENTS.md` | `5462 B` / `4864 ch` / `61ad27da2444d2e0` | `5794 B` / `5097 ch` / `2b74455ae3046d72c385bc3720ed42103095bb0053b6533e2b53952aef7294f3` | Loại bỏ placeholder `{env_summary}` / `{workspace}`, giữ nguyên `guardrails.md`, `LongTermMEMORY.md`, pointer on-demand tới `harness_library/aiops/INDEX.md` và `# CONFIGURED INVENTORY` không chứa secret. |
| `harness_active/guardrails.md` | `131 B` / `101 ch` / `f66963b440af30d9` | Giữ nguyên | Bảo toàn 100%. |
| `harness_active/LongTermMEMORY.md` | `2012 B` / `1837 ch` / `649aec539726e976` | Giữ nguyên | Bảo toàn 100%. |
| `portal_live/LongTermMEMORY.md` | `2543 B` / `2296 ch` / `1e4705b29f50e40a` | Giữ nguyên | Bảo toàn 100%. |
| `portal_live/opencode.json` | `431 B` / `431 ch` / `1d85ecf78b7a7065` | Giữ nguyên | `steps=120`, native `permission` (`allow` hẹp cho `inventory list/get/test`, `ask` cho `*`/`edit`/`external_directory`, `deny` cho `rm -rf /*`, `mkfs*`). |
| `portal_live/.opencode/skills/` | `[]` | `[]` | Gap ghi nhận trung thực: `harness_active/skills/` chưa có skill file (các bản promote trước là `always-on`). Không giả lập skill. |
| `harness_library/aiops/INDEX.md` | `1644 B` / `1528 ch` / `9c35858cd9405653` | Giữ nguyên | Có pointer trong `portal_live/AGENTS.md` để AI chủ động đọc on-demand qua `read` khi cần. |

## 2. Strata v0.2.35 / Engine `0.1.84` Native Monitor Contract
- **Nguồn:** `http://127.0.0.1:8080/metrics` (JSON) và `/metrics/prometheus` (`200 OK`), `api_monitor_off: true` (không bật `/api-monitor` để tránh lưu prompt/answer vào RAM).
- **Route same-origin trên `:8443`:** `GET https://10.176.69.41:8443/api/admin/telemetry` (đã có sẵn trong Nginx allowlist, trả thêm `strata_metrics`). Backend `:18000` cũng hỗ trợ `GET /api/monitor/metrics` (nếu mở trực tiếp trên `:8443` cần Owner/root chạy `nginx -t && systemctl reload nginx`).
- **Phân biệt giá trị `null` vs `0`:** Khi `strata_metrics.live.state == "idle"`, các trường `phase`, `prompt_tokens`, `generated`, `tok_s`, `tok_s_mean`, `prefill_tok_s_mean`, `reused` là `null` (không phải `0`).
