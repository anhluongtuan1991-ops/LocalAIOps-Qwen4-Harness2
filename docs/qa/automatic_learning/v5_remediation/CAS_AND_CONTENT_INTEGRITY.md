# CAS & Content Integrity Verification (V5)

## 1. OpenCode Snapshot & CAS Binding (`AL-04`)
- **Production Observation (`LIVE_VERIFIED` read-only on `10.176.69.41`):**
  OpenCode `tool.execute.after` passes `sessionID`, `callID`, and `args` without `message_id` or `part_id`, producing `"message_id": null, "part_id": null` in `read_snapshots/*.json`.
- **Fix:**
  1. `runtime/artifact_provenance.py` (`compare_artifact_read_to_disk`): allows `message_id: None` / `part_id: None` when absent in OpenCode hook snapshot, while strictly verifying `session_id`, `call_id`, `filePath`, `artifact_id`, `tool_output_sha256`, `read_ranges`, `cas_blob_path`, and `consumed_bytes_sha256`.
  2. `runtime/opencode_plugins/artifact-provenance.ts`: sets `consumed_bytes_sha256 = pre.sha256` **only** when `isFullFileVerified` (`ranges.length === 1 && !truncated && start_line === 1 && end_line === total_lines`), and `null` otherwise (partial reads never falsely claim `full_revision_verified`).
- **Negative Controls (`SOURCE_VERIFIED`):**
  - Tampered CAS blob -> `cas_integrity_verified=False`, `full_revision_verified=False`, `revision_status="UNKNOWN"`.
  - Partial read (`consumed_bytes_sha256=None`) -> `full_revision_verified=False`, `revision_status="UNKNOWN"`.

## 2. Full Title & Cue Preservation (`F01`)
- Removed `title[:200]` and `cue[:240]` truncation in `runtime/auto_learning.py` (`model_reflect_session`).
- Verified at boundary lengths `240`, `241`, `1000`, `4096` with multi-line Unicode Vietnamese text and store reload persistence.
