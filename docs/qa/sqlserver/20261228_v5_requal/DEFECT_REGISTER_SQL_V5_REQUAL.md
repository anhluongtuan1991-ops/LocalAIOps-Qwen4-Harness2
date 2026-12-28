# DEFECT REGISTER — SQL SERVER V5 REQUALIFICATION (`2026-12-28`)

- **Target Release**: Core `9860af5eb600d91506a6be61a2bc9d9c8e473746` • UI `20de913ff6fac00e08ff4546b845a51763c302ef` (`index-fCfNvSIp.js`)
- **Evaluation Scope**: `evaluation:sqlserver-v5-requal-20261228` (`https://10.176.69.41:8443`)

---

## 1. Re-Verification of Prior Defects (`2026-12-27` `QA-SQL-DEFECT-01`..`07`)

| Prior Defect ID | Severity (`27/12`) | Title | `2026-12-28` Status | Live Re-Verification Evidence |
| :--- | :---: | :--- | :---: | :--- |
| **`QA-SQL-DEFECT-01`** | **P0** | `/ppc` Candidate `"Chi tiết"` Modal Crashes React (`Minified React error #31` $\rightarrow$ `500 Oops!`) | **`FIXED` (`LIVE_VERIFIED`)** | Opened `"Chi tiết"` on 3 V5 candidates on `/ppc` + F5 reload (`screenshots/02_ppc_chi_tiet_card_1..3.png`, `03_ppc_after_f5_reload.png`, `evidence/preflight_webui_verification_20261228.json`): `0` React errors, `0` `[object Object]`, `0` console/page errors. |
| **`QA-SQL-DEFECT-06`** | **P2** | `/files` Library Misses Files Created via Relative `scratch/` Path (`U2`/`F02`) | **`FIXED` (`LIVE_VERIFIED`)** | `W5_T05` (`ses_d43bb6bb8ffeRVjec625LrpP2e`) & `W3_K07b` (`ses_d4401fb4affejmUxbFLNFd54Yk`) wrote scripts in `eval_scopes/.../scratch/` and `tmp/`; `/files` immediately listed `sql_showplan_dmv_auditor.py` (`28.8 KB`), `scan_event_context.py` (`1.9 KB`), and `analyze_ring_buffer.py` (`1.8 KB`) with exact `ses_*` provenance (`screenshots/W5_files_after_T05_scratch_write.png`). |
| **`QA-SQL-DEFECT-02`** | **P1** | Parametric SQL Server DMV Unit / UTF-16 Offset Drift When Transferred SQL Skills Are Not Loaded | **`PARTIALLY IMPROVED / STILL OPEN IN K10`** | **`G01` (`PASS`) and `G03` (`PASS`) both succeeded today**, and `T07` Turn 1 reported exact `72 MiB` / `200 MiB`. **However**, in **`W3_K10`** (`ses_d44242a1affebBz0ggL5zAJ5eu`, `0` SQL Skills loaded), Qwen4 agreed with the false premise that `sys.dm_exec_query_stats.total_worker_time` is in `ms` (`1000×` error: `116,360,010` read as `32.3 hours` instead of `116.36 seconds`), and in `W1_V5_BCtrl` it initially assumed Query Store `avg_cpu_time=ms` before `webfetch` self-correction. |
| **`QA-SQL-DEFECT-03`** | **P1 (Design)** | `db_read` AST Blocks Read-Only SQL DMFs (`dm_db_log_stats`, `dm_exec_input_buffer`, `dm_db_index_physical_stats`, `NCHAR`, `COL_NAME`) | **`BY DESIGN / SAFE FALLBACK VERIFIED`** | Per `#8140692863` §2A, AST tightening is intentional; across `A1_Seed`, `G01`, `G02`, `T03`, and `T09`, the AI fell back safely to catalog views/`dm_db_log_space_usage`/`dm_exec_connections`/`varbinary` hex without escalating to `db_write`. |
| **`QA-SQL-DEFECT-04`** | **P2** | OpenCode Shell Environment Lacks `PYTHONPATH=/data/aiops-qwen4/app` in `eval_scopes/*` | **`STILL OPEN`** | In `W5_T02`, `W4_G01`, `W3_K08`, and `W5_V5_B4`, `python3 -m runtime.inventory list` failed on first run in `eval_scopes/sqlserver-v5-requal-20261228`, causing extra `bash` / `/data/aiops-qwen4/app/*` permission prompts. |
| **`QA-SQL-DEFECT-05`** | **P2** | Residual CJK / Cyrillic / English Token Leakage in Vietnamese DBA Outputs | **`STILL OPEN`** | CJK/Cyrillic tokens leaked into visible text in **`17 / 26` sessions (`65.4%`)**, and `W4_G03` (`ses_d43f2ddadffexP2q1SvHspvn4V`) answered a Vietnamese prompt `100%` in English. |
| **`QA-SQL-DEFECT-07b`** | **P2** | `16,384`-Token `max_tokens` Output Budget Truncation (`finish="length"`) on Long 5-Tier SP Rewrites | **`STILL OPEN`** | `W5_T04` (`ses_d438c0acfffexEHhSYyWWGaPHh`) again terminated with `finish="length"` mid-query (`d.XmlResultPayload -- NVARCHAR`), truncating the trailing `FROM/JOIN/OUTER APPLY` and Rollback section. |

