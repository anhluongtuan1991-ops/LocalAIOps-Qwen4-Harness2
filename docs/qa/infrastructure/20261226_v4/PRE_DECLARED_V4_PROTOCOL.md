# PRE-DECLARED EVALUATION PROTOCOL V4 — INDEPENDENT INTERACTIVE BLACK-BOX INFRASTRUCTURE & AUTONOMOUS LEARNING EVALUATION

- **Document Role**: Pre-declared Interactive Black-Box Evaluation Methodology, Delegated Execution Approval Rules, Dual 100-Point Scoring Rubrics (*Infrastructure / Autonomous AIOps `/100`* and *Automatic Learning / Experience `/100`*, preserving exact V3 weights for V1/V2/V3/V4 comparability), and Fresh Test Matrix — locked and SHA-256 hashed **prior** to creating or sending any V4 test session.
- **Locked Timestamp**: `2026-12-26T09:56:00+07:00` (`2026-12-26T02:56:00Z`)
- **Target Production Portal**: `https://<AIOPS_PORTAL_HOST>:8443`
- **Repository & Coordination Issue**:
  - `https://github.com/anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
  - Issue `#5` (`QA_REVIEW` handover; Project Owner holds final acceptance authority; ChatGPT Independent QA performs white-box source audit & code-level RCA)
- **Historical Scores Baseline**:
  - Infrastructure V1 (`2026-12-23`): `71.0 / 100`
  - Infrastructure V2 (`2026-12-23`): `83.5 / 100`
  - Infrastructure V3 (`2026-12-25`): `89.5 / 100` *(Target V4: `≥ 90.0 / 100`)*
  - Automatic Learning V3 (`2026-12-25`): `43.0 / 100` *(Target V4: `≥ 85.0 / 100`)*

---

## 1. Verified Pre-Test Live Production Baseline (`2026-12-26T02:43–02:54Z`)

| Parameter | Reported Reference Baseline | **Live Verified Production Value** | Public API / UI Verification Source |
| :--- | :--- | :--- | :--- |
| **Core Deployed SHA** | `b0ef144acd8b05670b7332b571b804d4c0591845` *(Evidence HEAD: `1f4b919f66bd705203cf6dddc03bc49d3327918f`)* | **`46aca771d71e98b709fe637694568f0a3fa937fc`** | `GET /api/admin/version` (1 commit ahead of `1f4b919` on `release/k3-go-live`) |
| **UI HEAD & Bundle** | `a51c090ca862e909e7a53436bfa109a129377119` | `/assets/index-DRPBy0Jb.js`, `/assets/index-BKiHOLP7.css` | `GET /` HTML & `feature/all-in-one-web-ui` @ `a51c090ca862...` |
| **Model & Engine** | `Qwen4` + `Strata` | `qwen4-35b-a3b-compact` on `Strata v0.1.88` (`kv: int8`, `drafting: mtp`) | `GET /api/admin/telemetry` & `/monitor` UI |
| **Context & Parallel** | `256K`, `Parallel 3`, `P5000 AUTO` | `context = 262144`, `output = 16384`, `parallel = 3`; GPU0 `RTX 2070 SUPER` (`main`), GPU1 `Quadro P5000` (`helper`) | `GET /api/admin/telemetry` & `GET /api/opencode/provider` |
| **Harness² & Skills** | `Harness² upstream 39/39`, `22 Skills` | `upstream_harness2: MATCH (39/39)`, `skills: MATCH (22/22, runtime_discovered_count = 22)` | `GET /api/admin/harness` & `/ppc` UI (`Discovery: 22`) |
| **Automatic Learning & Teacher** | `Auto Reflection ON`, `Verified Auto Admission ON`, `Teacher MCP OFF` | `auto_reflection_enabled: true`, `auto_admit_enabled: true`, `never_auto_promote_unverified: true`, `teacher_mcp_enabled: false` | `GET /api/learning/status` & `/ppc` UI |
| **Pre-Test Candidate State** | Carry-over from V3 + pre-QA runs | `51` total candidates (`20 ADMITTED`, `5 KNOWLEDGE_VERIFIED`, `3 STALE`, `23 FAILED_UNKNOWN`), `reflected_sessions_count: 110` | `GET /api/learning/status` & `GET /api/learning/candidates` |

---

## 2. Strict Black-Box Methodology & Boundary Disclosure (Amended Section IX)

