# Safe Deployment & Rollback Plan (Issue #6 V5 Remediation)

> **Constraint:** Production host `10.176.69.41` has NOT been modified. Execute only upon explicit Owner approval.

## 1. Pre-Deploy Backup (Read-Only Snapshot)
1. Record current deployed SHA on `10.176.69.41`:
   `cd /data/aiops-qwen4/app && git rev-parse HEAD`
2. Backup `/data/aiops-qwen4/auto_learning/candidates.json` and `/data/aiops-qwen4/harness_library/aiops/INDEX.md` before updating runtime.

## 2. Deployment Steps (After Owner Approval)
1. Fast-forward or merge `fix/automatic-learning-v5-full-remediation` into target release branch.
2. Pull on `10.176.69.41` in `/data/aiops-qwen4/app`.
3. Sync `runtime/opencode_plugins/artifact-provenance.ts` to the active OpenCode plugin directory if applicable.
4. Restart **only** `web_server` / watcher service (do NOT restart Strata, Qwen4, or OpenCode unnecessarily).
5. Verify `/api/harness/integrity` and `/api/auto-learning/status` return HTTP 200 JSON with `active_artifact_count`, `stale_archived_count`, `deferred_error_count`, and `transient_retry_count`.

## 3. Rollback Procedure
1. `git checkout <previous_deployed_sha>` in `/data/aiops-qwen4/app`.
2. Restore backed-up `candidates.json` / `INDEX.md` if needed (note: additive `watcher_state.json` is safe to keep or remove).
3. Restart `web_server`.
