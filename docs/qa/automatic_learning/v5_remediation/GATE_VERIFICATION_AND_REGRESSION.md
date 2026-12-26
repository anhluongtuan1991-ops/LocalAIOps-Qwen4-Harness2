# V5 Gate Verification & Regression Report (F01–F09 Closure)

- **Status:** `READY_FOR_INDEPENDENT_QA` (live production `10.176.69.41` untouched pending Owner deploy approval)
- **Branch:** `fix/automatic-learning-v5-full-remediation`
- **Base Commit:** `46aca771d71e98b709fe637694568f0a3fa937fc`

## Gate A — Source Integrity & Hard Boundaries
- `git diff --stat harness2/`: empty (0 files modified in Harness² upstream 39/39).
- `systemprompt.md`, `SKILL.md`, `REFERENCE.md`, Context Knowledge Engineering V2: untouched.
- Production `10.176.69.41`: read-only audited only; no service restart or data deletion performed.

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
5. **Unresolved Boundary:** Full live OpenCode -> Watcher -> Portal UI cycle on `10.176.69.41` (including live recovery of the 13 historical timeout sessions) is **blocked pending Owner deployment approval** (`PENDING_OWNER_DEPLOY`).

## Automated Regression Suite (`40 passed, 0 failed` in `214.25s`)
```
python -m pytest tests/test_v5_automatic_learning.py tests/test_v3_remediation.py tests/test_harness_integrity_sync.py tests/test_r01_output_validator.py tests/test_core_completion_and_learning.py -v
```
- `tests/test_v5_automatic_learning.py`: 12/12 PASSED (F01–F08 & F10.1–F10.3 unit, concurrency, provenance, registries, and isolated HTTP mock watcher cycle)
- Real Qwen4 F10.2 & F10.3 Probes (`task-35891`, `task-35895`): `TEST_A_POS_SCRIPT` (`script_verified: true`), `TEST_C_NEG_ECHO` (`script_verified: false`), `TEST_B_POS_RESEARCH` (`research_verified: true`, claim bound to `postgresql.org`), `TEST_C_NEG_RESEARCH` (`research_verified: false`, caught `262144` vs `65536` contradiction).
- `tests/test_v3_remediation.py`: 9/9 PASSED
- `tests/test_harness_integrity_sync.py`: 13/13 PASSED
- `tests/test_r01_output_validator.py`: 3/3 PASSED
- `tests/test_core_completion_and_learning.py`: 3/3 PASSED
