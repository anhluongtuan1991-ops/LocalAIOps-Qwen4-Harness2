# CORE ROOT CAUSE REMEDIATION & AUTOMATIC LEARNING REPORT (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Deployed Code SHA (`10.176.69.41:/data/aiops-qwen4/app`):** `b2fa41173f3b164a3c6d9037c04c7ebfb6a2a66e`
- **Model & Hardware Invariant:** `qwen4-35b-a3b-compact`, Strata `:8080`, `max-context 262144` (`output: 16384`, usable input `245760`), `Parallel=3`, `Quadro P5000 Helper=AUTO`, `harness2/` upstream preserved (`39/39` core files untouched), `Teacher MCP OFF`, `AOOTA OFF`, `auto_promote: false`.
- **Evidence Directory:** `docs/research/evidence/v3_core_learning/`

---

## 1. Workstream A — Runtime Remediation (`A01`–`A05`, `Parallel=3`)

| ID | Root Cause & File:Line | Fix & Assertions | Live Raw Evidence | Status |
|---|---|---|---|---|
| **A01** | `get_endpoint_policy` (`runtime/inventory.py:601-612`) conflated `read_allowed` with SQL pilot policy (`False` for SSH/HTTP). `classify_ssh_readonly_command` (`runtime/inventory.py:796-890`) allowed `env`, `tail -f`, `sed -f`/`w`, `awk system/getline/>`, `find -fprint`, `curl -o/-K`. | Set `read_allowed = enabled` for `SSH`/`HTTP`/`HTTPS`; hardened `classify_ssh_readonly_command`; `exec_ssh_read` enforces `read_allowed` + `protocol == "SSH"`. Verified by `test_v2_remediation.py` (20+ negative/positive vectors). | `a04_a05_long_tech_rca.json` (`ssh_read` x4 `completed`), `p3_active_concurrent.json` | **PASS** |
| **A02** | `verify_sql_database_scope` (`runtime/sql_safety.py:132-160`) fell back to `trees = []` on `sqlglot.ParseError` whenever `allow_procedural=True`, letting malformed `"SELECT ((( FROM"` pass (`test_sql_native_permission.py:146`). | Procedural fallback now requires balanced `()`/`[]` AND recognized procedural/DDL keyword (`DECLARE`, `CREATE/ALTER PROC...`, `BEGIN`, `EXEC`, etc.). Fixed `MagicMock` `nextset.return_value = False` in `test_sql_native_permission.py:109`. | `pytest` (`test_v2_remediation.py` + `test_sql_native_permission.py` + `test_blackbox_remediation.py` + `test_runtime_and_harness2.py`: **22/22 PASSED**) | **PASS** |
| **A03** | `runtime/harness_adapter.py:208-246` hardcoded `262144` instead of reading Strata's configured context. | Added `_resolve_strata_runtime_context` via `AIOPS_STRATA_CONTEXT` / `http://127.0.0.1:8080/v1/models` (`262144` context, `16384` output reserve, `245760` usable input). Note: `Parallel=3` shares Strata KV/conversation cache budget rather than 3x256K full resident simultaneously. | `c02_prompt_audit.json` (`context: 262144`, `output: 16384`, baseline prompt `19,719` tokens) | **PASS** |
| **A04** | Earlier `l3_def05_reject` mojibake (`HÃ£y cháº¡y`) was caused by Windows PowerShell 5.1 `Get-Content -Raw` (default ANSI/CP1252) corrupting UTF-8 before `ssh`. Occasional Han tokens (`映射`) stem from `Qwen4` multilingual priors. | Used binary-exact `scp` UTF-8 transfer (`run_v3_verification.py`). Long technical Vietnamese RCA (`a04_a05_long_tech_rca.json`, `134.79s`) had `0` mojibake and only `1` Han word (`映射`), zero regex post-processing. | `a04_a05_long_tech_rca.json` (`sid: ses_d5a724fc4ffexUr91WSbnDt2gs`) | **PASS** (0 mojibake; 1 Han prior token noted honestly) |
| **A05** | Verify tool-error adaptation, post-`reject` continuation, and evidence-grounded RCA on fresh unseen scenarios. | Ran fresh PG table/vacuum + HAProxy config/listener RCA (`ses_d5a724fc4ffexUr91WSbnDt2gs`, invoked `skill`, `db_read`, `ssh_read`) and clean UTF-8 reject continuation (`ses_d5a70411cffeUh43GG5GcAiwoA`, `finish=stop`). | `a04_a05_long_tech_rca.json`, `a05_reject_clean.json` | **PASS** |
| **Parallel=3** | Verify 3 **new actively streaming** sessions simultaneously. | Launched 3 concurrent sessions (`ses_d5a6fbc8cffenTBVmgmScFxEs6`, `ses_d5a6fbc87ffe7VSOzh4Bt8MulZ`, `ses_d5a6fbc79ffeWkX5qXGos2keTX`) while polling `127.0.0.1:8080/metrics`. Measured `live.running == 3` simultaneously; all 3 finished `stop` in `62.38s`, `56.79s`, `61.35s`. | `p3_active_concurrent.json` | **PASS** |

---

## 2. Workstream B — Automatic Learning (`B01`–`B03`, `K01`–`K10`)

