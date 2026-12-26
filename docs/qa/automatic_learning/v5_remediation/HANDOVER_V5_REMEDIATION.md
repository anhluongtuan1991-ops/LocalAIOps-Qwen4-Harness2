# Handover — Issue #6 Automatic Learning V5 Full Remediation

- **Status:** `READY_FOR_INDEPENDENT_QA`
- **Branch:** `fix/automatic-learning-v5-full-remediation`
- **Base (`release/k3-go-live`):** `46aca771d71e98b709fe637694568f0a3fa937fc`

## Summary of Changes
1. **Workstream A (`runtime/web_server.py`):** Durable watcher state (`auto_learning/watcher_state.json`), transient error classification & exponential backoff (`60 * 3^(retry-1)`, max 3), per-`trace_sha` `deferred_error` isolation, `deferred_error_count` / `transient_retry_count` metrics, and chat yield priority.
2. **Workstream B & C / F01 (`runtime/auto_learning.py`):** Robust `_extract_json_object`, bounded 1-shot JSON & schema/citation model repair, removal of `title[:200]` / `cue[:240]` truncation, and generalized semantic `cue` reflection prompt.
3. **Workstream D (`runtime/artifact_provenance.py`, `runtime/opencode_plugins/artifact-provenance.ts`):** Support OpenCode `message_id: null` / `part_id: null` hook snapshots with full cryptographic binding + `consumed_bytes_sha256` recorded strictly on verified full-file reads.
4. **Workstream E/F/G (`runtime/knowledge_sync.py`):** Active vs stale-archived Experience Library accounting (`active_artifact_count`, `stale_archived_count`, `stale_archived_ids`) and surfacing `applicability_conditions` + up to 12 recent `portal_live/scratch/*.py` scripts in `AGENTS.md`.
5. **Regression & New Tests (`tests/test_v5_automatic_learning.py`):** `35 passed, 0 failed` across 5 test suites (`test_v5_automatic_learning.py`, `test_v3_remediation.py`, `test_harness_integrity_sync.py`, `test_r01_output_validator.py`, `test_core_completion_and_learning.py`).

## Next Action
Ready for Independent QA review on branch `fix/automatic-learning-v5-full-remediation` and Owner deploy approval for `10.176.69.41` (see `SAFE_DEPLOYMENT_AND_ROLLBACK.md`).
