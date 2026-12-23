# K3.3 Knowledge Core→UI API Contract (`v1.0.1`)

- **Branch:** `knowledge/k3-native-integration` (from `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Nginx `:8443` Routes:** `GET /api/admin/harness` -> `:18000/api/harness`; `GET /api/admin/harness/file` (and `/api/admin/harness/library/file`) -> `:18000/api/harness/file`; `GET /api/admin/sessions/{id}/messages` -> `:18000/api/sessions/{id}/messages`.

## 1. `GET /api/harness` (Backward-Compatible Extended Schema)
Existing fields (`files`, `library_index`, `library_entries`, `workspace_files`, `ppc_state`) remain intact:
- `library_entries`: `string[]` — exact list returned by `harness2.core.library.Library.entries()` (session/harness IDs; backward-compatible).
- `local_experience_entries`: `{ session_id: string, rel_path: string, provenance: "local_learned", bytes: number }[]` — structured local experience metadata (`harnesses/<session_id>/EXPERIENCE.md`).
- `active_workspace`: `string` — active OpenCode workspace path.
- `skills`:
  - `installed_count`: `number` (from `harness_active/skills`)
  - `workspace_staged_count`: `number` (from `<active_workspace>/.opencode/skills`)
  - `installed`: `SkillMeta[]` (`{ name, description, rel_path, bytes, sha256 }`)
  - `workspace_staged`: `SkillMeta[]` (`{ name, description, rel_path, bytes, sha256 }`)
  - `runtime_discovery`: `{ status: "unknown" | "measured", count: number | null, names: string[], reason: string }` — **NEVER** equates file presence in `.opencode/skills` with OpenCode runtime discovery.
- `memory`: `{ primary_source: string, rel_path: "LongTermMEMORY.md", bytes: number | null, sha256: string | null, in_sync_with_live: boolean | null, on_demand_modules: string[] }`
- `teacher_experiences`: `{ count: number, provenance: "teacher_candidate", index_path: string | null, entries: TeacherExpMeta[] }` (strictly separated from `local_experience_entries`).
- `reflection_status`: `{ live_session_reflect: "unavailable", http_status: 501, reason: "upstream_task_scoped_only", ppc_endpoint: "/api/harness/improve" }`.

## 2. `GET /api/harness/file` (Whitelisted Knowledge & Experience Reader)
- **Query:**
  - `?session_id=<id>` -> Local Experience `harnesses/<id>/EXPERIENCE.md` (`provenance: "local_learned"`)
  - `?rel_path=skills/<name>/SKILL.md` -> Admitted Skill (`provenance: "admitted_skill"`)
  - `?rel_path=LongTermMEMORY.md` -> Primary Memory (`provenance: "primary_memory"`)
  - `?rel_path=memory/<module>.md` -> On-demand Memory Module (`provenance: "memory_module"`)
  - `?rel_path=teacher_experiences/<rel>.md` -> Teacher Candidate Experience (`provenance: "teacher_candidate"`)
  - `?rel_path=INDEX.md` or `harnesses/<id>/EXPERIENCE.md` -> Local Library (`provenance: "local_learned"`)
- **Security:** Strictly contained to allowed directories. Rejects `..` and non-`.md` with `403 forbidden_path`; missing file returns `404 file_not_found`.
- **Response (`200 OK`):** `{ ok: true, rel_path, provenance, content, bytes, sha256 }`.

## 3. `GET /api/sessions/{id}/messages` (`knowledge_usage`)
Parsed from real OpenCode `opencode-local.db` (`mode=ro`) `skill` and `read` tool parts (never fakes `0` for legacy or token-only sessions):
```json
{
  "measured": true,
  "retrieval_status": "measured" | "unknown",
  "application_status": "not_evaluated_by_telemetry",
  "skill_calls": [{ "name": "...", "status": "completed" | "error" | "running" | "unknown", "tool_call_id": "...", "error": null }],
  "experience_reads": [{ "path": "...", "status": "completed" | "error" | "running" | "unknown", "tool_call_id": "...", "error": null }],
  "memory_reads": [{ "path": "...", "status": "completed" | "error" | "running" | "unknown", "tool_call_id": "...", "error": null }],
  "completed_skill_calls": ["..."],
  "completed_experience_reads": ["..."],
  "completed_memory_reads": ["..."],
  "failed_or_pending_calls": 0
}
```
- When `retrieval_status === "unknown"` (unsynced or token-only legacy session), `measured` is `false`.
- Failed/running `skill` or `read` calls appear in `skill_calls`/`experience_reads`/`memory_reads` with their actual `status` and increment `failed_or_pending_calls`, and are **excluded** from `completed_*`.
