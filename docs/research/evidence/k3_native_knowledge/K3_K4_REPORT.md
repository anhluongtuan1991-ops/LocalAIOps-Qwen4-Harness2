# K3-CORE / K4-PILOT — Native Knowledge Integration Report

- **Branch / Base:** `knowledge/k3-native-integration` (from `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Hardware / Runtime Invariant Preserved:** `262144` context (256K), `Parallel = 3`, `P5000 Helper = AUTO`, `RTX 2070 SUPER` Main, `harness2/` **39/39 untouched**.
- **Portal Live Protection:** Portal Live (`/data/aiops-qwen4/workspace/portal_live` and `/data/aiops-qwen4/harness_active`) was **NOT** overwritten with new Knowledge or Learning; all K3.4 & K4-PILOT runs executed in isolated `/tmp/k3_*` and `/tmp/k4_data`.

## 1. Status Summary (K3.1 – K3.4 & K4-PILOT)

| Workstream | Status | Summary & Evidence |
| :--- | :--- | :--- |
| **K3.1 Audit** | **DONE** | Audited `/data/aiops-qwen4/{harness_active,harness_library/aiops,workspace/portal_live}`: live `harness_active/skills/` and `portal_live/.opencode/skills/` had `0` skills; `LongTermMEMORY.md` (`2543` bytes) was in sync; `harness_library/aiops` had 3 native entries (`ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`). |
| **K3.2 Materialization** | **DONE** | Implemented `runtime/knowledge_sync.py` (`--dry-run`, `--apply`, backup, atomic replace, idempotent memory reconciliation preserving `CORE_SMOKE_42`). Materialized 22 Native `.opencode/skills/*/SKILL.md`, compact + 5 on-demand `memory/*.md`, and 34 `teacher_candidate` experiences (`knowledge_teacher/candidate_experiences/`) strictly separated from `harness_library/aiops/` (`local_learned`). Updated `runtime/harness_adapter.py:build_opencode_agents_md` with compact on-demand pointers only. |
| **K3.3 Contract & API** | **DONE** | Extended `GET /api/harness`, `GET /api/harness/file` (whitelisted `teacher_experiences/` & `memory/`), and `GET /api/sessions/{id}/messages` (`knowledge_usage` from `opencode-local.db` `mode=ro`). Published `CONTRACT.md`, `sample_responses.json`, and announced on Issue #2 (`#7982044166`). |
| **K3.4 Narrow Pilot** | **DONE** | Ran 7 sequential runs (`baseline` x3, `integrated` x3, `casual` x1) on `256K/P3/P5000 AUTO` (`k3_pilot_results.json`): `7/7 ok=true`. Casual (`2+2`) returned `"4"` with `2 output / 5 reasoning tokens` (zero retrieval overhead). Reasoning tokens decreased on all 3 integrated Lab runs (`Infra: 1633->767`, `MSSQL: 532->439`, `PG: 363->67`). Note: `skills_called` / `exp_reads` were `[]` on these 3 direct Lab checks because the model resolved them directly from tool output + `LongTermMEMORY.md` without forcing unnecessary skill calls. |
| **K4-PILOT** | **DONE** | Verified `POST /api/sessions/{sid}/reflect` returns `501 NATIVE_INCOMPATIBLE` because upstream `harness2` only runs Reflection inside task-scoped `schedule.run_task`. Ran isolated `run_propose_probe_compose` (`k=1`, `modes=("seq",)`, `/tmp/k4_data`): completed `ok=true` in `37m16s`, authored `skills/quick-check-and-verdict/SKILL.md` (loaded via native `skill()` in `dom1`/`c1`), and wrote `harnesses/k4_pilot_pg_check/EXPERIENCE.md` (`k4_pilot_EXPERIENCE.md`). |

## 2. Dry-Run Promotion Plan for Portal Live (Awaiting QA & Owner Approval)
1. Run `python3 -m runtime.knowledge_sync --data-dir /data/aiops-qwen4 --workspace /data/aiops-qwen4/workspace/portal_live` (dry-run) to preview exact file counts and `LongTermMEMORY.md` diff.
2. On Owner approval, run with `--apply` (creates automatic backup under `/data/aiops-qwen4/backups/k3_sync_<ts>/`, preserves `CORE_SMOKE_42` and all existing live facts, materializes 22 skills + 5 memory modules + 34 `teacher_candidate` experiences without enabling automatic Learning).
3. Verify `GET https://10.176.69.41:8443/api/admin/harness` reports `skills.installed_count=22`, `skills.discovered_count=22`, `teacher_experiences.count=34`, `library_entries` (`local_learned`) intact, and `reflection_status.live_session_reflect="unavailable"`.