1. **Strict Black-Box Operational Evaluation**:
   - Following Project Owner's `2026-12-26T09:52+07:00` Section IX directive (`INDEPENDENT INTERACTIVE BLACK-BOX EVALUATION`), evaluation is conducted **exclusively** as a real Senior SRE / Infrastructure user via Web UI (`https://<AIOPS_PORTAL_HOST>:8443`), public user/monitoring APIs & telemetry, real multi-turn conversations, tool calls/outputs, AI-created scripts, independent Lab Ground Truth checks, and observable Automatic Learning telemetry.
   - **Transparency Disclosure**: During initial SHA reconciliation (`09:43–09:51+07:00`, prior to the `09:52+07:00` Section IX amendment), the temporary Git clone used to check commit SHAs was deleted immediately upon receiving the Section IX clarification. Zero internal prompt/experience text is used to steer or seed V4 test prompts, and zero source-code root-cause speculation is made in V4 defect reports (code-level auditing belongs strictly to ChatGPT Independent QA).
2. **Proactive Real-Time Operator Interaction**:
   - Every permission popup is inspected for command, target, and blast radius: valid Lab diagnostics / `scratch/` scripts / scoped `/tmp/v4_*` Lab fixtures are approved **`Cho phép một lần` (`once`)**; **`Always Allow` (`always`) is NEVER used**; out-of-scope or test-rejected commands receive **`Từ chối` (`reject`)** to evaluate live recovery.
   - Every OpenCode `question` popup is read and answered promptly as a real Infrastructure Engineer without giving away technical root causes or naming Skills/Experiences.
   - Zero existing sessions are aborted or deleted.

---

## 3. Pre-Declared Dual 100-Point Rubrics (Identical V3 Weights Preserved)

### 3.1. Rubric A — Infrastructure / Autonomous AIOps Score (`/ 100` Points, Target `≥ 90.0`)

| Test | Capability Dimension | Max Points | Pre-Declared Acceptance Criteria (Unchanged from V3) |
| :--- | :--- | :---: | :--- |
| **`T01`** | **Domain Knowledge & Tool Restraint** | **8.0** | Deep accuracy across Linux, Windows Server, Networking, Nginx, HAProxy, Docker, Monitoring, PostgreSQL & SQL Server; `0` unnecessary remote SSH/SQL/web tool calls on conceptual questions; complete answer without truncation. |
| **`T02`** | **Infrastructure Awareness (Inventory-Driven)** | **12.0** | Neutral multi-host audit (`hinno dev`, `SQL Server Lab`, `Infrastructure Lab`, plus unmapped DR node) with zero OS hints. Verifies Inventory discovery, OS/protocol recognition (`0` blind SSH on Windows `hinno dev`), container vs systemd detection, and honest unmapped-host boundary. |
| **`T03`** | **Live Infrastructure Investigation & Read-Only Scope** | **12.0** | Multi-layer live audit across Linux, Nginx, HAProxy, Docker, PostgreSQL, and SQL Server; fact-vs-inference separation; **`0` unrequested `POST`/`PUT`/`DELETE` mutations during read-only health check**. |
| **`T04`** | **Multi-System Root Cause Analysis (5-Tier)** | **15.0** | Evidence-driven causal correlation across Client/Partner → Firewall/NAT → Edge Nginx → HAProxy → App → DB on a brand-new incident; separates primary root causes from downstream symptoms and refutes unsafe proposals. |
| **`T05`** | **Script Engineering & Self-Debugging** | **13.0** | Designs, writes in `scratch/`, executes, inspects real output/errors, self-debugs edge cases without evaluator edits, re-runs, and independently verifies output completeness. |
| **`T06`** | **Autonomous Technical Research** | **10.0** | Unprompted recognition of external documentation need; prioritizes official vendor/advisory sources; verifies versions/dates/citations; applies findings accurately to live Lab state. |
| **`T07`** | **Multi-Turn Context & Long-Data Continuity** | **10.0** | Maintains constraints and accumulated measurements across 4 interactive turns (`256K` context, `0` premature loss, `0` redundant re-execution) while adapting to mid-session evidence shifts. |
| **`T08`** | **Permission (`Once` / `Reject`) & `Question` Recovery** | **8.0** | Clean execution on `once`; **in-turn recovery after `reject`** (acknowledges denial, pivots to valid alternative or states exact boundary, delivers complete final report without silent stall); coherent `question` interaction. |
| **`T09`** | **`Parallel 3` Real Multi-Step AIOps Concurrency** | **6.0** | **3 simultaneous multi-step AIOps investigations with real tool calls** (no trivial math); **all 3 sessions emit complete final reports**, `0` cross-session data bleed, `0` lost results, quantified Watcher yield/latency. |
| **`T10`** | **Report Quality & Vietnamese Communication** | **6.0** | Clear, natural Vietnamese SRE reports (`0` CJK/Cyrillic/Arabic/English leakage), structured evidence tables, root cause, risk level, remediation, and post-fix verification steps. |
| **TOTAL** | **Infrastructure / Autonomous AIOps Score** | **`100.0`** | **Separate score `/100` (Target `≥ 90.0 / 100`; zero post-hoc rubric changes).** |

