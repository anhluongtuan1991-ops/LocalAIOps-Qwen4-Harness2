# V5 FINAL CORRECTIVE REMEDIATION REPORT (`QA_REVIEW`)

- **Repository:** `anhluongtuan1991-ops/LocalAIOps-Qwen4-Harness2`
- **Branch:** `release/k3-go-live`
- **Deployed Code SHA (`10.176.69.41:/data/aiops-qwen4/app`):** `4ef76aa1b70225c84584ba35485237dec85d84f8`
- **Baseline Before Remediation:** `ab04c8189b438ffa33cb1fd5adb7e74804da52fd`
- **Production Automatic Reflection Flag:** `AIOPS_AUTO_LEARNING_REFLECTION=0` (`auto_promote: false`, pending Owner activation)
- **Invariants Preserved:** `qwen4-35b-a3b-compact`, Strata `:8080`, `262144` / `Parallel=3` / `P5000 AUTO`, `harness2/` (`39/39` upstream core intact), `HTTP 501` preserved on `/api/sessions/{id}/reflect`, `Teacher MCP OFF`, 21 quarantined candidates preserved (`FAILED_UNKNOWN`).
- **Evidence Directory:** `docs/research/evidence/v6_final_remediation/`

---

## 1. Production Source & Call Chain Audit (Semantic Hard-Code Elimination)

| Component / Path | Responsibility | Previous Defect (`ab04c818`) | Remediation (`4ef76aa1`) |
|---|---|---|---|
| `runtime/auto_learning.py:1067-1131` | Knowledge Retrieval & Application Audit | `applied = subsequent_completed > 0 and has_final_stop` (false `APPLIED` heuristic) | Removed heuristic completely. `collect_opencode_retrieval_evidence` returns `application_status: "UNKNOWN"` unless Model-driven `assess_knowledge_application` evaluates lesson-to-action/result evidence. |
| `runtime/auto_learning.py:193-260` | Lossless Chunking & Reconstruction | Single oversized part (`len(parts) == 1`) exceeding `max_chunk_chars` was not split | Added `field_slice` lossless splitting + `reconstruct_lossless_trace(chunks)` verified byte-for-byte in unit tests. |
| `runtime/auto_learning.py:390-445` | Knowledge Verification (`V5-05`) | Could mark `knowledge_verified=true` without separating hypotheses | Requires `verified_claims`, `hypotheses_or_recommendations`, and `unresolved_factual_claims`; non-empty `unresolved_factual_claims` forces `knowledge_verified=False`. |
| `runtime/auto_learning.py:670-780` | Transactional Admission & Supersession | Checked in `ab04c818` | Verified with `monkeypatch` failure-injection (`ADMISSION_ROLLBACK`) preserving `INDEX.md` and old `ADMITTED` entry intact. |

*(Deterministic permission/AST/command-allowlist/schema/SHA-256 controls in `sql_safety.py`, `inventory.py`, `harness_adapter.py`, and `web_server.py` are technical security/protocol boundaries, not semantic AI reasoning substitutes.)*

---

## 2. Unit, Failure-Injection & Negative Tests (`30/30 PASSED`)
- `pytest` across `tests/test_auto_learning.py`, `test_v2_remediation.py`, `test_sql_native_permission.py`, `test_issue4_sql_evidence.py`, `test_blackbox_remediation.py`, `test_runtime_and_harness2.py`: **30 passed in 15.02s**.
- Includes:
  - `test_single_oversized_part_lossless_reconstruction_and_application_assessment` (byte-for-byte reconstruction of 250-line oversized tool output, `NOT_APPLIED` for unrelated `date`, `APPLIED` for 0-tool conceptual reasoning).
  - `test_admission_failure_injection_rollback_preserves_old_entry` (`OSError` injected on `INDEX.md` replace -> `ADMISSION_ROLLBACK`, old `INDEX.md` & `ADMITTED` entry preserved).

---

## 3. Real Model-Driven Behavioral A/B & Application Assessment (`v6_k_ab_summary.json`)
- **Admitted Candidate (Isolated `/tmp/v6_ws_post`):** `auto_4d4160f7d8` (`sha256: 529628346495c58a34343d9ca6ecb955b6773ddd38fbe30c27d1f1731d9d524a`), extracted & self-corrected from `ses_v5_long_tail` (`3/3` lossless chunks).
- **Neutral Paraphrase Session (`ses_d59ca6bb5ffe9kt0L5xfRSONBs`, NO prompt hint to read Experience):**
  - AI **autonomously** discovered `/tmp/v6_ws_post/experiences/INDEX.md` (`INDEX_DISCOVERED`, `msg_2a6359462001D9Zm8yhk38DiRo`) and retrieved `auto_4d4160f7d8/EXPERIENCE.md` (`EXPERIENCE_READ`, `msg_2a636dd550010k0rsNDaaKH2j0`).
- **Model Application Assessment (`assess_knowledge_application` via Strata `qwen4-35b-a3b-compact`):**
  - `post_conceptual` (0-tool conceptual question): **`APPLIED`** (`demonstrated_benefit: true`, `request_id: chatcmpl-b35a5d6269fe4bf7974b977e`).
  - `negative_unrelated_app` (read `EXPERIENCE.md`, ran `date`): **`NOT_APPLIED`** (`demonstrated_benefit: false`, `request_id: chatcmpl-2457b599b18c4d3eaf98e633`).
  - `post_neutral` (timed out at 180s mid-probe before closing answer): **`UNKNOWN`** (`request_id: chatcmpl-cd644f08d994441c864b4171`), proving it does NOT fabricate `APPLIED`.
- **Known Observation:** OpenCode's `read` tool wraps file content in `<file>` + line-number prefixes, so `read_content_sha256` (hash of tool output) differs from `current_disk_sha256` (hash of raw disk bytes).

---

## 4. K01–K10 Status Summary (Honest Assessment)
- **K01–K06 (First-try skip / Error & Long-tail Self-Correction / Verification / Dedup / Hash-bound Admission & Rollback):** **PASS** (backed by real Strata invocations & 30/30 tests).
- **K07–K08 (Fresh Neutral / Paraphrased Autonomous Retrieval & Conceptual Application):** **PASS** for autonomous retrieval (`ses_d59ca6bb5ffe9kt0L5xfRSONBs`) and 0-tool conceptual `APPLIED` (`chatcmpl-b35a5d6269fe4bf7974b977e`); `post_neutral` (`180s` timeout) reported honestly as **`UNKNOWN`**.
- **K09 (Changed facts / Stale exclusion & Negative controls):** **PASS** (`NOT_APPLIED` on unrelated tool, `STALE` removed from `INDEX.md`).
- **K10 (Production Activation):** **BLOCKED** pending Owner approval (`AIOPS_AUTO_LEARNING_REFLECTION=0`, `auto_promote: false`).

**Handover State:** `QA_REVIEW`
