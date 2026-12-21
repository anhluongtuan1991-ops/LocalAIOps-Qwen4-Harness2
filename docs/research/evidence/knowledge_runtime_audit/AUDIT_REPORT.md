# Báo cáo Kiểm toán Knowledge Runtime (`8748c28`) — `READY_FOR_INDEPENDENT_QA`

## 1. Tóm tắt điều hành
Cuộc kiểm toán **READ-ONLY** trên `LocalAIOps-Qwen4-Harness2` (HEAD & Deployed SHA `8748c28ad667ce89b0943abddec4baf17216bb1e`, OpenCode `v1.14.18` commit `23fb5e05`, Strata `0.1.84` `--parallel 1`, RTX 2070 SUPER + Quadro P5000 OFF, `39/39` file `harness2/` nguyên vẹn) xác nhận:

1. **Always-On `AGENTS.md` hoạt động ổn định** trên OpenCode Serve `:4096` (`instruction.ts:18,23,125-144`, `portal_live/AGENTS.md` = `5,567B`), và **`LongTermMEMORY.md` đã có bằng chứng `read` thực tế** (`2` lần `completed` trong `opencode-local.db`).
2. **Native OpenCode Skills đang TRỐNG (`0` file `SKILL.md`)** ở cả `portal_live/.opencode/skills`, `portal_live/skills`, và `harness_active/skills`; `skill` tool calls = `0` (`NOT_VERIFIED`).
3. **Harness² Experience Library (`INDEX.md` + 3 `EXPERIENCE.md`) chưa có bằng chứng truy xuất trên `:4096`:** `0` lần `read` tới `INDEX.md` hoặc `EXPERIENCE.md` trong `20` session / `140` tool calls của `opencode-local.db` (`NOT_VERIFIED` trên Chat Live).
4. **Phát hiện Drift giữa `harness_active` và `portal_live`:** `portal_live/LongTermMEMORY.md` (`2,543B`) và `systemprompt.md` (`949B`) đang khác `harness_active` (`2,012B` và `848B`), do `runtime/*.py` chưa có cơ chế đồng bộ `harness_active` → `portal_live`.
5. **Hai nhánh Teacher (`knowledge/teacher-infrastructure`, `knowledge/teacher-sqlserver`) hiện ở mốc `8748c28` (rỗng so với `main`):** chưa có gói tri thức nào được push lên để chuyển đổi (`BLOCKED`).

## 2. Sơ đồ Call Chain
```text
OpenCode Serve :4096 (Web Chat Live, x-opencode-directory=portal_live)
  ├─ instruction.ts:18,23,125-144 ──> portal_live/AGENTS.md (always-on)
  ├─ skill/index.ts:21-24,154-161 ──> .opencode/{skill,skills}/**/SKILL.md (0 files)
  └─ read tool                    ──> portal_live/LongTermMEMORY.md (2 calls) / INDEX.md (0 calls)

CLI / Legacy :18000 (runtime/web_server.py:668-714 → runtime/harness_adapter.py:83-111,161-197)
  └─ harness_active/ ──> copytree ──> workspace/sessions/<sid>/ + build_opencode_agents_md()

PPC (runtime/harness_adapter.py:454-532 → harness2/core/schedule.py + library.py:58-89)
  └─ harness_active/ + harness_library/aiops/INDEX.md & harnesses/*/EXPERIENCE.md
```

## 3. Tài liệu chi tiết kèm theo
- [CAPABILITY_MATRIX.md](CAPABILITY_MATRIX.md)
- [RUNTIME_MANIFEST.json](RUNTIME_MANIFEST.json)
- [CONTEXT_AUDIT.md](CONTEXT_AUDIT.md)
- [MEMORY_AUDIT.md](MEMORY_AUDIT.md)
- [EXPERIENCE_AUDIT.md](EXPERIENCE_AUDIT.md)
- [TEACHER_INTEGRATION_PLAN.md](TEACHER_INTEGRATION_PLAN.md)
- [MANIFEST.json](MANIFEST.json) (SHA-256 & phạm vi redaction toàn bộ raw evidence)

## 4. Đề xuất bước tiếp theo & Quyết định cần Owner phê duyệt
1. **Nhờ 2 Teacher push knowledge package** vào `knowledge/teacher-infrastructure` và `knowledge/teacher-sqlserver`.
2. **Phê duyệt đợt triển khai tiếp theo (khi đã có package):**
   - Hợp nhất `portal_live/LongTermMEMORY.md` → `harness_active/LongTermMEMORY.md` (Single Source of Truth) và bổ sung cơ chế sync an toàn từ `harness_active/` → `portal_live/` (tái tạo `AGENTS.md` + đồng bộ `.opencode/skills/`).
   - Chuyển đổi tri thức từ 2 nhánh Teacher thành `.opencode/skills/<name>/SKILL.md` + `EXPERIENCE.md` (giữ `AGENTS.md` gọn nhẹ).
   - Chạy kiểm thử xác minh thực tế trong `opencode-local.db`: `skill` tool call (`> 0`) và `read` tool call tới `INDEX.md` / `EXPERIENCE.md` (`> 0`).
