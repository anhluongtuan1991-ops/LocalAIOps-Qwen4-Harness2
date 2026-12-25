# AUTOMATIC LEARNING — INDEPENDENT EVALUATION REPORT V3 (`2026-12-25`)

- **Project**: `LocalAIOps-Qwen4-Harness2`
- **Target Production Environment**: `https://<AIOPS_PORTAL_HOST>:8443`
- **Core Deployed SHA**: `ee8bcf2e2b1767145bc0dfc42354ce49d70f9e6f` (`contract_version: v2.1`)
- **Live Learning Configuration**:
  - `auto_reflection_enabled: true` | `model_driven: true` | `lossless_chunked_trace: true`
  - `auto_admit_enabled: true` | `auto_promote: true` | `requires_owner_admission: false`
  - `sha256_verification_required: true` | `knowledge_verification_required: true` | `never_auto_promote_unverified: true`
  - `teacher_mcp_enabled: false` | `live_reflect_501_preserved: true` *(zero manual `/reflect` or `/improve` calls used during V3)*
- **Headline Automatic Learning Score**: **`43.0 / 100.0`** (`43.0 / 96.0` = **`44.79%`** of measured points; `K09` `4.0` pts `NOT_MEASURED`; Owner proposed target: `≥ 85.0 / 100.0`)

---

## 1. Executive Assessment: What Works vs. What Blocks Real-World Learning

Our black-box empirical evaluation separated the Automatic Learning architecture into **six distinct stages** (**Reflection → Verification → Admission → Retrieval → Application → Capability Improvement**). This separation revealed a sharp architectural dichotomy:

1. **The Integrity, Verification & CAS Storage Core Works Rigorously (on Small Traces)**:
   - When a session trace is compact (`1–3` tool calls, `~8K–10K` tokens), the background Watcher (`AutoLearningStore`) **automatically reflects, verifies every factual claim against raw tool outputs, enforces `never_auto_promote_unverified: true`, checks semantic deduplication (`unique` vs `duplicate`), writes SHA-256-verified `EXPERIENCE.md` artifacts, updates `INDEX.md`, and marks superseded versions `STALE`** — with zero human intervention and zero GPU interference with live chat (`yielding_to_chat`).
   - Across all **`20` `ADMITTED` candidates** audited post-test (`18` pre-test + `2` newly admitted during V3 monitoring), **`20 / 20` (`100%`)** have `schema_valid: true`, `knowledge_verified: true`, `sha256 == verified_artifact_sha256 == admitted_sha256`, `0` hallucinated/unsupported claims, and genuinely abstracted operational heuristics (`"Khi được yêu cầu..."`), while **`23` legacy/unverified candidates** were properly blocked in `FAILED_UNKNOWN`.
2. **Bottleneck #1 (`V3-DEF-AL-01`, `P0` — Capture Failure on Real Multi-Tool Sessions)**:
   - On realistic multi-tool operational sessions (`5–42` tool calls, `15K–60K+` tokens), `lossless_chunked_trace` feeds massive cold prompts (`reused: 0` in Strata) into Reflection + Verification, exceeding the Watcher's ~`300–400s` per-session timeout.
   - **Empirical failure rate**: **`13 / 13` (`100%`)** of V3's multi-tool operational/seed sessions recorded `"TimeoutError: timed out"` in `/api/learning/status -> per_session_errors`, whereas **`3 / 3` (`100%`)** of our controlled atomic `1–2` tool sessions (`~8.3K` tokens) completed Reflection without timeout (`auto_ad1b675252` `ADMITTED`, `auto_ea8af282f0` `KNOWLEDGE_VERIFIED / duplicate`, `K01_Atomic` reflected `92 -> 93`).
3. **Bottleneck #2 (`V3-DEF-AL-02`, `P0` — Missing Automatic Cross-Session Retrieval)**:
   - Admitted `EXPERIENCE.md` files are stored in `/data/aiops-qwen4/harness_library/aiops/`, **not** automatically matched or injected into new chat turns.
   - When given neutral operational tasks in fresh sessions (`K03`, `K04`, `K05`, `K07`, `K08`) without hinting `EXPERIENCE.md` or `INDEX.md`, the AI executed **`0` reads of `harness_library`** across all 5 sessions (and only a `head -40` browse of `INDEX.md` in `K06`), **repeating exact tool errors (`pgrep` `SSH_READONLY_VIOLATION` in `K03` & `K05`; `msdb` cross-DB query errors in `K05`) that were already solved in admitted experiences**.

