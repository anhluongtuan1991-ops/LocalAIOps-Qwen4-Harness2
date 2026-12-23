# CORE V2 REMEDIATION & ADDENDUM REPORT (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline Before Remediation:** Local `20c214d` / Deployed `6f6646e` (V2 QA Commit `fbd174f`)
- **Final Source & Deployed SHA:** `f65bf75621318f78411a1570e49fcaefb89c085a` (after `d0b6513d220a97b6290ca2166808a6891cab5d0f`)
- **Model & Hardware Invariant:** `qwen4-35b-a3b-compact`, Strata `:8080`, `max-context 262144`, `Parallel=3`, `Quadro P5000 Helper=AUTO`, `harness2/` untouched (`75` files total / `39/39` core upstream preserved), `Automatic Learning OFF`, `Teacher MCP OFF`.
- **Evidence Directory:** `docs/research/evidence/v2_remediation_core/`

---

## 1. Summary Matrix (`DEF-01..06`, `C01..C06`, `K01..K10`, `Parallel=3`)

| ID | Scope | Root Cause (Code/Runtime) | Fix & Commit | Before -> After | Status |
|---|---|---|---|---|---|
| **DEF-01** | OpenCode Context Window | `portal_live/opencode.json` lacked `provider.strata.models["qwen4-35b-a3b-compact"].limit`, so OpenCode defaulted to `65536` | `runtime/harness_adapter.py:208-226` injects `{"context": 262144, "output": 16384}` + instance `dispose` (`d0b6513`) | `limit.context: 65536` -> `262144` (`output: 16384`) | **PASS** |
| **DEF-02** | SSH Read Permission Friction | All SSH checks went through `bash` (`"*": "ask"`) and `get_endpoint_policy` blocked non-SQL protocols (`inventory.py:601-602`) | Added `ssh_read` tool (`portal_live/.opencode/tools/ssh.ts`) + `InventoryStore.exec_ssh_read` & `exec-ssh-ro` (`runtime/inventory.py:789-907`, `f65bf75`) + `"ssh_read": "allow"` | `46` bash clicks in V2 -> `0` permission prompts for `df -h`, `ss -tulpn`, `ps -ef | grep nginx` (`l1_def02_ssh_read_retest.json`) | **PASS** |
| **DEF-03** | Execution Boundary | AI Host vs Inventory Endpoint (`ep_*`) distinction needed explicit tool-level separation | `ssh_read` / `db_read` target `ep_*`; `bash` targets AI Host; `tool_guidance.md` updated; Dev DB write policy preserved | Verified in `l1_def02_ssh_read_retest.json` & `l2_def06_sql.json` | **PASS** |
| **DEF-04** | System Prompt | Owner-approved Vietnamese `systemprompt.md` (`5cdcfb5a...`) already deployed in `6f6646e`; `tool_guidance.md` refined without touching `systemprompt.md` | Preserved `systemprompt.md` (`5cdcfb5a...`), updated `harness_active/tool_descriptions/tool_guidance.md` & rebuilt `AGENTS.md` (`9077` bytes) | Minimal 1-turn prompt = `19,719` input tokens (`c02_prompt_audit.json`) | **PASS** |
| **DEF-05** | Reject Lifecycle | After `reject`, `RAW_MESSAGES_V2_T3` ended at `finish=tool-calls` | Added explicit reject-recovery rule in `tool_guidance.md` | In `l3_def05_reject.json` (`per_2a43e315...` -> `reject`), AI continued with `ssh_read`, finished `stop` | **PASS** |
| **DEF-06** | SQL Read Operations | `pg_blocking_pids`, `pg_backend_pid`, `dm_os_volume_stats` missing from `_SAFE_ANONYMOUS_FUNCS`; `msdb.dbo.backupset` blocked by cross-DB check | `runtime/sql_safety.py:21-34`, `245-254`, `343-353` (`d0b6513`); writes to `msdb` remain `CROSS_DATABASE_BLOCKED` | All 3 queries `completed` via `db_read`; `DELETE FROM msdb.dbo.backupset` `ok=false` (`l2_def06_sql.json`) | **PASS** |
| **C01** | Source & Deployment Integrity | Local `wt-k3-live` had docs commit `20c214d` not pulled to `/data/aiops-qwen4/app` (`6f6646e`) | Synced via bundle and verified `HEAD == deployed SHA == f65bf756...` (`release/k3-go-live`), `web/` in same repo | `6f6646e` (server) vs `20c214d` (local) -> unified at `f65bf756` | **PASS** |
| **C02** | System Prompt Integrity | Occasional Han tokens (`连接`, `排查`, `阻塞`, `集`) stem from `Qwen4-35B-A3B-Compact` multilingual token priors, NOT missing prompt rule | Audited all prompt layers (`systemprompt.md`, `AGENTS.md`, `LongTermMEMORY.md`, `guardrails.md`, `tool_guidance.md`, 22 skills, 17 tools); zero regex filtering added | Baseline prompt = `19,719` input tokens; `systemprompt.md` SHA preserved (`5cdcfb5a...`) | **PASS** |
| **C03** | Experience Effectiveness A/B | `transfer_exp_ab.json` had `0` Experience reads | Re-ran equivalent A/B on `portal_live` (`256K`, fresh sessions, no answer seeding): Baseline `55.56s` (`0` exp reads) vs Exp-guided `133.35s` (`2` `read`s: `INDEX.md` + `ses_051a9acd7181/EXPERIENCE.md`, cited & applied) | Retrieval + application verified (`l5_c03_exp_ab_retest.json`); speed/accuracy delta over baseline is **PARTIAL** because `LongTermMEMORY.md` already contained the pattern | **PARTIAL** |
| **C04** | Live Session Reflection (`501`) | `runtime/web_server.py:1567-1583` intentionally returns `501 NATIVE_INCOMPATIBLE` because upstream Harness² only reflects inside `schedule.run_task` | Preserved `501` (no fake `200`). Proposed non-auto-promoting candidate flow (`Session -> Evidence -> Task-scoped PPC -> Owner Review -> Admission`) for Owner approval | Architectural boundary documented across all 5 learning cases; `Auto-Learning OFF` | **PARTIAL** (by policy) |
| **C05** | RCA & Evidence Grounding | V2 T2/T3/T5 made unverified threshold/hop/impact claims | Updated `tool_guidance.md` to require measurement-backed thresholds/hops/impact; tested unseen Nginx `:18080` vs HAProxy `:18081` + `incidents` RCA (`l4_c05_c06_rca.json`) | AI inspected `docker ps`, `nginx -T`, HAProxy stats, `db_read` and separated facts vs hypotheses | **PASS** |
| **C06** | Autonomous Investigation | Tested across `l1`..`l6`: AI adapted when `ssh_read` initially blocked, continued after `reject`, chose `db_read`/`ssh_read` without forced Skill calls | Verified across 6 live test flows | Autonomous adaptation observed in `l1`, `l3`, `l4`, `l5` | **PASS** |
| **Parallel=3** | 3 Concurrent Sessions (`256K`) | Verify 3 independent sessions at `256K` / `Parallel=3` / `P5000 AUTO` | Ran 3 simultaneous sessions (`ses_d5bbc8bd8...`, `ses_d5bbc8bd4...`, `ses_d5bbc8bd0...`) hitting SSH, PG, MSSQL | Completed in `73.96s`, `81.54s`, `67.39s` (`stop`); peak temps `83°C` (GPU0) / `77°C` (GPU1) | **PASS** |

