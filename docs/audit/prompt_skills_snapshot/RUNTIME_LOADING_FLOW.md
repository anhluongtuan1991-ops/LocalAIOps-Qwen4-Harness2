# RUNTIME_LOADING_FLOW

1. **Always-On (Session Start):**
   - OpenCode `instruction.ts` loads `portal_live/AGENTS.md` (which includes the managed `K3_KNOWLEDGE_POINTERS` catalog of verified `ADMITTED` experience cues + `sha256`, plus `CONFIGURED INVENTORY`).
   - OpenCode injects native system/tool schemas (`bash`, `read`, `edit`, `db_read`, `ssh_read`, `skill`) and the list of 22 discovered Skill names/descriptions from `portal_live/.opencode/skills/*/SKILL.md`.
   - `opencode.json` (plus live `PATCH /config` verified by `GET /config`) applies `experimental.continue_loop_on_deny: true` and `external_directory` `allow` for `/data/aiops-qwen4/harness_library/aiops/**`.
2. **On-Demand (When Model Selects):**
   - Model calls `skill` to load full `SKILL.md`.
   - Model calls `read` on `harness_library/aiops/harnesses/<id>/EXPERIENCE.md` (or `catalog_shards/*.md`, `memory/*.md`, `knowledge_teacher/candidate_experiences/INDEX.md`).
3. **Background Auto-Learning (`web_server.py` + `auto_learning.py`):**
   - `_auto_learning_watcher` yields to active chat (`yielding_to_chat`), pre-scans only pending sessions, runs lossless chunked Reflection -> Knowledge Verification -> Semantic Dedup -> Auto-Admission (`INDEX.md` + `EXPERIENCE.md`), and refreshes `portal_live/AGENTS.md`.
