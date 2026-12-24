# V6 TARGETED CLOSURE & MANDATORY QUALITY GATES REPORT (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Deployed Code SHA (`10.176.69.41:/data/aiops-qwen4/app`):** `60580a37eba4baab93e3545c361314f878c759e0`
- **Baseline Before Closure:** `4ef76aa1b70225c84584ba35485237dec85d84f8`
- **Production Automatic Reflection Flag:** `AIOPS_AUTO_LEARNING_REFLECTION=0` (`auto_promote: false`, pending Owner activation)
- **Invariants Preserved:** `qwen4-35b-a3b-compact`, Strata `:8080`, `262144` / `Parallel=3` / `P5000 AUTO`, `harness2/` (`39/39` core files untouched), `HTTP 501` preserved on `/api/sessions/{id}/reflect`, `Teacher MCP OFF`, 21 quarantined candidates preserved (`FAILED_UNKNOWN`).
- **Evidence Directory:** `docs/research/evidence/v7_target_closure/`

---

## 1. Root Cause & Fix Summary (`V6-01`–`V6-08`)

| ID | Root Cause (`4ef76aa1`) | Fix (`60580a37`, `File:Lines`) | Verification | Status |
|---|---|---|---|---|
| **V6-01** | `web_server.py:1114-1118` called `collect_opencode_retrieval_evidence` with `assess_application=False`, never persisting assessments. | Added persistent `application_assessments` + append-only `assessment_history` (`auto_learning.py:1192-1274`), `POST /api/learning/sessions/{id}/assess-application` (`web_server.py:1780-1800`), watcher call, and `GET /api/learning/retrieval-evidence` join without inference on GET (`web_server.py:1114-1118`). | Live `v6_01_persistent_assessment`: `assess1_status=APPLIED` (`chatcmpl-1ff79e70273449c8af859d73`), idempotent 2nd call `0.012s`, `GET` joined `APPLIED`. | **PASS** |
| **V6-02** | `_remove_from_index` / `_save` ran outside rollback; no crash recovery journal. | Added write-ahead `tx_journal.json` (`_begin_tx`, `_commit_tx`, `_rollback_tx`, `recover_incomplete_transactions`, `auto_learning.py:911-967`) covering `EXPERIENCE.md`, `INDEX.md`, `candidates.json`, `reject`, `mark_stale`, `admit`, `supersede`. | `test_v6_crash_recovery...` + `test_admission_failure_injection_rollback_preserves_old_entry` (`31/31 PASSED`). | **PASS** |
| **V6-03** | `review_candidate` compared metadata strings without re-hashing stored raw trace on disk. | `review_candidate` reads `lossless_trace_path` from disk and recomputes SHA-256 against `verified_source_revision` (`auto_learning.py:1100-1113`). | `test_v6_crash_recovery...` (`TRACE_HASH_MISMATCH` on modified trace). | **PASS** |
| **V6-04** | `_build_lossless_trace` dropped `reasoning`, `file`/attachments, `part_id`, and unknown `info` keys. | `_build_lossless_trace` deep-copies full `info` & all `parts`; `_split_oversized_part` + `reconstruct_lossless_trace` reconstructs oversized `input`/`output`/`error`/`metadata`/Unicode byte-for-byte (`auto_learning.py:144-294`). | `test_v6_crash_recovery...` (exact round-trip of `info.extra_meta`, `file`, `reasoning`, oversized `input`/`error`). | **PASS** |
| **V6-05** | `tool_output_sha256` compared directly to raw disk bytes, causing false `file_changed_since_read: true`. | Separates `tool_output_sha256`, `artifact_content_sha256` (via `_strip_opencode_read_wrapper`), `current_disk_sha256`, returning `UNKNOWN` if unverified (`auto_learning.py:611-627, 1327-1356`). | `test_v6_crash_recovery...` + live `v6_01_persistent_assessment` (`file_changed_since_read: "UNKNOWN"`). | **PASS** |
| **V6-06** | `assess_knowledge_application` did not verify `msg_id`, `part_id`, `tool`, or chronology. | Validates every citation against `valid_msg_ids`, `valid_part_ids`, `msg_tools_map`, and `msg_index >= read_msg_index`; downgrades invalid/partial/incomplete sessions (`auto_learning.py:630-776`). | `test_v6_crash_recovery...` (nonexistent `fake_msg_999` downgraded to `UNKNOWN`). | **PASS** |
| **V6-07** | Context budget didn't subtract system prompt + catalog + output reserve. | `_compute_effective_chunk_chars` subtracts `sys_prompt + catalog_view + output_reserve` (`auto_learning.py:297-309`). | Unit + `long_tail_chunked.json`. | **PASS** |
| **V6-08** | Behavioral K01–K10 A/B under equivalent conditions. | `v7_k_ab_360s`: `baseline` completed (`93.13s`, `finish=stop`); `post_learning` paused at `bash` permission (`360.5s`, `running`) because test runner lacked permission reply handler for `bash`. | Reported honestly as **PARTIAL** for timed-out `post_learning`; `p3_check` **PASS** (`16.78s`, `16.77s`, `17.80s`). | **PARTIAL** |

---

## 2. Unit, Failure-Injection & Regression Tests (`31/31 PASSED`)
- Command: `python -m pytest tests/test_auto_learning.py tests/test_v2_remediation.py tests/test_sql_native_permission.py tests/test_issue4_sql_evidence.py tests/test_blackbox_remediation.py tests/test_runtime_and_harness2.py -q`
- Result: **31 passed in 15.54s**.

---

## 3. Final API Contract for Frontend (`Issue #2`, `:8443/api/learning/*`)
- `GET /api/learning/status`: `auto_reflection_enabled`, `model_driven`, `lossless_chunked_trace`, `auto_promote`, `live_reflect_501_preserved`, `total_candidates`, `counts_by_lifecycle_state`, `application_assessments_count`, `last_watcher_error`, `per_session_errors`, `admission_policy`.
- `GET /api/learning/candidates[?status=...]`: candidate list with `lifecycle_state` (`CANDIDATE_PENDING` | `SCHEMA_VALID` | `KNOWLEDGE_VERIFIED` | `ADMITTED` | `STALE` | `REJECTED` | `FAILED_UNKNOWN`), `sha256`, `verified_artifact_sha256`, `verified_source_revision`.
- `GET /api/learning/retrieval-evidence`: factual `DISCOVERED`/`RETRIEVED`/`PARTIAL_READ`, `tool_output_sha256`, `artifact_content_sha256`, `current_disk_sha256`, `file_changed_since_read`, joined with stored `application_status` (`APPLIED` | `NOT_APPLIED` | `UNKNOWN`) and `demonstrated_benefit` (zero inference on GET).
- `POST /api/learning/sessions/{id}/reflect-candidate`: authoritative trace reflection (`200`/`422`); `/api/sessions/{id}/reflect` remains `HTTP 501`.
- `POST /api/learning/sessions/{id}/assess-application`: revision-idempotent Model application assessment.
- `POST /api/learning/candidates/{id}/review`: `admit` / `reject` / `mark_stale` requiring `expected_sha256` behind Nginx `:8443` admin token.

**Handover State:** `QA_REVIEW`
