# G5 Final Handover — Core Architecture Alignment & Simplification (Native First)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `4d9cd849537a856028bdcce6eba3f0aa8275cb20`
- **Code Commit:** `5d9a7a3b3f9b7c09f9312ad7f1663ab76b52987f`
- **Evidence Files:**
  - `docs/research/evidence/v13_alignment/G0_ARCHITECTURE_AUDIT.md`
  - `docs/research/evidence/v13_alignment/v13_g3_summary.json`
  - `docs/research/evidence/v13_alignment/G5_FINAL_HANDOVER.md`

## 1. Summary of Simplification & Alignment

1. **Context Management (`runtime/auto_learning.py`):**
   - Removed the unproven token-estimate preflight veto in `_invoke_model_with_budget` (`L71–94`); `count_chat_tokens` is retained strictly as telemetry.
   - Verified Strata (`0.1.88`) never silently truncates and returns deterministic `HTTP 400 invalid_request_error` on overflow; both `default_strata_model_caller` and `_invoke_model_with_budget` catch actual `HTTP 400` context overflow cleanly (`ContextBudgetExceededError`) without cutting data or reducing reasoning.
2. **Truthful Provenance (`runtime/artifact_provenance.py`):**
   - `compare_artifact_read_to_disk` (`L560–603`) separates `range_content_match` from `full_revision_verified`. Partial reads (`is_partial=True`) never claim `revision_status="SAME"` (`full_revision_verified=False`, `revision_status="UNKNOWN"`), while `UNKNOWN` never blocks ordinary reads or chat.
   - Kept CAS storage, streaming `read_artifact_range`, and historical export (`D04`/`D05`) intact.
3. **Preserved Native Components:** `harness2/` (`39/39` files untouched), OpenCode native `ReadTool`/`Compaction`/`Skill`/`Plugin`, `qwen4-35b-a3b-compact`, `262144` / `Parallel=3` / `P5000 AUTO`, `AIOPS_AUTO_LEARNING_REFLECTION=0`, `auto_promote=false`.

## 2. Verification & Honest Runtime Results

- **G2 Independent Review (`40b2caee`):** `PASS` (verified diff, call chains, `harness2/` zero diff, and tests).
- **Pytest (Local, 5 suites):** **`25 passed in 11.41s`** (`test_v12_d01_d05_closure.py`, `test_v11_c05_c06_remediation.py`, `test_c05_c06_exact_closure.py`, `test_c05_c06_closure.py`, `test_c01_c07_targeted.py`).
- **G3 Runtime (`10.176.69.41`, `v13_g3_summary.json`):**
  - `strata_overflow_handling`: `overflow_caught=true` (`context_budget_exceeded at strata_http_400: 540009 > 245760`).
  - `provenance_and_export`:
    - Full read: `range_content_match=true`, `full_revision_verified=true`, `revision_status="SAME"`.
    - Partial read: `range_content_match=true`, `full_revision_verified=false`, `revision_status="UNKNOWN"`, `read_succeeded_normally=true`.
    - Deleted file historical CAS export: `deleted_export_match=true` (`cas_immutable`).
  - `isolated_learning_smoke` (`/tmp/v13_learning_smoke`):
    - `error_self_corrected` (`auto_0823c859a7`): `knowledge_verified=true`, `admission_status="ADMITTED"`.
    - `first_try_success` (`auto_31f0fbddfd`): `knowledge_verified=false`, `admission_status="VALIDATION_FAILED"`.
    - Neutral transfer session (`ses_d592641c1ffeM2ugILINig4wRD`): solved `:18404` check directly (`experience_reads_count=0`, `application_assessment=null` — unforced neutral retrieval remains `NOT_DEMONSTRATED` in this smoke and is scoped to K01–K10 evaluation).

## 3. Final API Contract (`v2.1` Additive)

- `GET /api/learning/retrieval-evidence` additionally includes `range_content_match` (`bool|"UNKNOWN"`) and `full_revision_verified` (`bool`) alongside `revision_status` (`"SAME"|"CHANGED"|"UNKNOWN"`), `read_ranges`, `read_coverage`, and CAS/disk hashes.
- `GET /api/learning/status` and `GET /api/learning/artifacts/export` remain unchanged (`v2.1`).
