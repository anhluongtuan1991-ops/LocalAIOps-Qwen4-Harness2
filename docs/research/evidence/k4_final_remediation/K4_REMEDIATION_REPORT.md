# K4-FINAL-REMEDIATION-CORE Report

- **Branch / Deployed App SHA (`/data/aiops-qwen4/app`):** `release/k3-go-live` @ `dd93f3eb2bdb30b55eb5dd5d7515f1fe103fcbda`
- **Process States (`10.176.69.41`):**
  - Backend `:18000`: `python3 -m runtime.web_server --host 0.0.0.0 --port 18000` (restarted cleanly)
  - Strata `:8080`: **`PID 803088`** untouched (`262144`, `Parallel=3`, `P5000 Helper=AUTO`, `qwen4-35b-a3b-compact`)
  - OpenCode Serve `:4096`: **`PID 144204`** untouched
- **Invariants:** `harness2/` **39/39 untouched**; K3 knowledge (`22` skills, `5` memory modules, `34` teacher candidates, `3` local entries `ses_051a9acd7181`, `ses_a9a74ddcfe76`, `ses_b3e5fe1bf905`) preserved; `k4_lab_pg_locks_v1` remains `pending_review`; auto-learning & Teacher MCP remain disabled.

## 1. Defect Matrix (`K4-01` – `K4-10`)

| Defect | Root Cause | Source Fix | Verification |
| :--- | :--- | :--- | :--- |
| **K4-01 / K4-02** | `accept`/`reject` ignored UI SHA/version, vulnerable to TOCTOU. | `runtime/web_server.py`: require `expected_sha256` (or `sha256`/`version` 64-hex), read single `snapshot_bytes`, return `400 MISSING_CHECKSUM` / `400 INVALID_CHECKSUM` / `409 STALE_CHECKSUM`. | Unit + live `:8443` E2E (`live_8443_e2e.json`: `missing=400`, `invalid=400`, `stale=409`, `exact=200`). |
| **K4-03 / K4-04** | Shared `.candidate_reviews.json.tmp` race; corrupt JSON treated as `{}`; cross-action/rollback missing. | `REVIEW_LOCK`, unique PID/TID temp file + `os.replace`, `CorruptReviewMetadataError` (`500`), strict state machine (`ALREADY_ACCEPTED`, `ALREADY_REJECTED`, `REVIEW_CONFLICT`), `422 INVALID_CANDIDATE_EXPERIENCE`, full `try/except` rollback (`500 PROMOTION_ROLLBACK`). | `test_k4_03_04_state_consistency_concurrency_rollback_and_corrupt` + live `:8443` E2E (`dup=409`, `cross=409`). |
| **K4-05** | `_current_strata_slots()` inferred `generating=1` / `exception=idle` and missed `strata_metrics.live`. | `_STRATA_LIVE_FIELDS` adds `parallel`, `running`; `_query_strata_slot_status()` reads `strata_metrics.live.{parallel,running,queued}` and returns `status: "unknown"` when unavailable. | `test_k4_05_real_strata_slot_parser` + live `:8443` (`/api/admin/harness` `strata_slots: {status:"measured", parallel:3, running:0, queued:0, available:3}`). |
| **K4-06** | `run_propose_probe_compose` returned `ok: True` without checking `EXPERIENCE.md` lesson/provenance; missing `active_task_id`. | `validate_candidate_experience()` checks file + non-empty `lesson` + provenance (`MISSING_CANDIDATE_ARTIFACT` / `INCOMPLETE`); `PPC_STATE` tracks `active_task_id`. | `test_k4_06_07_validation_missing_artifact_and_symlink`. |
| **K4-07** | `task_id` allowed `.` / `..`; `domain` unvalidated. | `is_valid_task_id()` (`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$` without `..`), `ALLOWED_DOMAINS=("aiops",)` (`400 INVALID_DOMAIN`), symlink escape blocked by `_safe_contained_file`. | `test_k4_06_07` + live `:8443` (`invalid_domain=400`). |
| **K4-08 / K4-09 / K4-10** | Contract fields (`conditions`, `version`, `strata_slots`, `active_task_id`) & `:8443` `403` vs `:18000` `501` `/reflect` needed alignment. | Published `CONTRACT.md v1.2.0` on Issue #2 (`#7990145143`); aligned `version=sha256`, `conditions`/`applicable_conditions`, `strata_slots`, `active_task_id`, and `:8443` ingress behavior. | `live_8443_e2e.json` + Issue #2 alignment. |

## 2. Regression & Known Limitations
- `python -m pytest tests/test_k4_native_learning.py tests/test_k3_knowledge_integration.py -v`: **`11 passed`**.
- `git diff --name-only origin/main -- harness2/`: **empty** (`39/39` untouched).
- **Honest Limitations:**
  - Live-chat Experience-only transfer remains **`PARTIAL`** (established in K4-FINAL `transfer_exp_ab.json`: passive `EXPERIENCE.md` pointer in `AGENTS.md` did not trigger autonomous `read` in live chat when `db_read` already solved the Lab query with 0 errors).
  - `POST /api/sessions/{id}/reflect` remains `501 NATIVE_INCOMPATIBLE` on `:18000` (`403` at Nginx `:8443` allowlist).
