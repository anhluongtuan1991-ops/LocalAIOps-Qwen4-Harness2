# G6 — CORE COMPLETION & AUTOMATIC LEARNING ACCEPTANCE (QA_REVIEW)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline Audited:** `0e8aa62b2b708fa1cf52783f38120a5003a5c068` (prior docs/evidence HEAD `596d1f4d4ba562a05ef089b06ce2af4c122152ba`)
- **Code/Test SHA (`SOURCE_VERIFIED` & `INDEPENDENTLY_REPRODUCED`):** `22847afc252064366f7c2c94b320ac68fa4aa3b1`
- **Deployed Server (`10.176.69.41:/data/aiops-qwen4/app`, `LIVE_VERIFIED`):**
  - **Deployed SHA:** `22847afc252064366f7c2c94b320ac68fa4aa3b1`
  - **File SHA-256:**
    - `runtime/artifact_provenance.py`: `1c555daf9000a266c70d62fcd8aa30e175480453f9d5f829886e95de3d75e503`
    - `runtime/auto_learning.py`: `786a859c109e2e91fab94fc077719315783417ba21c9d9ce4c285d661b221b66`
  - **Process Identity:** PID `1117533` (`python3 -m runtime.web_server --host 0.0.0.0 --port 18000`, `AIOPS_AUTO_LEARNING_REFLECTION=0`, `AIOPS_AUTO_LEARNING_AUTO_ADMIT=0`, `teacher_mcp_enabled=false`)
  - **UI Bundle (`10.176.69.41:/data/aiops-qwen4/web-portal/dist`):** `/data/aiops-qwen4/web-portal/dist/assets/index-B8RbF6mz.js` (SHA-256 `51838c6303683a5784e11752a96ed4bac4f9811db419347ccfa9d5a7a31f90b8`)
  - **Invariants Preserved:** `qwen4-35b-a3b-compact`, `max_context=262144`, `parallel=3`, `P5000 AUTO`, `harness2/` tracked files = `39`.

---

## 1. Root Cause Analysis & Code Diff Summary (`SOURCE_VERIFIED`)
1. **A01 — Exact Revision Verification (`runtime/artifact_provenance.py:571–635`):**
   - **Root Cause:** `full_revision_verified = bool(snap_valid and cas_verified and not is_partial)` treated CAS blob hash/size as proof of exact bytes consumed by `read.ts`, even though `artifact-provenance.ts` hashes the file in `before`/`after` hooks outside `read.ts` and normalizes `\r` when comparing lines (`A->B->A` / `CRLF->LF->CRLF` with identical normalized output could not be ruled out).
   - **Fix:** Added `consumed_bytes_sha256` authoritative native-reader binding check (`authoritative_consumed_bytes_bound = _is_sha256(consumed_sha) and consumed_sha == read_time_artifact_sha256`). Separated `cas_integrity_verified`, `normalized_range_match`, and `full_revision_verified` (`snap_valid and cas_verified and authoritative_consumed_bytes_bound and not is_partial`). Missing `consumed_bytes_sha256` returns `revision_status="UNKNOWN"` (`cas_and_normalized_range_verified_exact_consumed_bytes_unknown`) without blocking reads or Historical Export.
2. **A02 — Production Output Validation (`runtime/auto_learning.py:162–242`):** Preserved `finish_reason` + `raw_response` forwarding in `default_strata_model_caller` and strict validation in `_validate_model_invocation_output`.
3. **A03 — API Contract (`v15_fp2_verify.json` -> `v15_a03_a04.json`):**
   - **Root Cause:** The 5 `schema_ok=false` flags in `v15_fp2_verify.json` were caused by test assertion key guesses (`["commit","branch"]` vs `["git_sha","app_root","files_sha256"]`, `["ok"]` vs `["mode","parallel",...]`, `["strata"]` vs `["strata_ok","strata_metrics",...]`, `["path","exists"]` vs `["ok","rel_path","content","sha256"]`, dict vs list on `/api/opencode/session`). Fixed assertions; APIs were already compliant.
   - **Result (`LIVE_VERIFIED`):** All 10 Frontend routes via Nginx `:8443` returned `200 OK`, `Content-Type: application/json`, and `all_schema_ok: true` (`docs/research/evidence/v15_final_closure/v15_a03_a04.json`).
