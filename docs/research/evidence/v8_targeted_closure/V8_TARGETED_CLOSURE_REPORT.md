# Targeted Core Defect Closure Report (C01–C07)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline:** `60580a37eba4baab93e3545c361314f878c759e0`
- **Code & Test Commits:** `1fea241940a448538a2b74fde408ed511eef75cf` (C01–C06 fixes + regression tests), `5bf57b2b643ff0db26fbd49bc1eeaeeb41c1535b` (`collect_opencode_retrieval_evidence` `NameError` fix caught during live C07 + regression test)
- **Deployed SHA on `10.176.69.41`:** `5bf57b2b643ff0db26fbd49bc1eeaeeb41c1535b`
- **Runtime Invariants Preserved:** `qwen4-35b-a3b-compact`, `context=262144`, `parallel=3`, `P5000 AUTO`, `AIOPS_AUTO_LEARNING_REFLECTION=0`, `auto_promote=false`, `harness2/` untouched.

## 1. Defect Closure Matrix (C01–C07)

| Defect | Root Cause | Fix Location | Verification |
|---|---|---|---|
| **C01 — Assessment Identity** | Assessment key only used `(session_id, filePath)` so two Experience reads in the same message or different parts collided. | `runtime/auto_learning.py` (`assess_session_retrievals`, `collect_opencode_retrieval_evidence`) | `assess_key = f"{sid}:{mid}:{part_ident}:{_sha256_text(fp)[:8]}"` + `read_raw_trace_sha256` & `assessed_session_revision` stored. Verified by `test_c01_two_experiences_same_message_distinct_assessments` and `test_c01_collect_opencode_retrieval_evidence_part_identity`. |
| **C02 — Citation Validation** | Citation validator checked `msg_id` and `part_id` independently without verifying `part_id` belongs to `msg_id`, tool matches that part, or part-level chronology (`p_pos > read_part_index`). | `runtime/auto_learning.py` (`assess_knowledge_application`) | Built `msg_part_ids_map`, `msg_part_tool_map`, `msg_part_order_map`, and enforced `p_pos <= read_part_index` rejection inside the same message. Verified by `test_c02_citation_validation_part_belongs_to_msg_and_chronology`. |
| **C03 — Transaction Recovery** | Corrupt `tx_journal.json` or failed rollback could be silently overwritten or allow subsequent mutations. | `runtime/auto_learning.py` (`recover_incomplete_transactions`, `review_candidate`) | Preserves corrupt `tx_journal.json`, writes timestamped backup + `tx_history.jsonl`, sets `recovery_required = True` / `recovery_error`, blocks mutating Learning Store operations while leaving Chat unaffected. Verified by `test_c03_corrupt_journal_preserved_sets_recovery_required`. |
| **C04 — Content Integrity** | `_build_lossless_trace` / `_chunk_lossless_trace` / `reconstruct_lossless_trace` could drop unknown top-level fields, empty-part messages, or fail on oversized `info` metadata. | `runtime/auto_learning.py` (`_build_lossless_trace`, `_chunk_lossless_trace`, `reconstruct_lossless_trace`) | Preserves `extra_fields`, handles empty `parts`, and slices oversized `info` via `raw_header_json_slice`. Verified by `test_c04_empty_parts_and_oversized_info_and_top_level_fields_reconstruct`. |
| **C05 — Context Management** | Need full-request context budget check (`sys_str + user_str + output reserve`) before Model invocation, not only per-chunk size. | `runtime/auto_learning.py` (`_check_request_budget`) | Added `_check_request_budget(sys_str, user_str)` prior to Model invocation; returns structured incomplete/budget status if exceeded instead of sending an oversized prompt. |
| **C06 — Artifact Provenance** | `compare_artifact_read_to_disk` / `_strip_opencode_read_wrapper` treated CRLF/LF or missing trailing newline differences as `file_changed_since_read=True`. | `runtime/auto_learning.py` (`compare_artifact_read_to_disk`, `_normalize_lf_no_trailing`, `_strip_opencode_read_wrapper`) | Tracks `tool_output_sha256`, normalized LF `artifact_content_sha256`, and `current_disk_sha256` separately; compares normalized LF without assuming trailing newline. Verified by `test_c06_crlf_and_no_trailing_newline_not_flagged_changed`. |
| **C07 — Live Validation & Contract** | Live execution caught `NameError: name 'messages' is not defined` at `runtime/auto_learning.py:1667` in `collect_opencode_retrieval_evidence`. Fixed in `5bf57b2b`. | `runtime/auto_learning.py:1667`, `docs/research/evidence/v8_targeted_closure/v8_c07_summary.json` | Live neutral A/B on `10.176.69.41` + `https://10.176.69.41:8443/api/learning/status` (`200 OK`) & `/api/learning/retrieval-evidence` (`200 OK`, 5 items). |

