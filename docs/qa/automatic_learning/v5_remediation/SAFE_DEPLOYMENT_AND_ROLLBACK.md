# Safe Deployment, Integration & Rollback Plan (Issue #6)

> **Constraint:** Do NOT merge into `release/k3-go-live` or `main`, and do NOT deploy/restart `10.176.69.41` until QA accepts and Owner approves.

## 1. Safe Git Integration Plan (Post-QA & Owner Approval)
1. Merge `fix/automatic-learning-v5-full-remediation` into `release/k3-go-live` (fast-forward or merge commit, no force-push).
2. Run regression suite on `release/k3-go-live` to confirm clean merge.
3. After `release/k3-go-live` verification on `10.176.69.41`, merge `release/k3-go-live` into `main` per Owner release approval.

## 2. Production Deployment Steps on `10.176.69.41` (Post-Owner Approval)
1. Backup `/data/aiops-qwen4/auto_learning/candidates.json`, `watcher_state.json` (if any), and `/data/aiops-qwen4/harness_library/aiops/INDEX.md`.
2. Record current SHA in `/data/aiops-qwen4/app`, pull `release/k3-go-live`.
3. Sync `runtime/opencode_plugins/artifact-provenance.ts` to active OpenCode plugin path.
4. Restart **only** `web_server` / watcher (do NOT restart Strata, Qwen4, or OpenCode).
5. Trigger `POST /api/learning/requeue-deferred` if any historical timeout sessions remain in `deferred_error` and observe recovery via `/api/learning/status`.

## 3. Rollback Procedure
1. `git checkout <previous_deployed_sha>` in `/data/aiops-qwen4/app`.
2. Restore backed-up `candidates.json` / `INDEX.md` if needed.
3. Restart `web_server`.
