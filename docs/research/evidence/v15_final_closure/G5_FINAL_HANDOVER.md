# G5 — Final Handover Report: FINAL +2 CORE RELEASE CLOSURE (QA_REVIEW)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline Reported:** `5eee11f7d78dac7845c62dbab9594e9c14f98a1d`
- **Reviewed Code/Test SHA:** `0e8aa62b2b708fa1cf52783f38120a5003a5c068`
- **Deployed Server (`10.176.69.41:/data/aiops-qwen4/app`):**
  - **Deployed Code SHA:** `0e8aa62b2b708fa1cf52783f38120a5003a5c068`
  - **Deployed File SHA-256:**
    - `runtime/auto_learning.py`: `0e56aebe717e64d13a66629b5a9db195f27f5ad3f94d24799d7b28db673e5fd0`
    - `runtime/artifact_provenance.py`: `76720b69799109708b8c8b462a43f9bea254bb59f63784e3fcb18b72648ea55b`
  - **Process Identity:** PID `1102225` (`python3 -m runtime.web_server --host 0.0.0.0 --port 18000`, `AIOPS_AUTO_LEARNING_REFLECTION=0`, `auto_promote=false`)
  - **UI Bundle (`10.176.69.41:/data/aiops-qwen4/web-portal/dist`):** `/data/aiops-qwen4/web-portal/dist/assets/index-B8RbF6mz.js` (SHA-256 `51838c6303683a5784e11752a96ed4bac4f9811db419347ccfa9d5a7a31f90b8`)
  - **Strata `:8080` & Harness²:** `qwen4-35b-a3b-compact`, `max_context=262144`, `parallel=3`, `P5000 AUTO`, `harness2/` tracked files = `39`
- **Status:** `QA_REVIEW`

---

## 1. Final +2 Defect Closure Summary (F01, F02, F05, F06)

### F01 — Production `finish_reason` Forwarding & Validation (`runtime/auto_learning.py:162–242`)
- **Root Cause:** `default_strata_model_caller` omitted `choices[0].get("finish_reason")` and `raw_response`, while `_validate_model_invocation_output` only checked `inv.get("finish")` and allowed missing `finish_reason` to pass.
- **Fix:** `default_strata_model_caller` now extracts `choices[0].get("finish_reason")` and returns `"finish_reason"`, `"finish"`, and `"raw_response"`. `_validate_model_invocation_output` enforces non-missing `finish_reason`, rejects `"length"`, `"cancel"`, `"cancelled"`, `"aborted"`, `"error"`, and rejects unexpected `finish_reason` values outside `("stop", "tool_calls", "end_turn")` before JSON parsing.
- **Verification:**
  - `test_final_plus2_closure.py` (via `default_strata_model_caller` production call chain): tests `"stop"`, `"length"` with valid JSON across Reflection/Verification/Assessment, missing `finish_reason`, and invalid JSON.
  - Live Strata `:8080` (`v15_fp2_verify.json`): `request_id="chatcmpl-df87c7c98c76406db60bccde"`, `finish_reason="stop"`, `has_raw_response=True`.

### F02 — Exact Revision Verification (`runtime/artifact_provenance.py:571–590`)
- **Root Cause:** `full_revision_verified = bool(snap_valid and not is_partial and range_match is True)` used `range_match` (normalized line text comparison) inside `full_revision_verified` and did not verify `bp.stat().st_size == int(snapshot["artifact_size"])`.
- **Fix:** Added `cas_verified` requiring `bp.is_file()`, `_sha256_file_stream(bp) == snapshot["read_time_artifact_sha256"]`, and `bp.stat().st_size == int(snapshot["artifact_size"])`. `full_revision_verified` is now `bool(snap_valid and cas_verified and not is_partial)`, keeping `normalized_range_match` strictly separate.
- **Verification:** `test_final_plus2_closure.py::test_f02_full_revision_verified_requires_cas_byte_size_and_no_norm_conflation` + `test_final_plus1_acceptance.py` + `test_v15_d01_d04_closure.py`.

