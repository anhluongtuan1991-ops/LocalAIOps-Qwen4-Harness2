# V5 Gate Verification & Regression Report (F01–F09 Closure)

- **Status:** `READY_FOR_INDEPENDENT_QA` (integrated on `release/k3-go-live`; deployed to `10.176.69.41` under Owner Issue #6 authorization; NOT merged to `main`)
- **Branch:** `release/k3-go-live`

## Gate A — Source Integrity & Hard Boundaries
- `git diff --stat harness2/`: empty (0 files modified in Harness² upstream 39/39).
- `systemprompt.md`, `SKILL.md`, `REFERENCE.md`, Context Knowledge Engineering V2: untouched.

## Gate B — Real Qwen4 Probes (Isolated on `10.176.69.41:8080`, `qwen4-35b-a3b-compact`)
Executed read-only against Strata `/v1/chat/completions` without touching `/data/aiops-qwen4/auto_learning/`:
1. **Negative Reflection (`task-35689`):** Trace with single successful `pgrep` and no failure/checkpoint evidence -> Qwen4 returned `"should_learn": false` (`finish_reason: stop`, `365` prompt / `947` completion tokens), citing `msg_2/p2` and `msg_3/p3`.
2. **Positive Reflection (`task-35706`):** HAProxy reload failure -> `haproxy -c -f` verification trace -> Qwen4 returned `"should_learn": true` (`finish_reason: stop`), generalized semantic `cue` (`"service reload failure, config parse error, dry-run config check..."`).
3. **Unhinted Paraphrase vs Negative Control (`task-35689`):**
   - PG16 WAL flush paraphrase -> selected `["auto_pg_ckpt"]`.
   - Nginx TLS 1.3 negative control -> selected `[]`.
4. **Application Assessment (`task-35706`):**
   - Read `EXPERIENCE.md` + ran `haproxy -c -f` -> `"application_status": "APPLIED"`, `"demonstrated_benefit": true`.
   - Read `EXPERIENCE.md` + ran `df -h /var/log` -> `"application_status": "NOT_APPLIED"`, `"demonstrated_benefit": false`.
5. **Live Production Deployment & Watcher Verification (`10.176.69.41`, deployed SHA `5257ee3a3bded1d51cca406b9999c0caf480f9f8`, `WS_PID=2105671`):**
   - Multiple consecutive clean watcher cycles completed (`ses_d4dc3fe44ffelPHZxUTihRGbft` 521.9s -> `ses_d4e2aae61ffeo0TC333Cm4s7i7` 514.7s -> `ses_d4db05f56ffeRF9qyC9z5go166` 426.3s), ending at `watcher_progress.state = "idle"`, `percent = 100.0`, `last_watcher_error = null`, `last_registry_sync_error = null`, `per_session_errors = {}`.
   - Script learning & unhinted reuse: `ses_d4e3dc6feffemQ7blwQr8PMi8F` created `scratch/check_strata_health_v5.py` (`scr_612498a89a`, `VALIDATED`); `ses_d4df6ee54ffeCmsP5ONsFlGhjC` autonomously discovered (`glob -> grep -> read`), verified SHA-256, and executed it (`STRATA_HEALTH_256K_PASS`, `finish=stop`).
   - Technical research & honest verification: `ses_d4dd2cb4dffeVaciuFG7aAhK6y` (`finish=stop`) extracted 12 atomic `research_claims` into `res_e1e0752b73` with 2 verified `claim_bindings` (`opencode.json` + `http://127.0.0.1:8080/v1/models`), honestly remaining `UNVERIFIED` because 1 claim cited `glob` metadata not in `sources`. Unhinted reuse `ses_d4db05f56ffeRF9qyC9z5go166` completed with `finish=stop`.
   - Historical V3/2026-12-25 sessions: exported individually in `live_raw_evidence.json` (`v3_historical_candidates` and `historical_2026_12_25_reflected_sessions`).

## Automated Regression Suite (`44 passed, 0 failed` in `9.46s`)
```
python -m pytest tests/test_v5_automatic_learning.py tests/test_v3_remediation.py tests/test_harness_integrity_sync.py tests/test_r01_output_validator.py tests/test_core_completion_and_learning.py -v
```
- `tests/test_v5_automatic_learning.py`: 16/16 PASSED (F01–F10, durable admission & registry_sync stage recovery, `research_claims` separation, `verified_research` E2E, watcher `partial_pending`, CAS/exec_snapshot binding)
- Real Qwen4 F10.2 & F10.3 Probes (`task-35891`, `task-35895`): `TEST_A_POS_SCRIPT` (`script_verified: true`), `TEST_C_NEG_ECHO` (`script_verified: false`), `TEST_B_POS_RESEARCH` (`research_verified: true`, claim bound to `postgresql.org`), `TEST_C_NEG_RESEARCH` (`research_verified: false`, caught `262144` vs `65536` contradiction).
- `tests/test_v3_remediation.py`: 9/9 PASSED
- `tests/test_harness_integrity_sync.py`: 13/13 PASSED
- `tests/test_r01_output_validator.py`: 3/3 PASSED
- `tests/test_core_completion_and_learning.py`: 3/3 PASSED
