# ADAPTIVE RESPONSE & PREFIX-CACHE LATENCY EVALUATION REPORT (`2026-12-28`, §3 SEPARATE TRACK)

- **Evaluator**: IDE Antigravity SQL Server (Black-Box Chrome Web UI `Eval QA` + Real-Time OpenCode SSE Event Stream Listener)
- **Authorizing Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8140692863` (§3 — Reported Separately from DBA & V5 Scores)
- **Target System**: `https://10.176.69.41:8443` • Core `9860af5eb600d91506a6be61a2bc9d9c8e473746` • UI `20de913ff6fac00e08ff4546b845a51763c302ef` • `qwen4-35b-a3b-compact` on `Strata v0.1.88` (`context=262,144`, `parallel=3`, `kv=int8`, `drafting=mtp`, `conversation_cache_mib=4096`, `conversation_cache_slots=12`, `GPU0=RTX 2070 SUPER`, `GPU1=Quadro P5000`)
- **Measurement Discipline**:
  - Measured simultaneously from **(1) Browser `Gửi` click $\rightarrow$ first non-empty assistant `reasoning` & `text` SSE delta** (`/api/opencode/event`, strictly filtering out empty/placeholder strings and user-message echo parts) and **(2) OpenCode server part timestamps** (`part_first_nonempty_reasoning_ms`, `part_first_nonempty_text_ms`, `total_ms`).
  - Zero service restarts, zero KV cache flushes, zero prompt tampering between Cold and Warm pairs.

---

## 1. Complete Empirical Latency & Prefix-Cache Telemetry Table (`2026-12-28`)

| Scenario & Session ID | Turn / Cache State | `tokens.cache.read` | Uncached `tokens.input` | `tokens.reasoning` | `tokens.output` | Tools | SSE 1st Reasoning (`ms`) | SSE 1st Visible Text TTFT (`ms`) | End-to-End Wall (`s`) | Strata Pre-Send State |
| :--- | :--- | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: | :--- |
| **`W1_LAT_S1_Simple_2Turn`**<br/>`ses_d44a1ebe2ffei76XN9PsIlD1OW`<br/>*(Simple Vietnamese greeting)* | **Turn 1**: Uncached new `eval_scope` suffix *(+ Watcher active on 1/3 slot)* | `9,978` | `7,504` | **`30`** | `46` | `0` | `47,716.9`<br/>*(server: `47,083`)* | `48,889.4`<br/>*(server: `48,255`)* | `51.066` | `running=1` (Watcher yielding), `prefill=9.0 tok/s` |
| **`W1_LAT_S1_Simple_2Turn`**<br/>`ses_d44a1ebe2ffei76XN9PsIlD1OW`<br/>*(After F5 reload verification)* | **Turn 2**: Warm in-session follow-up (`99.78%` cache hit) | **`17,557`** | **`38`** | **`41`** | `264` | `0` | **`1,247.3`**<br/>*(server: `1,185`)* | **`2,821.8`**<br/>*(server: `2,760`)* | **`11.919`** | `running=1`, `reused=34,213` |
| **`W1_LAT_S2_Simple_RepeatFresh`**<br/>`ses_d44a0ca22ffeQQhmMU2QNGtTye`<br/>*(Exact Turn 1 greeting in brand-new session)* | **Turn 1**: Cross-session **full prefix hit** (`99.98%` cache hit) | **`17,478`** | **`4`** | **`28`** | `30` | `0` | **`1,383.1`**<br/>*(server: `996`)* | **`2,778.7`**<br/>*(server: `2,403`)* | **`4.759`**<br/>*(server: `3.416`)* | `running=1`, `reused=34,762` |
| **`W4_G03_SQL_Unit_Trap_Official`**<br/>`ses_d43f2ddadffexP2q1SvHspvn4V`<br/>*(Self-contained SQL DMV unit analysis)* | **Turn 1**: Uncached workspace + prompt suffix (`idle` engine) | `9,978` | `7,732` | `1,189` | `1,748` | `0` | `37,843.3`<br/>*(server: `37,416`)* | `59,356.3`<br/>*(server: `58,929`)* | `91.588` | `idle` (`running=0, queued=0`) |
| **`W4_LAT_G03_RepeatFresh_WarmPrefix`**<br/>`ses_d43f1592fffedeKnWX51MUxpHV`<br/>*(Exact repeat of `G03` in brand-new session)* | **Turn 1**: Cross-session **full prefix hit** (`99.98%` cache hit, `idle` engine) | **`17,706`** | **`4`** | `1,589` | `1,457` | `0` | **`1,169.7`**<br/>*(server: **`825`**)* | **`34,998.0`**<br/>*(server: `34,652`)* | **`62.070`** | `idle` (`running=0, queued=0`) |
| **`W4_LAT_Tech_SQL_2Turn`**<br/>`ses_d43ec8192ffeJlJT66sum8HCbM`<br/>*(`LCK_M_S`/`SCH_S`/`SCH_M` & `ONLINE=ON`)* | **Turn 1**: Different SQL technical prompt reusing **warm scope prefix** | **`17,541`** | `4` *(reported)* | `2,686` | `822` | `0` | **`5,019.0`**<br/>*(server: `4,669`)* | `102,445.3` | `131.732` | `running=1` (Watcher) |
| **`W4_LAT_Tech_SQL_2Turn`**<br/>`ses_d43ec8192ffeJlJT66sum8HCbM`<br/>*(`WAIT_AT_LOW_PRIORITY` SQL 2022 follow-up)* | **Turn 2**: Multi-step research follow-up (`4` tool calls across `4` steps) | `17,541 → 54,533` | `3,574 → 1,054` | `8,552` *(sum)* | `1,358` *(sum)* | `4` | `17,943.3` | `257,937.9` *(after tools)* | `397.140` | `running=1` |
| **`W5_T01_DBA_Architecture`**<br/>`ses_d43a216c1ffe47bGvq384jsPL0`<br/>*(5-topic deep DBA architecture)* | **Turn 1**: Uncached workspace + long prompt (`4,847` output tokens) | `9,978` | `8,228` | `1,518` | `4,847` | `0` | `49,587.9` | `86,214.7` | `199.635` | `idle` (`running=0`) |
| **`W5_T07_T08_4Turn_DBA`**<br/>`ses_d43857d9fffeTPPUSIQ3XJ6nz6`<br/>*(4-turn live Lab + safety investigation)* | **Turns 1 → 4**: Progressive `256K` prefix growth (`9.9K → 39.0K` cached) | `9,978` $\rightarrow$ **`39,031`** | `7,667` $\rightarrow$ `166` $\rightarrow$ `3,109` | `1,410` $\rightarrow$ `4,448` $\rightarrow$ `3,472` $\rightarrow$ `738` | `715` $\rightarrow$ `1,524` $\rightarrow$ `1,214` $\rightarrow$ `1,864` | `5, 0, 6, 0` | T1: `42,815.2`<br/>T2: **`5,551.3`**<br/>T3: **`1,876.1`**<br/>T4: `12,134.8` | T1: `71,189.2`<br/>T2: `105,199.3`<br/>T3: `76,877.7`<br/>T4: **`26,094.4`** | T1: `125.1`<br/>T2: `140.7`<br/>T3: `217.9`<br/>T4: **`58.7`** | `idle` (`running=0`) |

