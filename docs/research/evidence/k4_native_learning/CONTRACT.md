# K4-FINAL Native Experience Learning & Candidate Review Contract (`v1.1.0`)

## 1. Retrospective Session Reflection (`POST /api/sessions/{id}/reflect`)
- **Status:** HTTP `501 Not Implemented` (`error_code: "NATIVE_INCOMPATIBLE"`, `status: "BLOCKED"`).
- **Reason:** Upstream `harness2/core/schedule.py` & `selection.py:402-505` only support task-scoped PPC (`schedule.run_task(task_id, k, ...)`), not arbitrary completed chat sessions.

## 2. Task-Scoped Native PPC (`POST /api/harness/improve` -> `:8443 /api/admin/harness/improve`)
- Always creates a **candidate** (`candidate_only=True`, `k=1`, `modes=["seq"]`) in `harness_library_candidates/aiops/harnesses/<task_id>/EXPERIENCE.md` (`status: "pending_review"`). Passing `candidate_only: false` returns `403 CANDIDATE_ONLY_REQUIRED`.
- **Concurrency:** Permitted when Strata `--parallel >= 2` and `busy_slots < parallel` (returns `409 SLOTS_BUSY` if all slots are occupied, `409 PPC_ALREADY_RUNNING` if another PPC is running, `409 DUPLICATE_TASK_ID` if `task_id` exists).

## 3. Manual Candidate Review (`POST /api/harness/candidates/{task_id}/accept|reject` -> `:8443 /api/admin/harness/candidates/{task_id}/accept|reject`)
- **`GET /api/harness` (`candidate_experience_entries`):** Each entry exposes `{ task_id, rel_path, provenance: "ppc_candidate", status: "pending_review"|"accepted"|"rejected"|"incomplete", reviewed_at, review_note, promoted_rel_path, run_id, cue, lesson, evidence, confidence, conditions, sha256, bytes }` (`null` when absent).
- **`POST .../accept`:** Selectively copies **only** `EXPERIENCE.md` into `harness_library/aiops/harnesses/<task_id>/EXPERIENCE.md` (with `INDEX.md.bak` under `backups/k4_promote_*`), rebuilds `INDEX.md`, and records `"accepted"` in `candidate_reviews.json`. Never adopts incomplete generated harness trees or overwrites `harness_active`/`portal_live`. Returns `409 DUPLICATE_LIVE_ENTRY` if already present, `404 CANDIDATE_NOT_FOUND` if missing.
- **`POST .../reject`:** Marks `"rejected"` with `reason` without modifying live `harness_library`.
