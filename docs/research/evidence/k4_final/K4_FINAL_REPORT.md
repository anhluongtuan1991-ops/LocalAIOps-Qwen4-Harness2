# K4-FINAL-CORE — Integration, LTM Fix, Candidate Review & Transfer Report

- **Branch / Deployed App SHA (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `82b4cf2ca6600579ca4692133e0845f5a1de86bb`
- **Process States (`10.176.69.41`):**
  - Backend `:18000`: **`PID 912646`** (`python3 -m runtime.web_server --host 0.0.0.0 --port 18000`)
  - Strata `:8080`: **`PID 803088`** untouched (`262144`, `Parallel=3`, `P5000 Helper=AUTO`, `qwen4-35b-a3b-compact`)
  - OpenCode Serve `:4096`: **`PID 144204`** untouched
- **Invariants:** `harness2/` **39/39 untouched**; K3 baseline (`22` skills, `5` memory modules, `34` teacher candidates, `3` local entries `ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`) preserved; background learning & Teacher MCP remain disabled.

## 1. Fix 1 — Sửa tri thức sai tại nguồn (`ltm_fix_manifest.json`)
- **Root Cause:** `LongTermMEMORY.md` (lines 2, 10, 14), `runtime/agent_loop.py:49` (`tool_guidance.md`), `runtime/inventory.py:1222,1230`, and `runtime/harness_adapter.py:117` referenced legacy tool names (`inventory_list`, `inventory_get`, `endpoint_exec`) and did not distinguish **native tool `db_read(endpoint_id, sql)`** from **CLI `python3 -m runtime.inventory exec-ro <endpoint_id> "<SQL>"`** (verified via `python -m runtime.inventory --help`).
- **Fix Applied & Synced:** Updated all 4 source locations + `harness_active/LongTermMEMORY.md` (`sha256`: `c0bdf4abd9dc9361f1c37c2436d6403a244a7712159579cb54b6e1e0e4dda151` → `893bf9ff7f7cb241a97fb29a4cfcb9fb8d98fb31135147808764cd8c528cf193`), synced `portal_live/LongTermMEMORY.md` (`in_sync_with_live=true`), `tool_guidance.md`, and rebuilt `portal_live/AGENTS.md` (with backups in `/data/aiops-qwen4/backups/k4_final_ltm_fix/`).
- **Lab CLI Proof:** `python3 -m runtime.inventory exec-ro ep_c9ae9c17 "SELECT count(*) AS incidents_total FROM incidents;"` returned `{"ok": true, "protocol": "PostgreSQL", "read_only_enforced": true, ...}`.

## 2. Fix 2 — Candidate Review/Admission & Harness Tree Drift (`e2e_8443_review.json`)
- **Drift Root Cause:** Upstream `harness2/substrate/opencode.py` (`OPENCODE_SURFACE`) tracks `skills/` and `always_on` files only (not `memory/`, `references/`, `scripts/`), so `Library.add` stores a partial surface tree in `harnesses/<id>/harness/`. Therefore, `POST /api/harness/candidates/{task_id}/accept` **never** adopts the generated full `harness/` tree; it selectively copies **only** `EXPERIENCE.md` into `harness_library/aiops/harnesses/<task_id>/EXPERIENCE.md` (backing up `INDEX.md` first) and calls `Library.rebuild_index()`.
- **Contract & Endpoints (`CONTRACT.md v1.1.0`):**
  - Removed `owner_approved_promote` request boolean from `POST /api/harness/improve` (always creates `candidate_only=True`, `status="pending_review"`, returning `403 CANDIDATE_ONLY_REQUIRED` if `candidate_only=false`).
  - `GET /api/admin/harness` (`candidate_experience_entries`) exposes real parsed fields (`run_id`, `cue`, `lesson`, `evidence`, `confidence`, `conditions`, `sha256`, `status`, `reviewed_at`, `review_note`, `promoted_rel_path` — `null` if absent). `k4_lab_pg_locks_v1` remains `pending_review` (`confidence: low — ...`).
  - Verified live via `https://10.176.69.41:8443`: `accept=200`, `duplicate_accept=409 DUPLICATE_LIVE_ENTRY`, `reject=200` (using synthetic test entries cleaned up afterward).

## 3. Fix 3 — Autonomous Experience Transfer A/B (`transfer_exp_ab.json`)
- **Setup:** Identical `portal_live` environment/22 skills/fixed LTM/`db_read` tool; `experience_only` workspace pointed `AGENTS.md` `EXPERIENCE LIBRARY` to `/tmp/k4_final_exp_lib/aiops/INDEX.md` containing `k4_lab_pg_locks_v1/EXPERIENCE.md` (**no** extra `SKILL.md`, **no** filename hints).
- **Results:**
  - `baseline` (`ses_d5db91301ffeHzK6BYuJdDPS2w`): `66.21s`, `5` `db_read` (`0` errors), `skills=[]`, `exp_reads=[]`, tokens `in=6757, cache_read=56459, out=860, reasoning=1147`.
  - `experience_only` (`ses_d5db80fd9ffe4kNDs5q6pPP6TE`): `110.37s`, `5` `db_read` (`0` errors), `skills=[]`, `exp_reads=[]`, tokens `in=21702, cache_read=20220, out=884, reasoning=861`.
- **Truthful Assessment:** While Skill-level transfer (`postgresql-status-snapshot/SKILL.md` in K4-CORE) triggered autonomously via OpenCode's native `skill` tool, passive `EXPERIENCE.md` pointer in `AGENTS.md` did **not** trigger an autonomous `read` call in live chat when the model already solved the PostgreSQL Lab query cleanly with `0` errors using `db_read`. Reported honestly as **PARTIAL** for live-chat Experience-only transfer.

## 4. Fix 4 — Concurrency & Regression Tests
- `_current_strata_slots()` reads `(parallel_slots, busy_or_queued_slots)` from live Strata telemetry (`collect_telemetry()`), deferring `/improve` with `409 SLOTS_BUSY` if all slots are busy, `409 PPC_ALREADY_RUNNING` under `PPC_LOCK`, and `409 CHAT_LIVE_EXCLUSIVE` if `parallel < 2`.
- Nginx `:8443` (`/etc/nginx/sites-enabled/aiops-portal.conf`, backup `aiops-portal.conf.bak_k4`) updated to route `POST /api/admin/harness/(improve|candidates/[A-Za-z0-9_.-]+/(accept|reject))`.
- `python -m pytest tests/test_k4_native_learning.py tests/test_k3_knowledge_integration.py -v`: **`9 passed`**.