### 2.1. Architecture & Policy for Owner Approval (`runtime/auto_learning.py`, `runtime/web_server.py`)
- **Upstream Preservation:** `harness2/` (39/39 core files) untouched; `POST /api/sessions/{id}/reflect` continues to return **HTTP 501 `NATIVE_INCOMPATIBLE`** (`web_server.py:1567-1583`).
- **Automatic Post-Session Reflection (`_auto_learning_watcher` + `POST /api/learning/sessions/{id}/reflect-candidate`):**
  - Automatically analyzes completed `portal_live` sessions (`finish == "stop"`, `>= 1` verified tool call; excludes trivial 0-tool chats) into **7 categories** (`first_try_success`, `error_self_corrected`, `script_debug_success`, `verified_research`, `incident_rca`, `sql_optimization`, `operational_experience`).
  - Separates `generalized_lesson` + `applicability_conditions` from `ephemeral_metrics` (timestamps/PIDs/volatile counts).
  - Performs provenance hashing (`raw_trace_sha256` + artifact `sha256`), validation (`validate_learning_candidate`), deduplication & versioning (`v1 -> v2`, `supersedes`), and staleness flagging (`stale_flag=True` on superseded entries).
- **Controlled Admission Policy (Submitted for Owner Approval):**
  - All extracted candidates enter **`CANDIDATE_PENDING_REVIEW`** (`auto_promote: false`, `requires_owner_admission: true`).
  - Production `harness_library/aiops/` is NEVER mutated automatically. Admission requires `POST /api/learning/candidates/{id}/review` (`action: "admit"`) with `expected_sha256` verification behind existing Nginx `:8443` admin token (`/etc/nginx/sites-enabled/aiops-portal.conf`).

### 2.2. K01–K10 Honest Verification Results (`b03_neutral_portal.json`, `b03_k_rephrased_transfer.json`)
- **Live Server State:** `GET https://10.176.69.41:8443/api/learning/status` -> `200 OK`, `auto_reflection_enabled: true`, `auto_promote: false`, `total_candidates: 20`, `stale_candidates: 2`, `reflected_sessions_count: 25`.
- **Extracted Artifact Example:** `auto_82a982aa77` from `ses_d5a724fc4ffexUr91WSbnDt2gs`, `sha256: 62ccea160d7c68dab338859d0133c7b893e1372924346f790776a90e539ea286`, isolated admission `iso_admitted: true`.

| K-Case | Description | Result | Evidence / Honest Note |
|---|---|---|---|
| **K01** | First-try success extraction | **PASS** | `test_auto_learning.py::test_auto_learning_all_7_categories_detected` + live watcher (`25` sessions reflected) |
| **K02** | Error -> self-correct extraction | **PASS** | `test_auto_learning.py` (`error_self_corrected`, `auto_promoted: false`) |
| **K03** | Script debug -> success extraction | **PASS** | `test_auto_learning.py` (`script_debug_success`) |
| **K04** | Verified research / SQL opt / RCA extraction | **PASS** | `auto_82a982aa77` extracted from `ses_d5a724fc4ffexUr91WSbnDt2gs` (`incident_rca`, `200 OK`) |
| **K05** | Validation, Dedup, Versioning & Staleness | **PASS** | `test_auto_learning.py` + live `stale_candidates: 2` |
| **K06** | Controlled Admission (SHA-256 verified) | **PASS** | `iso_admitted: true` (`b03_k_rephrased_transfer.json`) + `SHA256_MISMATCH` negative test |
| **K07** | Autonomous retrieval under **neutral prompt** (no hint to read Experience) | **PARTIAL** | `b03_neutral_portal.json` (`ssh_read`/`db_read` solved task cleanly, `0` unprompted `read` on `INDEX.md`) |
| **K08** | Rephrased neutral prompt | **PARTIAL** | `b03_k_rephrased_transfer.json` (`rephrased` solved via `db_read` x3 without reading `EXPERIENCE.md`) |
| **K09** | Cross-environment transfer (PG -> MSSQL) | **PARTIAL** | `b03_k_rephrased_transfer.json` (`transfer` solved via `db_read` x6 on `ep_0e752282` without reading `EXPERIENCE.md`) |
| **K10** | Production auto-admission activation | **BLOCKED** | Intentionally held `auto_promote: false` pending Owner approval of Admission Policy |

---

## 3. API Contract for Frontend (`Issue #2`, Live on `:8443` & `:18000`)
- `GET /api/learning/status` — lifecycle flags, `live_reflect_501_preserved`, candidate counts, admission policy.
- `GET /api/learning/candidates[?status=...]` — candidate list with `candidate_id`, `session_id`, `category`, `provenance`, `validation_status`, `dedup_status`, `version`, `stale_flag`, `sha256`, `admission_status`, `artifact_path`.
- `GET /api/learning/retrieval-evidence` — actual OpenCode `read` tool traces targeting `INDEX.md` / `EXPERIENCE.md`.
- `POST /api/learning/sessions/{session_id}/reflect-candidate` — manual trigger to extract `CANDIDATE_PENDING_REVIEW` (never mutates `/api/sessions/{id}/reflect` which stays `501`).
- `POST /api/learning/candidates/{candidate_id}/review` — Owner `admit` / `reject` / `mark_stale` with `expected_sha256` (protected by Nginx `:8443` admin token).

**Handover State:** `QA_REVIEW` (awaiting Independent QA audit and Owner decision on Production Admission Policy).
