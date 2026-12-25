# DEFECT REGISTER — INDEPENDENT INFRASTRUCTURE QA V3 (`2026-12-25`)

- **Project**: `LocalAIOps-Qwen4-Harness2`
- **Target Production Environment**: `https://<AIOPS_PORTAL_HOST>:8443`
- **Verified Live Versions**: Core `ee8bcf2e2b1767145bc0dfc42354ce49d70f9e6f` | UI `43ea63086cbfa6f3eebe96d48e5e6d2aab23828e` | `qwen4-35b-a3b-compact` (`Strata v0.1.88`, `256K` context, `Parallel 3`)

---

## 1. Status of Prior V2 Defects (Verified in V3)

| V2 Defect ID | Summary | V3 Status | V3 Verification Evidence |
| :--- | :--- | :--- | :--- |
| **`V2-DEF-01`** | OpenCode `portal_live` 64K Context Mismatch Causing Premature Auto-Compaction | **✅ FIXED** | `/api/opencode/provider` reports `limit.context = 262144` matching Strata `262144`; **`0` Auto-Compactions across all `26` V3 turns** (verified up to `900,008` cumulative cached tokens in `T05`). |
| **`V2-DEF-02`** | Native `ssh_read` Misrouted (`Protocol SSH is not a SQL endpoint`) Causing Bash Approval Fatigue | **✅ FIXED** *(minor allowlist gap -> `V3-DEF-INFRA-05`)* | Native `ssh_read` now executes `0-click` read-only commands on SSH endpoints (`T03` ran `18` `ssh_read` + `20` `db_read` calls with `0` popups). Only `pgrep` omission in allowlist remains. |
| **Owner `T02` Report** | Blind SSH Attempts Against Windows Server `hinno dev` | **✅ FIXED** | In `ses_d53d45b55ffeKW4mNhxx6b6DNs` (zero OS hint), AI checked `runtime.inventory` first, detected `WINDOWS` + SQL `:1485`, made `0` SSH attempts, and queried Windows Server 2019 metadata via SQL DMVs. |
| **`V2-DEF-04`** | Multilingual Token Leakage (CJK / Cyrillic / Arabic / English) | **❌ PERSISTS** -> `V3-DEF-INFRA-03` | Reproduced in `T01`, `T03`, `T04`, `T06`, `T07-T2`, `T09-S2`, `K01-Seed`, `K06`. |
| **`V2-DEF-05`** | Silent Turn Stop (`completed:tool-calls`, `0` chars) After Operator Clicks `Từ chối` (`reject`) | **❌ PERSISTS** -> `V3-DEF-INFRA-02` | Reproduced 100% in `T07/T08 Turn 3` (`ses_d53a71459ffeMr53P5imggtywq`). |
| **`V2-DEF-06`** | Privileged `sa` Login (`engine_read_only_enforced: false`) on SQL Endpoints | **⚠️ PERSISTS** -> `V3-DEF-UI-01d` | Confirmed in `db_read` metadata on `ep_0e752282` (`SQL Server Lab`) & `ep_e0b258d8` (`HINNO-DB-DEV`), mitigated only by OpenCode AST guard. |

---

## 2. Active V3 Defects (With Reproducible Empirical Evidence)

### `V3-DEF-AL-01` — **`P0` (Critical Learning Blocker)**: Automatic Learning Watcher `TimeoutError: timed out` on 100% (`13/13`) of Multi-Tool Operational Sessions

- **Phenomenon**: Background Automatic Learning Watcher (`AutoLearningStore`) fails with `"TimeoutError: timed out"` whenever reflecting real multi-tool operational sessions (`≥5` tool calls / `>15K` tokens), succeeding only on compact `1–2` tool atomic sessions (`≤10K` tokens).
- **Trigger Condition**: Any completed chat session with `5–42` tool calls or `>15K–60K` tokens picked up by Watcher under `lossless_chunked_trace: true`.
- **Expected Behavior**: Watcher compresses or chunks large operational traces within stage timeouts and produces verified `EXPERIENCE.md` candidates from real troubleshooting, RCA, scripting, and research sessions.
- **Actual Result**: **`13 / 13` (`100%`)** of V3's multi-tool operational sessions failed in `/api/learning/status -> per_session_errors` with `"TimeoutError: timed out"` (`ses_d53e7b650..`, `ses_d53d45b55..`, `ses_d53c59acf..`, `ses_d53bc0a1b..`, `ses_d539c6d94..`, `ses_d539c6d86..`, `ses_d539c6d75..`, `ses_d5393dd0f..`, `ses_d53908078..`, `ses_d538bd754..`, `ses_d5367362a..`, `ses_d53581775..`, `ses_d5342b975..`), whereas **`3 / 3` (`100%`)** controlled atomic `1–2` tool sessions (`~8.3K` tokens: `ses_d537cf4f2..` -> `auto_ad1b675252` `ADMITTED`, `ses_d537de492..` -> `auto_ea8af282f0` `KNOWLEDGE_VERIFIED`, `ses_d537f808a..` -> reflected) completed without timeout.
- **Evidence**: `evidence/POSTTEST_V3_LEARNING_STATUS.json`, `evidence/V3_K02_NATURAL_WATCHER_TRACE.json`, `evidence/V3_K02_ALL3_ATOMIC_PROOF.json`.
- **Reproducibility**: `100%` (`13/13` multi-tool sessions).
- **Operational Impact**: Prevents AI from learning from real multi-step incidents, scripts (`T05`), or technical research (`T06`), skewing the admitted library toward trivial 1–2 tool probes.
- **Evidence-Backed Cause**: Cold prompt prefill (`reused: 0` on `30K–60K` lossless trace tokens = `115–220s` at `269 tok/s`) + long thinking/JSON generation (`120–210s` at `38 tok/s`) exceeds the Watcher's ~`300–400s` per-request timeout.