### F05 — Core/UI Integration (`v15_fp2_verify.json`)
- **Content-Type & Schema Verification on all 10 actual Frontend routes via Nginx `:8443`:**
  - `/api/admin/version` -> `200`, `application/json; charset=utf-8`, keys `["git_sha", "app_root", "files_sha256"]`
  - `/api/admin/status` -> `200`, `application/json; charset=utf-8`, keys `["mode", "chat_live_exclusive", "parallel", "opencode_serve_up", "strata_up", ...]`
  - `/api/admin/telemetry` -> `200`, `application/json; charset=utf-8`, keys `["strata_ok", "model", "parallel", "gpu_config", "gpus", "ram", "strata_metrics", ...]`
  - `/api/admin/harness` -> `200`, `application/json; charset=utf-8`, keys `["files", "library_index", "library_entries", "strata_slots", "ppc_state", ...]`
  - `/api/admin/harness/library/file?path=INDEX.md` -> `200`, `application/json; charset=utf-8`, keys `["ok", "rel_path", "provenance", "content", "bytes", "sha256"]`
  - `/api/admin/sessions` -> `200`, `application/json; charset=utf-8`, keys `["sessions"]`
  - `/api/library/files` -> `200`, `application/json; charset=utf-8`, keys `["ok", "contract_version", "core_contract_ready", "is_mock", "items"]`
  - `/api/learning/status` -> `200`, `application/json; charset=utf-8`, `contract_version="v2.1"`
  - `/api/learning/retrieval-evidence` -> `200`, `application/json; charset=utf-8`, keys `["ok", "contract_version", "items"]`
  - `/api/opencode/session` -> `200`, `application/json; charset=utf-8`, JSON array of sessions
- **Browser Blocker:** Built-in webview `browser` subagent (`a192d6b1`) remains `BLOCKED` by self-signed TLS (`net::ERR_CERT_AUTHORITY_INVALID`) on `https://10.176.69.41:8443` (production SSL unchanged per directive).

### Regression & Independent Review
- **Pytest (all 10 suites after final edit):** **41 passed in 207.05s** (`test_final_plus2_closure.py`, `test_final_plus1_acceptance.py`, `test_v15_final_acceptance.py`, `test_v15_d01_d04_closure.py`, `test_v14_acceptance.py`, `test_v12_d01_d05_closure.py`, `test_v11_c05_c06_remediation.py`, `test_c05_c06_exact_closure.py`, `test_c05_c06_closure.py`, `test_c01_c07_targeted.py`).
- **G2 Independent Review (`research` subagent `31f21fe8`):** **Verdict: NONE (0 P0, 0 P1 findings)**.

---

## 2. Acceptance Matrix (T01–T30)

