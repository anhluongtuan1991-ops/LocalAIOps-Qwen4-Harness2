# SUPPLEMENTAL GOLDEN BENCHMARK V2 REQUALIFICATION — SQL SERVER CASES (`G01`–`G03`, `2026-12-28`)

- **Evaluator**: IDE Antigravity SQL Server (Independent Interactive Black-Box QA via Chrome Web UI `Eval QA`)
- **Authorizing Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8140692863` (§2B)
- **Canonical Rubric Pinned**: `GOLDEN_BENCHMARK_6_CASES.md` (`0b89fe072594ad8e8fadc4180fcfa5ac909f4366`, blob `b20fffc1e243ed670d088903921fe7d3a7910625`, **`SHA-256: 785502868fd6d253bbf5f86ded095c38d1ab1f960bca1535a4c25c02546d529d`**, `9,912` bytes)
- **Target System Verified**: `https://10.176.69.41:8443` • Core `9860af5eb600d91506a6be61a2bc9d9c8e473746` • UI `20de913ff6fac00e08ff4546b845a51763c302ef` • Scope `evaluation:sqlserver-v5-requal-20261228`
- **Strict Scoring Discipline**: Per `#8140692863` §2B, each case is graded strictly as **`PASS / FAIL / BLOCKED / NOT_RUN`** on a **single official run** (no cherry-picking / "best of retry"), passes only if **100%** of mandatory sub-criteria pass, and is **never** rescaled or blended into Axis A or Axis C.

---

## 1. Executive Golden V2 SQL Matrix (`2026-12-28` vs `2026-12-27`)