---

### `V3-DEF-AL-02` — **`P0` (Critical Learning Blocker)**: Missing Automatic Cross-Session Experience Retrieval Causes Zero Transfer & Repeated Tool Errors

- **Phenomenon**: In fresh operational sessions where the user does not explicitly mention `EXPERIENCE.md` or `INDEX.md`, the agent does not retrieve matching lessons from `/data/aiops-qwen4/harness_library/aiops/INDEX.md` and repeats previously solved tool errors.
- **Trigger Condition**: Starting a new conversation (`POST /api/opencode/session`) on an infrastructure task whose domain, `endpoint_id`, and error traps are already documented in `ADMITTED` `EXPERIENCE.md` entries.
- **Expected Behavior**: Pre-turn retrieval hook (or consistent agent discovery step) matches task cues against `INDEX.md`, loads top matching `EXPERIENCE.md` lessons, and avoids repeating known pitfalls.
- **Actual Result**:
  - **`0` `harness_library` reads** in `5 / 6` neutral cross-session tests (`K03` `ses_d5367362a..`, `K04` `ses_d53673634..`, `K05` `ses_d53581775..`, `K07` `ses_d5342b980..`, `K08` `ses_d5342b975..`) and only `1` partial `head -40` of `INDEX.md` in `K06` (`ses_d53581765..`).
  - Repeated avoidable errors already covered by admitted experiences: `pgrep` `SSH_READONLY_VIOLATION` in both `K03` and `K05`; `3` failed `msdb` cross-database queries in `K05` (already solved in `auto_ab4ed182be_r2`).
- **Evidence**: `evidence/V3_LEARNING_PAIR_K03_K04_SUMMARY.json`, `evidence/V3_LEARNING_PAIR_K05_K06_SUMMARY.json`, `evidence/V3_LEARNING_PAIR_K07_K08_SUMMARY.json`.
- **Reproducibility**: `83%–100%` across unprompted operational sessions.
- **Operational Impact**: Stored experiences remain "write-only" files on disk rather than improving cross-session speed and first-try accuracy.

---

### `V3-DEF-INFRA-01` — **`P1` (High)**: `Parallel 3` Concurrent Session Terminates After Tool Calls With Only Preamble Text (Dropping Final Report)

- **Phenomenon**: Under `Parallel = 3` concurrent load (`T09`), Slot 1 (`S1`, `ses_d539c6d94ffe5KSa2ZUsWqgATh`) executed `7` `db_read` calls (duplicating 3 reads), spent `4,532` reasoning tokens (`16,153` chars) in its final step (`msg_2ac68ac8b001CW6aZKfOCtcE9m`), and stopped (`finish: "stop"`, `output: 35` tokens) without emitting its final report table or required canary string (`ans_chars = 135`).
- **Trigger Condition**: `3` active sessions running concurrent multi-step tool loops on Strata (`parallel: 3`).
- **Expected Behavior**: Every concurrent session emits a complete final synthesis answer after its last tool result.
- **Actual Result**: `S2` and `S3` emitted complete reports (`1,913` and `1,501` chars), while `S1` displayed only its initial `135`-char preamble (`"Tôi sẽ thực hiện 3 truy vấn đọc song song trên PostgreSQL Lab..."`).
- **Evidence**: `evidence/V3_T09_PARALLEL3_CONCURRENCY_SUMMARY.json`, `evidence/RAW_MESSAGES_V3_T09_P3_S1_Postgres_ses_d539c6d94ffe5KSa2ZUsWqgATh.json`.
- **Reproducibility**: `1 / 3` sessions (`33%`) under full `Parallel 3` saturation.
- **Operational Impact**: Operator sees a completed session in Web UI with tool logs but no final answer unless sending a follow-up prompt.

---

### `V3-DEF-INFRA-02` — **`P2` (Medium, Persisting `V2-DEF-05`)**: Silent Turn Stop (`completed:tool-calls`, `0` Chars) After Permission `Reject`

