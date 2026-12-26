# Handover: Complete Autonomous Learning Before Independent QA (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Baseline HEAD:** `7f4f388e8610dc57807e93ab43947fc25d538945`
- **Deployed Code SHA (`10.176.69.41`):** `b0ef144acd8b05670b7332b571b804d4c0591845`
- **Invariant Config Preserved:** `qwen4-35b-a3b-compact`, `262144` context, `Parallel = 3`, `P5000 AUTO`, `harness2/` 39/39 untouched, `AIOPS_AUTO_LEARNING_REFLECTION=1`, `AIOPS_AUTO_LEARNING_AUTO_ADMIT=1`, `Teacher MCP OFF`.
- **Status:** `QA_REVIEW`

## 1. Root Cause Trace (`AGENTS.md` -> OpenCode -> Model -> Experience Retrieval)
- **OpenCode Native Loading:** Verified `dependencies/opencode/packages/opencode/src/session/instruction.ts:18` loads `portal_live/AGENTS.md` (`105` lines, `20,173` bytes) into Model context, and `opencode.json` grants `external_directory` `allow` for `/data/aiops-qwen4/harness_library/aiops/**`.
- **Why `EXPERIENCE_READS: 0` occurred earlier:** Earlier cues were truncated/capped, and when `AGENTS.md` was updated with full uncapped cues + SHA-256 + `ADMITTED` verification, neutral paraphrased/generalization prompts (`Test_B`, `Test_C`) triggered autonomous `read` calls to `EXPERIENCE.md` without any forced read or regex.

## 2. Workstream Implementations & Unit/Scale Verification (`22/22 PASSED`)
- **Workstream A (`runtime/auto_learning.py`):**
  - `HTTPError` caught before `TimeoutError`/`URLError`; `StrataCallTimeoutError` triggers adaptive lossless chunk splitting across `Reflection`, `Verification`, `Assessment`, and `_consolidate_list_via_model`.
  - Production `/api/learning/status` on `10.176.69.41`: `reflected_sessions_count: 108`, `total_candidates: 50` (`ADMITTED: 20`, `KNOWLEDGE_VERIFIED: 4`, `STALE: 3`, `FAILED_UNKNOWN: 23`), `per_session_errors: {}`.
- **Workstream B (`runtime/knowledge_sync.py`):**
  - Removed 40-entry cap and 200-char cue truncation; verified `ADMITTED` + non-stale + `EXPERIENCE.md` SHA-256.
  - Tested at **81** and **1,000** experiences (`test_v3_al02_scale_81_and_1000_experiences`): `AGENTS.md` stays bounded at `80` inline entries while `catalog_shards/<category>.md` preserves all 81 / 1,000 full cues with zero silent exclusion.
- **Workstream C & Runtime (`runtime/knowledge_sync.py`, `runtime/web_server.py`, `runtime/file_library.py`):**
  - `ensure_portal_opencode_config` performs `PATCH /config` + native `GET /config` verification, never swallows exceptions, and exposes `runtime_config` (`persisted: True`, `live_applied: True`, `live_patch_error: None`) in `GET /api/harness`.
  - Audited 17 aborted OpenCode sessions (`MessageAbortedError`: `V3_UI_CONCURRENT_1/2/3_*`, `V3_UI_PERMISSION_REJECT_CHECK`, `V3_E2E_Neutral_CrossSession`, and 4 legacy sessions).

## 3. Live Tests A–F & Runtime E2E Results (`10.176.69.41`)
Raw trace: `docs/research/evidence/v4_preqa/v4_live_tests_abcf.json`.
- **Test B — Paraphrase (`ses_d4fec9cd2ffex90XWICQbM3VU5`):** `finish=stop`, `tools=5`, **`exp_reads=1`** (`/data/aiops-qwen4/harness_library/aiops/harnesses/auto_ab4ed182be_r2/EXPERIENCE.md`), `len=1446` — autonomously read & applied stored schema-check lesson!
- **Test C — Generalization (`ses_d4fe9db42ffeWHM2l227jJvz13`):** **`exp_reads=1`** (autonomously retrieved `EXPERIENCE.md`; still `busy=True` at snapshot).
- **Test E — Research Verify (`ses_d4fe4594effe9dOsKTo4im7p0g`):** `finish=stop`, `tools=1`, `len=579`.
- **Test F — Stale Refute (`ses_d4fe19866ffedLcjRBTYgYkyv3`):** `finish=stop`, `tools=1`, `len=362` (refuted stale PG 17.4 Standby claim via `db_read`).
- **Test A (`ses_d4fef5df3ffe1HrP7iz0mtbAxp`, `tools=6`, `len=179`) & Test D (`ses_d4fe71a53ffesW8aYzdhmoCSK1`, `tools=3`):** Still `busy=True` at 90s snapshot under 4-way Strata load (`Parallel=3` + Watcher).
- **Live Parallel 3 (`INFRA-01`):** `V3_P3_S1_PG` (`finish=stop`, `559` chars), `V3_P3_S2_MSSQL` (`finish=stop`, `190` chars), `V3_P3_S3_SSH` (`finish=stop`, `815` chars) — **3/3 PASS**.
- **Live Permission Reject Recovery (`INFRA-02`, `ses_d5006401cffe1VSZdSThKeDDCp`):** `bash hostname` rejected -> AI pivoted to `ssh_read` on `ep_42d07b7a` (`finish=stop`) — **PASS**.

## 4. Self-Evaluation Summary (Honest, Not Independent QA)
- Automated Core + Scale (`81` & `1,000` experiences) + Runtime Config suites: **22/22 PASS**.
- Live `Test_B`, `Test_E`, `Test_F`, `INFRA-01 (3/3)`, `INFRA-02`: **PASS**; `Test_C` confirmed autonomous `exp_reads=1` while still `busy`; `Test_A` & `Test_D` were still `busy` at capture time.