4. **B04 — Automatic Admission Policy (`runtime/auto_learning.py:1524–1540, 1853–1869, 2165–2167`):**
   - Added `auto_admit` (`AIOPS_AUTO_LEARNING_AUTO_ADMIT == "1"`, defaulting `False` on production) to `AutoLearningStore`. When enabled, `record_from_session` automatically invokes transactional `review_candidate(action="admit", expected_sha256=art_sha)` **only** when `schema_valid`, `knowledge_verified`, `verified_artifact_sha256 == art_sha`, and `rel_type not in ("duplicate", "contradicts")`. Unverified/contradicting/duplicate candidates are never auto-admitted.

---

## 2. Failing Tests (G1), Passing Tests (G3) & Independent Review (G2)
- **G1 Failing Tests (`tests/test_core_completion_and_learning.py` on baseline `596d1f4`):** `3 failed in 0.29s` (`test_a01_cas_and_norm_match_without_consumed_bytes_returns_unknown`, `test_a01_authoritative_consumed_bytes_binding_verifies_exact_revision_and_catches_crlf_lf`, `test_b04_automatic_admission_policy_verified_vs_unverified`).
- **G2 Independent Review (`research` subagent `2cf47cd4`, `EVIDENCE_REVIEWED`):** Verdict **0 P0, 0 P1** on production code; 2 weak-assertion notes in `tests/test_core_completion_and_learning.py` (`harnesses/` path + `auto_admit=None` default) fixed and re-tested.
- **G3 Full Regression (`INDEPENDENTLY_REPRODUCED`):** `44 passed in 243.07s` across all 11 suites (`test_core_completion_and_learning.py`, `test_final_plus2_closure.py`, `test_final_plus1_acceptance.py`, `test_v15_final_acceptance.py`, `test_v15_d01_d04_closure.py`, `test_v14_acceptance.py`, `test_v12_d01_d05_closure.py`, `test_v11_c05_c06_remediation.py`, `test_c05_c06_exact_closure.py`, `test_c05_c06_closure.py`, `test_c01_c07_targeted.py`).

---

## 3. Workstream B & C — Live Automatic Learning ON & K01–K10 (`LIVE_VERIFIED`)
Evidence: `docs/research/evidence/v15_final_closure/v15_g4_learning.json` (isolated `/tmp/g4_iso_*`, `auto_admit=True`, live Strata `:8080`, `qwen4-35b-a3b-compact`, `3m10s`):
- **K01 / K02 (Self-Correction & Auto-Reflection -> Auto-Admission):** `ses_g4_k01` (`/api/health` 404 -> `/health` 200) -> `eligible=true`, `candidate_id="auto_28c3ef63ac"`, `knowledge_verified=true`, `admission_status="ADMITTED"`, `lifecycle_state="ADMITTED"`.
- **First-Try Success:** `ses_g4_fts` (`systemctl is-active nginx` -> `active`) -> `eligible=true`, `candidate_id="auto_09b04aab01"`, `knowledge_verified=true`, `admission_status="ADMITTED"`.
- **K03 / K04 / B05 (Neutral Cross-Session Transfer):**
  - Rephrased task (*"Hãy xác minh tình trạng sống của backend Web UI trên cổng 18000"*) + `INDEX.md` -> AI autonomously selected `harnesses/auto_28c3ef63ac/EXPERIENCE.md` (`{"need_read": true, "selected_path": "harnesses/auto_28c3ef63ac/EXPERIENCE.md"}`), generated `curl -fsS http://127.0.0.1:18000/health` (avoiding `/api/health` 404), and `assess_knowledge_application` verified `application_status="APPLIED"`, `demonstrated_benefit=true`.
- **K09 (Persistence Across Restart):** Fresh `AutoLearningStore` instance loaded `total_candidates=2`, `counts_by_lifecycle_state={"ADMITTED": 2}`, `reflected_sessions_count=3`, `recovery_required=false`.
- **K10 (Negative / Unverified Rejection):** `ses_g4_k10` (fabricated PostgreSQL/VACUUM claim) -> `eligible=false`, never admitted.
- **K05 / K06 / K07 / K08:** Covered by existing `AutoLearningStore` unit/contract tests (`supersedes`/`stale`/script-fix/research categories); live multi-host cross-version `K05` and live web-research `K07` are `REPORTED` (not re-executed as separate live multi-host sessions in this isolated run).

