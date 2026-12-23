# K4-CORE Native Experience Learning Contract (`v1.0.0`)

## 1. Retrospective Session Reflection (`POST /api/sessions/{id}/reflect`)
- **Status:** HTTP `501 Not Implemented` (`error_code: "NATIVE_INCOMPATIBLE"`, `status: "BLOCKED"`).
- **Reason:** Upstream `harness2/core/schedule.py` & `selection.py:402-505` (`reflect_adoption`) only support task-scoped PPC (`schedule.run_task(task_id, k, ...)` requiring `RunView` rollouts, `candidates`, `adoption.json`, and `harness_dir`), **not** arbitrary completed chat sessions.
- **Response (`501`):**
```json
{
  "ok": false,
  "status": "BLOCKED",
  "error_code": "NATIVE_INCOMPATIBLE",
  "session_id": "<sid>",
  "supported_mode": "task_scoped_ppc",
  "ppc_endpoint": "/api/harness/improve",
  "candidate_only_default": true,
  "k": 1,
  "error": "Upstream Harness² only runs reflection inside schedule.run_task via Proposer(claude_cli|opencode); custom reflect_and_record is disabled per UPSTREAM BASELINE FIRST."
}
```

## 2. Task-Scoped Native PPC (`POST /api/harness/improve`)
- **Concurrency:** Uses `k=1`, `modes=["seq"]` on `Strata --parallel 3` (runs only when `_current_strata_parallel() >= 2` if `chat_live_exclusive.flag` is set; leaves `>=2` slots free for live chat; protected by `PPC_LOCK` so concurrent PPC returns `409 PPC_ALREADY_RUNNING`).
- **Safety:** `candidate_only` defaults to `true` (writes to isolated `harness_library_candidates/aiops/harnesses/<task_id>/` and `ppc_runs/<task_id>/`, never mutating `harness_active`, `portal_live`, or live `harness_library`). Setting `candidate_only=false` without `owner_approved_promote=true` returns `403 CANDIDATE_ONLY_REQUIRED`. Duplicate `task_id` returns `409 DUPLICATE_TASK_ID`. Invalid `task_id` returns `400 INVALID_TASK_ID`.
- **Request:** `{ "task_id": "<safe_id>", "prompt": "<lab_task_prompt>", "domain": "aiops", "candidate_only": true }`
- **Response (`200 OK`):** `{ ok, status, task_id, candidate_only: true, k: 1, modes: ["seq"], library_root, experience_rel_path: "candidate_experiences/<task_id>/EXPERIENCE.md", provenance: { task_id, domain, candidate_only, k, modes }, errors, result, elapsed_s }`.

## 3. Candidate Inspection (`GET /api/harness` & `GET /api/harness/file`)
- `GET /api/harness` adds `candidate_experience_entries: [{ task_id, rel_path, provenance: "ppc_candidate", bytes }]` (strictly separated from `local_experience_entries` and `teacher_experiences`) and updates `reflection_status` (`task_scoped_ppc_available: true`, `candidate_only_default: true`, `k: 1`).
- `GET /api/harness/file?rel_path=candidate_experiences/<task_id>/EXPERIENCE.md` returns `200 OK` with `provenance: "ppc_candidate"`.
