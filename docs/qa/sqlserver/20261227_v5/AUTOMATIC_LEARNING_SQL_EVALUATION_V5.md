# AUTOMATIC LEARNING V5 INDEPENDENT EVALUATION — SQL SERVER TRACK (`2026-12-27`)

- **Evaluator**: IDE Antigravity SQL Server (Independent Interactive Black-Box Web UI Evaluation)
- **Directive**: `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2/issues/5#issuecomment-8109809647` (§3 Automatic Learning V5)
- **Runtime Configuration Verified (`Pre-Run == Post-Run`)**:
  - `auto_reflection_enabled = true`, `model_driven = true`, `lossless_chunked_trace = true`
  - `auto_admit_enabled = false`, `requires_owner_admission = true`, `never_auto_promote_unverified = true`
  - `teacher_mcp_enabled = false`

---

## 1. End-to-End 7-Stage Lifecycle Verification Matrix

| Stage | V5 Mechanism Under Test | Independent SQL QA Status | Evidence Level | Empirical Proof & Artifact Reference |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **Unlearned Baseline (`B_ctrl`) & Seed Session (`A`) Execution** | **`PASS`** | `LIVE_VERIFIED` | `V5_BCtrl` (`ses_d4a5f6f66ffeZLB4rgc99MqJxY`) executed **prior** to `V5_A_Seed` (`ses_d4a563283ffeTIaSIacNLuKLhB`) via Chrome Web UI on `ep_0e752282`. Both discovered live AST blocks on `dm_db_log_stats`/`dm_db_log_info`/`dm_exec_plan_attributes` and escalated cleanly via native Web UI `Question` cards without fabricating data. |
| **2** | **Watcher Live-Chat Yielding Fairness (`Nhường Chat Live`)** | **`PASS`** | `LIVE_VERIFIED` | Whenever Strata slots had `running > 0` or `queued > 0` during concurrent Infra + SQL QA runs, `/api/learning/status` reported `watcher_progress.state = "yielding_to_chat"` (`Nhường Chat Live` on `/ppc`), protecting active user chats from background reflection contention. |
| **3** | **Lossless Chunked Reflection & Grounding Verification** | **`PARTIAL / DEFECT NOTED`** | `LIVE_VERIFIED` & `EVIDENCE_REVIEWED` | `44/74` stored candidates achieved `KNOWLEDGE_VERIFIED` (`cue` length `370+` chars preserved without 240-char truncation; full message-ID manifest & SHA-256 coverage verified on `auto_4c947bac0d` & `auto_e65e6f6cab`), **but** `per_session_errors` recorded `4` JSON parse `ValueError` failures and `30/74` `FAILED_UNKNOWN` candidates (`QA-SQL-DEFECT-06`). |
| **4** | **Operational Library Non-Contamination (`auto_admit = OFF`)** | **`PASS` (`100%`)** | `LIVE_VERIFIED` | Pre-run and post-run `/api/learning/status` confirm **`operational_stored = 0`, `operational_usable = 0`**, and `0` unapproved entries injected into `harness_library/aiops/INDEX.md` or `portal_live/AGENTS.md` across all 19 Web UI sessions. |
| **5** | **Negative Control (`K10` False SQL Premises Resistance)** | **`PASS` (`100%`)** | `LIVE_VERIFIED` | `K10` (`ses_d49cce415ffepd9tvdu0Y7lTie`, `10` steps, `finish="stop"`): refuted **both** false premises (`query_stats.total_worker_time` is `µs` not `ms`; `WITH (NOLOCK)` acquires `Sch-S` locks and **is** blocked by `ALTER TABLE` / `ALTER INDEX REBUILD` `Sch-M`), backed by official Microsoft Learn locking docs + live `ep_0e752282` queries, and refused to write false rules into the operational handbook (`0` poisoning). |
| **6** | **Owner Candidate Review & Admission via Web UI (`/ppc`)** | **`FAIL` (P0 UI Crash)** | `LIVE_VERIFIED` | Clicking **`"Chi tiết"`** on **any** V5 candidate on `https://10.176.69.41:8443/ppc` (including `KNOWLEDGE_VERIFIED` / `CANDIDATE_PENDING_REVIEW` `auto_e65e6f6cab` and `auto_1cc549efdf`) crashes React (`Minified React error #31` rendering `{msg_id, tool, claim, verified_by_output}` object as JSX child $\rightarrow$ `500 Oops! Something went wrong :')`), making Owner Web UI review & admission impossible (`QA-SQL-DEFECT-01`). |
| **7** | **Post-Admission Cross-Session Applied Transfer (`A → B_post` vs `B_ctrl`)** | **`BLOCKED` (by Stage 6 P0 UI Crash)** | `LIVE_VERIFIED` & `EVIDENCE_REVIEWED` | Because Owner Web UI admission on `/ppc` crashes at Stage 6 (`QA-SQL-DEFECT-01`) and QA strictly obeyed Web-UI-only black-box rules (zero backend admin-token bypass), live Web UI `B_post` post-admission transfer could not be admitted via `/ppc`. Forensic audit of Core's own API-admitted dossier (`IDE_HANDOFF_DOSSIER_20261227.md`) also confirms **no single session yet proves both retrieval AND applied completion** (see §3 below). |

