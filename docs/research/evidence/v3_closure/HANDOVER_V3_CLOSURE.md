# Handover: V3 Targeted Defect Closure (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `ce144fd9a582df95b40b736e7e4d46c3ba65dcb1`
- **Deployed Code SHA (`10.176.69.41`):** `89a9f652278aabbf1fdfdb39f53be09d0ca04c9c`
- **Invariant Config Preserved:** `qwen4-35b-a3b-compact`, `262144` context, `Parallel = 3`, `P5000 AUTO`, `harness2/` 39/39 untouched (`git diff harness2/` empty), `AIOPS_AUTO_LEARNING_REFLECTION=1`, `AIOPS_AUTO_LEARNING_AUTO_ADMIT=1`, `Teacher MCP OFF`.
- **Status:** `QA_REVIEW`

## 1. Workstream A — Automatic Learning Timeout (P0)
- **Root Causes Fixed:**
  1. `urllib.error.HTTPError` is a subclass of `urllib.error.URLError`; `_invoke_model_with_budget` (`runtime/auto_learning.py`) previously caught `URLError` before `HTTPError`, making HTTP 400 context overflow handling unreachable. Reordered so `HTTPError` precedes `TimeoutError` and `URLError`.
  2. Multi-tool traces (15K–60K+ tokens) exceeded the 300s socket timeout at `DEFAULT_TRACE_CHUNK_CHARS=120000`. Tuned `DEFAULT_TRACE_CHUNK_CHARS=48000`, `DEFAULT_STRATA_CALL_TIMEOUT_S=900`, and added `StrataCallTimeoutError(TimeoutError)` to all 3 adaptive lossless chunk-splitting loops (`Reflection`, `Verification`, `Assessment`) plus `_consolidate_list_via_model`.
- **Live Server State (`10.176.69.41`):**
  - `reflected_sessions_count: 94`, `total_candidates: 50` (`ADMITTED: 20`, `KNOWLEDGE_VERIFIED: 4`, `STALE: 3`, `FAILED_UNKNOWN: 23`), `per_session_errors: {}`.

## 2. Workstream B — Autonomous Experience Retrieval (P0)
- **Fixes Implemented (`runtime/knowledge_sync.py`, `runtime/auto_learning.py`, `runtime/web_server.py`):**
  1. Removed the silent `max_entries=40` cap and `200`-char cue truncation: `_collect_verified_experience_catalog` preserves full original `cue` strings verbatim.
  2. Added scalable two-tier navigation: when active `ADMITTED` entries exceed `inline_limit` (`AIOPS_AGENTS_INLINE_EXP_LIMIT`, default `80`), `_write_catalog_shards` writes full-cue per-category shard files under `harness_library/aiops/catalog_shards/<category>.md` and links them in `AGENTS.md` so zero entries are silently excluded.
  3. Verified `ADMITTED` status, non-`STALE`/`REJECTED`, and `EXPERIENCE.md` SHA-256 before listing in `AGENTS.md`.
  4. `refresh_portal_agents_pointers` returns structured status (`ok`, `entry_count`, `skipped_unverified`, `agents_sha256`, `error`) with retry; `AutoLearningStore` and `web_server.main()` (with `global LAST_LEARNING_WATCHER_ERROR`) surface any refresh error instead of swallowing exceptions.
- **Live Verification:** `portal_live/AGENTS.md` contains 23 verified experience entries with full cues & `sha256=`; `GET /api/admin/harness` returns `overall_status: MATCH`, `experience_library.status: MATCH`, `last_agents_refresh_error: None`.

## 3. Workstream C — Runtime & Autonomous Investigation
- **INFRA-01 (Parallel 3):** Verified 3 concurrent live OpenCode sessions on `10.176.69.41`:
  - `V3_P3_S1_PG` (`ses_d4ffc90abffe8XaWh4IzjBsag7`): `finish=stop`, `559` chars.
  - `V3_P3_S2_MSSQL` (`ses_d4ffc9047ffeejVEYdSqpDfCU3`): `finish=stop`, `190` chars.
  - `V3_P3_S3_SSH` (`ses_d4ffc902effebW6BwLZFHDywYj`): `finish=stop`, `815` chars.
- **INFRA-02 (Permission Reject Recovery):**
  - Enabled `experimental.continue_loop_on_deny: true` in `portal_live/opencode.json` AND auto-`PATCH /config` to live `opencode serve` (`:4096`) via `ensure_portal_opencode_config`.
  - Live E2E (`ses_d5006401cffe1VSZdSThKeDDCp`): `bash hostname` rejected (`per_2affbdfc10011nmdbTNS4mpRFL`) -> AI recognized rejection, did not stop silently, pivoted to `ssh_read` on `ep_42d07b7a` (`lab-infra`), and returned complete Vietnamese explanation (`finish=stop`).
- **INFRA-03 / INFRA-04 / UI-01:**
  - `ssh_read` allows `pgrep` and `pidof` while blocking compound/unsafe shells (`&&`, `;`, etc.).
  - `FileLibraryStore.register_artifact` (`runtime/file_library.py`) now deduplicates output artifacts by `(session_id, sha256, filename)` across `message_id` (preventing new 9x `proxy_chain_auditor.py` duplicates).
  - Read-only scope reminder added to `AGENTS.md` managed block without restricting authorized writes.

## 4. Test & Review Summary
- `tests/test_v3_remediation.py` + `tests/test_harness_integrity_sync.py`: **20/20 PASSED** (`29.57s`).
- Independent Code Review (`research` subagent): reviewed diff; flagged missing `global LAST_LEARNING_WATCHER_ERROR` in `web_server.py:main()`, which was fixed in `197d321`.

## 5. Honest Remaining Observations
- In neutral live probe `ses_d500164baffegELKUsOZmkwKmt`, AI solved the 2-tool query directly without calling `read` on `EXPERIENCE.md` (`EXPERIENCE_READS: 0`), and hit a `bash` permission prompt when `ep_42d07b7a` returned `curl` exit 7.
- Pre-existing 9 duplicate rows for `proxy_chain_auditor.py` in `file_assets` (session `ses_d5ca33edfffeOLXKK5YRwWyQ1n`) and `FP2_*` test sessions in OpenCode were preserved untouched per non-destructive policy.
- Model-level multilingual token leakage / 16,384 output token cap (`INFRA-03`) remains governed by Model weights + `systemprompt.md` Vietnamese rule without regex post-processing.
