# BLACKBOX FINAL REMEDIATION & SYSTEM PROMPT IMPLEMENTATION — CLOSURE REPORT

- **Branch / Deployed App SHA (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `6f6646e02dbed45f5dc1bcf4031334ec988dc47fa`
- **Paired UI SHA (`feature/all-in-one-web-ui`):** `70c768e508a4bf68b913537f4b27c0a62215c2cf` (plus `6d28f2cfbf1add012f4ecda7926f45539dd229fd`)
- **Process PIDs (Before → After):**
  - Strata `:8080`: **`PID 803088`** → **`PID 803088`** (untouched; `262144` / `Parallel=3` / `P5000 Helper=AUTO` / `qwen4-35b-a3b-compact`)
  - OpenCode Serve `:4096`: **`PID 144204`** → **`PID 144204`** (untouched; reloaded `portal_live` via scoped `POST /instance/dispose`)
  - Backend `:18000`: restarted cleanly for `6f6646e0` (`python3 -m runtime.web_server --host 0.0.0.0 --port 18000`)
- **Invariants:** `harness2/` **39/39 untouched**; Auto-learning & Teacher MCP OFF; `k4_lab_pg_locks_v1` remains `pending_review`.

## 1. System Prompt Audit & Replacement (`dispose_and_prompt_snapshot.json`)
- **Prompt Layers Audited in `portal_live`:**
  1. OpenCode Native System Prompt + tool schemas + `.opencode/skills/` frontmatter
  2. `AGENTS.md` composed by `runtime/harness_adapter.py:build_opencode_agents_md()` (L83–122) from `systemprompt.md`, `guardrails.md` (`131` B), `LongTermMEMORY.md` (`3,298` B), `tool_descriptions/tool_guidance.md` (`272` B), On-Demand Knowledge pointers, dynamic `env_summary` (`inventory.prompt_metadata_summary()`, secret-free), and `K3_KNOWLEDGE_POINTERS`.
- **Before vs After (`systemprompt.md` & `AGENTS.md`):**
  - **Old `systemprompt.md`:** `1,046` bytes, `sha256=7b7212048c66351f79c778aed08b2fd7163c195250e4c11d0cc235ab62b8d741`
  - **New `systemprompt.md` (Owner-approved `#7995286467`):** `2,282` bytes, `sha256=9318b9b34d5...` (exact hash in `dispose_and_prompt_snapshot.json`)
  - **Old `AGENTS.md`:** `7,985` bytes (`sha256=aa111272edd79bb46210983db763a7a804a0ca096507cd53e8c9cbc297d7000a`)
  - **New `AGENTS.md`:** `9,221` bytes (exact hash in `dispose_and_prompt_snapshot.json`)
  - **Backup Location:** `/data/aiops-qwen4/backups/bb_closure_20261223_140119` (or exact path in `dispose_and_prompt_snapshot.json`)

## 2. Knowledge Runtime Reload (`POST /instance/dispose`)
- **Before Dispose:** `skills.runtime_discovery`: `status="measured", count=0` (`PID 144204` cached Dec 21 state).
- **Dispose Executed:** `POST http://127.0.0.1:4096/instance/dispose?directory=/data/aiops-qwen4/workspace/portal_live` → `true` (after verifying Strata `live.running == 0`).
- **After Dispose:** `skills.runtime_discovery`: **`status="measured", count=22`** (all 22 skills live on `portal_live`!).
- **Knowledge Inventory Preserved:** `22` installed/staged skills, `5` memory modules, `34` teacher candidates, `3` local entries (`ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`), `1` PPC candidate (`k4_lab_pg_locks_v1`).

## 3. Core Fixes & Live Verification (`live_smoke_traces.json`)
- **`collect_admin_status()` (`runtime/web_server.py:404-466`):** Distinguishes `status="unknown"` from `0` / empty, and parses `opencode_session_statuses` (`busy` vs `retry` vs `idle`) + `opencode_pending_permissions`.
- **`configure_portal_opencode_permissions()` (`runtime/harness_adapter.py:150-208`):** Narrow `external_directory` read-allow on `harness_library/aiops` & `knowledge_teacher/candidate_experiences`; `edit` `deny` on both relative and absolute paths for `references/**`, `memory/**`, `.opencode/skills/**`, `skills/**`, `LongTermMEMORY.md`, `AGENTS.md`, `harness_active/**`, `harness_library/**`, `knowledge_teacher/**`; `scratch/**` `allow`.
- **Live Smoke on `portal_live` (`live_smoke_traces.json`):**
  - `portal_live_investigate` (`43.65s`, tokens `in=8844, cache=31251, out=320, reasoning=183`): `db_read` (`ep_c9ae9c17`, `0.077s`) + `read` (`/data/aiops-qwen4/harness_library/aiops/INDEX.md`) both **`completed`**, zero `external_directory: deny`, accurate Vietnamese summary.
  - `workspace_boundary`: `write` + `bash` in `scratch/bb_smoke.py` **`completed` (`SCRATCH_OK`)**.
  - `general_question` (`smax` vs `slim` HAProxy): model attempted `curl` to `18404/stats` (rejected by smoke harness) because HAProxy Lab URL was present in `AGENTS.md`.
- **Regression Tests:** `python -m pytest tests/test_blackbox_remediation.py tests/test_k4_native_learning.py tests/test_issue4_sql_evidence.py -v` → **`13 passed`**.

## 4. Remaining Limitations (Honest `PARTIAL` Disclosure)
1. **Bash vs `edit` Guard:** OpenCode's `edit` permission blocks `references/**` writes, while approved `bash` commands execute under the `anhlt` OS user (governed by `bash: {"*": "ask"}`).
2. **Experience-Only Live Transfer:** `portal_live_investigate` proved `INDEX.md` is now readable without `external_directory: deny`; autonomous unprompted transfer across unrelated tasks remains `PARTIAL` (not re-benchmarked).
3. **Stale OpenCode Sessions:** `ses_d5ec22263ffeHPqGbClv81JueA` & `ses_d5d05066bffefdO0YRHj0xNl5S` remain visible in OpenCode `/session/status` (surfaced truthfully by `collect_admin_status()`, never auto-approved or deleted).