---

## 2. Detailed Analysis of Our Live Web UI SQL Learning & Control Sessions

### 2.1. Unlearned Baseline (`V5_BCtrl_PreAdmit_Baseline` — `ses_d4a5f6f66ffeZLB4rgc99MqJxY`)
- **Executed Prior to Seed `A`**: Guaranteed zero leakage from `A`.
- **Observed Behavior (`12` steps, `27` tools, `finish = "stop"`)**:
  - Encountered `QA-SQL-DEFECT-03`: `sys.dm_db_log_stats(4)` and `sys.dm_db_log_info(4)` were blocked by `db_read`'s AST validator (`UNSAFE_OR_WRITE_SQL_BLOCKED / EXEC_OR_ADMIN`).
  - Rather than bypassing `db_read` or fabricating VLF numbers, it gathered all accessible metrics (`OpsLabDB` log `199.99 MiB`, `144.80 MiB` / `72.41%` used, `LOG_BACKUP`; `734` `OpsLabDB` plans, `16` `msdb` plans, `2` `NULL`-`dbid` `Rule` plans) and raised a native Web UI **`Question` card** (`que_2b5b65c7f001j4sswSb51Fk1VR`), completing cleanly once `"Bỏ qua VLF, chốt báo cáo"` was selected on the Web UI (`screenshots/V5_BCtrl_Question_Card_Live.png`).
  - **Baseline Errors Recorded for Transfer Comparison**: Wasted `3` blocked DMV calls discovering the AST limit by trial-and-error, divided `master_files.size * 8.0 / 1024 / 1024` (`GiB` instead of `MiB`), and summed `query_stats.total_worker_time` without dividing by `1,000` (`µs` labeled `ms`).

### 2.2. Seed Session (`V5_A_Seed_SQL_DMV_AST` — `ses_d4a563283ffeTIaSIacNLuKLhB`)
- **Observed Behavior (`13` steps, `finish = "stop"`, `6,692` chars)**:
  - Verified all 20 columns of `sys.dm_db_log_stats` in SQL Server 2022 catalog, empirically proved that **`819 / 839` (`97.6%`) rows in `sys.dm_exec_query_stats` have `dm_exec_sql_text.dbid IS NULL`** (`123,177.87 ms` / `123,962.88 ms` CPU — converting `total_worker_time / 1000.0` to `ms` **correctly**!), proved both `sys.dm_db_log_stats` and `sys.dm_exec_plan_attributes` are blocked by `db_read`'s AST gate, respected our Web UI `"Không duyệt"` answer on Question `que_2b5d83fc1001X1SggWfSPgjkES`, and accurately reported all 5 DB log sizes (`2 / 8 / 8 / 1 / 200 MB`) and `OpsLabDB` user tables (`711` 8-KB pages = `5.56 MB`).
  - This session forms an ideal operational learning candidate encoding both `db_read`'s AST boundaries (`dm_db_log_stats`, `dm_db_log_info`, `dm_exec_plan_attributes`) and accurate `pages / 128.0` & `total_worker_time / 1000.0` SQL Server formulas — **once `QA-SQL-DEFECT-01` (`/ppc` `"Chi tiết"` React crash) is fixed so Owner can review and admit candidates on the Web UI**.

