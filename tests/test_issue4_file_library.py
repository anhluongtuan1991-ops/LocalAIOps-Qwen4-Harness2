"""Unit & HTTP integration tests for Issue #4 Native File Library & Artifact Catalog."""
from __future__ import annotations

import hashlib
import io
import json
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from runtime.file_library import (
    MAX_FILE_BYTES,
    FileLibraryStore,
    parse_multipart_form_data,
)
from runtime import web_server


def _make_minimal_docx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>",
        )
    return buf.getvalue()


def _make_minimal_xlsx(sheet_name: str, rows: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        row_xml = []
        for r_idx, row in enumerate(rows, start=1):
            cells = "".join(
                f'<c r="A{r_idx}" t="inlineStr"><is><t>{val}</t></is></c>'
                for val in row
            )
            row_xml.append(f'<row r="{r_idx}">{cells}</row>')
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"<sheetData>{''.join(row_xml)}</sheetData></worksheet>",
        )
    return buf.getvalue()


def _build_multipart(boundary: str, fields: dict[str, str], files: list[tuple[str, str, str, bytes]]) -> bytes:
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
        )
    for field_name, filename, ctype, data in files:
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode("utf-8")
            + data
            + b"\r\n"
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks)


def test_file_library_upload_preview_reuse_artifact_and_guards(tmp_path: Path) -> None:
    store = FileLibraryStore(tmp_path)
    sql_bytes = b"SELECT 1 AS ping;\r\n"
    utf16_bytes = "Tiếng Việt UTF-16".encode("utf-16")
    docx_bytes = _make_minimal_docx("Docx Canary Content")
    xlsx_bytes = _make_minimal_xlsx("Metrics", [["col1", "col2"], ["val1", "42"]])

    items, errs = store.save_uploaded_files(
        [
            {"filename": "../../evil/../../sp_orig.sql", "content_type": "text/plain", "data": sql_bytes},
            {"filename": "notes_utf16.txt", "content_type": "text/plain", "data": utf16_bytes},
            {"filename": "spec.docx", "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "data": docx_bytes},
            {"filename": "sheet.xlsx", "content_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "data": xlsx_bytes},
            {"filename": "too_big.bin", "content_type": "application/octet-stream", "data": b"x" * (MAX_FILE_BYTES + 1)},
        ],
        session_id="ses_test_1",
        session_title="Canary Test",
    )
    assert len(items) == 4
    assert len(errs) == 1
    assert errs[0]["error"] == "file_too_large"

    # Byte-for-byte integrity on SQL upload
    sql_item = items[0]
    assert sql_item["filename"] == "sp_orig.sql"
    assert sql_item["sha256"] == hashlib.sha256(sql_bytes).hexdigest()
    blob_path, _ = store.get_blob_info(sql_item["id"])  # type: ignore[misc]
    assert blob_path.read_bytes() == sql_bytes

    # Previews
    p_utf16 = store.preview_asset(items[1]["id"])
    assert p_utf16 is not None and "Tiếng Việt UTF-16" in p_utf16["content"]
    p_docx = store.preview_asset(items[2]["id"])
    assert p_docx is not None and p_docx["is_derivative"] is True and "Docx Canary Content" in p_docx["content"]
    p_xlsx = store.preview_asset(items[3]["id"])
    assert p_xlsx is not None and p_xlsx["is_derivative"] is True and "Metrics" in p_xlsx["content"] and "42" in p_xlsx["content"]

    # Reuse without duplicating blob
    reused = store.reuse_asset(sql_item["id"], session_id="ses_test_2", session_title="Session 2")
    assert reused is not None
    assert reused["source"] == "reused"
    assert len(store.list_files(session_id="ses_test_2")) == 1

    # Register AI artifact + forbidden guards
    out_file = store.portal_workspace / "sp_optimized.sql"
    out_file.write_text("CREATE OR ALTER PROCEDURE dbo.sp_test AS SELECT 1;", encoding="utf-8")
    art = store.register_artifact(workspace_path="sp_optimized.sql", session_id="ses_test_1")
    assert art["direction"] == "output"
    assert art["source"] == "ai_generated"

    with pytest.raises(ValueError, match="forbidden_workspace_path"):
        store.register_artifact(workspace_path="../../etc/passwd")

    secret_file = store.portal_workspace / ".env"
    secret_file.write_text("SECRET=123", encoding="utf-8")
    with pytest.raises(ValueError, match="forbidden_secret_artifact"):
        store.register_artifact(workspace_path=".env")


def test_http_multipart_upload_and_library_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lib = FileLibraryStore(tmp_path)
    monkeypatch.setattr(web_server, "FILE_LIBRARY", lib)
    monkeypatch.setattr(web_server, "_is_admin_mutation_allowed", lambda headers: (True, 200, {}))

    srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        boundary = "----Issue4Boundary123"
        payload = b"-- Fixed SP\nSELECT 42 AS ok;\n"
        body = _build_multipart(
            boundary,
            {"session_id": "ses_http_1", "session_title": "HTTP Test"},
            [("files", "check.sql", "text/plain", payload)],
        )
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/admin/upload",
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            assert resp.status == 200
            up = json.loads(resp.read().decode("utf-8"))
        assert up["ok"] is True
        fid = up["items"][0]["id"]

        # List
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/library/files?session_id=ses_http_1", timeout=5) as resp:
            lst = json.loads(resp.read().decode("utf-8"))
        assert len(lst["items"]) == 1

        # Download exact bytes
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/library/files/{fid}/download", timeout=5) as resp:
            dl = resp.read()
            assert resp.headers.get("X-Content-SHA256") == hashlib.sha256(payload).hexdigest()
        assert dl == payload

        # Preview paginated
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/library/files/{fid}/preview?offset=0&limit=10", timeout=5) as resp:
            prev = json.loads(resp.read().decode("utf-8"))
        assert prev["has_more"] is True
        assert prev["content"] == "-- Fixed S"

        # Delete
        del_req = urllib.request.Request(f"http://127.0.0.1:{port}/api/library/files/{fid}", method="DELETE")
        with urllib.request.urlopen(del_req, timeout=5) as resp:
            assert json.loads(resp.read().decode("utf-8"))["ok"] is True
    finally:
        srv.shutdown()
        srv.server_close()
