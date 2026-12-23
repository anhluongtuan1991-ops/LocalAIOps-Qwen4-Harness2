# K4-CORE — Native Experience Learning Report

- **Branch / Deployed App SHA (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `567b151b36c6756b613281f69017ce78732f6ada`
- **Hardware / Runtime Invariants Preserved:** `262144` context (256K), `Parallel = 3`, `P5000 Helper = AUTO`, `RTX 2070 SUPER` Main, `harness2/` **39/39 untouched**.
- **Knowledge & Live Protection:** K3 baseline (`22` skills, `5` memory modules, `34` teacher candidates, `3` local entries, `LongTermMEMORY.md` sha256 `c0bdf4abd9dc9361f1c37c2436d6403a244a7712159579cb54b6e1e0e4dda151`) is **100% unchanged** (`guards_and_manifest.json`). Background learning & Teacher MCP remain disabled.

## 1. Native Contract & Source Provenance
- **Retrospective Session Reflection (`POST /api/sessions/{sid}/reflect`):** Returns **HTTP `501 NATIVE_INCOMPATIBLE`** (`runtime/web_server.py`). Upstream `harness2/core/schedule.py:561-616` and `harness2/core/selection.py:402-505` (`reflect_adoption`) only support task-scoped PPC (`schedule.run_task(task_id, k, ...)` requiring `RunView` rollouts, `candidates`, `adoption.json`, and `harness_dir`), not arbitrary completed chat sessions.
- **Task-Scoped Native PPC (`POST /api/harness/improve`):**
  - Uses `k=1`, `modes=["seq"]` (`runtime/harness_adapter.py:run_propose_probe_compose`), isolated under `harness_library_candidates/aiops/harnesses/<task_id>/` and `ppc_runs/<task_id>/` (`candidate_only=True` default).
  - Updated concurrency guard (`_current_strata_parallel()` in `runtime/web_server.py`): permits PPC when Strata `--parallel >= 2` (leaves `>=2` slots free on `--parallel 3`), while holding with `409 CHAT_LIVE_EXCLUSIVE` only if `parallel < 2`. Protected by `PPC_LOCK` (`409 PPC_ALREADY_RUNNING`), `403 CANDIDATE_ONLY_REQUIRED`, `400 INVALID_TASK_ID`, and `409 DUPLICATE_TASK_ID`.
  - Contract published at [`CONTRACT.md`](CONTRACT.md) and posted on Issue #2 (`#7985699089`).

## 2. Scoped Lab PPC Pilot (`k4_lab_pg_locks_v1`)
- **Executed via:** `POST http://127.0.0.1:18000/api/harness/improve` (`k=1`, `modes=["seq"]`, `candidate_only=True`)
- **Result:** `ok: true, status: "ok"`, authored `skills/postgresql-status-snapshot/SKILL.md` (40 lines) and `candidate_experiences/k4_lab_pg_locks_v1/EXPERIENCE.md` (`provenance: "ppc_candidate"`).
- **Guard & Readback Verification (`guards_and_manifest.json`):**
  - `POST /api/sessions/ses_k4_check/reflect` → `501 NATIVE_INCOMPATIBLE`
  - `POST /api/harness/improve` (`candidate_only=false` without approval) → `403 CANDIDATE_ONLY_REQUIRED`
  - `POST /api/harness/improve` (`task_id="k4_lab_pg_locks_v1"` duplicate) → `409 DUPLICATE_TASK_ID`
  - `GET https://10.176.69.41:8443/api/admin/harness/file?rel_path=candidate_experiences/k4_lab_pg_locks_v1/EXPERIENCE.md` → `200 OK`

## 3. Independent Transfer Test (`transfer_test_result.json`)
- **Prompt (no skill/file hints):** Read-only PostgreSQL Lab health check (`client backend` connections, active wait events, deadlock counter, top DB sizes).
- **Baseline (`/data/aiops-qwen4/workspace/portal_live`, `ses_d5df44...`):** `48.16s`, `5` `db_read` calls, `0` errors, `skills=[]`, tokens `in=6355, cache_read=40304, out=819, reasoning=236`. Accurate report across all 4 categories.
- **With Candidate Skill (`/tmp/k4_transfer_ws`, `ses_d5df39...`):** `118.38s`, **autonomously** invoked `skill(name="postgresql-status-snapshot")` (`completed`) + `4` `db_read` calls (`0` errors), tokens `in=21633, cache_read=40596, out=959, reasoning=1032`. Applied learned `backend_type='client backend'` filter, structured wait-event table, and verbatim query provenance (`4` DB queries vs `5`), though slower and higher token cost on a clean healthy DB (plus a minor endpoint ID typo in the header note).
- **Honest Verdict:** Native end-to-end `PPC -> Candidate Skill/Experience -> Autonomous Discovery & Transfer` works cleanly (`0` tool errors, fewer DB queries), but because `baseline` already solved the simple healthy Lab DB faster (`48.16s` vs `118.38s`), `k4_lab_pg_locks_v1` remains in `harness_library_candidates/` awaiting Owner review rather than auto-promoting to live.

## 4. Regression Tests
- `python -m pytest tests/test_k4_native_learning.py tests/test_k3_knowledge_integration.py -v`: **`9 passed`**.
- `git diff --name-only origin/main -- harness2/`: **empty** (`39/39` upstream files untouched).