## 2. Regression Test Results

- **Pre-fix (5 new targeted tests in `tests/test_c01_c07_targeted.py`):** `5 failed in 0.28s`
- **Post-fix (after `5bf57b2b` across 7 suites):**
  `python -m pytest tests/test_c01_c07_targeted.py tests/test_auto_learning.py tests/test_v2_remediation.py tests/test_sql_native_permission.py tests/test_issue4_sql_evidence.py tests/test_blackbox_remediation.py tests/test_runtime_and_harness2.py -q`
  → **`37 passed in 15.66s`**

## 3. Live C07 Evidence (`v8_c07_summary.json`)

- **Baseline (`ses_d59848628ffeY9QlvfQXD19GtN`):** `finishes=["tool-calls", "tool-calls", "stop"]`, tools `bash`, `ssh_read`, `bash` completed, tokens `input=5710, output=764, reasoning=2251, cache_read=65930`.
- **Post-Learning (`ses_d59834c49ffe7rUKd7KaXhZt48`):** `finishes=["tool-calls", "stop"]`, tools `skill`, `bash`, `ssh_read`, `ssh_read` completed, tokens `input=8849, output=650, reasoning=3885, cache_read=43063`.
- **Application Assessment (`assess_knowledge_application`):**
  - `application_status`: `APPLIED`
  - `demonstrated_benefit`: `true`
  - `cited_evidence`: 5 part-level citations across `msg_2a67cb3d8001ihf0jVnOyRang8` and `msg_2a67dde9a001ShLogbIV2dJW5Z`
  - `assessment_invocation`: `request_id=chatcmpl-b3ec73f992604a1a8ee425b4`, `model=qwen4-35b-a3b-compact`, `prompt_tokens=21339`, `completion_tokens=2283`, `elapsed_s=38.051`
- **Production HTTPS `:8443` Verification:**
  - `GET https://10.176.69.41:8443/api/learning/status` → `200 OK` (`ok=true`, `auto_reflection_enabled=false`, `model_driven=true`, `lossless_chunked_trace=true`, `auto_promote=false`, `recovery_required=false`, `total_candidates=21`, `stale_candidates=2`, `reflected_sessions_count=26`, `application_assessments_count=1`)
  - `GET https://10.176.69.41:8443/api/learning/retrieval-evidence` → `200 OK` (`5` items returned with `assessment_key`, `tool_output_sha256`, `artifact_content_sha256`, `current_disk_sha256`, `file_changed_since_read`, `provenance_note`)

## 4. Final API Contract for Agent Web UI (`#2`)

1. `GET /api/learning/status` returns:
   - `ok`, `auto_reflection_enabled`, `model_driven`, `lossless_chunked_trace`, `auto_promote`, `requires_owner_admission`, `live_reflect_501_preserved`, `teacher_mcp_enabled`
   - `total_candidates`, `stale_candidates`, `counts_by_lifecycle_state`, `reflected_sessions_count`, `application_assessments_count`
   - `recovery_required` (boolean), `recovery_error` (string|null), `last_watcher_error` (string|null), `per_session_errors` (object)
   - `admission_policy`
2. `GET /api/learning/retrieval-evidence` returns `{ "ok": true, "items": [...] }` where each item includes:
   - `session_id`, `msg_id`, `part_id`, `assessment_key`, `session_title`, `filePath`
   - `discovery_status`, `retrieval_status`, `application_status`, `demonstrated_benefit`, `assessment_reason`
   - `tool_output_sha256`, `artifact_content_sha256`, `current_disk_sha256`, `file_changed_since_read`, `provenance_note`, `output_bytes`

## 5. Remaining Limitations

- `AIOPS_AUTO_LEARNING_REFLECTION=0` and `auto_promote=false` remain intentionally disabled on `10.176.69.41` until Owner / Independent QA sign-off.
- `C07` live `baseline` vs `post_learning` ran on `/tmp/v6_ws_base` and `/tmp/v6_ws_post` rather than mutating production `harness_library/aiops/`.
