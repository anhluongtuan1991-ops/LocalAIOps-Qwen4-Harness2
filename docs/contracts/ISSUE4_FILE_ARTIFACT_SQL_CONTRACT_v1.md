# Issue #4 Core-UI Contract (`v1.0.0`) — Native File Attachments, Artifact Library & SQL Evidence

- **Branch:** `feature/issue-4-native-files` (base `main` `56ad621af3ef1cbc2d338b1eb1d1263dd3dc9348`)
- **Contract Version:** `1.0.0`
- **Status:** `C0_PROPOSED_FOR_UI_WIRING`

## 1. OpenCode `v1.14.18` Native Audit Summary
- `PromptInput.parts` (`session/prompt.ts:1742`) natively supports `FilePartInput` (`{ type: "file", mime, filename?, url }`).
- Installed runtime tools on `10.176.69.41`: `pytds` (MS SQL), `pg8000` (PostgreSQL), `PIL` (images), `/usr/bin/pdftotext` + `/usr/bin/pdfinfo` (PDF), `/usr/bin/unzip` + Python stdlib `zipfile`/`xml` (DOCX/XLSX).
- Existing `GET /api/files/<rel>` (`runtime/web_server.py:569`) serves files contained in `DEFAULT_DATA_DIR / "workspace"`.

## 2. File & Artifact Library API (`:18000` / Nginx `/api/...`)

### 2.1. `POST /api/admin/upload` (alias `POST /api/library/upload`)
- **Request:** `multipart/form-data` with one or more `files` parts, optional form fields `session_id`, `session_title`.
- **Quota:** `MAX_FILE_BYTES = 26214400` (25 MiB/file), `MAX_SESSION_BYTES = 104857600` (100 MiB/session).
- **Response (`200 OK`, or `400`/`413` with per-file `errors`):**
```json
{
  "ok": true,
  "contract_version": "1.0.0",
  "items": [
    {
      "id": "file_a1b2c3d4e5f6",
      "session_id": "ses_123",
      "session_title": "Debug SP",
      "message_id": null,
      "part_id": null,
      "filename": "sp_orig.sql",
      "mime_type": "text/plain",
      "extension": ".sql",
      "size_bytes": 4096,
      "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      "direction": "input",
      "source": "owner_upload",
      "status": "ready",
      "created_at": "2026-12-23T02:30:00Z",
      "preview_kind": "text",
      "workspace_path": ".attachments/file_a1b2c3d4e5f6_sp_orig.sql",
      "download_url": "/api/library/files/file_a1b2c3d4e5f6/download",
      "preview_url": "/api/library/files/file_a1b2c3d4e5f6/preview",
      "opencode_file_part": {
        "type": "file",
        "mime": "text/plain",
        "filename": "sp_orig.sql",
        "url": "file:///data/aiops-qwen4/workspace/portal_live/.attachments/file_a1b2c3d4e5f6_sp_orig.sql"
      }
    }
  ],
  "errors": []
}
```

### 2.2. `GET /api/library/files`
- **Query:** `?session_id=<sid>&direction=input|output&q=<search>`
- **Response (`200 OK`):**
```json
{
  "ok": true,
  "contract_version": "1.0.0",
  "core_contract_ready": true,
  "is_mock": false,
  "items": []
}
```

### 2.3. `POST /api/library/reuse`
- **Request:** `{ "asset_id": "file_...", "session_id": "ses_...", "session_title": "..." }`
- **Behavior:** Creates a `session_asset_links` reference (`source: "reused"`) **without duplicating bytes** on disk. Returns `{ "ok": true, "item": { ... } }`.

### 2.4. `POST /api/library/artifacts` (Register AI-generated workspace artifact)
- **Request:** `{ "session_id": "ses_...", "message_id": "msg_...", "workspace_path": "...", "filename": "..." }`
- **Behavior:** Validates path containment inside managed workspace (no traversal, no secrets), computes raw SHA-256 + byte length, registers `direction: "output"`, `source: "ai_generated"`, returns `{ "ok": true, "item": { ... } }`.

### 2.5. `GET /api/library/files/<asset_id>/download`
- Streams **exact original bytes** (`Content-Disposition: attachment`, `X-Content-SHA256: <sha256>`).

### 2.6. `GET /api/library/files/<asset_id>/preview?offset=0&limit=65536`
- Returns `{ "ok": true, "id": "...", "preview_kind": "text|image|binary", "is_derivative": false, "content": "...", "offset": 0, "limit": 65536, "total_bytes": 4096, "has_more": false, "sha256": "..." }`.
- For PDF/DOCX/XLSX, returns extracted text derivative (`is_derivative: true`) while preserving original bytes for download.

## 3. SQL Measurement Contract (`runtime/inventory.py`)
- **MS SQL (`pytds`):** Iterates `cur.nextset()` for **all** resultsets (`result_sets: [{ columns, column_types, rows, row_count, truncated }]`), preserves typed `NULL` (`None` vs `"NULL"`), captures TDS `info_messages` (`STATISTICS IO`, `STATISTICS TIME`, `PRINT`), and supports Estimated (`SET SHOWPLAN_XML ON`) & Actual (`SET STATISTICS XML ON`) Showplan XML with session setting restoration.
- **PostgreSQL (`pg8000`):** Supports `EXPLAIN (FORMAT JSON)` and `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` returning structured JSON plan + timing/buffers.
