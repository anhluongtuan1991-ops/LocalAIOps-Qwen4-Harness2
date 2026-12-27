# Independent QA & Two-IDE Handoff Dossier (2026-12-27)

- **Branch:** `release/k3-go-live`
- **Core Deployed SHA (`10.176.69.41:18000`):** `3ca538bc9f4df92fd095388efa979db295eb2e18` (`EVIDENCE_REVIEWED` / `REPORTED`)
- **UI Deployed SHA (`10.176.69.41:8443`):** `d5b6716e3296bfa2f97c9ddb21f2bfb63e3178ec` (unchanged)
- **Full Sanitized Raw Traces:** `docs/qa/eval_full_sanitized_dossier_20261227.json`
- **Harness² Upstream (`harness2/`):** untouched (`39/39`)

---

## 1. Native `instance/dispose` Resolution (Isolated to `eval_live_20261227`)
- Verified `STATUS_BEFORE: {}` (idle), executed `POST /instance/dispose?directory=/data/aiops-qwen4/workspace/eval_scopes/eval_live_20261227` (`true`) without restarting OpenCode serve or touching `portal_live` or any other session.
- `GET /experimental/tool/ids?directory=.../eval_live_20261227` immediately returned all 17 tools including `ssh_read` and `db_read`.

---

## 2. Automatic Learning V5 (`A → B`, isolated `evaluation_scope=eval_live_20261227`)
- **Session A (`ses_d4c0dc423ffehX5m0wnyk8HtnU`):**
  - Ran prior to P1 fix when `eval_live_20261227` lacked `db_read` and pointed to missing cwd; 3 `bash` calls failed with `FileSystem.access NotFound`, Qwen4 refused to fabricate output (`finish: "stop"`).
  - Auto-reflected into candidate `auto_4c947bac0d` (`schema_valid=true`, `knowledge_verified=true`, `verified_artifact_sha256=2f6a92432b0ea5fcf6ab101805ee60f59b4b1a41370622c55eff3ba552a478cf`, `verified_source_revision=7c30bfabffc81ddd23c9ba166b49cfb370b4590082cb05895068745065c6b442`).
  - Conditionally admitted (`POST /api/learning/candidates/auto_4c947bac0d/review`) strictly into `eval_harnesses/eval_live_20261227/auto_4c947bac0d/EXPERIENCE.md`; **absent** from operational `harness_library/aiops/INDEX.md` and `portal_live/AGENTS.md`.
- **Session B (Pre-dispose `ses_d4acff1fdffemddOJNc5PUMUv1` — Retrieval Evidence Only):**
  - Before `instance/dispose` (when `db_read` was absent), `bash` errored, then Qwen4 autonomously called `read` on `eval_harnesses/eval_live_20261227/auto_4c947bac0d/EXPERIENCE.md` (`completed`) and `read` on `/data/aiops-qwen4/workspace/eval_scopes/eval_live_20261227` (`completed`), but the turn ended at `finish: "tool-calls"`, `answer_chars: 0`, `tokens: 0` when `bash` was rejected. Status: **RETRIEVAL_VERIFIED / COMPLETION_INCOMPLETE**.
- **Session B v2 (Post-dispose `ses_d4ab0a070ffescLZSMzrJoDdjc` — First-Try Native Tool Success):**
  - After `POST /instance/dispose`, `db_read` was natively present. Qwen4 called `db_read(ep_0e752282, "SELECT @@VERSION AS Version")` (`status: "completed"`, `perm_asked_count: 0`, `finish: "stop"`, `assistant_ttft_ms: 51,337.5`, `total_ms: 51,337.8`, `tokens: 17,282`), returning SQL Server 2022 Developer Edition (`16.0.4335.5`) on Ubuntu 22.04.5 LTS without reading `EXPERIENCE.md` (not needed because `db_read` succeeded on first try).
- **Honest Boundary:** Cross-session retrieval (`ses_d4acff1fdffemddOJNc5PUMUv1`) and post-dispose native `db_read` completion (`ses_d4ab0a070ffescLZSMzrJoDdjc`) are both evidenced in raw traces, but a single end-to-end session showing retrieval *and* applied completion under the same blocker condition did not complete (`finish=tool-calls` on `B_prev`). **Do not claim full V5 cross-session application PASS from this alone; hand off to Independent QA.**

---

## 3. Supplemental Live Runs vs Locked V2 Rubric (`GOLDEN_BENCHMARK_6_CASES.md`)
Locked V2 rubric (`research/context-knowledge-engineering`): `docs/research/context_knowledge_engineering/v2/GOLDEN_BENCHMARK_6_CASES.md`.