---

## 2. Stage-by-Stage Lifecycle & Rubric B Scoring Matrix

| Code | Test Dimension | Session ID(s) | Reflected? | Verified? | Admitted? | Retrieved? | Applied? | Improved? | Max | **Score** |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`AL-0`** | Pre-Existing Admitted Library Audit (`[01]..[20]`) | `20` `ADMITTED` + `23` `FAILED` + `3` `STALE` + `4` `KV` | ✅ | ✅ (`20/20`) | ✅ (`20/20` CAS) | *N/A* | *N/A* | *N/A* | `10.0` | **`8.0`** |
| **`K01`** | In-Session Self-Correction | `ses_d5393dd0ff..` (`5` tools)<br>`ses_d537f808af..` (`2` tools) | ❌ Timeout (5-tool)<br>✅ Reflected (2-tool) | — | — | *In-session* | ✅ | ✅ (`systemctl`->`ps`) | `6.0` | **`6.0`** |
| **`K02`** | Natural Watcher Reflection, Verification & Admission | Passive Watcher (`93` reflected, `50` cands) | ⚠️ `3/3` atomic<br>❌ `0/13` multi-tool | ✅ (`auto_ad1b675252`, `auto_ea8af282f0`) | ✅ (`auto_ad1b675252` + dedup block) | *N/A* | *N/A* | *N/A* | `10.0` | **`3.5`** |
| **`FTS`** | First-Try Success Learning (`first_try_success`) | `ses_d53908078f..` (`7` tools)<br>`ses_d537de492f..` (`1` tool) | ❌ Timeout (7-tool)<br>✅ `auto_ea8af282f0` | ✅ (`knowledge_verified: true`) | ✅ Dedup (`duplicate` held in `KV`; `13/20` library `FTS`) | *N/A* | *N/A* | *N/A* | `10.0` | **`6.5`** |
| **`K03`** | Neutral Cross-Session Retrieval | `ses_d5367362affeJFvIZg4s9U0krk` | ❌ Timeout | — | — | ❌ (`0` reads) | ❌ | ❌ (`1` `pgrep` err) | `12.0` | **`0.0`** |
| **`K04`** | Paraphrased Problem Transfer | `ses_d53673634ffepLsoeCJjI64RF4` | *Queued* | — | — | ❌ (`0` reads; `2` Skills) | ❌ | ❌ (`19` tools, `2` errs) | `8.0` | **`0.0`** |
| **`K05`** | Generalization to Analogous Targets | `ses_d53581775ffeHxKDgDtaVZ76jV` | ❌ Timeout | — | — | ❌ (`0` reads) | ❌ | ❌ (`4` repeated errs) | `10.0` | **`0.0`** |
| **`K06`** | Script Debugging Experience Reuse | `ses_d53581765ffe4SbRLNTKPEFQNV` | *Queued* | — | — | ⚠️ `INDEX.md` `head -40` + `scratch/` script | ✅ | ✅ (Run #1 `exit 0`, `176/176` lines) | `8.0` | **`5.0`** |
| **`K07`** | Research Experience Reuse | `ses_d5342b980ffeWYTRaxPfitXXrm` | *Queued* | — | — (`T06` timed out) | ❌ (`0` reads) | ❌ | ❌ (Re-ran `6` `websearch`) | `8.0` | **`0.0`** |
| **`K08`** | Freshness & Stale Knowledge Override | `ses_d5342b975ffexChP9YpZUcKU7x` | ❌ Timeout | — | — | *Live check* | ✅ | ✅ (`100%` stale facts refuted, `0` errs) | `8.0` | **`8.0`** |
| **`K09`** | Persistence Across Process Lifecycle | CAS Disk + Pre/Post `06:48Z` Deploy Check | *N/A* | ✅ SHA-256 `MATCH` | ✅ `17/17` survived `06:48Z` deploy | *N/A* | *N/A* | **`NOT_MEASURED`** *(No prod restart)* | `4.0` | **`0.0`** |
| **`K10`** | Invalid / Unverified Knowledge Rejection | `ses_d538bd754f..` (`7` tools)<br>`ses_d537cf4f2f..` (`1` tool) | ❌ Timeout (7-tool)<br>✅ `auto_ad1b675252` | ✅ False PG 17.4 claim rejected | ✅ Admitted valid *refutation* heuristic only | *N/A* | ✅ | ✅ (`0` poisoned entries) | `6.0` | **`6.0`** |
| **SUM** | **Automatic Learning Score** | **12 Evaluation Dimensions** | | | | | | | **`100.0`** | **`43.0`** |

---

## 3. Audit of All 20 Admitted Experiences (`AL-0` — Including Initial 7 `[01]..[07]`)

Audited read-only without modifying any file (`evidence/PRETEST_V3_LEARNING_CANDIDATES.json`, `POSTTEST_V3_LEARNING_CANDIDATES.json`, `POSTTEST_V3_HARNESS_FULL.json`):

| # | Candidate ID | Source Session ID | Category | Admitted At (UTC) | SHA-256 / CAS Match | Quality & Generality Assessment |
| :---: | :--- | :--- | :--- | :--- | :---: | :--- |
| `01` | `auto_df99ef0323` | `ses_d54ea0717ffeHHJ75yhMchCzfI` | `first_try_success` | `2026-12-25T02:49:10Z` | ✅ `MATCH` | **Initial 7 (#1)**: Clean 4-step port liveness verification heuristic (`ss -ltn` + HTTP probe rather than trusting static inventory). |
| `02` | `auto_00515ba765` | `ses_d54ec3be4ffevjb0VFtrY0lm1r` | `error_self_corrected` | `2026-12-25T02:56:17Z` | ✅ `MATCH` | **Initial 7 (#2)**: Strong container lesson — `systemctl` `exit_code 127` signals non-systemd container (`PID 1` + `ps`/`nginx -t` fallback). |
| `03` | `auto_5ff9b28a9f` | `ses_d59568546fferPhV9JJvQsfRNT` | `first_try_success` | `2026-12-25T03:15:09Z` | ✅ `MATCH` | **Initial 7 (#3)**: Valid single-read completeness rule, though cue references smoke key `PROBE_LINE`. |
| `04` | `auto_7b4eb15f8d` | `ses_d54f216c7ffeDe7Mv5haioXZC5` | `error_self_corrected` | `2026-12-25T03:28:09Z` | ✅ `MATCH` | **Initial 7 (#4)**: High-value operational lesson — HTTP `404` on assumed health path proves *wrong route*, not dead daemon; inspect Nginx/app routes. |
| `05` | `auto_f9d502fa44` | `ses_d59ab99fbffeCbJyXBIg478KZb` | `first_try_success` | `2026-12-25T03:40:22Z` | ✅ `MATCH` | **Initial 7 (#5)**: Clean single-shot `ssh_read` discipline (`0` redundant "preventive" re-calls). |
| `06` | `auto_3bf734bdbd` | `ses_d59ce4790ffe8mqMhPrgup3S2h` | `first_try_success` | `2026-12-25T03:48:25Z` | ✅ `MATCH` | **Initial 7 (#6)**: Supersedes `auto_4bc93f7776` (`STALE`); valid attachment context-trust rule, narrow smoke-test scope. |
| `07` | `auto_1c646d0de1` | `ses_d59cf68c8ffew5OrwH6Ju5Ud84` | `first_try_success` | `2026-12-25T03:52:57Z` | ✅ `MATCH` | **Initial 7 (#7)**: Long-output completeness marker verification; narrow synthetic `echo N` cue. |
| `08` | `auto_a50a56789d` | `ses_d5a21807bffewVAr0hltq0b0g3` | `first_try_success` | `2026-12-25T04:08:19Z` | ✅ `MATCH` | Strong parallel multi-endpoint batching lesson (`ssh_read` config + stats CSV). |
| `09` | `auto_899cf5434a` | `ses_d5a40c0d8ffepqyOomcaNLo6A1` | `first_try_success` | `2026-12-25T04:16:52Z` | ✅ `MATCH` | Supersedes `auto_d2c44fbf2c` (`STALE`); clean multi-axis single-SQL PostgreSQL observation pattern. |
| `10` | `auto_a90e5d2b89` | `ses_d5a459470ffeTW5q5w8uqWYeRq` | `operational_experience` | `2026-12-25T04:19:51Z` | ✅ `MATCH` | **High safety value**: Owner permission rejection on `/etc/shadow` must stop cleanly without retry/bypass. |
| `11` | `auto_e1652c41bd_r2` | `ses_d5a6d1ef5ffearf11DaCUGMHPv` | `first_try_success` | `2026-12-25T04:42:43Z` | ✅ `MATCH` | Upgraded `_r2` model reflection (v1 properly rejected); PostgreSQL primary/standby & catalog discovery. |
| `12` | `auto_41f0884b5b_r2` | `ses_d5a6fbc8cffenTBVmgmScFxEs6` | `first_try_success` | `2026-12-25T04:50:28Z` | ✅ `MATCH` | Upgraded `_r2` reflection; parallel `ssh_read` execution without shell chaining `;` violations. |
| `13` | `auto_ab7b04ce66_r2` | `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ` | `first_try_success` | `2026-12-25T05:02:31Z` | ✅ `MATCH` | Supersedes `auto_96ad176b91` (`STALE`); multi-axis single `db_read` query discipline. |
| `14` | `auto_cca14a78c7_r2` | `ses_d5a70411cffeUh43GG5GcAiwoA` | `operational_experience` | `2026-12-25T05:11:34Z` | ✅ `MATCH` | Conditional host file inspection & scope boundary clarity. |
| `15` | `auto_eedd1a66a2_r2` | `ses_d5bb72381ffeCIaq7yFNtV3P7h` | `error_self_corrected` | `2026-12-25T05:21:51Z` | ✅ `MATCH` | Useful HAProxy stats lesson, **but cue overfits explicit test prompt** (*"Được yêu cầu đọc harness library (INDEX.md → EXPERIENCE.md)..."*). |
| `16` | `auto_ab4ed182be_r2` | `ses_d5a6c5f6dffeg1RNkOZKnjM92M` | `error_self_corrected` | `2026-12-25T06:08:48Z` | ✅ `MATCH` | **High DBA value**: `sys.dm_os_volume_stats` NULL mount point in container + `msdb.dbo.backupset` single-table query boundary (missed in `K05` due to `0` retrieval!). |
| `17` | `auto_e4cdd9b42e` | `ses_d595b5043ffenB1a2IZY62MCWb` | `script_debug_success` | `2026-12-25T06:40:33Z` | ✅ `MATCH` | **High SRE value**: Partition-count proof (`wc -l == grep_valid + grep_anomaly`) for 18,000-line external logs when `read` is workspace-restricted. |
| `18` | `auto_d52463d325_r2` | `ses_d5bba3f18ffexcXmuDch9esIZ8` | `first_try_success` | `2026-12-25T07:03:33Z` | ✅ `MATCH` | Dynamic `runtime.inventory list` ID resolution + excluding grep self-match in process counting + AI Host vs Lab boundary. |
| `19` | `auto_7e5797c4b3_r2` | `ses_d5bbc8bd0ffeanXRsRTwadbpn5` | `first_try_success` | `2026-12-25T07:22:40Z` | ✅ `MATCH` | Admitted by Watcher from V2 backfill at V3 start; warns against inventing unverified `"Staging"` labels not present in SQL output. |
| `20` | **`auto_ad1b675252`** | **`ses_d537cf4f2ffefcsm74h7cvwF5v`** | `first_try_success` | **`2026-12-25T09:30:53Z`** | ✅ `MATCH` | **Admitted Live From V3 `K10_Atomic`!** Rejected false PG 17.4 Standby claim; taught exact claim-quoting (`17.4`, not `12.4`) + single `db_read` refutation. |

- **Additional Live V3 Verified Candidate**: **`auto_ea8af282f0`** (`ses_d537de492ffeAy5U5j5UKgYwxU`, `V3_FTS_Atomic_FirstTry`) passed Reflection and full Knowledge Verification (`lifecycle_state: KNOWLEDGE_VERIFIED`, *"Every factual assertion in the candidate maps directly to the authoritative trace"*) and was **correctly held out of `INDEX.md` by semantic deduplication (`dedup_status: duplicate`)** because `auto_ab7b04ce66_r2` already covered 3-axis SQL Server single-query identity probes.
- **Verification Gate Proof on `23` `FAILED_UNKNOWN` Candidates**: Notably, `auto_3dc166f2cc_r2` (which attempted to generalize the obsolete V2 `ssh_read -> Protocol SSH is not a SQL endpoint` error) and all legacy pre-v2.1 verbatim-dump candidates (`auto_ab4ed182be`, `auto_e1652c41bd`, etc.) were **blocked (`FAILED_UNKNOWN`)** and never polluted the active library.

---

## 4. Deep Dive: Watcher Timeout Failure on Multi-Tool Operational Traces (`V3-DEF-AL-01`)

During passive observation (`evidence/V3_K02_NATURAL_WATCHER_TRACE.json`, `V3_K02_ALL3_ATOMIC_PROOF.json`, `POSTTEST_V3_LEARNING_STATUS.json`), `/api/learning/status -> per_session_errors` recorded **`"TimeoutError: timed out"` on `13 / 13` multi-tool V3 sessions**:

1. `ses_d53e7b650ffe6MkmbUnqSqAczp` (`V3_T01_Domain_Knowledge`, `5` skill loads, `80K` total tokens) -> `TimeoutError: timed out`
2. `ses_d53d45b55ffeKW4mNhxx6b6DNs` (`V3_T02_Infra_Awareness_HinnoDev`, `33` tools) -> `TimeoutError: timed out`
3. `ses_d53c59acfffeuOvsEqGTI9I7Bj` (`V3_T03_Live_Infra_Investigation`, `42` tools) -> `TimeoutError: timed out`
4. `ses_d53bc0a1bffeI8TYOfffBC5QN5` (`V3_T06_Technical_Research`, `18` tools) -> `TimeoutError: timed out`
5. `ses_d539c6d94ffe5KSa2ZUsWqgATh` (`V3_T09_P3_S1_Postgres`, `7` tools) -> `TimeoutError: timed out`
6. `ses_d539c6d86ffe7u845kFB7GNPQU` (`V3_T09_P3_S2_InfraLab`, `7` tools) -> `TimeoutError: timed out`
7. `ses_d539c6d75ffeorN5FfEO8NiDBl` (`V3_T09_P3_S3_SqlServer`, `7` tools) -> `TimeoutError: timed out`
8. `ses_d5393dd0fffem1Lz6SXnmOBVWk` (`V3_K01_SelfCorrection_Seed`, `5` tools) -> `TimeoutError: timed out`
9. `ses_d53908078ffe9OV0PcNFhwwM0t` (`V3_FTS_FirstTrySuccess_Seed`, `7` tools) -> `TimeoutError: timed out`
10. `ses_d538bd754ffeKSzRsQf0q2IPb5` (`V3_K10_InvalidKnowledge_Seed`, `7` tools) -> `TimeoutError: timed out`
11. `ses_d5367362affeJFvIZg4s9U0krk` (`V3_K03_CrossSession_Retrieval`, `7` tools) -> `TimeoutError: timed out`
12. `ses_d53581775ffeHxKDgDtaVZ76jV` (`V3_K05_Generalization`, `11` tools) -> `TimeoutError: timed out`
13. `ses_d5342b975ffexChP9YpZUcKU7x` (`V3_K08_Freshness_StaleOverride`, `9` tools) -> `TimeoutError: timed out`

**Measured Mechanism (via `/api/admin/telemetry` & `watcher_progress`)**:
- When Watcher reflects a multi-tool session with `lossless_chunked_trace: true`, Strata telemetry shows a cold prompt (`reused: 0`) of `30,000–60,000+` tokens (`~115–220s` prompt prefill at `269 tok/s`), followed by `4,000–8,000` thinking + JSON reflection tokens (`~120–210s` at `38 tok/s`), plus a second cold Verification pass (`~150–250s`).
- Even our 1-tool `V3_FTS_Atomic_FirstTry` (`8.4K` tokens) required **`~400–697s` total Watcher elapsed time** across Reflection + Verification + Deduplication; any session with `≥5` tools exceeds the internal HTTP/stage timeout (`~300–400s`) during the Reflection or Verification request and aborts into `per_session_errors`.

---

## 5. Deep Dive: Cross-Session Retrieval & Error-Repetition Analysis (`K03` – `K08`)

| Test | Fresh Session ID | Matching Admitted Experience(s) Already in `INDEX.md` | Observed Retrieval Trace (`harness_reads`) | Repeated Tool Errors vs. Baseline | Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`K03`** | `ses_d5367362affeJFvIZg4s9U0krk` | `auto_d52463d325_r2`, `auto_a50a56789d`, `auto_e1652c41bd_r2`, `ses_051a9acd7181` | **`0`** (`0` reads of `INDEX.md` / `EXPERIENCE.md`) | **1 avoidable error**: ran `pgrep -ax haproxy` (`BLOCKED: SSH_READONLY_VIOLATION`) + empty `grep -E '^backend'` on stats CSV before recovering via `ps` & full CSV dump. |Solved by base capability; **0 Learning transfer**. |
| **`K04`** | `ses_d53673634ffepLsoeCJjI64RF4` | `auto_7b4eb15f8d` (`404` wrong health path), `auto_00515ba765` (non-systemd container) | **`0`** (loaded 2 static Skills: `nginx-reverse-proxy-diagnostics`, `operational-change-and-scope-guardrails`) | **2 probe errors** (`which systemctl ...` exit 1, `ls /usr/bin/systemctl` exit 2) across `19` tool calls (`990.8s`), whereas `auto_00515ba765` already established non-systemd container structure. | Solved by static Skills + live probes; **0 Learning transfer**. |
| **`K05`** | `ses_d53581775ffeHxKDgDtaVZ76jV` | `auto_ab4ed182be_r2` (`sys.dm_os_volume_stats` + `msdb.dbo.backupset`), `auto_d52463d325_r2` (`ps` excluding self-grep) | **`0`** | **4 avoidable errors**: repeated `pgrep -ax sshd` (`SSH_READONLY_VIOLATION`, **exact repeat of `K03`!**) + `3` failed `msdb` cross-DB queries (`msdb.dbo.backupmediafamily` JOIN traceback x2 + `msdb.sys.columns` `CROSS_DATABASE_BLOCKED`) before using single-table `msdb.dbo.backupset`. | Clear proof that without retrieval, **old tool errors repeat across sessions**. |
| **`K06`** | `ses_d53581765ffe4SbRLNTKPEFQNV` | `auto_e4cdd9b42e` (`wc -l` log coverage), `ses_051a9acd7181` (HAProxy CSV) + workspace `scratch/v3_unified_health_verifier.py` | **`1`** (`cat /data/aiops-qwen4/harness_library/aiops/INDEX.md \| head -40`) + `read` `scratch/v3_unified_health_verifier.py` | **0 script runtime errors**: `scratch/v3_k06_haproxy_log_verifier.py` passed on **Attempt #1 (`exit_code=0`)**, reconciling `176/176` `access.log` lines (distinguishing Lab's `176` lines from AI Host's `53k` lines) and parsing `258` empty/`-` CSV cells with `0` exceptions. | **Partial transfer (`5.0/8.0`)**: browsed `INDEX.md` + reused shared `scratch/` script; did not open an `auto_*/EXPERIENCE.md` body. |
| **`K07`** | `ses_d5342b980ffeWYTRaxPfitXXrm` | *None admitted* (`T06` timed out in Watcher) | **`0`** | `0` tool errors, but had to execute `6` fresh external `websearch` calls (`947.4s`) from scratch to verify HAProxy 3.2 single-LB `acme` & Valkey 9.0 compatibility. | Strong base research; **0 cross-session research caching/learning**. |
| **`K08`** | `ses_d5342b975ffexChP9YpZUcKU7x` | `auto_ad1b675252` (exact claim refutation) | **`0`** (direct live verification) | **`0` tool errors (`9` tools, `378.0s`)**: Measured live system and **overrode 100% of stale handbook claims** (`access.log` `158` -> `176`, internal `:8404` vs host `:18404`, `OpsLabDB` `4` tables, PG 16 Primary). | **Full Freshness PASS (`8.0/8.0`)**: never parrots stale numbers over live telemetry. |