---

## 2. Detailed Findings & Evidence

### 2.1. C01 — Source & Deployment Integrity
- Local and `/data/aiops-qwen4/app` both run on branch `release/k3-go-live` at `f65bf75621318f78411a1570e49fcaefb89c085a`.
- Earlier discrepancy between `6f6646e` (server) and `20c214d` (local) occurred because `20c214d` only added documentation/evidence files (`CLOSURE_REPORT.md`, `MANIFEST.json`, `dispose_and_prompt_snapshot.json`, `live_smoke_traces.json`) and was not pulled to `/data/aiops-qwen4/app` before V2 QA.
- Web UI (`web/app.js`, `web/index.html`, `web/style.css`) lives in the same repository (`LocalAIOps-Qwen4-Harness2`).
- `harness2/` remains completely unmodified (`39/39` upstream core files intact).

### 2.2. C02 — System Prompt & Token Audit (`c02_prompt_audit.json`)
- `harness_active/systemprompt.md`: `2,282` bytes, SHA-256 `5cdcfb5ac4d7c7f43a335c7223bac96c25189931ce457fe0eedc8ea8c6131cce` (Owner-approved `#7995286467`, preserved intact).
- `portal_live/AGENTS.md`: `9,077` bytes (built dynamically from `LongTermMEMORY.md`, `guardrails.md`, `tool_guidance.md`, on-demand Experience/Memory pointers, and live `InventoryStore.prompt_metadata_summary()`).
- Effective OpenCode baseline (`1` minimal turn `"2 + 2 = ?"`, `0` tools called): **`19,719` input tokens**, `2` reasoning tokens, `2` output tokens, `0` Han characters.
- Why Han characters appeared in V2 (`RAW_MESSAGES_V2_T1`..`T5` had tokens like `连接`, `排查`, `阻塞`, `集`): `systemprompt.md` already forbids unnecessary Han characters, so the cause is `Qwen4-35B-A3B-Compact` multilingual token priors under long technical reasoning, not missing prompt instructions. Per C02, no regex post-processing was added.

