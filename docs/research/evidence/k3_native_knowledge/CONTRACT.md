# K3.3 Knowledge Core→UI API Contract (`v1.0.0`)

- **Branch:** `knowledge/k3-native-integration` (from `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Nginx `:8443` Routes:** `GET /api/admin/harness` -> `:18000/api/harness`; `GET /api/admin/harness/file` (and `/api/admin/harness/library/file`) -> `:18000/api/harness/file`; `GET /api/admin/sessions/{id}/messages` -> `:18000/api/sessions/{id}/messages`.

## 1. `GET /api/harness` (Backward-Compatible Extended Schema)
Existing fields (`files`, `library_index`, `library_entries`, `workspace_files`, `ppc_state`) remain intact. Added fields:
- `active_workspace`: `string` — active OpenCode workspace path.
- `skills`: `{ installed_count: number, discovered_count: number, installed: SkillMeta[], discovered: SkillMeta[] }`
- `memory`: `{ primary_source: string, bytes: number | null, sha256: string | null, in_sync_with_live: boolean | null, on_demand_modules: string[] }`
- `teacher_experiences`: `{ count: number, provenance: "teacher_candidate", index_path: string | null, entries: TeacherExpMeta[] }` (strictly separated from `library_entries` where `provenance: "local_learned"`).
- `reflection_status`: `{ live_session_reflect: "unavailable", http_status: 501, reason: "upstream_task_scoped_only", ppc_endpoint: "/api/harness/improve" }`.

## 2. `GET /api/harness/file` (Whitelisted Knowledge & Experience Reader)
- **Query:** `?session_id=<id>` (for Local Experience `harnesses/<id>/EXPERIENCE.md`) OR `?rel_path=teacher_experiences/<rel>.md` OR `?rel_path=memory/<module>.md` OR `?rel_path=INDEX.md`.
- **Security:** Strictly contained to `harness_library/aiops/`, `knowledge_teacher/candidate_experiences/`, and `harness_active/memory/`. Rejects `..` and non-`.md` with `403 forbidden_path`; missing file returns `404 file_not_found`.
- **Response (`200 OK`):** `{ ok: true, rel_path, provenance: "local_learned"|"teacher_candidate"|"memory_module", content, bytes, sha256 }`.

## 3. `GET /api/sessions/{id}/messages` (`knowledge_usage`)
Adds `knowledge_usage: { measured: boolean, skill_calls: string[], experience_reads: string[], memory_reads: string[] }` parsed from real OpenCode `opencode-local.db` (`mode=ro`) `skill` and `read` tool parts. `measured: false` when session telemetry is not synced (never fakes `0` as measured).
