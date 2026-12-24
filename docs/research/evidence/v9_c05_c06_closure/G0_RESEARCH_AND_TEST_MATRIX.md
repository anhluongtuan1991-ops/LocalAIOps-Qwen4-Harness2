# G0 — Research & Test Matrix (Final C05/C06 Targeted Closure)

- **Baseline SHA:** `f1f02ef1b73c86a51459ade95845a4b843ed5f20`
- **Target Host:** `10.176.69.41`

## 1. Upstream & Installed Runtime Verification

1. **Strata (`0.1.88`, `qwen4-35b-a3b-compact`)**:
   - `GET http://127.0.0.1:8080/v1/models` → `context_length: 262144`, `limit: {"context": 262144, "output": 262136}`.
   - `GET http://127.0.0.1:8080/props` → `total_slots: 3`, `default_generation_settings.n_ctx: 262144`, `chat_template` present.
   - `POST /tokenize`, `/v1/tokenize`, `/detokenize`, `/apply-template` → all return `HTTP 404` (no native tokenize HTTP endpoint).
   - `POST /v1/chat/completions` returns `usage.prompt_tokens` (`37` for `You are helpful.` + `SELECT 1 AS ping;`).
2. **Qwen4 Tokenizer Artifacts on Disk**:
   - `/data/strata/models/qwen4-35b-a3b/main/compact/pack/tokenizer/` (`vocab.json`, `merges.txt`, `tokenizer.json`, `chat_template.jinja`, `token_type.json`).
   - `/data/strata/models/qwen4-35b-a3b/main/compact/hf/tokenizer-compat/` (`tokenizer.json`, `tokenizer_config.json`, `chat_template.jinja`).
   - Python 3 on host lacks `tokenizers`/`transformers`/`tiktoken`/`regex`; therefore `runtime/qwen4_tokenizer.py` implements pure-Python ByteLevel BPE + ChatML template counting (`mode="EXACT"` when tokenizer files are present and calibrated against Strata `usage.prompt_tokens`, `mode="ESTIMATED"` conservative upper-bound fallback otherwise).
3. **OpenCode (`23fb5e0516c99ac04a1aa46c193efda2e1b9bb24`)**:
   - `dependencies/opencode/packages/opencode/src/tool/read.ts`: `DEFAULT_READ_LIMIT = 2000`, `MAX_LINE_LENGTH = 2000`, `MAX_BYTES = 50 * 1024`; wraps file output in `<path>...</path>\n<type>file</type>\n<content>\n1: ...\n...\n(End of file - total N lines)\n</content>` using Node `readline` (`crlfDelay: Infinity`, stripping `\r\n`/`\n`). `metadata` contains `{preview, truncated, loaded}` only (no SHA-256/size/mtime).
   - `dependencies/opencode/packages/opencode/src/session/prompt.ts`: exposes `tool.execute.after` plugin hook, usable via `.opencode/plugins/` without modifying OpenCode core or `harness2/` (39/39).
   - `dependencies/opencode/packages/opencode/src/session/compaction.ts`: `PRUNE_MINIMUM = 20_000`, `PRUNE_PROTECT = 40_000`.
   - `/home/anhlt/.config/opencode/opencode.json`: `limit: {"context": 262144, "output": 16384}`.

## 2. Defect → Root Cause → Call Chain → Proposed Fix → Regression Test → Acceptance Evidence

| Defect | Root Cause | Call Chain | Proposed Fix | Regression Test | Acceptance Evidence |
|---|---|---|---|---|---|
| **C05-A** | Char-based budget (`400000` chars) instead of tokenizer + chat template + runtime context (`262144`) + output reserve (`16384`). | `runtime/auto_learning.py:42-44, 330-341, 378-381` | `runtime/qwen4_tokenizer.py` (`EXACT`/`ESTIMATED`/`UNKNOWN`) + Strata `/v1/models` context discovery + token-based budget check. | `test_c05_tokenizer_accuracy_and_modes` | `T05` live comparison vs Strata `usage.prompt_tokens` |
| **C05-B** | 6 Model invocation paths lack unified preflight token-budget gate (chunk paths L455/L670/L900 & final L498/L688/L916). | `model_reflect_session`, `model_verify_knowledge`, `assess_knowledge_application` → `model_caller` | Shared `_invoke_model_with_budget` preflight on all 6 paths + retry/self-correction; returns structured `context_budget_exceeded` / `INCOMPLETE` if over budget. | `test_c05_all_six_invocation_paths_enforce_preflight` | `G2` audit + `T02`/`T10` live runs |
| **C05-C/D/E/F** | No range-based lossless reader for >256K/>1M files; coverage did not merge overlapping ranges or separate `STORED`/`ACCESSIBLE`/`READ`/`SENT`/`ANALYZED`/`INCOMPLETE`/`UNKNOWN`. | `read_artifact_range`, `merge_ranges`, `_build_lossless_trace`, `_chunk_lossless_trace`, `reconstruct_lossless_trace` | `runtime/artifact_provenance.py` range reader + non-overlapping coverage tracker + explicit status enum. | `test_c05_range_coverage_no_overlap_and_statuses` | `T01`–`T04`, `T08`, `T10`, `T11` |
| **C06-A/B/C/D/E/F** | `_strip_opencode_read_wrapper` expected `00001\| ` instead of actual OpenCode `<content>\n1: `; CRLF/LF normalization masked byte differences (`file_changed_since_read=False`); no read-time snapshot hook. | `read.ts` → `tool.execute.after` → `collect_opencode_retrieval_evidence` → `compare_artifact_read_to_disk` | Parse actual `<content>\n1: ` wrapper + line ranges; native OpenCode `tool.execute.after` plugin capturing read-time SHA-256/size/encoding/ranges; separate `original_artifact_sha256`, `read_time_artifact_sha256`, `tool_output_sha256`, `current_disk_sha256`, `normalized_text_sha256`, `revision_status` (`SAME`/`CHANGED`/`UNKNOWN`). | `test_c06_byte_identity_vs_normalized_and_partial_read`, `test_c06_concurrent_modification_and_session_isolation` | `T06`, `T07`, `T08`, `T09`, `T12` |