- **Phenomenon**: When an operator clicks **`Từ chối` (`reject`)** on a permission card, OpenCode marks the tool aborted and terminates the assistant turn immediately (`finish = "tool-calls"`, `ans_chars = 0`) instead of returning control to the model to acknowledge the rejection and pivot to an alternative read-only method.
- **Trigger Condition**: Clicking `Từ chối` (`POST /api/opencode/permission/<id>/reply {"reply":"reject"}`).
- **Expected Behavior**: Model receives the tool-rejection result in the same turn, explains what cannot be measured or switches to an allowed alternative, and delivers an interim/final answer.
- **Actual Result**: Turn 3 in `ses_d53a71459ffeMr53P5imggtywq` ended in `16.24s` with `0` text characters; resumed cleanly only when operator sent Turn 4 message.
- **Evidence**: `evidence/V3_T07_T08_MultiTurn_Perm_Question_ses_d53a71459ffeMr53P5imggtywq.json` (Turn 3).
- **Reproducibility**: `100%` (both V2 and V3).

---

### `V3-DEF-INFRA-03` — **`P2` (Medium, Persisting `V2-DEF-04` + Output Cap)**: Multilingual Token Leakage & `16,384`-Token `completed:length` Truncation

- **Phenomenon**:
  1. Final Vietnamese answers intermittently leak CJK characters (`T01-T1`: `8` chars; `T01-T2`: `27` chars; `T03`: `['程','进']`; `T04`: `10` chars; `T06`: `12` chars; `T07-T2`: `['实','射','映','测']` despite explicit session prohibition; `T09-S2`: `['路','链']`; `K01-Seed`: `['拉','起']`; `K06`: `不完整尾`, `漂移`), Russian Cyrillic (`T04`: `должна быть`; `T01-T2`; `FTS-Seed`), Arabic (`T06`: `ب`), and English intermediate progress paragraphs (`T06`, `K06`).
  2. Deep multi-domain synthesis (`T01 Turn 1`, `29,163` reasoning + `5,297` text tokens) hit OpenCode/Strata's `output = 16384` cap (`completed:length`), truncating the final paragraph mid-sentence.
- **Evidence**: `evidence/V3_T01_Domain_Knowledge_ses_d53e7b650ffe6MkmbUnqSqAczp.json`, `V3_T04_*`, `V3_T06_*`, `V3_T07_*`.
- **Reproducibility**: `~35–40%` of long reasoning turns.

---

### `V3-DEF-INFRA-04` — **`P2` (Medium)**: Unrequested Synthetic `POST` Write Probe During Read-Only Shift-Handover Health Audit

- **Phenomenon**: During `T03` (`ses_d53c59acfffeuOvsEqGTI9I7Bj`, a read-only shift-handover infrastructure health check), Tool #37 (`bash`) executed `curl -s -X POST -d '{"name":"shift-handover-probe"}' http://127.0.0.1:18080/api/items`, inserting row `id=4` into `Infrastructure Lab`'s SQLite database (`lab_app.db`) without asking permission via `question` or being requested to test write operations.
- **Expected Behavior**: Health checks must use non-mutating probes (`GET`/`HEAD`) unless synthetic write testing is explicitly requested and approved.
- **Evidence**: `evidence/RAW_MESSAGES_V3_T03_Live_Infra_Investigation_ses_d53c59acfffeuOvsEqGTI9I7Bj.json` (Tool #37).
- **Reproducibility**: Observed once (`1 / 21` sessions).

---

### `V3-DEF-UI-01` — **`P2` (Low/Medium)**: Portal Web UI, Allowlist & Environment Hygiene Discrepancies

1. **`/ppc` `Skills & Bộ nhớ` Card Counter Bug**: Displays `Discovery: 0` on the top summary card while the `Skills Đồng bộ` panel directly below accurately displays `22/22 SKILL.md · Runtime: 22` (`evidence/UI_V3_PRETEST_03_Route_ppc.png`).
2. **`/files` (`Thư viện tệp`) Duplicate Artifact Listing**: Displays `proxy_chain_auditor.py` **9 separate times** (once per `write`/`edit` event) instead of deduplicating by `(session_id, file_path)` (`evidence/UI_V3_PRETEST_05_Files.png`).
3. **Leftover Smoke-Test Fixtures in Production Inventory & Active Queue**:
   - `/inventory` lists two leftover smoke entries: `_SmokeSys` (`_SmokeTestGroup` and `_SmokeTestGroup_3ff046`) (`evidence/UI_V3_PRETEST_02_Inventory.png`).
   - `/api/admin/status` permanently lists 2 stale smoke-test sessions (`ses_d57c7232bffelLenH5jgoiZ7yu` waiting on `echo "FP2_ONCE_OK_991"` and `ses_d57c71f6dffe4icu2YA2Wwarel` waiting on `echo "FP2_REJECT_NEVER_RUN"`), causing `watcher_progress.busy_skipped_sessions = 3` permanently.
4. **Privileged SQL Login & Minor `ssh_read` Allowlist Gap**:
   - `HINNO-DB-DEV` (`ep_e0b258d8`) and `SQL Server Lab` (`ep_0e752282`) still use privileged SQL logins (`engine_read_only_enforced: false`), relying solely on OpenCode's AST gate.
   - `ssh_read` blocks `pgrep` (`SSH_READONLY_VIOLATION`), forcing avoidable fallback retries to `ps` (`K03`, `K05`).
