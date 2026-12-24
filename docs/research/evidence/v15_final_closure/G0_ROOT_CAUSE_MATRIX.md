# G0 — Baseline & Root Cause Matrix (Final Corrective Pass & Release Acceptance)

- **Branch:** `release/k3-go-live`
- **Baseline HEAD & Deployed SHA:** `e59bc8bdace7301064fb5cf2111a18b91b572dbe` (Code/Test SHA: `c1a55089e29c23cb086990df64f413782131e359`)
- **Production Runtime Config (`10.176.69.41`):**
  - Strata `:8080` (`qwen4-35b-a3b-compact`, `context_limit=262144`, `output_reserve=16384`, `parallel=3`, `P5000 AUTO`)
  - OpenCode Serve `:4096`
  - `runtime.web_server` `:18000` (Nginx `:8443`, `AIOPS_AUTO_LEARNING_REFLECTION=0`, `auto_promote=false`, `harness2/` 39/39 untouched)

| Defect ID | Location | Root Cause | Acceptance Criteria & Target Test |
|---|---|---|---|
| **FP-A1** | `runtime/auto_learning.py:786–798` | `chunks = [[]] * max(1, chunks_viewed)` makes `chunks_viewed == len(chunks)` tautological (`True` by construction). | Replace with immutable `source_manifest` (`source_trace_sha256`, `msg_ids`, `total_chars`) + `analyzed_manifest` via `reconstruct_lossless_trace(succeeded_chunks)`; distinguish stored / dispatched / succeeded / analyzed / synthesized (`test_fp_a1_source_manifest_and_5stage_coverage`). |
| **FP-A2** | `runtime/auto_learning.py:421–455` | `_split_overflowing_chunk` calling `_chunk_lossless_trace([item], ...)` on an item that already has `part_slice` overwrites `part_slice` to `"1/1"`, causing `(mid, ps)` collisions in `reconstruct_lossless_trace` under nested splits; multi-level slice labels need deterministic non-colliding preservation. | Preserve `part_slice` on sub-items and assign unambiguous non-colliding slice IDs; prove `reconstruct_lossless_trace(leaf_chunks) == full_trace` after 3+ levels of nested splits (`test_fp_a2_nested_split_lossless_reconstruction`). |
| **FP-A3** | `runtime/auto_learning.py:96` | `b["runtime_overflow_error"] = body[:400]` silently truncates HTTP 400 error bodies to 400 chars. | Preserve full `body` without truncation + `runtime_overflow_error_sha256` (`test_fp_a3_full_error_body_preserved`). |
| **FP-B** | `runtime/auto_learning.py` (`model_reflect_session`, `model_verify_knowledge`, `assess_knowledge_application`) | `model_verify_knowledge` and `assess_knowledge_application` lacked `evidence_coverage` manifest tracking; single-item/nested overflow across all request components must recover cleanly with progress guard. | All 3 pipelines emit manifest-verified `evidence_coverage` (`test_fp_b_all_pipelines_manifest_coverage`). |
| **FP-C** | `runtime/artifact_provenance.py:536–585` | Verified missing-ID fix (`c1a5508`), confirm `UNKNOWN` never blocks ordinary reads/chat and CAS/streaming/historical export remain intact. | Non-regression + `UNKNOWN` non-blocking check (`test_v15_d01_d04_closure.py`, `test_c05_c06_closure.py`). |
| **FP-D** | `model_verify_knowledge` (`v15_g3_summary.json`) | `knowledge_verified=false` in `v15_g3_summary.json` lacked raw response inspection; must verify positive & negative cases with raw Strata evidence. | Positive & negative verification tests (`test_fp_d_verification_positive_and_negative`) + live Strata raw trace in G3. |
| **FP-E** | `v15_g3_summary.json` | Real Strata HTTP 400 was tested in an isolated call rather than inside the same Reflection/Verification/Assessment execution (`overflow_recovered=false`). | G3 live Strata execution triggering actual Strata HTTP 400 overflow -> split/recovery -> subsequent invocation -> completed result in one execution for Reflection, Verification, and Assessment. |