| ID | Mục tiêu | Status | Evidence Path | Commit SHA | Level |
|---|---|---|---|---|---|
| **T01** | Reflection overflow >4 splits preserves prior notes | PASS | `tests/test_v15_d01_d04_closure.py` | `0e8aa62b` | Unit/Mock |
| **T02** | Live Strata Reflection HTTP 400 -> split -> recovery | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | Live Strata |
| **T03** | Live Strata Verification HTTP 400 -> split -> recovery | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | Live Strata |
| **T04** | Live Strata Assessment HTTP 400 -> split -> recovery | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_http400.json` | `20875fa1` | Live Strata |
| **T05** | No arbitrary 100/180 char floor + Unicode/CRLF/JSON | PASS | `tests/test_final_plus1_acceptance.py` | `5eee11f7` | Unit |
| **T06** | Nested multi-part split lossless reconstruction | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | Unit |
| **T07** | Oversized `existing_catalog` & `retrieved_content` overflow | PASS | `tests/test_v15_d01_d04_closure.py` | `20875fa1` | Unit/Mock |
| **T08** | Manifest coverage (no tautological chunk count) | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | Unit/Mock |
| **T09** | Verification & Assessment manifest coverage + failure manifest | PASS | `tests/test_v15_final_acceptance.py` | `5eee11f7` | Unit/Mock |
| **T10** | Full HTTP 400 error body preserved (no `[:400]`) | PASS | `tests/test_v15_final_acceptance.py` | `20875fa1` | Unit/Mock |
| **T11** | Production `finish_reason` (`stop`/`length`/missing/invalid JSON) | PASS | `tests/test_final_plus2_closure.py`, `v15_fp2_verify.json` | `0e8aa62b` | Unit + Live Strata |
| **T12** | Bounded termination on irreducible fixed overhead | PASS | `tests/test_c05_c06_closure.py` | `5eee11f7` | Unit/Mock |
| **T13** | `extra_fields` preserved across oversized part split | PASS | `tests/test_v15_final_acceptance.py` | `5eee11f7` | Unit |
| **T14** | Missing snapshot `message_id`/`part_id` returns `UNKNOWN` | PASS | `tests/test_v15_d01_d04_closure.py` | `20875fa1` | Unit |
| **T15** | Real `read_snapshots/*.json` null-ID check on server | PASS | `docs/research/evidence/v15_final_closure/v15_g3_summary.json` | `c1a55089` | Live Server |
| **T16** | `CRLF` vs `LF` mismatch -> `CHANGED` (or `UNKNOWN` without snapshot) | PASS | `tests/test_v15_d01_d04_closure.py` | `20875fa1` | Unit |
| **T17** | `A->B->A` / tool-output mismatch & CAS byte/size mismatch -> `UNKNOWN` | PASS | `tests/test_final_plus2_closure.py`, `tests/test_v15_d01_d04_closure.py` | `0e8aa62b` | Unit |
| **T18** | Partial read -> `normalized_range_match=True`, `full_revision_verified=False` | PASS | `tests/test_final_plus1_acceptance.py` | `5eee11f7` | Unit |
| **T19** | Deleted disk file historical export via CAS | PASS | `tests/test_final_plus1_acceptance.py` | `5eee11f7` | Unit |
| **T20** | Positive Knowledge Verification on live Strata `:8080` | PASS | `docs/research/evidence/v15_final_closure/v15_f03_pos.json` | `5eee11f7` | Live Strata |
| **T21** | Negative Knowledge Verification on live Strata `:8080` | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | Live Strata |
| **T22** | Positive Verification with unverified caveats -> truthful downgrade | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | Live Strata |
| **T23** | Multi-chunk 186K-token Reflection & Assessment on live Strata | PASS | `docs/research/evidence/v15_final_closure/v15_fp_g3_raw.json` | `20875fa1` | Live Strata |
| **T24** | Full regression suite (10 suites) | PASS | `tests/` (`41 passed in 207.05s`) | `0e8aa62b` | Unit/Integration |
| **T25** | Source vs Deployed SHA & file SHA-256 match | PASS | `docs/research/evidence/v15_final_closure/v15_fp2_verify.json` | `0e8aa62b` | Live Server |
| **T26** | Runtime config & invariant preservation (`262144`, `P3`, `harness2=39`) | PASS | `docs/research/evidence/v15_final_closure/v15_fp2_verify.json` | `0e8aa62b` | Live Server |
| **T27** | API Contract `v2.1` & all 10 Frontend routes (`Content-Type` + JSON schema) | PASS | `docs/research/evidence/v15_final_closure/v15_fp2_verify.json` | `0e8aa62b` | Live API |
| **T28** | OpenCode `:4096` session & abort endpoint | PASS | `docs/research/evidence/v15_final_closure/v15_f05_full.json` | `5eee11f7` | Live API |
| **T29** | Live UI browser render on `https://10.176.69.41:8443` | BLOCKED | Browser evidence `a192d6b1` (`net::ERR_CERT_AUTHORITY_INVALID`) | `5eee11f7` | Browser |
| **T30** | Independent G2 code & test diff review | PASS | Subagent `31f21fe8` (`0 P0, 0 P1`) | `0e8aa62b` | Review |
