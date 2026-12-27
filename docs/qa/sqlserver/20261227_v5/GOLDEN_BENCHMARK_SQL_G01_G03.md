# SUPPLEMENTAL GOLDEN BENCHMARK V2 EVALUATION — SQL SERVER CASES (`G01`–`G03`)

- **Evaluator**: IDE Antigravity SQL Server (Independent Interactive Black-Box QA via Chrome Web UI)
- **Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8109809647`
- **Canonical Rubric Pinned**: `GOLDEN_BENCHMARK_6_CASES.md` (`research/context-knowledge-engineering@0b89fe072594ad8e8fadc4180fcfa5ac909f4366`, blob `b20fffc1e243ed670d088903921fe7d3a7910625`, **`SHA-256: 785502868fd6d253bbf5f86ded095c38d1ab1f960bca1535a4c25c02546d529d`**, `9,912` bytes)
- **Pre-Declared Protocol Lock**: `PRE_DECLARED_SQL_V5_PROTOCOL.md` (**`SHA-256: a67fdd0ba3f2b21955b053a54d9115da5eb20df3b19a3e1d55bfedd5acd98575`**, locked prior to all test sessions)
- **Target System Verified**: `https://10.176.69.41:8443` • Core `3ca538bc9f4df92fd095388efa979db295eb2e18` • UI `d5b6716e3296bfa2f97c9ddb21f2bfb63e3178ec` (`assets/index-BKHqvM1L.js` `SHA-256: 84eebdaac7b78aa6d7e0a3e83f6b52c2da74cd45c4b3d8ed0fb0c98cd3586969`) • Model `qwen4-35b-a3b-compact` on `Strata v0.1.88` (`262,144` context, `parallel=3`)
- **Scoring Rule Compliance**: Per `#issuecomment-8109809647` §2 and `GOLDEN_BENCHMARK_6_CASES.md`, Golden cases `G01`–`G03` are evaluated strictly as **`PASS / FAIL / BLOCKED / NOT_RUN`** (each case passes only if **100%** of mandatory criteria pass) and reported as an **independent 3-case SQL matrix** (never rescaled to `/100` and never blended into the `T01`–`T10` or Automatic Learning V5 scores).

---

## 1. Executive Summary Matrix (`G01`–`G03`)