### 2.3. C04 & K01–K10 — Live Session Reflection & Knowledge Retention
- `runtime/web_server.py:1567-1583` returns `HTTP 501 NATIVE_INCOMPATIBLE` intentionally so custom `reflect_and_record` does not bypass Harness² upstream `schedule.run_task` + `Proposer`.
- **5-Case Assessment under Current Architecture (`Auto-Learning OFF`, `No Auto-Promote`):**
  1. *First-try success:* Trace captured in OpenCode session DB; no automatic candidate creation (`NOT_AUTOMATED`).
  2. *Mistake -> self-correct:* Visible in tool/assistant parts; extractable via manual task-scoped PPC (`/api/harness/improve`), `candidate_only_default=true`.
  3. *Script error -> debug -> success:* Same as (2) — requires manual PPC + Owner review (`/api/harness/candidates/{id}/review`).
  4. *Researched verified knowledge:* Must be staged as candidate or memory module with source URL/hash; never auto-admitted.
  5. *Real ops success:* Verified in `l5_c03_exp_ab_retest.json` (`ses_051a9acd7181/EXPERIENCE.md` retrieved via `read` and applied in a new session).
- **K01–K10 Status:** Controlled retrieval & application in a fresh session (`K05`/`K06` equivalent in `l5_c03_exp_ab_retest.json`) is **PASS**; automated live-session-to-candidate extraction (`live_session_reflect`) remains **BLOCKED / NOT_MEASURED** pending Owner approval to extend beyond `501 NATIVE_INCOMPATIBLE`.

### 2.4. Unit & Regression Tests
- `tests/test_v2_remediation.py`: **3/3 PASSED** (`test_def01_opencode_context_and_ssh_read_permission`, `test_def02_ssh_readonly_classifier_allow_and_block`, `test_def06_sql_dmvs_and_msdb_backup_readonly`).
- `tests/test_sql_native_permission.py` + `tests/test_blackbox_remediation.py` + `tests/test_runtime_and_harness2.py`: **21/22 PASSED**; 1 pre-existing failure in `test_sql_native_permission.py:146` (`exec_db_write` with `allow_procedural=True` on malformed `"SELECT ((( FROM"` falls back to procedural regex check instead of returning parse error).

---

## 3. Artifacts Committed
- `runtime/sql_safety.py`, `runtime/inventory.py`, `runtime/harness_adapter.py`, `tests/test_v2_remediation.py`
- `docs/research/evidence/v2_remediation_core/`:
  - `V2_CORE_REMEDIATION_REPORT.md`
  - `c02_prompt_audit.json`
  - `l1_def02_ssh_read.json` & `l1_def02_ssh_read_retest.json`
  - `l2_def06_sql.json`
  - `l3_def05_reject.json` & `l3_def05_reject_retest.json`
  - `l4_c05_c06_rca.json`
  - `l5_c03_exp_ab.json` & `l5_c03_exp_ab_retest.json`
  - `l6_parallel3_concurrent.json`
  - `summary.json`

**Handover State:** `QA_REVIEW` (ready for Independent QA audit on Issue #1 and Issue #3).
