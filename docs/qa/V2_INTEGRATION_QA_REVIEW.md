# V2 Context & Knowledge Engineering — QA_REVIEW Handover

- **Status:** `QA_REVIEW` (awaiting Independent QA & Owner `ACCEPTED`; NOT self-accepted)
- **Branch:** `release/k3-go-live`
- **V2 Research Source:** `research/context-knowledge-engineering@0b89fe072594ad8e8fadc4180fcfa5ac909f4366`
- **Code Commit SHA:** `f393ab7eaf8663e154dcff6c8945bb8db75b2918`
- **Production Deployed SHA (`10.176.69.41`):**
  - Before promote: `5257ee3a3bded1d51cca406b9999c0caf480f9f8`
  - After promote: `f393ab7eaf8663e154dcff6c8945bb8db75b2918` (`WS_PID=2137547`)
- **Verification Level:** `LIVE_VERIFIED` (code tests, dry-run/apply, live OpenCode `agent.build.prompt` + 22 skills, native OpenCode `G01`–`G06`, provider token measurement)

## 1. Automated Regression & Offline Gates (`SOURCE_VERIFIED`)
- **Pytest Suite (`54 passed, 0 failed in 22.99s`):**
  - `tests/test_k3_knowledge_integration.py`: 10/10 PASSED (includes failing-first QA regression `test_v2_offload_preserves_owner_note_in_snapshot_same_prefix_and_substring`, randomized multi-pass `test_v2_legacy_nonempty_workspace_refreshes_agents_offloads_history_and_protects_corrupt_opencode_json`, corrupt/non-object `opencode.json` fail-closed protection).
  - `tests/test_v5_automatic_learning.py`: 16/16 PASSED
  - `tests/test_v3_remediation.py`: 9/9 PASSED
  - `tests/test_harness_integrity_sync.py`: 13/13 PASSED
  - `tests/test_r01_output_validator.py`: 3/3 PASSED
  - `tests/test_core_completion_and_learning.py`: 3/3 PASSED
- **T-SQL AST & Fixtures (`sqlglot 30.41.0`):** 7/7 `READ_SELECT` + `scope_ok=true`, 3/3 blocked negative controls (`dm_db_log_info`, XQuery `x.e.value`, `fn_xe_file_target_read_file`), deadlock XML fixture PASS.
- **Harness² Upstream Integrity:** `git diff --stat harness2/` empty (39/39 untouched).

## 2. Controlled Production Promote (`10.176.69.41`, `LIVE_VERIFIED`)
- **Backup:** `/data/aiops-qwen4/backups/k3_sync_20261226_142416_936388`
- **Dry-run & Apply:** `ok=true, applied=true`, `skills_count=22`, `teacher_experiences_count=34`, `memory_ltm_sha256_after=43fd95eef08fbd5a5b3bc367ca5ea301e4f2dadac63c9a63d2b801f2f4c0c993`.
- **Parity & Integrity:**
  - `harness_active/LongTermMEMORY.md == portal_live/LongTermMEMORY.md` (`2867` bytes), `CORE_SMOKE_42` preserved, historical snapshot offloaded to `memory/workspace_observations_20261226.md`, Skill Routing Table appears **once** in `LongTermMEMORY.md` and **once** in `AGENTS.md`.
  - `harness_active/skills` & `portal_live/.opencode/skills`: 22 `SKILL.md` + 22 `REFERENCE.md`.
  - OpenCode live `/agent`: `build.prompt` length `1520` (`HAS_V2=True`); `/api/harness` `runtime_discovery`: `status="measured", count=22`.

## 3. Native OpenCode Golden Benchmarks (`G01`–`G06`) & Token Comparison
Raw transcripts: `docs/qa/v2_native_opencode_evidence.json`.

| Case | Session ID | Finish | Tools / Skills Invoked | Prompt+Cache Tokens | Total Tokens | Result |
|---|---|---|---:|---:|---:|---|
| `Baseline_G03` (pre-V2) | `ses_d4d453923ffeDd1ZXunj66pn11` | `stop` | 0 | `32,747` (`16321+16426`) | `34,847` | Baseline |
| `V2_Native_G03_Unit_Trap` | `ses_d4d3743a6ffeAf97ow4EVzjQeD` | `stop` | 0 | `29,486` (`12852+16634`) | `42,054` | **PASS** |
| `V2_Native_G01_SP_Tuning` | `ses_d4d424541ffek50GDJdqp0s6gn` | `stop` | 32 (`2` Local Exp `read`, `AGENTS.md`, `3` `bash`, `db_read`, `webfetch`) | `127,655` (`308+127347`) | `135,619` | **PASS** |
| `V2_Native_G02_Sleeping_Blocker` | `ses_d4d3cc476ffeZAYybv2r1HJe6A` | `stop` | 2 (`skill(sqlserver-blocking-deadlock-and-transactions)`, `read(REFERENCE.md)`) | `34,563` (`1929+32634`) | `39,745` | **PASS** |
| `V2_Native_G04_HAProxy_Queue` | `ses_d4d31c2abffee4hDnCLCKIa6ox` | `stop` | 0 | `29,645` (`13011+16634`) | `43,243` | **PASS** |
| `V2_Native_G05_Nginx_Keepalive` | `ses_d4d2c4158ffeONx7qz5ZeIGZNj` | `stop` | 3 (`skill(nginx-reverse-proxy-diagnostics)`, `read(REFERENCE.md)`, `read(universal_infra_invariants.md)`) | `44,155` (`3815+40340`) | `50,219` | **PASS** |
| `V2_Native_G06_Deleted_FD` | `ses_d4d26c07effe2hVNIeIz2rv20V` | `stop` | 12 (`2 skill`, `read(REFERENCE.md)`, `read(linux_storage_and_port_auditor.py)`, `bash`, `grep`, `glob`, `ssh_read`) | `79,776` (`7302+72474`) | `92,196` | **PASS** |

- **Same-workload OpenCode Native Prompt Token Delta (`G03`):** `32,747` (Pre-V2) → `29,486` (V2), **`-3,261` prompt tokens** due to offloading historical snapshot facts out of always-on `LongTermMEMORY.md` / `AGENTS.md`.

## 4. Automatic Learning V5 Status & Honest Boundary
- `auto_reflection_enabled=true`, `auto_admit_enabled=true`, `teacher_mcp_enabled=false`.
- Live cross-session reuse observed in `G01` (`ses_d4d424541ffek50GDJdqp0s6gn` autonomously read `ses_a9a74ddcfe76/EXPERIENCE.md` and `ses_051a9acd7181/EXPERIENCE.md`), alongside existing `ADMITTED` script reuse (`scr_612498a89a` -> `ses_d4df6ee54ffeCmsP5ONsFlGhjC`) and `APPLIED` assessment (`ses_d5bb72381ffeCIaq7yFNtV3P7h`).
- **Isolation Limitation:** OpenCode's background watcher scans all `portal_live` sessions without a benchmark-exclusion flag; consequently, running `G01`–`G06` in `portal_live` caused the watcher to queue those sessions (`auto_99fe0128c3` was auto-admitted from `Baseline_G03`). No data was deleted or reset.
