# TOKEN_BUDGET_REPORT (SNAP-04)

- **Model Context Limit:** `262,144` tokens (`qwen4-35b-a3b-compact`, `output_reserve: 16,384`, `available_input_budget: 245,760`)
- **Measurement Note:** Offline token counts below use `runtime.qwen4_tokenizer.count_chat_tokens` on Windows (`mode=ESTIMATED`, `method=utf8_byte_upper_bound`), which is an **upper bound**, NOT exact HF `tokenizer.json` tokens (on `10.176.69.41`, `tokenizer_probe.txt` reports `mode=ESTIMATED`, `tokenizer_impl=pure_python_qwen4_bpe`). Exact counts come only from `PROVIDER_USAGE`.

## 1. Fixed / Always-On vs On-Demand Upper Bounds (`ESTIMATED / utf8_byte_upper_bound`)
- **`portal_live/AGENTS.md` (Always-On):** 20173 bytes, `~20301` upper-bound tokens (`ESTIMATED`)
- **22 Skills (`SKILL.md`, On-Demand — NOT preloaded):** 174311 bytes total, `~177127` upper-bound tokens if all 22 were opened simultaneously
- **Experience Library (`EXPERIENCE.md`, On-Demand — NOT preloaded):** 158300 bytes across 36 files, `~162908` upper-bound tokens total

## 2. Observed Provider Usage (`PROVIDER_USAGE` from `learning_invocation_samples.json`)
| Candidate / Stage | Model | Prompt Tokens | Completion Tokens | Elapsed | Source |
|---|---|---:|---:|---:|---|
| `auto_df99ef0323` (verification_invocation) | `qwen4-35b-a3b-compact` | 7567 | 3493 | 86.63s | `PROVIDER_USAGE` |
| `auto_00515ba765` (verification_invocation) | `qwen4-35b-a3b-compact` | 7598 | 6680 | 139.721s | `PROVIDER_USAGE` |