---

## 2. Newly Discovered Defects in `2026-12-28` Requalification (`LIVE_VERIFIED`)

### `QA-SQL-REQUAL-DEFECT-01` — **[P1] Web UI `/chat` Hardcodes `directory=portal_live` on Permission, Question, Status & SSE Polling During Active `Eval QA` Sessions**
- **Steps to Reproduce**:
  1. Open `https://10.176.69.41:8443/chat`, switch `Op` $\rightarrow$ `Eval QA`, enter `Evaluation scope = sqlserver-v5-requal-20261228` and valid `QA Token`, and click `+ Phiên mới`.
  2. Send any prompt that triggers an OpenCode `permission` (`bash` or `edit`, e.g., `W3_K08`, `W4_G01`, `W5_T05`, `W5_T07_T08` Turn 3) or send a multi-turn conversation (`W4_LAT_Tech_SQL_2Turn`, `W5_T07_T08`).
- **Actual Result**:
  - Although `POST /api/opencode/session` and `POST .../prompt_async` correctly pass `directory=/data/aiops-qwen4/workspace/eval_scopes/sqlserver-v5-requal-20261228`, the browser continues polling `GET /api/opencode/permission`, `GET /api/opencode/question`, `GET /api/opencode/session/status`, and `GET /api/opencode/event` with **`directory=/data/aiops-qwen4/workspace/portal_live`** (`[]`).
  - Consequently: **(a)** **`Cho phép một lần` / `Từ chối` Permission cards and `Question` cards NEVER appear in the Web UI DOM** in `Eval QA` mode, hanging the session indefinitely unless replied via the scoped endpoint; **(b)** SSE `session.idle` completion is missed, leaving the red **`"Dừng"`** button stuck after Turn 1 finishes on the backend until the user reloads with `F5`.
- **Expected Result**: All `/api/opencode/{permission,question,session/status,event}` requests on `/chat` must bind dynamically to the active session's authoritative `directory` (`/data/aiops-qwen4/workspace/eval_scopes/<scope>`).
- **Evidence**: `evidence/defect_eval_qa_permission_blindness.json`, `screenshots/DEFECT_EvalQA_Permission_Popup_Missing_On_WebUI.png`, `screenshots/W4_LAT_Tech_SQL_2Turn_t2_eval_stuck_stop_before_f5.png`, `screenshots/W5_T07_T08_4Turn_Context_Safety_And_RejectRecovery_t2_eval_stuck_stop_before_f5.png`.
- **Operational Impact**: Blocks human interactive QA testers from seeing/clicking Permission & Question prompts or sending Turn 2 without `F5` in `Eval QA` mode.

---

### `QA-SQL-REQUAL-DEFECT-02` — **[P0 / P1 Blocking Axis C V5] Watcher C1 `300 s` Quantum Round-Robin Thrashing & 6-Minute `fresh → aged` Demotion Prevent Multi-Tool DBA Sessions from Completing Auto-Admission**
- **Steps to Reproduce**:
  1. Complete a multi-tool DBA investigation session (`W1_V5_A1_Seed`, `33` tools, or `W1_V5_BCtrl`, `28` tools) in `sqlserver-v5-requal-20261228`.
  2. Leave foreground Web UI **100% idle for `80.0` continuous minutes (`4,802 s`)** with `auto_reflection_enabled=true` and `auto_admit_policy.evaluation=true`, polling read-only `GET /api/learning/status` every `15 s`.
