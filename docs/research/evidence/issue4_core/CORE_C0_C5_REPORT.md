# Issue #4 — Joint Core+UI Remediation & Staging E2E Report (I4-01 .. I4-08)

- **Core Branch / Base:** `feature/issue-4-native-files` (from `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Paired UI Branch / SHA:** `feature/issue-4-file-ui` (`24479ca42801c03eb5b7bc11b123440958cef705`)
- **Status:** `QA_REVIEW — JOINT CORE+UI E2E`
- **Production Integrity:** `10.176.69.41` Production (`256K / Parallel=3 / P5000 Helper AUTO` on `:8080`, Portal Live `:18000` at `56ad621`, `harness2/` 39/39 files) remained **100% untouched**.

## 1. Remediation Matrix (I4-01 .. I4-08)

| ID | Resolution & Verification | Evidence |
| :--- | :--- | :--- |
| **I4-01** | Replaced `os.link` with `shutil.copyfile` (`_copy_to_workspace`) and marked immutable blobs `0444`. In-place workspace edits no longer alter original blob or download SHA-256. | `runtime/file_library.py`, `tests/test_issue4_file_library.py` (`AếB😀C` test) |
| **I4-02** | Verified real Browser (`24479ca` live-mode bundle) -> HTTP/2 TLS proxy -> `POST /api/admin/upload` (`X-Admin-Token`) -> `POST /api/opencode/session/<id>/prompt_async` sending native `FilePartInput` (`type: "file"`, `url: "file://..."`), and OpenCode `:4096` natively invoking `Read` on the staged `.attachments/...` file. | `joint_e2e_trace.json`, `joint_e2e_opencode_parts.json`, `joint_e2e_desktop.png` |
| **I4-03** | Implemented `FileLibraryStore.sync_session_artifacts` (read-only `opencode-local.db` scan of completed `write`/`edit`/`bash` tool parts), auto-invoked on `GET /api/library/files?session_id=<oc_sid>` and `POST /api/library/sessions/<oc_sid>/sync-artifacts`. Verified real AI `write` after UI Native Permission click (`Cho phép một lần`) auto-registered `art_a1b6d9a1c5c5` with exact `(session_id, message_id, part_id)`. | `runtime/file_library.py`, `runtime/web_server.py`, `joint_e2e_trace.json` |
| **I4-04** | Fixed `list_files(session_id=...)` to return link `session_id`, `source='reused'`, and `direction` from `session_asset_links`. Fixed text/derivative preview pagination (`_build_text_preview_response`) to slice on character boundaries (`next_offset`, `total_chars`), eliminating UTF-8 split corruption (`Aế` + `B😀C` == `AếB😀C`). | `runtime/file_library.py`, `tests/test_issue4_file_library.py`, `joint_e2e_trace.json` |
| **I4-06** | Preserved exact `Decimal` strings in `_json_safe_cell`; captured all `plans_xml` (`plan_count`, `plans[]`) without overwriting; read `pytds` `cur.messages` once after `nextset()` without deduplicating repeated statements' messages; stripped SQL comments and blocked dynamic SQL (`EXEC(...)`/`sp_executesql`) in `allow_procedural`. | `runtime/inventory.py`, `runtime/sql_safety.py`, `tests/test_issue4_sql_evidence.py` |
| **I4-07** | AI Local (`Qwen4-35B-A3B-Compact`) autonomously re-checked `v1` (77 reads) vs `v2` (96 reads), identified the open-ended `(@to IS NULL OR o.OrderDate < @to)` Index Seek cause (43 reads vs 5 reads closed range), authored `dbo.usp_lab_issue4_order_report_v3` using `EOMONTH(@from)` (`i4_07_artifacts/sp_final.sql`), and verified 7-case exact parity (`ALL CASES IDENTICAL: True`) with **77 -> 58 logical reads (-24.7% vs `v1`, -39.6% vs `v2`)**. | `i4_07_artifacts/sp_final.sql`, `i4_07_artifacts/reconcile_and_perf.py` |
| **I4-08** | Replaced mock/loopback-only proof with real Browser -> HTTP/2 TLS (`X-Admin-Token` ingress) -> `:18001` Core -> `:4096` OpenCode -> Qwen4 -> Native Permission -> `write` -> `sync_session_artifacts` -> Download SHA-256 / UTF-8 Preview / Reuse E2E. | `tests/e2e/verify_joint_e2e_staging.mjs`, `joint_e2e_trace.json`, `joint_e2e_opencode_parts.json` |

## 2. Gate I4-07 Real Measurements (`OpsLabDB` `ep_0e752282`, 3 runs per SP)
- `v1` (original): `reads=77, scans=2, cpu=(6,6,10)ms, elapsed=(10,12,11)ms`
- `v2` (open-ended range): `reads=96, scans=2, cpu=(13,18,18)ms, elapsed=(19,19,19)ms`
- `v3` (`EOMONTH(@from)` closed range): `reads=58, scans=2, cpu=(8,10,9)ms, elapsed=(12,11,11)ms`
- 7-case typed row-by-row parity (`CUST01`, `NULL` prefix, `2020-01` empty, `2020-01` NULL, `2025-12` edge, `9999-12` overflow edge, `NULL` params): **7/7 `EXACT MATCH: True`**.
