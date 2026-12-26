# TOKEN_BUDGET_REPORT

- **Model Context Limit:** `262144` tokens (`qwen4-35b-a3b-compact`, `output_reserve: 16384`)
- **`portal_live/AGENTS.md` (Always-on):** 20173 bytes, ~20419 tokens
- **All Skills (`SKILL.md` + refs, On-Demand):** ~178559 tokens total (only skill name+description loaded upfront)
- **All Experience `EXPERIENCE.md` files (On-Demand):** ~163591 tokens total (NOT preloaded; read on-demand via `read`)