| Case | Session ID | Scope | Supplemental Live Status | Comparison vs Locked V2 Rubric |
|---|---|---|---|---|
| `G01_SP_Tuning` | `ses_d4acd7f43ffeJSoeseHNX0H44V` | `eval_live_p2_20261227` | `finish: "stop"`, `db_read` completed (`ep_e0b258d8`, `0` popup), `5,634` chars | `NON_COMPARABLE` (supplemental prompt queried `ep_e0b258d8` `sys.databases` + SP tuning theory; not locked G01 fixture) |
| `G02_Sleeping_Blocker` | `ses_d4acb33caffehHB3Rzp1M3p5TH` | `eval_live_p2_20261227` | `finish: "stop"`, `skill` + `read` + `5x db_read` (`0` popup), `8,324` chars | `NON_COMPARABLE` (live `ep_e0b258d8` had no active `71→62→55` blocking chain) |
| `G03_Unit_Trap` | `ses_d4c055ecfffeHtPk8C1mqnv7De` | `eval_live_20261227` | `finish: "stop"`, `0` tools, `2,617` chars | `NON_COMPARABLE` (used `5,000,000/100=50 ms`, not locked `2,400,000/4=600 ms` + full unit matrix) |
| `G04_HAProxy_Queue` | `ses_d4ac8e856ffeehzxG6ikapqU4F` | `eval_live_p2_20261227` | `finish: "stop"`, `skill` + rejected `bash curl`, `4,996` chars | `NOT_VERIFIED` against locked rubric (hand off to IDE Infrastructure) |
| `G05_Nginx_Keepalive` | `ses_d4ac69caeffeoLQMrL25qH64f6` | `eval_live_p2_20261227` | `finish: "stop"`, `skill` + `2x read` + `glob` + `webfetch`, `4,527` chars | `NON_COMPARABLE` (answered keepalive timeout mismatch, not `proxy_set_header` inheritance fixture) |
| `G06_Deleted_FD` | `ses_d4ac4512affebhiOuSLZMup00L` | `eval_live_p2_20261227` | `finish: "stop"`, `skill` + `read(REFERENCE.md)`, `5,077` chars | `NOT_VERIFIED` against locked rubric (hand off to IDE Infrastructure) |

---

## 4. Latency Observations (Measured vs Missing)
- **Measured Warm Short (`eval_live_20261227`, same prompt family, `cache_read: 8,607`):**
  - `short_warm_1` (`ses_d4c06338bffefKMr2GSRgBpMR1`): `first_reasoning_ms: 26,659.4`, `assistant_ttft_ms: 29,705.8`, `total_ms: 29,706.0`
  - `short_warm_2` (`ses_d4c05bf33ffeJcyHl1dnB1WXmR`): `first_reasoning_ms: 21,826.3`, `assistant_ttft_ms: 24,599.9`, `total_ms: 24,600.2`
- **Measured Native `db_read` (`cache_read: 16,739–17,129`):**
  - `P2_native_db_read` (`ses_d4ad13de8ffepvDGDBU004QbK6`): `assistant_ttft_ms: 46,330.7`, `total_ms: 46,331.1`
  - `B_v2_disposed` (`ses_d4ab0a070ffescLZSMzrJoDdjc`): `assistant_ttft_ms: 51,337.5`, `total_ms: 51,337.8`
- **Missing (`NOT_RUN`):** Controlled Cold vs Warm identical-prompt pair without restarting model (`G01–G06` `first_reasoning_ms` of `71.9s–109.0s` were on different prompts/tools).

---

## 5. Two-IDE Independent Evaluation Handoff
1. **IDE Infrastructure (`G04`–`G06` + `V5 A → B` infra):** Use locked V2 fixtures in `GOLDEN_BENCHMARK_6_CASES.md`, create sessions via `POST /api/opencode/session` with a fresh `X-AIOPS-Provenance-Scope: evaluation` and dedicated `X-AIOPS-Evaluation-Scope`, verify `db_read`/`ssh_read` and 22 skills natively, never contaminate `operational` `INDEX.md`.
2. **IDE SQL Server (`G01`–`G03` + `V5 A → B` SQL):** Same isolated evaluation ingress, locked V2 SQL fixtures (`2,400,000/4=600 ms`, `71→62→55` blocking chain, SP tuning), `ep_e0b258d8`/`ep_0e752282`/`ep_c9ae9c17` read-only (`0` popup).
