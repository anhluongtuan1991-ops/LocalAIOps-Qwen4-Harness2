# K4-FINAL-REMEDIATION Core↔UI Contract (`v1.2.0`)

## 1. `GET /api/harness` (via `:8443 /api/admin/harness`)
- **`ppc_state`:** `{ "running": boolean, "active_task_id": string | null, "last_result": object | null }`
- **`strata_slots`:** `{ "status": "measured" | "unknown", "parallel": number | null, "running": number | null, "queued": number | null, "available": number | null }` (derived directly from Strata `/metrics` `live.parallel`, `live.running`, `live.queued` — never inferred from `generating` or defaulted to `idle` on error).
- **`candidate_experience_entries`:** Array of:
  ```json
  {
    "task_id": "k4_lab_pg_locks_v1",
    "rel_path": "candidate_experiences/k4_lab_pg_locks_v1/EXPERIENCE.md",
    "provenance": "ppc_candidate",
    "status": "pending_review | accepted | rejected | incomplete",
    "reviewed_at": "2026-12-23T...Z | null",
    "review_note": "string | null",
    "promoted_rel_path": "harnesses/<task_id>/EXPERIENCE.md | null",
    "run_id": "string | null",
    "cue": "string | null",
    "lesson": "string | null",
    "evidence": "string | null",
    "confidence": "string | null",
    "conditions": "string | null",
    "applicable_conditions": "string | null",
    "sha256": "<64-hex> | null",
    "version": "<64-hex> | null",
    "bytes": 1234
  }
  ```

## 2. `POST /api/harness/candidates/{task_id}/accept` & `.../reject` (via `:8443`)
- **Required Request Body:**
  ```json
  {
    "expected_sha256": "<64-hex SHA-256 of the exact EXPERIENCE.md bytes viewed by Owner>",
    "review_note": "optional note (or reason for reject)"
  }
  ```
  (Aliases accepted: `sha256` or `version`, must match 64-hex SHA-256 of the single read snapshot.)
- **Error Responses (zero mutation on any error):**
  - `400 INVALID_TASK_ID` / `400 MISSING_CHECKSUM` / `400 INVALID_CHECKSUM`
  - `404 CANDIDATE_NOT_FOUND`
  - `409 STALE_CHECKSUM` (`{ ok: false, error_code: "STALE_CHECKSUM", expected_sha256, actual_sha256 }`)
  - `409 ALREADY_ACCEPTED` / `409 ALREADY_REJECTED` / `409 REVIEW_CONFLICT` / `409 DUPLICATE_LIVE_ENTRY`
  - `422 INVALID_CANDIDATE_EXPERIENCE` (missing valid `lesson`)
  - `500 CORRUPT_REVIEW_METADATA` / `500 PROMOTION_ROLLBACK`
- **Success (`200 OK`):**
  ```json
  {
    "ok": true,
    "task_id": "...",
    "status": "accepted | rejected",
    "sha256": "<64-hex>",
    "version": "<64-hex>",
    "reviewed_at": "2026-12-23T...Z",
    "review_note": "...",
    "promoted_rel_path": "harnesses/<task_id>/EXPERIENCE.md | null",
    "backup_dir": "string | null"
  }
  ```

## 3. `POST /api/harness/improve` (via `:8443 /api/admin/harness/improve`)
- Validates `task_id` (`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`, `".." not in task_id`) and `domain` (`"aiops"` only -> `400 INVALID_DOMAIN`).
- Checks `_query_strata_slot_status()`: holds if `status == "unknown"` and `chat_live_exclusive`, or `available <= 0` / `queued > 0` (`409 SLOTS_BUSY`).
- Returns `ok: true` **only** when `EXPERIENCE.md` exists and passes lesson/provenance validation; otherwise returns `500` (`status: "INCOMPLETE"`, `error_code: "MISSING_CANDIDATE_ARTIFACT"`), preserving raw evidence.

## 4. `POST /api/sessions/{id}/reflect`
- Remains `501 NATIVE_INCOMPATIBLE` at Core `:18000` (and `403` at Nginx `:8443` ingress allowlist, which intentionally blocks unmapped `/api/admin/*` POST paths).