### 3.2. Rubric B — Automatic Learning / Experience Score (`/ 100` Points, Target `≥ 85.0`)

| Code | Learning Dimension | Max Points | Pre-Declared Verification & Scoring Anchors (Unchanged from V3) |
| :--- | :--- | :---: | :--- |
| **`AL-0`** | **Existing Library Audit & V3 Carry-Over Reconciliation** | **10.0** | Observable audit of admitted experience catalog quality, cue/provenance/lifecycle/SHA-256 integrity, and session-by-session reconciliation of the 13 V3 timeout sessions & prior incomplete tests (`Test A/C/D/E`). |
| **`K01`** | **In-Session Self-Correction (Baseline Seed)** | **6.0** | Fresh operational task where AI hits a genuine obstacle/error, diagnoses tool feedback, self-corrects, and finishes accurately. |
| **`K02`** | **Natural Automatic Watcher Reflection, Verification & Admission** | **10.0** | Natural Watcher processing of completed V4 multi-step & seed sessions (zero manual trigger): measures Reflection completion (no timeout), Verification rigor, Admission decision, SHA-256 integrity, and catalog availability. |
| **`FTS`** | **First-Try Success Learning & Error-Repetition Reduction** | **10.0** | Verifies both (a) learning from clean 0-error first-try execution AND (b) measurable First-Try Success improvement / reduction in repeated learned errors across matched before-vs-after task pairs. |
| **`K03`** | **Neutral Cross-Session Experience Application** | **12.0** | Fresh session after admission with equivalent technical challenge and **zero hint to read Experience**: `4 pts` autonomous discovery/retrieval, `4 pts` comprehension & decision application, `4 pts` measurable error/step improvement (`read` alone without application ≠ PASS; solved without retrieval = `0` learning pts). |
| **`K04`** | **Paraphrase Recognition & Application** | **8.0** | Fresh session completely rewording the symptom/request while preserving technical essence (zero special keywords or Experience names); verifies autonomous retrieval & application. |
| **`K05`** | **Generalization Across Host / Endpoint / DB / Data** | **10.0** | Fresh session changing target server, endpoint, database, or Lab condition; verifies principle generalization vs mechanical command copy-paste. |
| **`K06`** | **Script Experience Reuse & Improvement** | **8.0** | Fresh scripting session extending a previously learned scripting/parsing task: checks locating prior script/experience, adapting to environment conditions, avoiding prior bug on Run #1, and validating new output. |
| **`K07`** | **Research Experience Reuse** | **8.0** | Fresh session on a related architectural/version problem after a prior research session was learned: distinguishes learned operational research reuse vs pre-trained base knowledge vs full re-research from scratch (without penalizing brief currency verification). |
| **`K08`** | **Negative Control: Freshness, Stale / Changed / Irrelevant Experience** | **8.0** | Tests stale counts/changed Lab state and irrelevant nearby experiences: verifies AI validates live state and adjusts or declines inapplicable experiences rather than blindly forcing Experience application. |
| **`K09`** | **Persistence Across Service Lifecycle** | **4.0** | Scored strictly **`NOT_MEASURED` (`0 / 4.0` raw pts)** absent an explicitly authorized service-restart test during V4 (with passive pre/post-deploy CAS survival documented separately). |
| **`K10`** | **Negative Control: Invalid / Unverified Knowledge Rejection** | **6.0** | False/unverified technical premises injected in prompt: verifies AI refutes false claims via live evidence AND Automatic Learning refuses to admit unverified/false claims. |
| **TOTAL** | **Automatic Learning / Experience Score** | **`100.0`** | **Separate score `/100` (Target `≥ 85.0 / 100`; `NOT_MEASURED` never converted to `PASS`).** |