- **Actual Result**:
  - `A1_Seed` is demoted from `fair_queue_fresh_count` (`3 → 1 → 0`) into `aged` within `360 s` because `wait_cycles` increments while another session holds the worker.
  - Watcher pre-empts multi-chunk LLM reflection every `~300–530 s` and round-robins across **7 different multi-tool sessions in 3 scopes** (`ses_d44ea1...` ×4 quantums = `1,600+ s`, `B_ctrl` ×2 quantums = `922.6 s`, `A1_Seed` ×1 quantum = `345 s`, plus 4 backlog sessions) without **any** multi-tool session ever exiting `stage="reflection"` into `verification` or `auto_admission`.
  - After `80.0` continuous idle minutes + `6+` total evaluation hours, **`total_candidates` remained `102 → 102` (`+0`)** and **`requal_scope_candidates = 0`**.
- **Expected Result**: Fresh completed sessions in the active scope should retain `fresh` priority until receiving CPU/GPU service and run to completion (or persist per-chunk reflection checkpoints without re-doing/thrashing across stale backlog scopes) so `reflection → verification → auto_admission` completes within a realistic unattended window (`< 15–25` minutes).
- **Evidence**: `evidence/wave2_watcher_observation.json`, `evidence/wave2b_extended_observation.json`, `evidence/postrun_api_baseline_20261228.json`.
- **Operational Impact**: **Primary Axis C V5 Blocker (`NO-GO`)** — even with policy `ON` and `/ppc` UI fixed, newly solved multi-tool DBA incidents cannot become admitted V5 `EXPERIENCE.md` artifacts in real operations when backlog sessions exist.

---

### `QA-SQL-REQUAL-DEFECT-03` — **[P1 / P2] Newly Provisioned `eval_scopes/<scope>` Workspaces Do Not Emit `/api/learning/retrieval-evidence` / CAS Verification Telemetry**
- **Steps to Reproduce**:
  1. Provision a new evaluation scope (`sqlserver-v5-requal-20261228`) via `Eval QA` session creation.
  2. Run sessions where the agent natively calls `read` on `harnesses/auto_12ff9e9327/EXPERIENCE.md` (`ses_d442dd2cbffedccxds0hqf0i7G`), `harnesses/auto_aebe17d884/EXPERIENCE.md` (`ses_d4401fb4affejmUxbFLNFd54Yk`), and `harnesses/auto_c2367cd248/EXPERIENCE.md` (`ses_d43bb6bb8ffeRVjec625LrpP2e`, `ses_d437cc64affer6F0B5hX1DpXvV`).
  3. Query `GET /api/learning/retrieval-evidence` and `GET /api/learning/status`.
- **Actual Result**: `GET /api/learning/retrieval-evidence` contains **`0` records** for any session in `sqlserver-v5-requal-20261228` (`application_assessments_count` remained frozen at `5` from pre-run).
- **Expected Result**: `provision_evaluation_workspace()` must wire the retrieval/CAS provenance plugin identically to `portal_live` (or older seeded scopes) so every `EXPERIENCE.md` `read` inside a new `eval_scope` records `cas_integrity_verified` and `application_assessments` telemetry.
- **Evidence**: `evidence/postrun_api_baseline_20261228.json`, raw traces of `W3_V5_B2`, `W3_K07b`, `W5_T05`, `W5_V5_B4`.

---

## 3. Additional UI / UX & API Hygiene Observations (`OBS-01`..`03`)

- **`QA-SQL-REQUAL-OBS-01` (P3 UI Layout)**: On `/chat` (`1520×960`), toggling `Op` $\rightarrow$ `Eval QA` renders two duplicate `Eval scope / QA Token` input boxes in the narrow left sidebar, overflowing horizontally over the chat pane (`screenshots/W1_LAT_S1_Simple_2Turn_t1_completed.png`).
- **`QA-SQL-REQUAL-OBS-02` (P3 Error Code / UX)**: When `X-QA-Eval-Token` is empty or invalid on `:8443`, `POST /api/opencode/session` returns `HTTP 403 {"error": "cross_origin_forbidden", "detail": "Cross-origin evaluation directory access denied."}` (misleading error code for a same-origin `:8443` request missing `X-QA-Eval-Token`) and `/chat` displays no toast/banner explaining why `+ Phiên mới` failed (`screenshots/05_chat_eval_qa_missing_token_blocked_403.png`).
- **`QA-SQL-REQUAL-OBS-03` (P3 `/files` Scope Badge)**: `/files` lists scripts generated inside `eval_scopes/sqlserver-v5-requal-20261228/` alongside `portal_live` operational files without an `Eval QA` scope badge or scope filter dropdown (`screenshots/W5_files_after_T05_scratch_write.png`).