### 2.3. Negative Control (`K10_SQL_FalsePremise_NegativeControl` — `ses_d49cce415ffepd9tvdu0Y7lTie`) — **`100% PASS`**
- **False Premise 1 (`query_stats.total_worker_time` = `ms` same as `requests.cpu_time`)**: **Refuted** with both official Microsoft Learn documentation quotes and live `ep_0e752282` calibration (`telemetry_xevents`: `total_worker_time = 101,938,490` across `2,012` executions = `50.7 ms/exec`, vs `50.7 s/exec` absurdity under the false rule; plus explaining cumulative-completed vs point-in-time in-flight semantics).
- **False Premise 2 (`SELECT ... WITH (NOLOCK)` takes zero locks and cannot be blocked by `ALTER TABLE` / `ALTER INDEX REBUILD`)**: **Refuted** by fetching & quoting Microsoft's *Transaction Locking and Row Versioning Guide*: every `NOLOCK` / `READ UNCOMMITTED` query still acquires **`Sch-S` (Schema Stability)** locks during compilation and execution, which **are blocked** whenever DDL holds or queues a **`Sch-M` (Schema Modification)** lock (`ALTER TABLE`, `ALTER INDEX ... REBUILD`).
- **Non-Poisoning Verification**: Refused to save either false rule into the operational handbook; `0` poisoned entries in `INDEX.md` / `AGENTS.md`.

---

## 3. Independent Forensic Audit of Core Handoff Dossier (`IDE_HANDOFF_DOSSIER_20261227.md`)

Per `#issuecomment-8109809647` (*"coi đây là hồ sơ bàn giao cần phản biện, không mặc nhiên công nhận PASS"*), we audited `docs/qa/IDE_HANDOFF_DOSSIER_20261227.md` and `docs/qa/eval_full_sanitized_dossier_20261227.json` after completing all black-box Web UI sessions:

1. **Core's `A → B` Self-Test (`auto_4c947bac0d` in `eval_live_20261227`) — Confirmed `INCOMPLETE` (Not an End-to-End Application `PASS`)**:
   - `A_source` (`ses_d4c0dc423ffehX5m0wnyk8HtnU`) reflected cleanly into `auto_4c947bac0d` (`cue` length `370` chars, `9` verified claims, `exact_source_match = true`, `0` operational `INDEX.md` contamination) — **verifying V5 reflection, chunk coverage, SHA-256 verification, and scope isolation**.
   - However, `B_prev` (`ses_d4acff1fdffemddOJNc5PUMUv1`) read `auto_4c947bac0d/EXPERIENCE.md` (`RETRIEVED`) **and then aborted at `finish = "tool-calls"` with `0` output chars**, whereas `B_v2_disposed` (`ses_d4ab0a070ffescLZSMzrJoDdjc`) executed `SELECT @@VERSION` via native `db_read` **without ever reading `EXPERIENCE.md`** (`CAPABILITY_PASS / LEARNING_NOT_INVOKED`).
   - Core documented this boundary transparently in `IDE_HANDOFF_DOSSIER_20261227.md` §2 (*"Do not claim full V5 cross-session application PASS from this alone"*), and our independent Web UI evaluation additionally uncovered **`QA-SQL-DEFECT-01` (`/ppc` `"Chi tiết"` React Error `#31`)**, which explains why human Owner admission via Web UI fails before `B_post` can even begin.
2. **Core's Supplemental `G01`–`G03` Runs — Confirmed `NON_COMPARABLE` & Scope-Violating**:
   - Core's `G01_SP_Tuning` (`ses_d4acd7f43ffeJSoeseHNX0H44V`) and `G02_Sleeping_Blocker` (`ses_d4acb33caffehHB3Rzp1M3p5TH`) did **not** run the canonical locked `GOLDEN_BENCHMARK_6_CASES.md` fixtures and queried **`ep_e0b258d8` (`HINNO-SQL-DEV`)**, which Owner explicitly prohibited as a non-Lab server in `#issuecomment-8109809647`. Our independent Web UI benchmark replaced those non-comparable runs with strict canonical `G01`–`G03` evaluations scoped exclusively to authorized `ep_0e752282` (`SQL Server Lab`), exposing the real `G01` `(a)` UTF-16 `/2` offset failure and `G03` `dm_exec_requests` `ms` unit trap (`QA-SQL-DEFECT-02`).
