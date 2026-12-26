# Handover — Issue #6 Automatic Learning V5 Full Remediation (F01–F09 Closure)

- **Status:** `READY_FOR_INDEPENDENT_QA`
- **Branch:** `fix/automatic-learning-v5-full-remediation`
- **Base (`release/k3-go-live`):** `46aca771d71e98b709fe637694568f0a3fa937fc`

## Summary of F01–F09 Closure
1. **F01 & F08 (`runtime/auto_learning.py`):** String-aware `_strip_trailing_commas_outside_strings` + `_strip_think_outside_json`, outer-object `_extract_json_object` with `expected_keys`, schema+original-evidence `reflection_json_repair`, raw `raw_output` persistence on all invocations + `repair_history`, full `title`/`cue` preservation, `audit_historical_recoverability()`, and `reconcile_admission_library()`.
2. **F02 (`runtime/artifact_provenance.py`, `runtime/opencode_plugins/artifact-provenance.ts`):** Byte-for-byte `consumed_bytes_sha256` verification against CAS blob (`null` on CRLF/partial/mismatch), non-empty `session_id`/`call_id`, and strict rejection of empty-string `message_id`/`part_id` or swapped/altered outputs.
3. **F03 & F05 (`runtime/knowledge_sync.py`):** Structured script lifecycle (`scripts_registry.json`, `auto_execute=False`, `VALIDATED` vs `STALE_HASH_MISMATCH`) and research reuse lifecycle (`research_registry.json`, `FRESH` vs `NEEDS_REVALIDATION` TTL), surfaced in `AGENTS.md`.
4. **F04 & F09 (Real Qwen4 Gate B):** Verified `qwen4-35b-a3b-compact` on Strata (`10.176.69.41:8080`) for negative/positive reflection, unhinted paraphrase discovery vs negative control, and `APPLIED` vs `NOT_APPLIED` assessment. Full live OpenCode->Watcher->UI cycle on `10.176.69.41` awaits Owner deploy approval.
5. **F06 & F07 (`runtime/web_server.py`):** Per-iteration `trace_sha = None` reset, `__prescan__` transient backoff, `reflection_done` stage checkpoint/resume, `requeue_deferred_sessions()` + `POST /api/learning/requeue-deferred`, separate progress counters, `eta_status="UNKNOWN"` when insufficient data, and `all_backoff`/`deferred_pending`/`yielding_to_chat` states.
6. **Regression Suite:** `39 passed, 0 failed` (`205.50s`).