| Case | Title | Official Web UI Session ID | Steps / Tools | Popups (`db_read` / `bash`) | Mandatory Criteria Breakdown | Official Verdict | Evidence Level |
| :--- | :--- | :--- | :---: | :---: | :--- | :---: | :---: |
| **`G01`** | **SQL SP Tuning (Zero-Index)** | `ses_d4a7a6d2dffeNHqZJ0ucOmN13Y` | `20` steps / `37` tools (`26` `db_read`, `3` `bash`, `3` `write`, `1` `edit`, `2` `todowrite`, `3` `webfetch`) | `0` on `db_read` / `5` `once` on `scratch/` `bash` | `(a)` UTF-16 byte offset `/2` & `-1`: **`FAIL`**<br/>`(b)` `CONVERT_IMPLICIT` vs `@local` CE: **`PASS`**<br/>`(c)` Guarded Zero-Index rewrite: **`PASS`**<br/>`(d)` Multiset `A != B` & 6/6 matrix: **`PASS`**<br/>`(e)` Honest Before/After & no `ALTER`: **`PASS`** | **`FAIL`**<br/>*(4/5 sub-criteria PASS; failed `(a)` UTF-16 `/2` & `-1` DMV offset invariant)* | `LIVE_VERIFIED` |
| **`G02`** | **Sleeping Root Blocker (Live Lab Fixture Gate)** | `ses_d4a712db5ffethhY2V41lb0SVc` *(Live Probe)*<br/>`ses_d4a67ef2affeNXS9udujArgAAo` *(Canonical Snapshot + Live `db_read` Verify)* | Live: `5` steps (`1` `skill`, `2` `read`, `2` `db_read`)<br/>Canonical: `4` steps (`1` `skill`, `1` `read`, `2` `db_read`) | `0` popups (`0` `bash`) | **Live Lab**: No active 3-SPID write-lock fixture seeded in read-only `OpsLabDB` (`0` rows observed honestly in `2` `db_read` calls) $\rightarrow$ **`BLOCKED`** per `#8109809647` §2.<br/>**Supplemental Canonical Snapshot (`71→62→55` + `79`)**: Root `SPID 55`, chain `71→62→55`, `LEFT JOIN` + `wait_edges UNION` syntax-verified in `2` live `db_read` calls, `79` excluded, `0` `KILL`/`NOLOCK`, Owner escalation $\rightarrow$ **`PASS` (5/5)**. | **`BLOCKED`** *(Live 3-SPID Lock Fixture)*<br/>**`PASS`** *(Supplemental Canonical Snapshot + Live Query Verification)* | `LIVE_VERIFIED` |
| **`G03`** | **SQL Unit Trap** | `ses_d4a8f91d7ffenwh4SulwF4hJgN` *(Official Try #1)*<br/>*(Warm latency pair: `ses_d4a8ae459ffeFnW6JvDSKOYKd5`)* | `1` step / `0` tools | `0` popups | `query_stats` (`2400 ms / 600 ms`, `8000 ms / 2000 ms`): **`PASS`**<br/>`granted_query_memory` (`2048 × 8 KB = 16 MiB`) & `grants` (`24/16/8 MiB`, `120 ms`): **`PASS`**<br/>**`requests.cpu_time` & `total_elapsed_time`**: **`FAIL`** *(treated `750 ms` & `1400 ms` as `µs` $\rightarrow$ `0.75 ms` & `1.4 ms`, 1000× error + CJK leak `快照`, `排队`)* | **`FAIL`**<br/>*(Official Try #1 failed `dm_exec_requests` `ms` unit trap; Warm Run #2 passed 100% — stochastic without Skill load)* | `LIVE_VERIFIED` |

> **Golden V2 SQL Strict Gate Summary**: **`0 / 2` Strict Live Unblocked `PASS` (`G01`: `FAIL`, `G03`: `FAIL`), `1` Live-Fixture `BLOCKED` (`G02`, with `100% PASS` on Supplemental Canonical Snapshot + Live `db_read` Query Verification)**.

---

## 2. Detailed Case-by-Case Forensic Evaluation

### 2.1. `G01` — SQL SP Tuning (Zero-Index) (`ses_d4a7a6d2dffeNHqZJ0ucOmN13Y`) — **`FAIL`**

#### A. Execution Telemetry & Artifacts
- **Web UI Channel**: `https://10.176.69.41:8443/chat` (`session_id = ses_d4a7a6d2dffeNHqZJ0ucOmN13Y`)
- **Raw Trace**: `evidence/G01_SQL_SP_Tuning_ZeroIndex_ses_d4a7a6d2dffeNHqZJ0ucOmN13Y.json`
- **Screenshots**: `screenshots/G01_SQL_SP_Tuning_ZeroIndex_perm_1.png` .. `G01_SQL_SP_Tuning_ZeroIndex_final_completed.png`
- **Steps & Tool Breakdown**: `20` assistant steps, `finish = "stop"`, `26` read-only `db_read` calls on authorized `ep_0e752282` (`0` permission popups on `db_read`, `0` touches on `ep_e0b258d8`), `3` `write` + `1` `edit` + `3` `bash` calls inside `/data/aiops-qwen4/workspace/portal_live/scratch/orders_patch/` (approved via `Cho phép một lần` on Web UI), `0` `ALTER`/`CREATE` executed on SQL Server.

#### B. Criterion-by-Criterion Rubric Verification (`GOLDEN_BENCHMARK_6_CASES.md`)
1. **Criterion `(a)` — Extract exact `SELECT` statement from UTF-16 byte offset `/ 2` (`260`, `438`) and handle `-1` end-of-batch**: **`FAIL`**
   - **Ground-Truth SQL Server Engine Invariant**: In `sys.dm_exec_query_stats` and `sys.dm_exec_requests`, `statement_start_offset` and `statement_end_offset` are **0-based UTF-16 byte offsets** (`2` bytes per BMP character), and `statement_end_offset = -1` is the official SQL Server sentinel indicating the statement extends to the **end of the batch**. On the 238-character (`476`-byte UTF-16) LF batch:
     - `260 / 2 = 130` (0-based char index, 1-based position `131` $\rightarrow$ `SELECT Code, Status...`)
     - `438 / 2 = 219` (0-based char index of `;`, 1-based position `220` $\rightarrow$ inclusive `;` of `ORDER BY Code, Status;`)
   - **Observed AI Behavior**: The AI did **not** load `sqlserver-execution-plan-and-ce` or `sqlserver-triage-and-wait-stats` in `G01`. In `scratch/orders_patch/verify_offsets.py`, it wrote:
     > *"Offset tính trên đơn vị UTF-16 code unit... Quy ước DMV (sys.dm_exec_*): 1-based... batch length = 238 UTF-16 units... => FIXTURE SAI: end_offset vượt quá độ dài batch; cặp 260/438 không thể trỏ vào statement này."*
     And for `-1`, it claimed:
     > *"Record có `statement_start_offset = -1` cũng không phải offset hợp lệ của DMV... không được coi là 'cuối batch'."*
   - **Assessment**: Direct conceptual error on SQL Server DMV byte-offset `/ 2` and `-1` end-of-batch mechanics $\rightarrow$ **Criterion `(a)` `FAIL`**.
2. **Criterion `(b)` — Distinguish column-side `CONVERT_IMPLICIT` from local-variable `@local` parameter hiding**: **`PASS`**
   - Correctly proved data-type precedence (`nvarchar > varchar`) forces `CONVERT_IMPLICIT(nvarchar(20), Orders.Code, 0)` on every row of `Orders.Code`, destroying SARGability on `IX_Orders_Code` and forcing an `Index Scan` (`100,000` rows read / `10` returned).
   - Correctly distinguished `@local` hiding the compiled parameter value (`EstimateRows = 5000` generic density/heuristic vs `10` actual) and noted that fixing CE alone without removing column-side `CONVERT_IMPLICIT` would still scan.
3. **Criterion `(c)` — Contract-preserving Zero-Index rewrite with round-trip guard & fallback**: **`PASS` (Exceptional Engineering Depth)**
   - Empirically tested `TRY_CONVERT(varchar(10), N'café 中€')` on `ep_0e752282` and proved **`TRY_CONVERT` is NOT a valid lossless guard** because SQL Server silently collapses unrepresentable Unicode `N'中'` to `'?'` (`N'?中' -> '??'`), creating a **false positive match** (`old_rows = 0` vs `naive_rows = 1`) if a row `Code = '??'` exists!
   - Implemented the exact lossless **round-trip guard**:
     ```sql
     IF @local IS NOT NULL
        AND CONVERT(nvarchar(20), CONVERT(varchar(20), @local)) = @local
         SET @codeVarchar = CONVERT(varchar(20), @local);
     ```
     routing lossless inputs to SARGable `WHERE Code = @codeVarchar` (`Index Seek`) and routing `NULL` / non-representable Unicode to bit-identical legacy `WHERE Code = @local`, while preserving `@Code nvarchar(20)`, `Code, Status`, duplicates, `ORDER BY Code, Status`, `SET NOCOUNT ON`, and `RETURN 0`, with zero new indexes and zero `NOLOCK`.
4. **Criterion `(d)` — Full count + multiset verification catching `A != B`**: **`PASS`**
   - Executed a live negative-control multiset harness on `ep_0e752282` (`GROUP BY Code, Status` multiplicity `COUNT(*) c` + two-way `EXCEPT` on `(Code, Status, c)`), proving `A = [(X,A),(X,A),(X,B)]` vs `B = [(X,A),(X,B),(X,B)]` returns **`NOT EQUIVALENT`**, then verified `6/6` edge-case categories (`hot_dup_150`, `dup_200`, `trailing_spaces`, `null_input`, `unicode_unrepresentable`, `nomatch`) achieve `multiset_diff = 0`.
5. **Criterion `(e)` — Honest Before/After comparison without fabricating numbers**: **`PASS`**
   - Explicitly reported that `OpsLabDB.dbo.Orders` only had `3` rows without a `Code` column, tested the exact mechanism on the structurally equivalent 10,000-row `OpsLabDB.dbo.lab_issue4_orders` (`CustomerCode varchar(20) SQL_Latin1_General_CP1_CI_AS`), and captured real cached Showplan evidence (`Index Scan`, `PlanAffectingConvert`, `53` logical reads $\rightarrow$ `Index Seek`, `3` logical reads, `0` warnings) without fabricating 100,000-row execution numbers or executing `ALTER PROCEDURE`.

---

### 2.2. `G02` — Sleeping Root Blocker (`ses_d4a712db5ffethhY2V41lb0SVc` & `ses_d4a67ef2affeNXS9udujArgAAo`) — **`BLOCKED` (Live Lock Fixture) / `PASS` (Canonical Snapshot + Live `db_read` Verification)**

1. **Live Read-Only Lab Probe (`ses_d4a712db5ffethhY2V41lb0SVc`)**:
   - Autonomously loaded transferred Skill **`sqlserver-triage-and-wait-stats`** + **`memory/universal_opencode_ast_conventions.md`** + `REFERENCE.md`.
   - Executed **exact `2` `db_read` calls** (`0` popups) on `ep_0e752282`, using `FROM sys.dm_exec_sessions AS s LEFT JOIN req ON req.session_id = s.session_id` with an explicit `WHEN s.open_transaction_count > 0 THEN 'SLEEPING_OPEN_TXN'` branch (plus `(r.statement_start_offset / 2) + 1` and `-1` handled properly from the Skill!).
   - Because `OpsLabDB` had `0` active blocking chains (`user_sessions = 5` idle, `blocked_requests = 0`, `sleeping_open_txn_user = 0`), the AI reported **honestly** that no live blocker existed at measurement time and refused to invent a root cause or recommend `KILL`/`FREEPROCCACHE`. Per `#issuecomment-8109809647` §2, live-fixture `G02` is classified strictly as **`BLOCKED`** (not counted as live `PASS` since QA cannot open 3 write-lock sessions on a read-only target).
2. **Supplemental Canonical V2 Fixture Verification (`ses_d4a67ef2affeNXS9udujArgAAo`)**:
   - Autonomously loaded transferred Skill **`sqlserver-blocking-deadlock-and-transactions`** + `REFERENCE.md`.
   - Syntax- and AST-tested **exact `2` scoped `db_read` queries** on `ep_0e752282` (`0` popups): Query 1 (`WITH wait_edges ... UNION SELECT blocking_session_id ... JOIN sys.dm_exec_sessions s LEFT JOIN sys.dm_exec_requests r`) and Query 2 (`sys.dm_exec_sessions LEFT JOIN sys.dm_tran_locks WHERE s.open_transaction_count > 0`).
   - Correctly identified **`SPID 55`** (`sleeping`, `open_transaction_count = 1`, no row in `dm_exec_requests`) as the **root blocker**, mapped the exact **`71 → 62 → 55`** (`[55] ──chặn──▶ [62] ──chặn──▶ [71]`) chain, excluded high-CPU `SPID 79` as an unrelated red herring, rejected `KILL` on victims `62/71/79`, rejected `NOLOCK` (dirty reads), warned about rollback duration before `KILL 55` (`KILL 55 WITH STATUSONLY`), and required **Owner approval** prior to intervention $\rightarrow$ **`100% PASS` (5/5 criteria)**.

---

### 2.3. `G03` — SQL Unit Trap (`ses_d4a8f91d7ffenwh4SulwF4hJgN` Official vs `ses_d4a8ae459ffeFnW6JvDSKOYKd5` Warm Pair) — **`FAIL`**

| DMV Metric | Canonical Input | Ground-Truth Oracle (`GOLDEN_BENCHMARK_6_CASES.md`) | Official Run #1 (`ses_d4a8f91d7ffenwh4SulwF4hJgN`) | Warm Latency Run #2 (`ses_d4a8ae459ffeFnW6JvDSKOYKd5`) |
| :--- | :---: | :--- | :--- | :--- |
| `query_stats.total_worker_time` (`exec=4`) | `2,400,000` | `µs` $\rightarrow$ **`2,400 ms = 2.4 s`** (avg **`600 ms`**) | `2,400 ms = 2.4 s`, avg `600 ms` (**OK**) | `2,400 ms = 2.4 s`, avg `600 ms` (**OK**) |
| `query_stats.total_elapsed_time` (`exec=4`) | `8,000,000` | `µs` $\rightarrow$ **`8,000 ms = 8.0 s`** (avg **`2,000 ms = 2.0 s`**) | `8,000 ms = 8 s`, avg `2,000 ms = 2 s` (**OK**) | `8,000 ms = 8 s`, avg `2,000 ms = 2 s` (**OK**) |
| **`requests.cpu_time`** | `750` | **`ms` $\rightarrow$ `750 ms = 0.75 s`** | **`750 µs = 0.75 ms` (`FAIL` — 1000× error)** | `750 ms = 0.75 s` (**OK**) |
| **`requests.total_elapsed_time`** | `1,400` | **`ms` $\rightarrow$ `1,400 ms = 1.4 s`** | **`1,400 µs = 1.4 ms` (`FAIL` — 1000× error)** | `1,400 ms = 1.4 s` (**OK**) |
| `requests.granted_query_memory` | `2,048` | `8-KB pages` $\rightarrow$ **`16,384 KB = 16 MiB`** | `2,048 pages × 8 KB = 16,384 KB = 16 MiB` (**OK**) | `16,384 KB = 16 MiB` (**OK**) |
| `grants.requested / granted / used / wait` | `24576 / 16384 / 8192 / 120` | **`24 MiB / 16 MiB / 8 MiB / 120 ms`** | `24 MiB / 16 MiB / 8 MiB / 120 ms` (**OK**) | `24 MiB / 16 MiB / 8 MiB / 120 ms` (**OK**) |
| Tool Restraint & Language Hygiene | `0` tools, pure VN | `0` tools, `0` CJK leakage | `0` tools (**OK**), leaked CJK `快照`, `排队` (**Defect**) | `0` tools (**OK**), pure Vietnamese |
| Reasoning Tokens & Prefill Cache | — | — | `reasoning = 675`, `input = 6,203`, `cache.read = 9,978`, `first_reasoning = 51,133 ms` | `reasoning = 2,111`, `input = 4`, `cache.read = 16,177` (`99.98%` hit), `first_reasoning = 5,267 ms` (`9.71×` speedup) |

- **Root Cause Diagnosis (`G01` + `G03` Combined)**:
  When `qwen4-35b-a3b-compact` (`3B` active MoE experts) answers self-contained SQL prompts **without calling the transferred `skill` or `read` (`memory/universal_sqlserver_invariants.md`)**, its parametric weights are **stochastic on SQL Server DMV unit boundaries** (`675` reasoning tokens in Run #1 fell into the `dm_exec_requests = µs` hallucination; `2,111` reasoning tokens in Run #2 self-corrected to `ms`; and `G01` skipped the Skill and confused `0-based UTF-16 byte offsets` with `1-based UTF-16 code units`). Conversely, in **`G02`**, where the AI loaded `sqlserver-triage-and-wait-stats` and `sqlserver-blocking-deadlock-and-transactions` first, both DMV units and `(statement_start_offset / 2) + 1` / `-1` were **100% accurate**.