---

## 4. Original Acceptance Matrix (T01–T30)

| ID | Requirement | Assertion & Actual Result | Status | Evidence Path | SHA | Level |
|---|---|---|---|---|---|---|
| **T01** | Reflection overflow >4 splits preserves prior notes | `eligible=True`, `m1_done=1`, `overflow_retries=6` | PASS | `tests/test_v15_d01_d04_closure.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T02** | Live Strata Reflection HTTP 400 -> split -> recovery | `HTTP_400_OVERFLOW` (`0.94s`) -> 4 `OK` -> `eligible=True, overflow_recovered=True` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T03** | Live Strata Verification HTTP 400 -> split -> recovery | `HTTP_400_OVERFLOW` (`0.92s`) -> 4 `OK` -> `overflow_recovered=True` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T04** | Live Strata Assessment HTTP 400 -> split -> recovery | `HTTP_400_OVERFLOW` (`0.92s`) -> 4 `OK` -> `APPLIED, overflow_recovered=True` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T05** | No arbitrary 100/180 char floor + Unicode/CRLF/JSON | `splits >= 5`, `reconstruct_lossless_trace(leaf) == full_trace` | PASS | `tests/test_final_plus1_acceptance.py` | `5eee11f7` | `INDEPENDENTLY_REPRODUCED` |
| **T06** | Nested multi-part split lossless reconstruction | `reconstruct_lossless_trace(leaf_chunks) == full_trace` | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | `INDEPENDENTLY_REPRODUCED` |
| **T07** | Oversized `existing_catalog` & `retrieved_content` overflow | `eligible=True`, `application_status='APPLIED'` | PASS | `tests/test_v15_d01_d04_closure.py` | `20875fa1` | `INDEPENDENTLY_REPRODUCED` |
| **T08** | Manifest coverage (no tautological chunk count) | `source_manifest` vs `analyzed_manifest` `exact_source_match=True` | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | `INDEPENDENTLY_REPRODUCED` |
| **T09** | Verification & Assessment manifest + failure manifest | `exact_source_match=True` on pass; `missing_msg_ids=['m1','m2']` on fail | PASS | `tests/test_v15_final_acceptance.py` | `5eee11f7` | `INDEPENDENTLY_REPRODUCED` |
| **T10** | Full HTTP 400 error body preserved (no `[:400]`) | `runtime_overflow_error == full_body`, `runtime_overflow_error_sha256` present | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | `INDEPENDENTLY_REPRODUCED` |
| **T11** | Production `finish_reason` (`stop`/`length`/missing/invalid JSON) | Unit + Live Strata `finish_reason='stop'`, `has_raw_response=True` | PASS | `tests/test_final_plus2_closure.py`, `v15_fp2_verify.json` | `0e8aa62b` | `LIVE_VERIFIED` |
| **T12** | Bounded termination on irreducible fixed overhead | `context_budget_exceeded=True`, `1 <= len(calls) <= 15` | PASS | `tests/test_c05_c06_closure.py` | `5eee11f7` | `INDEPENDENTLY_REPRODUCED` |
| **T13** | `extra_fields` preserved across oversized part split | `reconstruct_lossless_trace(...) == ft_extra` | PASS | `tests/test_v15_final_acceptance.py` | `5eee11f7` | `INDEPENDENTLY_REPRODUCED` |
| **T14** | Missing snapshot `message_id`/`part_id` returns `UNKNOWN` | `full_revision_verified=False`, `revision_status='UNKNOWN'` | PASS | `tests/test_v15_d01_d04_closure.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T15** | Real `read_snapshots/*.json` null-ID check + A01 no `consumed_bytes_sha256` -> `UNKNOWN` | `cas_integrity_verified=True`, `normalized_range_match=True`, `full_revision_verified=False`, `revision_status='UNKNOWN'` | PASS | `tests/test_core_completion_and_learning.py`, `v15_g3_summary.json` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T16** | `CRLF` vs `LF` mismatch -> `CHANGED` (with `consumed_bytes_sha256`) | `revision_status='CHANGED'`, `normalized_equivalence=True` | PASS | `tests/test_core_completion_and_learning.py`, `tests/test_v15_d01_d04_closure.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T17** | `A->B->A` / `consumed_bytes_sha256` mismatch -> `UNKNOWN` | `full_revision_verified=False`, `revision_status='UNKNOWN'` | PASS | `tests/test_core_completion_and_learning.py`, `tests/test_final_plus2_closure.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T18** | Partial read -> `normalized_range_match=True`, `full_revision_verified=False` | `revision_status='UNKNOWN'`, `normalized_range_match=True` | PASS | `tests/test_final_plus1_acceptance.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T19** | Deleted disk file historical export via CAS | `revision_status='UNKNOWN'`, `read_time_artifact_sha256 == cm['sha256']` | PASS | `tests/test_final_plus1_acceptance.py` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T20** | Positive Knowledge Verification on live Strata `:8080` | `knowledge_verified=True`, `unsupported_claims=[]` | PASS | `docs/research/evidence/v15_final_closure/v15_f03_pos.json` | `5eee11f7` | `LIVE_VERIFIED` |
| **T21** | Negative Knowledge Verification on live Strata `:8080` | `knowledge_verified=False` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T22** | Positive Verification with unverified caveats -> downgrade | Raw `true` + caveats -> `false` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T23** | Multi-chunk 186K-token Reflection & Assessment on live Strata | `eligible=True`, `full_coverage=True`, `APPLIED` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | `LIVE_VERIFIED` |
| **T24** | Full regression suite (11 suites) | `44 passed in 243.07s` | PASS | `tests/` | `22847afc` | `INDEPENDENTLY_REPRODUCED` |
| **T25** | Source vs Deployed SHA & file SHA-256 match | Exact match `22847afc`, PID `1117533` | PASS | `docs/research/evidence/v15_final_closure/v15_a03_a04.json` | `22847afc` | `LIVE_VERIFIED` |
| **T26** | Runtime config & invariant preservation (`262144`, `P3`, `harness2=39`) | Verified (`262144`, `P3`, `auto_reflection=false`, `39`) | PASS | `docs/research/evidence/v15_final_closure/v15_a03_a04.json` | `22847afc` | `LIVE_VERIFIED` |
| **T27** | API Contract `v2.1` & all 10 Frontend routes (`Content-Type` + JSON schema) | `all_schema_ok=True`, `application/json`, `200 OK` | PASS | `docs/research/evidence/v15_final_closure/v15_a03_a04.json` | `22847afc` | `LIVE_VERIFIED` |
| **T28** | OpenCode `:4096` session & abort endpoint | `opencode_abort_status=200` | PASS | `docs/research/evidence/v15_final_closure/v15_f05_full.json` | `5eee11f7` | `LIVE_VERIFIED` |
| **T29** | Live UI browser render on `https://10.176.69.41:8443` | Built-in webview `browser` subagent blocked by self-signed cert `net::ERR_CERT_AUTHORITY_INVALID` (Playwright/chromium not installed on host) | BLOCKED | Browser evidence `a192d6b1` | `5eee11f7` | `REPORTED` |
| **T30** | Independent G2 code & test diff review | `0 P0, 0 P1` on production code; 2 weak test assertions fixed & re-tested | PASS | Subagent `2cf47cd4` | `22847afc` | `EVIDENCE_REVIEWED` |

---

## 5. Production Activation & Rollback Plan for Automatic Learning (Pending Owner Approval)
- **Activation (when Owner approves):**
  - Restart `runtime.web_server` on `10.176.69.41:18000` with `AIOPS_AUTO_LEARNING_REFLECTION=1 AIOPS_AUTO_LEARNING_AUTO_ADMIT=1` (keeps `teacher_mcp_enabled=false`, yields to active chat/Strata slots via `_query_strata_slot_status()`).
- **Rollback (instant, zero data loss):**
  - Restart `runtime.web_server` with `AIOPS_AUTO_LEARNING_REFLECTION=0 AIOPS_AUTO_LEARNING_AUTO_ADMIT=0` (and optionally `review_candidate(..., action="mark_stale"|"reject")` for any specific candidate via `/api/admin/harness/candidates/<id>/reject` backed by `tx_journal.json`).
