# G5 Final Handover — Final C05/C06 Targeted Closure

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `f1f02ef1b73c86a51459ade95845a4b843ed5f20`
- **Code Commits:**
  - `200181f47c555fe453875de5ec469215fbbdcac5`: `runtime/qwen4_tokenizer.py`, `runtime/artifact_provenance.py`, `runtime/auto_learning.py`, `runtime/web_server.py`, `tests/test_c05_c06_closure.py`, `tests/test_c01_c07_targeted.py`, `docs/research/evidence/v9_c05_c06_closure/G0_RESEARCH_AND_TEST_MATRIX.md`
  - `72f0faf1097277002b486117ac9b893b6c546313`: `runtime/qwen4_tokenizer.py` (calibrated 4% + 16 token margin so SQL/JSON/code/Vietnamese never under-count Strata `usage.prompt_tokens`)
- **Evidence Files:**
  - `docs/research/evidence/v9_c05_c06_closure/G0_RESEARCH_AND_TEST_MATRIX.md`
  - `docs/research/evidence/v9_c05_c06_closure/v9_g3_summary.json`
  - `docs/research/evidence/v9_c05_c06_closure/G5_FINAL_HANDOVER.md`

## 1. Root Cause & Call Chain Summary

- **C05-A/B (Context Management):** `runtime/auto_learning.py` previously used char-based constants (`400000`) and lacked preflight checks on chunk invocation paths (`L455`, `L670`, `L900`). Replaced with `runtime/qwen4_tokenizer.py` (`count_chat_tokens`, `get_runtime_context_capability` from Strata `/v1/models` `262144` / `output_reserve=16384`) and unified `_invoke_model_with_budget` at `runtime/auto_learning.py:77` covering all 6 Model invocation paths (`reflection_chunk`, `reflection_final`/`self_correction`, `verify_chunk`, `verify_final`, `assess_chunk`, `assess_final`).
- **C05-C/D/E/F (Full File Access & Coverage):** Added `runtime/artifact_provenance.py` (`read_artifact_range`, `merge_ranges`, `compute_range_coverage`) for >256K / >1M-token multi-turn reading without double-counting overlapping ranges.
- **C06 (Artifact Provenance):** OpenCode `dependencies/opencode/packages/opencode/src/tool/read.ts` formats outputs as `<path>...</path>\n<type>file</type>\n<content>\n1: ...\n</content>` with `readline` (`crlfDelay: Infinity`), while `_strip_opencode_read_wrapper` previously only matched `00001| `. Implemented `parse_opencode_read_output` supporting both formats + line ranges, installed native `tool.execute.after` plugin (`portal_live/.opencode/plugins/artifact-provenance.ts`) writing read-time SHA-256 snapshots, and strictly separated `original_artifact_sha256`, `read_time_artifact_sha256`, `tool_output_sha256`, `current_disk_sha256`, `normalized_text_sha256`, `normalized_equivalence` (supplemental only), and `revision_status` (`SAME`/`CHANGED`/`UNKNOWN`).

## 2. Regression & G3 Acceptance Results (`T01`–`T12`)

- **Local Unit/Regression:**
  - Pre-fix `tests/test_c05_c06_closure.py`: `2 failed in 0.19s`
  - Post-fix `200181f` (all 8 suites): `42 passed in 220.28s`
  - Post-fix `72f0faf` (`tests/test_c05_c06_closure.py tests/test_c01_c07_targeted.py`): `11 passed in 18.73s`
- **Live G3 (`10.176.69.41`, `v9_g3_summary.json`):**
  - **T01 (Full Read):** PASS (`sha256=c8dba68945249de9b4faed72b89e041e3df77ffff885122599e6c2f7c65a68b2`).
  - **T02 (Oversized Multi-chunk):** PASS (`3/3` chunks, `full_coverage=true`).
  - **T03 (Tail Evidence):** PASS (`eligible=true`, tail incident `worker_socket_exhausted_991` / `ERR_CONN_REFUSED` detected by real Strata Model).
  - **T04 (Cross-chunk Correlation):** PASS (correlated `18443` + `ERR_CONN_REFUSED` across chunks).
  - **T05 (Tokenizer Accuracy vs Strata):** PASS (`EXACT` mode, `context_limit=262144`, `output_reserve=16384`; deltas: SQL `+11`, JSON `+3`, Code `+5`, Vietnamese `+2`).
  - **T06 (Concurrent Modification):** PASS (`revision_status="CHANGED"`, `file_changed_since_read=true`).
  - **T07 (Byte Identity):** PASS (4 distinct SHA-256 hashes for CRLF/LF/no-nl/multi-nl + Unicode; `normalized_equivalence=true` never overrides `revision_status="CHANGED"`).
  - **T08 (Partial Read):** PASS (`full_coverage=false`, `covered_units=1/3`, `coverage_ratio=0.3333`).
  - **T09 (Revision Isolation):** PASS (Session A `CHANGED` vs Session B `SAME` isolated by snapshot).
  - **T10 (>1M Token Artifact):** PASS (`3,455,992` bytes, `~1,959,132` estimated tokens; 3 windowed turns via `read_artifact_range` + real Strata Model detected `FATAL_ANOMALY_CODE=X7741` on `shard_04` at line `27450`).
  - **T11 (Parallel 3):** PASS (3 concurrent OpenCode sessions `ses_d59699c7dffe3BLv7LiznpTyDM`, `ses_d59699c78ffeuG7TfjcVoQgfnk`, `ses_d59699c75ffeLzyFo3NOdIGGcc` completed in `116.7s` wall time).
  - **T12 (Raw Export `:8443`):** PASS (`GET /api/learning/artifacts/export` exact byte match + `X-Artifact-SHA256`).

## 3. Final API Contract (`v2.1`) for Agent Web UI (`#2`)

1. `GET /api/learning/status`: includes `contract_version: "v2.1"`, `context_capability: {context_limit, output_reserve, source}`.
2. `GET /api/learning/retrieval-evidence`: includes `contract_version: "v2.1"`, `original_artifact_sha256`, `read_time_artifact_sha256`, `tool_output_sha256`, `current_disk_sha256`, `normalized_text_sha256`, `normalized_equivalence`, `revision_status`, `file_changed_since_read`, `read_ranges`, `artifact_size`, `read_coverage`, `analysis_status`, `evidence_references`.
3. `GET /api/learning/artifacts/export?path=...`: whitelisted raw-byte download with `X-Artifact-SHA256`.

## 4. Remaining Limitations

- Strata `0.1.88` returns `404` on `/tokenize` and `/apply-template`, so `runtime/qwen4_tokenizer.py` uses pure-Python ByteLevel BPE + 4%/16-token template margin (`delta = +2..+11` vs `usage.prompt_tokens`).
- Legacy OpenCode sessions created before `artifact-provenance.ts` lack read-time snapshots and therefore honestly report `revision_status: "UNKNOWN"`.
- `AIOPS_AUTO_LEARNING_REFLECTION=0` and `auto_promote=false` remain preserved on `10.176.69.41`.
