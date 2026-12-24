# G5 Final Handover — Final Core Remediation (D01–D05)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `5cfde3f463e92474bfc90c58c2f1d101b056018d`
- **Code Commit:** `256058866bfd748ea0c31e2e626264a8d38e3504`
- **Plugin Source (Tracked) & Deployed Hash (`10.176.69.41`):**
  - Tracked Source: `runtime/opencode_plugins/artifact-provenance.ts`
  - Deployed Path: `/data/aiops-qwen4/workspace/portal_live/.opencode/plugins/artifact-provenance-v3.ts`
  - SHA-256: `c57370ad42829542e1bee5f57c6417412bb359c9f77ae0ddde36dbcff0efd303`
- **Evidence Files:**
  - `docs/research/evidence/v12_root_cause_closure/G0_DEFECT_MATRIX.md`
  - `docs/research/evidence/v12_root_cause_closure/v12_g3_summary.json`
  - `docs/research/evidence/v12_root_cause_closure/G5_FINAL_HANDOVER.md`

## 1. Defect Closure Matrix (D01–D05)

| Defect | Verdict | Root Cause & Fix Summary |
|---|---|---|
| **D01/D02 (Read-time Revision & ABA)** | **FIXED** | `artifact-provenance.ts` (`StringDecoder("utf8")`) and `compare_artifact_read_to_disk` (`runtime/artifact_provenance.py`) verify `pre_sha == post_sha`, `read_ranges` match, CAS blob SHA-256, and streamed CAS lines `[start_line..end_line]` vs `output.output` (catching `A→B→A` ABA races & failing closed on empty/unrecognized output). |
| **D03 (Token Budget Safety)** | **FIXED** | `runtime/qwen4_tokenizer.py` removes the 4% safety assumption; separates `token_estimate`, `proven_upper_bound` (ByteLevel BPE `<= 1 tok/byte + framing`), and `safety_bound`; returns `safe_fit="UNKNOWN"` (`fits=False`) when unverified or in the ambiguous zone. |
| **D04 (Historical Raw Export)** | **FIXED** | `runtime/web_server.py` (`_resolve_artifact_export`) resolves whitelisted paths and serves verified historical CAS revisions (`200`, `X-Artifact-Revision-Source: cas_immutable`) even after the original file is deleted or moved; returns `409` (`revision_unavailable`) if unavailable, never falling back to current disk. |
| **D05 (Streaming & CAS Repair)** | **FIXED** | 1 MiB chunked streaming across CAS store, verify, and HTTP export; pre-existing corrupt CAS blobs are detected and repaired atomically. |

## 2. Independent Review & Verification

- **Separate Independent Review (`research` subagent `25a2cba1`):** Audited full `git diff` and `tests/test_v12_d01_d05_closure.py`, identified 3 edge cases (fail-closed on empty `read_ranges`, trailing blank line in `_verify_cas_lines_match_output`, and `StringDecoder` chunk-boundary UTF-8/CRLF in `artifact-provenance.ts`), all 3 fixed and re-tested.
- **Pytest:** Pre-fix `tests/test_v12_d01_d05_closure.py`: `4 failed in 2.53s`; Post-fix (`5` suites): **`25 passed in 11.70s`**.
- **Runtime & Failure Injection (`10.176.69.41`, `v12_g3_summary.json`):**
  - `d01_d02_d04_deleted_export`: `revision_verified=true`, `cmp_same_status="SAME"`, after deleting file on disk: `deleted_file_export_code=200`, `deleted_file_export_sha_match=true`, `deleted_file_export_source="cas_immutable"`, `deleted_file_no_rev_code=404`.
  - `d05_cas_failure_injection`: corrupt CAS → `corrupt_cas_status="UNKNOWN"`; repaired → `repaired_sha_match=true`, `repaired_cas_status="SAME"`.
  - `d03_runtime_budget`: small (`13`/`136`) → `safe_fit=true`; huge (`37509`/`300127`) → `safe_fit="UNKNOWN"`, `fits=false`.

## 3. Remaining Limitations

- Strata `0.1.88` returns `404` on `/tokenize` and `/apply-template`, so `token_estimate` remains `mode="ESTIMATED"` with `proven_upper_bound` used for `safe_fit`.
- `AIOPS_AUTO_LEARNING_REFLECTION=0` and `auto_promote=false` remain preserved on `10.176.69.41`.