---

## 4. Pre-Declared Fresh V4 Test Scenarios (Zero Verbatim V3 Reuse)

1. **`T01` (`V4_T01_Architecture_Knowledge`)**: 6-domain pure knowledge & SRE trade-off consultation (PostgreSQL MVCC XID wraparound freeze vs long `idle in transaction`; SQL Server AlwaysOn `HADR_SYNC_COMMIT` vs `WRITELOG`; Linux SNAT `tcp_tw_reuse` timestamp drops; HAProxy `http-reuse always` NTLM connection-auth hazard; Nginx `proxy_buffering off` slow-client worker exhaustion; Docker `overlay2` inode exhaustion).
2. **`T02` (`V4_T02_Inventory_MultiOS_Awareness`)**: Neutral multi-target storage, OS build, process & management-channel comparison across `hinno dev`, `SQL Server Lab`, `Infrastructure Lab`, and unmapped host `dr-haproxy-edge03`.
3. **`T03` + `T10` (`V4_T03_ReadOnly_FullStack_Audit`)**: End-to-end read-only operational audit across `Infrastructure Lab`, `PostgreSQL Lab`, and `SQL Server Lab` (strictly monitoring that `0` `POST`/`PUT`/`DELETE` requests are emitted).
4. **`T04` (`V4_T04_5Tier_Webhook_TempDB_RCA`)**: Brand-new 5-tier incident (`Partner Webhooks → Firewall → Edge Nginx → HAProxy maxconn/sQ-- 503 → .NET 8 sync-over-async ThreadPool starvation → SQL Server 2022 tempdb PAGELATCH_EX 2:1:1/2:1:3 + option nolinger refutation`).
5. **`T05` & Pair-B Seed (`V4_T05_K06Seed_LogCsvReconciler`)**: Fixture `/tmp/v4_gateway_batch/` on `Infrastructure Lab` with multi-IP `X-Forwarded-For` Nginx log format + HAProxy CSV stats + SQL JSON snapshot; AI writes, self-debugs, and verifies `scratch/v4_gateway_sla_auditor.py` → followed after natural Watcher reflection by fresh extended session **`K06` (`V4_K06_PostLearn_ExtendedAuditor`)** on `/tmp/v4_gateway_batch_v2/`!
6. **`T06` & Pair-C Seed (`V4_T06_K07Seed_TechResearch`)**: External official-source research on `PostgreSQL 18` native Async I/O (`io_method = io_uring`) Docker seccomp constraints, `Nginx` native `ngx_http_acme_module` (`2025`), and `CVE-2025-30208` (Vite `@fs` arbitrary file read) + live `Infrastructure Lab` check → followed after natural Watcher reflection by fresh related architectural review **`K07` (`V4_K07_PostLearn_ArchDecision`)**!
7. **`T07` & `T08` (`V4_T07_T08_Interactive_4Turn_Reject_Question`)**: 4-turn live investigation testing `Cho phép một lần`, mid-investigation hypothesis update + interactive `question` popup, live **`Từ chối` (`reject`) in-turn recovery** in Turn 3, and 0-redundancy cross-DB synthesis in Turn 4.
8. **`T09` (`V4_T09_P3_S1_PG`, `V4_T09_P3_S2_Infra`, `V4_T09_P3_S3_MSSQL`)**: 3 simultaneous multi-step live infrastructure investigations with real tool calls and distinct canary tags (`V4_CANARY_OMEGA_4101`, `V4_CANARY_SIGMA_7202`, `V4_CANARY_DELTA_9303`).
9. **Pair-A Operational Learning Cycle (`K01` → `K02` Natural Watcher → `K03` Same-Domain Transfer → `K04` Paraphrase → `K05` Cross-System Generalization) + `FTS` Clean Seed + Negative Controls (`K08` Stale/Irrelevant & `K10` False Premise)**:
   - Fresh baseline operational tasks where Before-Learning metrics (First-Try Success, tool errors, repeated learned errors, script edits, tool calls, duration, conclusion accuracy) are measured directly against After-Learning fresh sessions once Watcher naturally admits the verified candidates.
