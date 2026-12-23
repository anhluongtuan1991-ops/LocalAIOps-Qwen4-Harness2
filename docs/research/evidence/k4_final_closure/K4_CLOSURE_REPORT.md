# K4-FINAL-CLOSURE-CORE Report

- **Deployed App SHA (`/data/aiops-qwen4/app`, unchanged — no Core source bug found):** `dd93f3eb2bdb30b55eb5dd5d7515f1fe103fcbda` (`release/k3-go-live`)
- **Paired UI SHA (baseline reported in directive):** `c0052c9cad0ce813c2e4331ec093b1f7a4d220cc`
- **Invariants:** `262144` context, `Parallel=3`, `P5000 Helper=AUTO`, `harness2/` **39/39 untouched**, Strata `:8080` (`PID 803088`) & OpenCode `:4096` (`PID 144204`) untouched, auto-learning & Teacher MCP remain disabled.

## 1. `:8443` Contract & Raw Responses for Agent UI ([raw_8443_harness.json](raw_8443_harness.json))
- Confirmed Core returns **top-level** `strata_slots`: `{"status": "measured", "parallel": 3, "running": 0, "queued": 0, "available": 3}` and `ppc_state`: `{"running": false, "active_task_id": null, "last_result": null}`.
- Core API was **not** altered to match UI's wrong `ppc_state.slots.active` path; raw redacted `:8443` JSON for `GET /api/admin/harness`, `POST /api/admin/harness/candidates/{task_id}/accept|reject` (200/400/409), and `POST /api/admin/harness/improve` was published on Issue #2 (`#7990577288`).

## 2. K4-04 Concurrent Review, Rollback & Crash Recovery (`tests/test_k4_native_learning.py`)
- **Added & Verified (`test_k4_04_concurrent_different_ids_and_granular_rollback_recovery`):**
  1. Concurrent `accept` of **different** candidate IDs (`cand_diff_1`, `cand_diff_2`) -> both `200`, both recorded in `candidate_reviews.json` under `REVIEW_LOCK`.
  2. Injected failure writing `EXPERIENCE.md` (`Path.replace`) -> `500 PROMOTION_ROLLBACK`, `INDEX.md` SHA-256 unchanged, retry succeeds.
  3. Injected failure updating `INDEX.md` (`Library.rebuild_index`) -> `500 PROMOTION_ROLLBACK`, `INDEX.md` restored to pre-failure SHA-256, retry succeeds.
  4. Injected failure writing `candidate_reviews.json` (`_save_candidate_reviews`) -> `500 PROMOTION_ROLLBACK`, `EXPERIENCE.md` & `INDEX.md` restored to pre-failure SHA-256, retry succeeds.
  5. Corrupt `candidate_reviews.json` -> `500 CORRUPT_REVIEW_METADATA` (never treated as empty).
  6. Native `Library.entries()` and `Library.index.read_text()` read all recovered entries cleanly.
- **Exception Rollback vs Crash Recovery:** In-process exceptions trigger automatic `except` rollback (`EXPERIENCE.md`, `INDEX.md`, `candidate_reviews.json` restored); process crash mid-promotion is protected by atomic `temp.replace()` per file (`_save_candidate_reviews` uses `.candidate_reviews.json.tmp.<pid>.<tid>`) and `backups/k4_promote_*`, with `409 DUPLICATE_LIVE_ENTRY` preventing silent overwrite on retry.

## 3. K4-06 PPC Artifact Validation & Live Library Integrity ([live_closure_check.json](live_closure_check.json))
- Verified `k4_lab_pg_locks_v1` in `harness_library_candidates/` (`sha256=1b5906093afa52355d11778abcdbf17c89106a7b51f655cd7d0d2f76db969c63`, `status="pending_review"`, `run_id="operational-lab-oc-seq1/k4_lab_pg_locks_v1/c1"`).
- Verified `test_k4_06_ppc_incomplete_when_lesson_empty` + `test_k4_06_07_validation_missing_artifact_and_symlink`: `status="ok"` without valid lesson returns `ok=False, status="INCOMPLETE", error_code="MISSING_CANDIDATE_ARTIFACT"`.
- Verified **zero** test fixtures remain in live `harness_library` (`ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905` only) or `harness_library_candidates` (`k4_lab_pg_locks_v1` only), and `:8443` endpoints (`/health`, `/api/admin/status`, `/api/admin/telemetry`, `/api/admin/harness`, `/api/library/files`) all return `200`.

## 4. Regression & Limitations
- `python -m pytest tests/test_k4_native_learning.py tests/test_k3_knowledge_integration.py -v`: **`13 passed`**.
- **Known Limitations:** Live-chat Experience-only transfer remains **`PARTIAL`** (not re-run); `POST /api/sessions/{id}/reflect` remains `501 NATIVE_INCOMPATIBLE` on `:18000` (`403` at `:8443` allowlist).
