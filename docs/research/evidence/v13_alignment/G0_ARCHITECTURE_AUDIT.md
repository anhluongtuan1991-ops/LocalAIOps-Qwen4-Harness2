# G0 — Architecture Audit & KEEP/SIMPLIFY/REMOVE Matrix (Native First)

- **Baseline SHA:** `4d9cd849537a856028bdcce6eba3f0aa8275cb20`
- **Strata Overflow Behavior (Verified Live):** `POST http://127.0.0.1:8080/v1/chat/completions` with 540,022 tokens returns `HTTP 400 invalid_request_error`: `"request exceeds the context window: prompt (540022 tokens) leaves no room to answer in the context (262144); requests are never truncated"`. Strata **never** silently truncates.

## 1. Architecture Audit Matrix

| Component | Native Capability | Custom Logic | Dependencies | Decision | Evidence |
|---|---|---|---|---|---|
| **OpenCode `ReadTool` & `Compaction`** (`dependencies/opencode`) | Native `read` (`offset`/`limit`, 50 KB/2000 lines), `SessionCompaction`, `Skill`, `tool.execute.before`/`after` hooks | None in OpenCode core (untouched) | Strata `:8080`, `.opencode/plugins/` | **KEEP (Native)** | `dependencies/opencode/packages/opencode/src/tool/read.ts`, `compaction.ts`, `prompt.ts` |
| **Harness² Upstream** (`harness2/`, 39/39) | `Library.entries()`, `INDEX.md`, `EXPERIENCE.md`, PPC proposer (`harness2/core/proposer.py`) | None (39/39 files preserved) | `harness_library/aiops` | **KEEP (Native)** | `git diff harness2/` empty |
| **Tokenizer & Context Budget** (`runtime/qwen4_tokenizer.py`) | Strata `/v1/models` (`262144`) + deterministic `HTTP 400` overflow | Pure-Python BPE + `utf8_byte_upper_bound` vetoing requests before calling Model | `runtime/auto_learning.py`, `runtime/web_server.py` | **SIMPLIFY** | Remove preflight veto in `_invoke_model_with_budget`; keep `count_chat_tokens` strictly as telemetry; handle real Strata `HTTP 400` overflow via lossless multi-pass retry |
| **Shared Model Invocation** (`runtime/auto_learning.py:71-82`) | Strata `/v1/chat/completions` | `_invoke_model_with_budget` across 6 paths | `model_reflect_session`, `model_verify_knowledge`, `assess_knowledge_application` | **SIMPLIFY** | Pass requests through; catch actual `HTTP 400` context-overflow or `ContextBudgetExceededError` without cutting data |
| **Artifact Provenance & CAS** (`runtime/artifact_provenance.py`, `artifact-provenance.ts`) | OpenCode `before`/`after` hooks (no native CAS) | Single-FD streaming CAS, `read_artifact_range`, `compare_artifact_read_to_disk` | `runtime/auto_learning.py`, `runtime/web_server.py` | **KEEP + SIMPLIFY** | Distinguish `range_content_match` vs `full_revision_verified`; partial reads never claim full `revision_status='SAME'`; `UNKNOWN` never blocks reads/chat |
| **Historical Raw Export** (`runtime/web_server.py`) | None in OpenCode | `GET /api/learning/artifacts/export` streaming CAS/disk | `runtime/artifact_provenance.py` | **KEEP** | `D04`/`D05` verified (`200` `cas_immutable` even after file delete, `409` if unavailable) |
| **Knowledge Sync** (`runtime/knowledge_sync.py`) | OpenCode `AGENTS.md`, `.opencode/skills/` | Syncs `LongTermMEMORY.md` + 22 Skills | `portal_live` | **KEEP** | Verified in K3 |
