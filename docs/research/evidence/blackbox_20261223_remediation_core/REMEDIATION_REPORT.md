# BLACKBOX-20261223-CORE Remediation Report

- **Branch / Deployed App SHA (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `7c306d7a5232456fdc1bcf4031334ec988dc47fa`
- **Paired UI SHA (latest on `feature/all-in-one-web-ui`):** `6d28f2cfbf1add012f4ecda7926f45539dd229fd`
- **Process States (`10.176.69.41`):**
  - Backend `:18000`: restarted cleanly (`python3 -m runtime.web_server --host 0.0.0.0 --port 18000`)
  - Strata `:8080`: **`PID 803088`** untouched (`262144`, `Parallel=3`, `P5000 Helper=AUTO`, `qwen4-35b-a3b-compact`)
  - OpenCode Serve `:4096`: **`PID 144204`** untouched (running since Dec 21 — see Owner Decision Required below)
- **Invariants:** `harness2/` **39/39 untouched**; K3/K4 knowledge (`22` skills, `5` memory modules, `34` teacher candidates, `3` local entries, `k4_lab_pg_locks_v1` `pending_review`) preserved; auto-learning & Teacher MCP remain OFF.

## 1. Defect Matrix & Root Cause Analysis

| Workstream / Defect | Root Cause | Source / Config Fix | Live / Test Verification |
| :--- | :--- | :--- | :--- |
| **WS-A (`DEF-BB-01/02 P0`):** `external_directory: deny` & 0 Skills discovered | 1) `portal_live/opencode.json` had `"external_directory": "ask"`, blocking `read` on `harness_library/aiops/` & `knowledge_teacher/candidate_experiences/`. 2) OpenCode `:4096` (`PID 144204`) started Dec 21 before K3 materialized 22 skills, caching `Skill.all() = []`. | `runtime/harness_adapter.py:configure_portal_opencode_permissions` sets narrow `external_directory` `allow` globs for `harness_library/aiops` & `knowledge_teacher/candidate_experiences` (`"*": "ask"`). `runtime/web_server.py` queries `:4096/skill` for truthful `runtime_discovery`. | `live_verify.json`: fresh OpenCode instance with `portal_live` config discovers **`22` skills** and **reads `/data/aiops-qwen4/harness_library/aiops/INDEX.md` (`status="completed"`, `error=None`)**. Live `portal_live` currently reports `count=0` until OpenCode `:4096` reloads instance. |
| **WS-B (`DEF-BB-03/04 P1`):** SSH sent to SQL Inspector & `db_read` boundary | `runtime/inventory.py:inspect_sql_target` returned `"Protocol SSH is not a SQL endpoint"` as an error for non-SQL endpoints. | `runtime/inventory.py` returns `ok=True, is_sql_endpoint=False, operation_category="NON_SQL_COMMAND", reason=None`. Added `exp.Copy` to `runtime/sql_safety.py`. Added `ast_read_only_enforced` + `engine_read_only_enforced` alongside `read_only_enforced`. | `live_verify.json`: `:8443 /api/admin/sql/inspect` on SSH `ep_42d07b7a` returns `NON_SQL_COMMAND`. PG `INSERT` and MSSQL `SELECT INTO` blocked (`status="BLOCKED"`). |
| **WS-C (`DEF-BB-05 P1`):** `db_read` duplicated rows bloating context | `runtime/inventory.py` emitted `columns`+`rows` at top-level AND identical `result_sets[0]` for single-resultset queries. | Omit `result_sets` when `result_set_count <= 1` (keep `columns`, `rows`, `row_count`, `truncated`, `raw_output_path`; keep `result_sets` when `> 1`). | `test_ws_c_single_resultset_no_duplicate_rows_in_db_read` + `live_verify.json` (`pg_dedup=True`, `bytes=251`). |
| **WS-D (`DEF-BB-06 P1`):** Orphaned permissions & stale busy sessions | UI/status lacked visibility into OpenCode `:4096` pending permissions vs Strata `live.running`. | `collect_admin_status()` (`GET /api/admin/status`) exposes `opencode_pending_permissions` (`count`, `items`) and `opencode_busy_sessions` from `:4096`. | `live_verify.json`: `status_8443` surfaces real `opencode_pending_permissions` (`count=1`, `ses_d5ec22263ffeHPqGbClv81JueA`) & `opencode_busy_sessions`. |
| **WS-E (Knowledge Integrity):** AI attempted write to `references/` | `portal_live/opencode.json` `edit` had `"*": "ask"` without explicit `deny` on shared knowledge dirs. | `configure_portal_opencode_permissions` sets `edit` `"deny"` on `references/**`, `memory/**`, `.opencode/skills/**`, `skills/**`, `LongTermMEMORY.md`, `AGENTS.md`, while keeping `scratch/**` `"allow"`. | `test_ws_a_and_e_opencode_permissions_narrow_read_and_protect_shared_knowledge` + `opencode.json` SHA-256 recorded (`live_verify.json`). |
| **WS-F / WS-G (Reasoning & Language):** | `portal_live/systemprompt.md` verified (concise Vietnamese rule, no regex stripping or raw log translation). Model-level HAProxy/RFC interpretation errors require Skill/reference verification rather than hard-coded rules. | Preserved `systemprompt.md` and Web Search without hard-coded keyword triggers. | Inspected `systemprompt.md` on `10.176.69.41`. |

## 2. Regression Tests
- `python -m pytest tests/test_blackbox_remediation.py tests/test_issue4_sql_evidence.py tests/test_k4_native_learning.py -v`: **`13 passed`**.
- `git diff --name-only origin/main -- harness2/`: **empty** (`39/39` untouched).

## 3. Owner Decision Required to Complete Live Cutover (`PARTIAL` → Full)
- **Blocker on `portal_live`:** OpenCode Serve `:4096` (`PID 144204`, started Dec 21) still holds the pre-K3 cached `portal_live` instance (`skills.runtime_discovery.count = 0` and old `external_directory: "ask"` in memory), even though `opencode.json` and 22 skills are already updated on disk.
- **Recommended Action (awaiting Owner approval):** Execute `POST http://127.0.0.1:4096/instance/dispose?directory=/data/aiops-qwen4/workspace/portal_live` (or restart `opencode serve :4096` only — Strata `:8080` `PID 803088` untouched) and optionally abort the 2 stale idle/orphaned sessions (`ses_d5ec22263ffeHPqGbClv81JueA`, `ses_d5d05066bffefdO0YRHj0xNl5S`) so live `portal_live` immediately activates all 22 skills and the new `external_directory` / `edit` rules.
