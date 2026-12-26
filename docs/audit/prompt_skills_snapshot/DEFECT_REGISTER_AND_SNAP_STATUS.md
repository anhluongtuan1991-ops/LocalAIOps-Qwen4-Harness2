# SNAP-01..05 Status & Defect Register

| Item | Status | Summary & Evidence |
|---|---|---|
| SNAP-01 | RESOLVED | Manifest covers all `179` payload files (`snapshots/**`, `model_request_evidence/**`), `.gitattributes -text` prevents CRLF drift, `3` redactions logged, `verify_snapshot.py` verifies 100% SHA-256 & bytes. |
| SNAP-02 | RESOLVED | Full AST/source-range prompt extraction (`snapshots/harness2_and_learning_prompts.json`), OpenCode `system.ts` & `opencode_prompts/` classified (`ACTIVE` vs `HISTORICAL_OR_UNUSED`), `admission_prompt` documented as `NOT_PRESENT` (deterministic). |
| SNAP-03 | PARTIAL (Truthful `NOT_CAPTURED`) | `model_request_evidence/opencode_session_traces.json` classified accurately as `SESSION_TOOL_TRACE`; `learning_invocation_samples.json` provides `PROVIDER_INVOCATION_METADATA`; full HTTP `ACTUAL_REQUEST` (`system` + `tools` schema sent to Strata `:8080`) is `NOT_CAPTURED` because OpenCode/Strata did not log raw HTTP request bodies (and no new inference/logging was enabled per read-only rules). |
| SNAP-04 | RESOLVED | Distinguished `ESTIMATED (utf8_byte_upper_bound)` vs `ESTIMATED (pure_python_qwen4_bpe)` vs `PROVIDER_USAGE` in `TOKEN_BUDGET_REPORT.md`, separating always-on vs on-demand budgets. |
| SNAP-05 | RESOLVED | Dependency closure across 22 Skills resolved `16` referenced `scripts/` & `references/` paths (`16` `PRESENT`, `0` `MISSING`). |

## Defect Register (Observed Read-Only, Not Modified in Snapshot Task)
- **DEF-SNAP-01 (`runtime/auto_learning.py:985`):** `cue[:240]` truncation when building Experience catalog / candidate cue (recorded per SNAP-05 #5; untouched in this read-only audit branch).
