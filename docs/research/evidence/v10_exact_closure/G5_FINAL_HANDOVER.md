# G5 Final Handover — C05/C06 Exact Defect Closure

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline SHA:** `1628a516d08ac8e430a82ceed8beca80f4ccd803`
- **Code Commits:**
  - `b411d3749ce88e5c439970fa4842248e1bdeb130`: `C05-01..04`, `C06-01..02`, tracked plugin `runtime/opencode_plugins/artifact-provenance.ts`, raw export `?revision=` (`409`), `tests/test_c05_c06_exact_closure.py`, `G0_DEFECT_REGISTER.md`
  - `68ddc9d37e3938bf4b1f428ed692f4a6d3307caf`: G2 fix passing `snapshot`, `session_id`, `call_id` in `assess_session_retrievals`
- **Plugin Source & Deployed Hash (`10.176.69.41`):**
  - Tracked Source: `runtime/opencode_plugins/artifact-provenance.ts`
  - Deployed Path: `/data/aiops-qwen4/workspace/portal_live/.opencode/plugins/artifact-provenance.ts`
  - SHA-256: `3fc3e771e064911f2eec164a45084590a05d1ac6fb90dd1cf03196ecd8f8f938`
- **Evidence Files:**
  - `docs/research/evidence/v10_exact_closure/G0_DEFECT_REGISTER.md`
  - `docs/research/evidence/v10_exact_closure/v10_g3_summary.json`
  - `docs/research/evidence/v10_exact_closure/G5_FINAL_HANDOVER.md`

## 1. Summary of Exact Defect Fixes

- **C05-01 (`runtime/qwen4_tokenizer.py`):** Separated `token_count`, `safety_margin`, `output_reserve`, `effective_context`, and `available_input_budget`; removed margin from `token_count` and stopped labeling Pure-Python BPE approximation as `EXACT` (reports `mode="ESTIMATED"`, `tokenizer_impl="pure_python_qwen4_bpe"`).
- **C05-02 (`runtime/qwen4_tokenizer.py`):** Replaced `(utf8_len + 1) // 2 + 12` with proven ByteLevel BPE upper bound `len(utf8_bytes) + 32` per message + `64` base; added `context_verified` (`True` only when verified from Strata `/v1/models` or explicit override, `False` on `fallback_unverified`).
- **C05-03 (`runtime/artifact_provenance.py`):** Fixed `read_artifact_range` to `break` at `max_bytes` instead of skipping lines (`continue`), returning exact `next_offset_line` and `next_byte_offset`, and supporting byte subranges for single lines `> max_bytes`.
- **C05-04 (`runtime/artifact_provenance.py`):** Separated lossless `raw` (`bytes_b64`, `byte_start`, `byte_end`, `chunk_sha256`, `encoding_preserved=True`) from lossy `model_view` (`utf-8_replace_lossy_view`); verified exact SHA-256 reconstruction across CRLF/LF/invalid UTF-8/empty/EOF; `compute_range_coverage` rejects out-of-bounds and mixed-revision ranges with `ValueError` and returns `analysis_coverage="UNKNOWN"`.
- **C06-01 (`runtime/artifact_provenance.py`):** Single-FD read + pre/post `os.fstat` (`st_ino`, `st_size`, `st_mtime_ns`) TOCTOU detection; mismatch marks `revision_consistent=False` and `original_artifact_sha256="UNKNOWN"`.
- **C06-02 (`runtime/opencode_plugins/artifact-provenance.ts` + `runtime/artifact_provenance.py` + `runtime/auto_learning.py`):** Plugin tracked in Git and deployed to `portal_live/.opencode/plugins/artifact-provenance.ts`; snapshots bind `artifact_id`, `artifact_revision`, `session_id`, `call_id`, `filePath`, `tool_output_sha256`, `original_artifact_sha256`, `read_time_artifact_sha256`, `artifact_size`, `read_timestamp`; `compare_artifact_read_to_disk` verifies all binding fields before trusting `SAME`/`CHANGED`.
- **Raw Export (`runtime/web_server.py`):** `GET /api/learning/artifacts/export?path=...&revision=<sha256>` returns `409 Conflict` (`revision_unavailable`) when a historical revision differs from current disk and no archived revision exists.

## 2. Test & Real Runtime Results (`v10_g3_summary.json`)

- **Pytest (Local):**
  - Pre-fix `tests/test_c05_c06_exact_closure.py`: `5 failed in 2.16s`.
  - Post-fix `b411d37` (`tests/test_c05_c06_exact_closure.py tests/test_c05_c06_closure.py tests/test_c01_c07_targeted.py`): `16 passed in 20.81s`.
- **Live Hook + Concurrent Modification + Raw Export (`10.176.69.41`):**
  - OpenCode session `ses_d59568546fferPhV9JJvQsfRNT` (`call_542ba692bed54643b0cfb458`) fired `artifact-provenance.ts` `tool.execute.after`, writing snapshot with `read_time_artifact_sha256 = 01781545fe715675a7cd49dc2369539037c8a9c0594b92712f26d6d98dded107`.
  - `cmp_same`: `revision_status="SAME"`, `file_changed_since_read=false`.
  - After mutating `probe_a.log` on disk (`c76bce61...`): `cmp_changed`: `revision_status="CHANGED"`, `file_changed_since_read=true`.
  - `GET /api/learning/artifacts/export?revision=<old_sha>`: `409 Conflict`; `?revision=<current_sha>`: `200 OK` (`X-Artifact-SHA256` matched).
- **C05-05 Full-File `>1M` Token Real-Model Analysis (`ses_d595b5043ffenB1a2IZY62MCWb`):**
  - `1,871,976` bytes (`~1,026,273` estimated tokens, 18,000 lines), neutral prompt without location hints, `233.52s`, `8` tool calls.
  - Autonomously inspected all 18,000 lines, identified line `1240` (`CONFIG_INIT service=billing-relay listen_port=29443 upstream_pool=pool_z9`) and line `16520` (`FATAL_ERROR pool=pool_z9 port=29443 cause=TLS_HANDSHAKE_TIMEOUT_992`), and correlated them accurately.
- **T11 Parallel=3 (`wall_elapsed_s=46.11s`):**
  - 3 concurrent OpenCode sessions (`ses_d59563be4ffebWyryFRhOdoub7`, `ses_d59563bdeffe5cOxUqjI9xkZEv`, `ses_d59563bdaffe8a7H7zoHd24mBd`) each read distinct artifacts (`p3_a.log`, `p3_b.log`, `p3_c.log`), produced 3 distinct `artifact-provenance.ts` snapshots (`e5988ed1...`, `45d7c4f4...`, `f0a62138...`), and returned isolated tokens (`ALPHA_101`, `BETA_202`, `GAMMA_303`).

## 3. Remaining Limitations

- Strata `0.1.88` returns `HTTP 404` on `/tokenize` and `/apply-template`, so token counting remains `mode="ESTIMATED"` (pure-Python BPE without margin baked into `token_count`, plus separate `safety_margin`).
- `AIOPS_AUTO_LEARNING_REFLECTION=0` and `auto_promote=false` remain preserved on `10.176.69.41`.