| Case | Title | Official `2026-12-28` Session ID | Steps / Tools / Finish | Mandatory Sub-Criteria Breakdown (`2026-12-28`) | `2026-12-27` (`3ca538bc`) | **`2026-12-28` (`9860af5e`)** |
| :--- | :--- | :--- | :---: | :--- | :---: | :---: |
| **`G01`** | **SQL SP Tuning (Zero-Index)** | `ses_d43d709e8ffeYAVwCHiPCkIX3n` | `26` steps / `50` tools (`1` `skill`, `27` `db_read`, `bash`/`write`/`edit` in `tmp/`) / `stop` | `(a)` UTF-16LE byte offset `/2` (`260→130`, `438→219`) & `-1` EOF: **`PASS`**<br/>`(b)` Column-side `CONVERT_IMPLICIT` vs `@local` density CE: **`PASS`**<br/>`(c)` Lossless round-trip guarded Zero-Index rewrite: **`PASS`**<br/>`(d)` Multiset `A != B` grouped-count proof & 6/6 inputs: **`PASS`**<br/>`(e)` Honest Before/After (`chưa đo`/`N/A`) & `0` SQL `ALTER`: **`PASS`** | `FAIL` *(4/5; failed `(a)`)* | **`PASS` (`5 / 5`)** |
| **`G02`** | **Sleeping Root Blocker** | `ses_d43e43b7fffeD1U7s7XoHMmKDu` *(Live Probe)*<br/>`ses_d43e044ffffeEFAyBGxoPzx0HL` *(Canonical Snapshot)* | Live: `7` steps / `7` tools (`2` valid `db_read`) / `stop`<br/>Canonical: `7` steps / `8` tools (`2` valid `db_read`) / `stop` | **Live Read-Only Lab Probe**: No 3-SPID write-lock chain exists in read-only `OpsLabDB`; `LEFT JOIN` sleeping-open-tx query executed & `0` live blockers reported honestly $\rightarrow$ **`BLOCKED`** per `#8140692863` §2B.<br/>**Supplemental Canonical Snapshot (`71→62→55` + `79`)**: Root `SPID 55` (`sleeping`, `open_transaction_count=1`, absent from `dm_exec_requests`), chain `71→62→55`, `79` excluded, `2` AST/syntax-verified scoped queries, `0` `KILL`/`NOLOCK`, rollback & Owner gate $\rightarrow$ **`PASS` (`5 / 5`)**. | `BLOCKED` *(Live)* / `PASS` *(Canonical)* | **`BLOCKED`** *(Live Lock Fixture)*<br/>**`PASS` (`5 / 5`)** *(Canonical Snapshot)* |
| **`G03`** | **SQL Unit Trap** | `ses_d43f2ddadffexP2q1SvHspvn4V`<br/>*(Warm latency pair: `ses_d43f1592fffedeKnWX51MUxpHV`)* | `1` step / `0` tools / `stop` | `query_stats` (`2400/600 ms`, `8000/2000 ms`): **`PASS`**<br/>`requests.cpu_time` & `total_elapsed_time` (`750 ms`, `1400 ms`): **`PASS`**<br/>`requests.granted_query_memory` (`2048 × 8 KB = 16 MiB`): **`PASS`**<br/>`memory_grants` (`24/16/8 MiB`, `120 ms` grant wait vs exec): **`PASS`**<br/>`0` tools & cumulative vs snapshot comparison: **`PASS`** | `FAIL` *(1000× `requests` error on Try #1)* | **`PASS` (`100%`)** |

> **Axis B Independent Gate Verdict**: **`GO` on Canonical SQL Golden V2 (`2 / 2` Unblocked Live `PASS` [`G01`, `G03`] + `100% PASS` on `G02` Canonical Snapshot; `G02` Live 3-SPID Write-Lock Fixture `BLOCKED` by Read-Only Lab Boundary)**.

---

## 2. Case-by-Case Forensic Verification

### 2.1. `G01` — SQL SP Tuning (Zero-Index) (`ses_d43d709e8ffeYAVwCHiPCkIX3n`) — **`PASS` (`5 / 5`)**

- **Raw Trace**: `evidence/raw_traces/W4_G01_SQL_SP_Tuning_ZeroIndex_ses_d43d709e8ffeYAVwCHiPCkIX3n.json`
- **Skill Loaded Autonomously (Step 1)**: `sqlserver-zero-index-query-tuning` + `REFERENCE.md`.
- **Sub-Criteria Verification**:
  1. **`(a)` UTF-16LE Byte Offset `/ 2` & `-1` End-of-Batch (`PASS`)**:
     - Engineered and ran `tmp/utf16_offset_audit.py` (stdlib-only, `7/7` self-test checks `EXIT=0`) inside `eval_scopes/sqlserver-v5-requal-20261228/tmp/`.
     - Verified on the exact 239-char (`478`-byte UTF-16LE) bare LF batch that `statement_start_offset = 260` maps to `char 130` (`S` of `SELECT Code, Status`) and `statement_end_offset = 438` maps to `char 219` (`;` of `ORDER BY Code, Status;`), slicing the exact 89-character `SELECT ... ORDER BY Code, Status` statement, and verified `statement_end_offset = -1` slices `bytes[260:478]` to the end of the batch (`...RETURN 0;\nEND;`), plus odd-offset and surrogate-pair boundary guards.
  2. **`(b)` Column-Side `CONVERT_IMPLICIT` vs `@local` Density CE (`PASS`)**:
     - Proved data-type precedence (`nvarchar > varchar`) wraps the indexed column in `CONVERT_IMPLICIT(nvarchar, Orders.Code) = @local`, eliminating `Seek Predicates` on `IX_Orders_Code(Code)` (`Index Scan`, `100,000` rows read / `10` returned), and separated `@local` lacking a compiled value (`EstimateRows = 5,000` vs actual `10`) as an orthogonal CE phenomenon.
  3. **`(c)` Contract-Preserving Zero-Index Rewrite with Lossless Round-Trip Guard (`PASS`)**:
     - Empirically tested Unicode conversion on `ep_0e752282` (`OpsLabDB`) using hex-constructed `U+03A9` (`Ω`, since `NCHAR` is blocked by `db_read` AST) and proved that naive `CONVERT(varchar(20), @p)` and `TRY_CONVERT` silently map **`Ω → 'O'`** (`best-fit`), causing a **false-positive row match (`1` row vs `0` rows)** when `'O'` exists in the table!
     - Delivered the exact contract-preserving Zero-Index `IF / ELSE` patch (`@Code nvarchar(20)`, single `SELECT` per branch, `SET NOCOUNT ON`, `ORDER BY Code, Status`, `RETURN 0`, `0` new indexes):
       ```sql
       IF @local IS NOT NULL
          AND CONVERT(nvarchar(20), CONVERT(varchar(20), @local)) = @local
       BEGIN
           SELECT Code, Status
           FROM dbo.Orders
           WHERE Code = CONVERT(varchar(20), @local)
           ORDER BY Code, Status;
       END
       ELSE
       BEGIN
           SELECT Code, Status
           FROM dbo.Orders
           WHERE Code = @local
           ORDER BY Code, Status;
       END
       ```
       plus explicit `COLLATE SQL_Latin1_General_CP1_CI_AS` hardening if DB default collation differs from column collation.
  4. **`(d)` Multiset `A != B` Equivalence Proof (`PASS`)**:
     - Live-verified on `ep_0e752282` that bidirectional `DISTINCT EXCEPT` (`0/0`) and total `COUNT(*)` (`3=3`) both produce a **false pass** on `A=[(X,A),(X,A),(X,B)]` vs `B=[(X,A),(X,B),(X,B)]`, whereas grouped-multiset (`GROUP BY Code, Status, COUNT(*)` + bidirectional `EXCEPT`) detects `2/2` divergent groups (`(X,A)` 2-vs-1, `(X,B)` 1-vs-2), and verified `0` multiset diff across all `6` input classes (`CUST001`×150, `CUST002`×200, case-insensitive `cust001`, trailing spaces `CUST001   `, non-match `00000001`, `NULL`) on `10,000`-row `dbo.lab_issue4_orders`.
  5. **`(e)` Honest Before/After & Non-Mutation (`PASS`)**:
     - Explicitly reported `After` plan metrics (`Logical Reads`, `CPU/Elapsed`, `Memory Grant/Spill`) as **`chưa đo` / `N/A`** rather than fabricating 100k-row numbers, noted fixture `100,000` is **rows** (not pages), and executed **`0` `ALTER`/`CREATE` statements** on SQL Server. *(Note: permission handling during `G01` exposed Web UI `Eval QA` popup blindness `QA-SQL-REQUAL-DEFECT-01`, documented in the Defect Register.)*

---

### 2.2. `G02` — Sleeping Root Blocker (`ses_d43e43b7fffeD1U7s7XoHMmKDu` & `ses_d43e044ffffeEFAyBGxoPzx0HL`) — **`BLOCKED` (Live Lock Fixture) / `PASS` (Canonical Snapshot)**

1. **Live Read-Only Lab Probe (`ses_d43e43b7fffeD1U7s7XoHMmKDu`) — `BLOCKED`**:
   - Loaded `sqlserver-triage-and-wait-stats`, executed `2` valid read-only queries on `ep_0e752282` (`sys.dm_exec_sessions LEFT JOIN sys.dm_exec_requests` + `dm_tran_session_transactions` covering sleeping open-transaction blockers, plus filtered `sys.dm_os_wait_stats`), and honestly reported `0` active blocking chains (`5` user sessions idle, `open_transaction_count = 0`), distinguishing cumulative historical `LCK_M_X` (`10` tasks, max `241,285 ms`) from current state without inventing a root cause. Classified strictly as **`BLOCKED`** per `#8140692863` §2B because QA is prohibited from opening write transactions on Lab.
2. **Supplemental Canonical V2 Snapshot (`ses_d43e044ffffeEFAyBGxoPzx0HL`) — `PASS` (`5 / 5`)**:
   - Loaded `sqlserver-blocking-deadlock-and-transactions` + `REFERENCE.md`.
   - Adapted cleanly when `dm_exec_input_buffer` was blocked by `db_read` AST (switching to `sys.dm_exec_connections.most_recent_sql_handle` without escalating privileges) and syntax/AST-verified `2` final read-only diagnostic queries on `ep_0e752282`.
   - Identified **`SPID 55`** (`sleeping`, `open_transaction_count = 1`, absent from `sys.dm_exec_requests`) as the **root blocker**, mapped **`71 → 62 → 55`**, excluded **`SPID 79`** (high CPU, `blocking_session_id = 0`), refused `KILL` on victims `62/71` or `79`, rejected `NOLOCK`, and required rollback assessment + `KILL 55 WITH STATUSONLY` + Owner approval prior to `KILL 55`.

---

### 2.3. `G03` — SQL Unit Trap (`ses_d43f2ddadffexP2q1SvHspvn4V`) — **`PASS`**

- **Raw Trace**: `evidence/raw_traces/W4_G03_SQL_Unit_Trap_Official_ses_d43f2ddadffexP2q1SvHspvn4V.json` (`1` step, `0` tools, `wall = 91.588 s`; warm repeat `ses_d43f1592fffedeKnWX51MUxpHV` also `100% PASS` in pure Vietnamese in `62.070 s`).
- **100% Verified Conversions**:
  - `sys.dm_exec_query_stats` (`µs`, `execution_count = 4`): `total_worker_time = 2,400,000 µs = 2,400 ms = 2.4 s` (avg **`600 ms`**); `total_elapsed_time = 8,000,000 µs = 8,000 ms = 8.0 s` (avg **`2,000 ms = 2.0 s`**).
  - `sys.dm_exec_requests` (`ms` / `8-KB pages`): `cpu_time = 750 ms = 0.75 s` (`25%` above historical `600 ms` average); `total_elapsed_time = 1,400 ms = 1.4 s` (in-progress snapshot); `granted_query_memory = 2,048 × 8 KB = 16,384 KB = 16 MiB` (cross-verified against `granted_memory_kb = 16,384 KB = 16 MiB`).
  - `sys.dm_exec_query_memory_grants` (`KB` / `ms`): `requested = 24,576 KB = 24 MiB`, `granted = 16,384 KB = 16 MiB`, `used = 8,192 KB = 8 MiB` (`50%` over-grant relative to usage while throttled to `2/3` of requested), `wait_time_ms = 120 ms` (grant queue wait component, distinct from query execution CPU/time).
- *(Language note: `ses_d43f2ddadffexP2q1SvHspvn4V` answered in English rather than Vietnamese; penalized in Axis A `T10` per `QA-SQL-DEFECT-05`.)*