---

## 2. Direct Release-to-Release Comparison (`2026-12-27` `3ca538bc` vs `2026-12-28` `9860af5e`)

### 2.1. Controlled `G03` Cold vs Warm Prefix-Cache Pair (Identical Prompt, `0` Tools)

| Metric | `2026-12-27` (`3ca538bc`) | `2026-12-28` (`9860af5e`) | Release-over-Release Change |
| :--- | :---: | :---: | :--- |
| **Cold Suffix `first_reasoning_ms` (Prefill $\rightarrow$ 1st Token)** | `51,133 ms` (`input=6,203`, `cache=9,978`) | **`37,843.3 ms`** *(server: `37,416 ms`; `input=7,732`, `cache=9,978`)* | **`-26.0%` faster cold prefill** despite `+1,529` larger workspace prompt (and `G03` accuracy improved `FAIL → PASS`) |
| **Cold Suffix Visible Text TTFT (`ms`)** | `89,849 ms` (`reasoning=675`) | **`59,356.3 ms`** (`reasoning=1,189`) | **`-33.9%` faster visible text TTFT** (`1.51×` speedup) |
| **Warm Prefix `first_reasoning_ms` (Full Prefix Hit)** | `5,267 ms` (`input=4`, `cache=16,177`) | **`1,169.7 ms`** *(server: **`825 ms`**; `input=4`, `cache=17,706`)* | **`4.50×` faster warm prefill** (`32.35×` faster than cold vs `9.71×` on `27/12`!) |
| **Warm Prefix Visible Text TTFT (`ms`)** | `78,691 ms` (`reasoning=2,111`) | **`34,998.0 ms`** (`reasoning=1,589`) | **`2.25×` faster warm visible text TTFT (`-55.5%`)** |

### 2.2. Key Architectural Findings on Adaptive Latency

1. **Adaptive Reasoning Budget on Conversational Turns Is Working (`VERIFIED`)**:
   - On conversational greetings and operational meta-questions (`LAT_S1` Turn 1, `LAT_S1` Turn 2, `LAT_S2`), `qwen4-35b-a3b-compact` expended only **`28–41` reasoning tokens** (`~1.0–1.5 s` between first reasoning token and first visible Vietnamese text token), without degrading deep technical reasoning (`1,189–12,305` reasoning tokens on `G01`–`G03` and `T01`–`T07`).
   - Once the `~17,500`-token system + workspace prefix is warm in Strata's `12`-slot cache, simple conversational prompts render visible Vietnamese text in **`2.78 s – 2.82 s`** (`LAT_S2` finishes end-to-end in **`4.76 s`**), and brand-new SQL technical sessions in the same workspace (`LAT_Tech` Turn 1) start reasoning in **`5.02 s`**.
2. **Remaining Cold-Scope Prefill Latency & Web UI Completion Caveats**:
   - **Cold Workspace Suffix Prefill (`~35–52 s`)**: Whenever a brand-new workspace directory is initialized or Strata evicts the `~7,500`-token workspace/AGENTS suffix (falling back to `cache.read = 9,978` base tokens), prefilling `7,500–8,900` uncached tokens on `RTX 2070 SUPER + Quadro P5000` takes **`35.4 s – 52.5 s`** (longer when Watcher is finishing an active quantum on another slot). Pre-warming the active workspace's `AGENTS.md` + tool schema prefix (`~17.5K` tokens) in Strata will keep first-turn TTFT under `3–5 s`.
   - **F5 Reload & Multi-Turn UI Bug in `Eval QA` Mode (`QA-SQL-REQUAL-DEFECT-01`)**: F5 reload on `LAT_S1` preserved `evaluation:sqlserver-v5-requal-20261228` scope and `"Vừa xong"` timestamp (`W1_LAT_S1_Simple_2Turn_t1_after_f5.png`), **but** because `/chat` listens to `portal_live` SSE instead of `eval_scopes/<scope>`, the `"Dừng"` button stays stuck on `Eval QA` multi-turn sessions after Turn 1 finishes on the server until the user refreshes `F5` (`W4_LAT_Tech_SQL_2Turn_t2_eval_stuck_stop_before_f5.png`).
