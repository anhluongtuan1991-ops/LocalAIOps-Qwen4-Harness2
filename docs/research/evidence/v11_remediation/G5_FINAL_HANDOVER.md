# G5 Final Handover — Final Targeted C05/C06 Remediation

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `9483596a58c3b8e937a70ea7697642bdb0e5887d`
- **Code Commit:** `85e74c89e66221cd9ade5068e690329c740c1436`
- **Plugin Source & Deployed Hash (`10.176.69.41`):**
  - Tracked Source: `runtime/opencode_plugins/artifact-provenance.ts`
  - Deployed Path: `/data/aiops-qwen4/workspace/portal_live/.opencode/plugins/artifact-provenance-v2.ts` (loaded cleanly via `POST /instance/dispose`)
  - SHA-256: `6d3649f2ec1a21a57c947c53c17154ccac0c9f6df952b729dae1d6f928bfbfc1`
- **Evidence Files:**
  - `docs/research/evidence/v11_remediation/G0_DEFECT_REGISTER.md`
  - `docs/research/evidence/v11_remediation/v11_g3_summary.json`
  - `docs/research/evidence/v11_remediation/ses_d595b5043ffenB1a2IZY62MCWb_raw.json` (complete 88 KB raw messages of 18,000-line full-file session)
  - `docs/research/evidence/v11_remediation/G5_FINAL_HANDOVER.md`

## 1. Verdict per Defect

| Defect | Verdict | Summary |
|---|---|---|
| **C06-P0-1 (Read-time Race)** | **FIXED** | `artifact-provenance.ts` runs `tool.execute.before` + `tool.execute.after` single-FD `fstat` + streaming SHA-256; any A→B mutation sets `revision_verified=false` and `read_time_artifact_sha256="UNKNOWN"` (never attaches B). |
| **C06-P0-2 (Mandatory Binding)** | **FIXED** | `compare_artifact_read_to_disk` enforces `artifact_id`, `artifact_revision`, `session_id`, `message_id`, `part_id`, `call_id`, `filePath`, `read_ranges`, `artifact_size`, `original_artifact_sha256`, `read_time_artifact_sha256`, `tool_output_sha256`, `read_timestamp`, `revision_verified=True`, and CAS blob SHA-256. |
| **C06-P0-3 (Immutable CAS)** | **FIXED** | Atomic streaming content-addressed CAS (`cas_blobs/<sha[:2]>/<sha>.blob`) with post-write SHA-256 verification and deduplication; no 64 MiB skip. |
| **C06-P0-4 (Historical Export)** | **FIXED** | `GET /api/learning/artifacts/export?path=...&revision=...` serves exact CAS bytes (`200`, `X-Artifact-Revision-Source: cas_immutable`) when a snapshot binds `path` to `revision`; `200` (`current_disk`) for current; `409` (`revision_unavailable`) otherwise. |
| **C05-P1-1 (Context Capability)** | **FIXED** | `get_runtime_context_capability` matches active `model_id`, caches by `(url, model_id)`, and marks missing context field or `env_override` as `context_verified=False`. |
| **C05-P1-2 (Token Budget Safety)** | **FIXED** | `count_chat_tokens` serializes full request (`messages` + `tools`), keeps `mode="ESTIMATED"`, and separates `token_estimate`, `safety_bound`, `output_reserve`, `effective_context`, `available_input_budget`. |
| **Large-File Raw Evidence** | **VERIFIED** | Complete raw messages (`88 KB`) of `ses_d595b5043ffenB1a2IZY62MCWb` preserved at `ses_d595b5043ffenB1a2IZY62MCWb_raw.json`, distinguishing tool full-file scan (Python over 18,000 lines), targeted `sed` reads, Model exposure, cross-chunk correlation (L1240↔L16520), and `analysis_coverage="UNKNOWN"`. |

## 2. Test & Live Runtime Results

- **Pytest (Local):**
  - Pre-fix `tests/test_v11_c05_c06_remediation.py`: `5 failed in 0.72s`.
  - Post-fix `85e74c8` (`test_v11_c05_c06_remediation.py`, `test_c05_c06_exact_closure.py`, `test_c05_c06_closure.py`, `test_c01_c07_targeted.py`): **`21 passed in 21.49s`**.
- **Live G3 (`10.176.69.41`, `v11_g3_summary.json`):**
  - Historical CAS + Export (`ses_d594c3236ffemwMrC2ZMRp49F4`): `cmp_same_status="SAME"`, after disk mutation `cmp_changed_status="CHANGED"`, `export_revA_exact_match=true` (`cas_immutable`), `export_revB_exact_match=true` (`current_disk`), `export_missing_code=409`.
  - Live Race Condition (`ses_d594c241effet1CVF0lZthzgUr`): `pre_sha256="31987370..."`, `post_sha256="d3f48cf1..."`, `revision_verified=false`, `read_time_artifact_sha256="UNKNOWN"`, `cmp_race_status="UNKNOWN"`.
  - Context Capability: `model_id="qwen4-35b-a3b-compact"`, `context_limit=262144`, `output_reserve=16384`, `source="strata_v1_models"`, `context_verified=true`.

## 3. Remaining Limitations

- Strata `0.1.88` returns `404` on `/tokenize` and `/apply-template`, so token counting remains `mode="ESTIMATED"`.
- `AIOPS_AUTO_LEARNING_REFLECTION=0` and `auto_promote=false` remain preserved on `10.176.69.41`.
