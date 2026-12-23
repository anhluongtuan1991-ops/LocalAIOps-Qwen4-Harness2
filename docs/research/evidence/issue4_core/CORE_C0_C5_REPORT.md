# Issue #4 — Agent Core C0–C5 Completion Report

- **Branch:** `feature/issue-4-native-files` (base `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Status:** `QA_REVIEW — JOINT CORE+UI E2E`
- **Production Integrity:** `10.176.69.41` Production (`256K / Parallel=3 / P5000 Helper AUTO` on `:8080`, Portal Live `:18000` at `56ad621`, `harness2/` 39/39 files) remained **100% untouched** during all staging/testing.

## 1. Gate Summary

| Gate | Scope | Result | Key Evidence |
| :--- | :--- | :--- | :--- |
| **C0** | Core-UI Contract `v1.0.0` | **DONE** (`832ba1b`) | `docs/contracts/ISSUE4_FILE_ARTIFACT_SQL_CONTRACT_v1.md`, confirmed by Agent UI (`6d911ba`) |
| **C1–C2** | `runtime/file_library.py` + `runtime/web_server.py` | **PASS** | SQLite `file_library.db`, `.attachments`/`.artifacts`, SHA-256 byte integrity, 25 MiB/file & 100 MiB/session quotas, `reuse` without byte duplication, `pdftotext`/`pdfinfo`, `PIL` image, stdlib `zipfile`+`xml` DOCX/XLSX, UTF-16 BOM, traversal/secret guards |
| **C3** | `runtime/inventory.py` + `runtime/sql_safety.py` | **PASS** (`96de58d`) | MS SQL `pytds` `cur.nextset()` multi-resultset, typed `None` (not `"NULL"`), TDS `cur.messages` (`STATISTICS IO`/`TIME`), `SET SHOWPLAN_XML ON`, `SET STATISTICS XML ON`, PG `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)`, single-DB procedural `EXEC`/`CREATE PROCEDURE` in `exec_db_write` (cross-DB still blocked) |
| **C4** | Autonomous Lab SP Optimization (`ep_0e752282` `OpsLabDB`) | **PASS** | AI Local (`Qwen4-35B-A3B-Compact` via OpenCode Native) inspected `dbo.lab_issue4_orders` (10,000 rows) and authored `dbo.usp_lab_issue4_order_report_v2` (`c4_artifacts/sp_optimized.sql`) with **0 schema/index changes** and **100% 3-case exact row-by-row parity** |
| **C5** | Staging HTTP E2E (`127.0.0.1:18001` on `10.176.69.41`) | **PASS** | Real multipart `POST /api/admin/upload`, `POST /api/library/reuse`, `GET /download` (SHA-256 match), `GET /preview` (PDF derivative), `POST /api/library/artifacts`, `GET /api/library/files` |

## 2. Gate C4 Live SQL Server (`OpsLabDB` `ep_0e752282`) Measurements

- **Target SP:** `dbo.usp_lab_issue4_order_report` vs AI-authored `dbo.usp_lab_issue4_order_report_v2` (`c4_artifacts/sp_optimized.sql`)
- **3-Case Output Parity (`exact_match`):**
  - `@Year=2025, @Month=6, @CustomerPrefix='CUST01'`: `orig_rows=90`, `v2_rows=90`, `exact_match=True`
  - `@Year=2025, @Month=6, @CustomerPrefix=NULL`: `orig_rows=200`, `v2_rows=200`, `exact_match=True`
  - `@Year=2020, @Month=1, @CustomerPrefix=NULL`: `orig_rows=0`, `v2_rows=0`, `exact_match=True`
- **Actual Execution Plan & `STATISTICS IO/TIME` (`@CustomerPrefix='CUST01'`):**
  - **Baseline:** `logical reads 77`, `CPU time = 7 ms`, `elapsed time = 12 ms`, Actual Showplan XML `18,449` bytes (`c4_artifacts/baseline_plan.sqlplan`).
  - **Optimized (`_v2`):** `logical reads 96`, `CPU time = 11 ms`, `elapsed time = 12 ms`, Actual Showplan XML `18,227` bytes (`c4_artifacts/optimized_plan.sqlplan`).
  - **Honest Technical Note:** `_v2` eliminated `YEAR()/MONTH()` and the correlated scalar subquery while preserving exact `NULL` and boundary semantics. On this 10,000-row (~60-page) table, SQL Server chose a Hash Match + Index Scan on `IX_lab_issue4_orders_date` for `_v2` (without `OPTION (RECOMPILE)` on local `@from`/`@to` variables), resulting in 96 vs 77 logical reads at 10K scale.

## 3. Cutover Note for Live `:8443` Deployment (Requires Owner Approval)
When Owner approves deploying `feature/issue-4-native-files` + `feature/issue-4-file-ui` to `:18000` / `:8443`, `/etc/nginx/sites-enabled/aiops-portal.conf` needs allowlist entries for:
- `POST /api/admin/upload` (with `client_max_body_size 32m;`)
- `/api/library/` (`GET /api/library/files`, `POST /api/library/upload`, `POST /api/library/reuse`, `POST /api/library/artifacts`, `GET /api/library/files/<id>/download`, `GET /api/library/files/<id>/preview`, `DELETE /api/library/files/<id>`)
