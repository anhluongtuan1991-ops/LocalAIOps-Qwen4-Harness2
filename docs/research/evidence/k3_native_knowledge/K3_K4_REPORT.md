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
3. Verify `GET https://10.176.69.41:8443/api/admin/harness` reports `skills.installed_count=22`, `skills.workspace_staged_count=22`, `teacher_experiences.count=34`, `library_entries` (`local_learned` `string[]`), `local_experience_entries`, and `reflection_status.live_session_reflect="unavailable"`.

---

## 3. K3-FINAL-CORE Finalization (`C-F1` – `C-F5`)

Addressing Independent QA findings (`#7983340574`) per Owner Directive (`#7983434986`):

| Task | Status | Verification & Evidence |
| :--- | :--- | :--- |
| **C-F1** (`web_server.py`) | **DONE** | Fixed `Library.entries()` (`list[str]`) `TypeError` in `GET /api/harness`: preserved `library_entries: string[]` and added `local_experience_entries: [{session_id, rel_path, provenance: "local_learned", bytes}]`. Verified via real `ThreadingHTTPServer` for `0` and `3` synthetic entries (`test_cf1_http_harness_empty_and_three_local_entries`) and on staging `:18002` with live copied `harness_library` (`actual_http_responses.json`). |
| **C-F2** (`knowledge_sync.py`) | **DONE** | Reconciles **both** `harness_active/LongTermMEMORY.md` and `portal_live/LongTermMEMORY.md` (`reconcile_two_memories`), preserving `ACTIVE_ONLY`, `LIVE_ONLY`, `CORE_SMOKE_42`, and conflicts with provenance tags; updates `AGENTS.md` via managed block `<!-- BEGIN/END K3_KNOWLEDGE_POINTERS -->` preserving Owner rules; aborts on stale dry-run (`expected_hashes` -> `STALE_DRY_RUN_ABORT`); creates full backup + `rollback_manifest.json` + automatic `rollback_knowledge_apply` on mid-apply failure. Fixed Windows backslash escape bug in `merge_managed_agents_md` (`lambda _: block`). |
| **C-F3** (`CONTRACT.md v1.0.1`) | **DONE** | Separated `skills.installed` & `skills.workspace_staged` from `skills.runtime_discovery` (`status: "unknown", count: null` unless queried from OpenCode runtime). Extended `GET /api/harness/file` allowlist to `skills/<name>/SKILL.md` (`admitted_skill`) and `LongTermMEMORY.md` (`primary_memory`), preserving `403 forbidden_path` & `404 file_not_found`. Updated `knowledge_usage` with `retrieval_status` (`measured`/`unknown`), `application_status: "not_evaluated_by_telemetry"`, per-call `status` (`completed`/`error`/`running`/`unknown`), `completed_*`, and `failed_or_pending_calls`. Published `CONTRACT.md v1.0.1` on Issue #2 (`#7983619664`). |
| **C-F4** (Focused Lab + Smoke + Readback) | **DONE** | Ran 1 unseen Lab case (`ses_d5e39c035ffeJ0M17ZGm3OYsZG`, `140.75s`, `262144` / `P3` / `P5000 AUTO`) on `/tmp/k3_data/workspace/portal_live`: AI **autonomously** invoked native `skill(name="nginx-reverse-proxy-diagnostics")` (`status: "completed"`) + 7 read-only `bash` checks without any skill hint (`cf4_live_trace.json`). Ran 1 casual chat smoke (`ses_d5e379a32ffeICTmEZPenK5sDV`, `24.25s`, `skills=[]`, `87` output tokens). Verified actual HTTP readback via `GET /api/sessions/{sid}/messages` (`cf4_readback_session_messages.json`: `retrieval_status="measured"`, `completed_skill_calls=["nginx-reverse-proxy-diagnostics"]`). |
| **C-F5** (Scoped Promotion Prep) | **DONE** | Executed read-only dry-run against `/data/aiops-qwen4` (`cf5_promotion_dry_run.json`: `ok=true`, `skills_count=22`, `teacher_experiences_count=34`, `active_only=0`, `live_only=0`, `conflicts=0`). Portal Live untouched; Learning and Teacher MCP remain disabled. |

### Regression & Integrity Checks
- `python -m pytest tests/ -q`: **`47 passed`** (including 6 new `C-F1`/`C-F2`/`C-F3` tests in `tests/test_k3_knowledge_integration.py`).
- `git diff --name-only origin/main -- harness2/`: **empty** (`39/39` upstream files untouched).

---

## 4. K3-GO-LIVE — Official Deployment on `10.176.69.41` (`2026-12-23T15:13+07:00`)

Per Owner Go-Live Directive (`#7983967112`), K3-FINAL (`cdfd987`) was selectively integrated onto official live `feature/issue-4-native-files` (`d92bced`) on branch `release/k3-go-live` (`e3d428e32b6ad4715902ccd1b5f0c0ea3467b6c9`) without overwriting Issue #4 attachment/library/monitor work:

- **Deployed App (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `e3d428e32b6ad4715902ccd1b5f0c0ea3467b6c9`, `harness2/` **39/39 untouched**.
- **Process States:**
  - Backend `:18000`: restarted once cleanly (`PID 869572` -> **`PID 891184`**).
  - Strata `:8080`: **`PID 803088`** untouched (`262144`, `Parallel=3`, `P5000 Helper=AUTO`, `qwen4-35b-a3b-compact`, `loaded=true`).
  - OpenCode Serve `:4096`: **`PID 144204`** untouched.
  - Temporary `:18002`: confirmed **not running**.
- **Nginx `:8443` (`/etc/nginx/sites-enabled/aiops-portal.conf`):** Backed up to `/data/aiops-qwen4/backups/aiops-portal.conf.bak_k3`, updated read-only allowlist to include `/api/admin/harness(/(library/)?file)?`, reloaded `nginx`.
- **Official Knowledge Materialization (`expected_hashes` guarded):**
  - Backup: `/data/aiops-qwen4/backups/k3_sync_20261223_080840_267068`
  - `22` Native Skills, `LongTermMEMORY.md` (`2976` bytes, `sha256=c0bdf4abd9dc9361f1c37c2436d6403a244a7712159579cb54b6e1e0e4dda151`, `in_sync_with_live=true`, `conflicts=0`), `5` on-demand memory modules, `34` teacher candidate experiences, `3` existing local library entries preserved (`ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`).
- **Official `https://10.176.69.41:8443` Verification (`live_8443_responses.json` & `live_smoke_8443.json`):**
  - `GET /api/admin/harness` -> `200 OK`
  - `GET /api/admin/harness/file` -> `200 OK` across all 5 admitted kinds (`admitted_skill`, `primary_memory`, `memory_module`, `teacher_candidate`, `local_learned`), `403` on `../../etc/passwd`.
  - Live Portal session (`ses_d5e0d013cffecuEYts0HNEQFCu`) + `:8443` readback (`GET /api/admin/sessions/{app_sid}/messages`) -> `200 OK`, `telemetry_synced=true`, `knowledge_usage.retrieval_status="measured"`.
