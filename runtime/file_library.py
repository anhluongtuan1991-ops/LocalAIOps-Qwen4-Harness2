"""Native File Attachment & Artifact Library for LocalAIOps-Qwen4-Harness2 (Issue #4)."""
from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import uuid
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default as email_default_policy
from pathlib import Path
from typing import Any

CONTRACT_VERSION = "1.0.0"
MAX_FILE_BYTES = 26_214_400  # 25 MiB
MAX_SESSION_BYTES = 104_857_600  # 100 MiB

_TEXT_EXTENSIONS = {
    ".txt", ".log", ".sql", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".sqlplan",
    ".md", ".markdown", ".yaml", ".yml", ".ini", ".conf", ".cfg", ".sh", ".ps1",
    ".py", ".ts", ".tsx", ".js", ".jsx", ".html", ".css", ".diff", ".patch",
}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
_DOC_EXTENSIONS = {".pdf", ".docx", ".xlsx"}

_FORBIDDEN_ARTIFACT_NAMES = {
    ".env", "inventory.db", "file_library.db", "opencode-local.db",
    "id_rsa", "id_ed25519", "credentials.json",
}
_FORBIDDEN_ARTIFACT_SUFFIXES = (".pem", ".key", ".pfx", ".p12")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_filename(raw_name: str) -> str:
    base = Path(str(raw_name or "").replace("\\", "/")).name
    base = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    base = re.sub(r"[^A-Za-z0-9._\-\u00C0-\u1EF9 ]+", "_", base)
    base = base.strip(". ") or "attachment.bin"
    if len(base) > 160:
        stem = Path(base).stem[:120]
        ext = Path(base).suffix[:20]
        base = f"{stem}{ext}"
    return base


def _guess_mime_and_preview_kind(filename: str, declared_mime: str | None = None) -> tuple[str, str, str]:
    ext = Path(filename).suffix.lower()
    mime = (declared_mime or "").split(";")[0].strip().lower()
    if not mime or mime == "application/octet-stream":
        guessed, _ = mimetypes.guess_type(filename)
        if ext == ".sqlplan":
            mime = "application/xml"
        elif ext in (".sql", ".log", ".md", ".yaml", ".yml"):
            mime = "text/plain"
        elif guessed:
            mime = guessed
        else:
            mime = "application/octet-stream"

    if ext in _IMAGE_EXTENSIONS or mime.startswith("image/"):
        return mime, ext, "image"
    if ext in _TEXT_EXTENSIONS or ext in _DOC_EXTENSIONS or mime.startswith("text/") or mime in ("application/json", "application/xml", "application/sql"):
        return mime, ext, "text"
    return mime, ext, "binary"


def parse_multipart_form_data(content_type: str, body: bytes) -> tuple[dict[str, str], list[dict[str, Any]]]:
    """Parse multipart/form-data cleanly using stdlib email.parser (Python 3.10-3.14+)."""
    if not content_type or "multipart/form-data" not in content_type.lower():
        raise ValueError("Content-Type must be multipart/form-data")
    raw_msg = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        + body
    )
    msg = BytesParser(policy=email_default_policy).parsebytes(raw_msg)
    if not msg.is_multipart():
        raise ValueError("Invalid multipart payload")

    fields: dict[str, str] = {}
    files: list[dict[str, Any]] = []
    for part in msg.iter_parts():
        disp = part.get("Content-Disposition", "")
        if not disp:
            continue
        field_name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename is not None:
            files.append(
                {
                    "field": field_name or "files",
                    "filename": filename,
                    "content_type": part.get_content_type() or "application/octet-stream",
                    "data": payload,
                }
            )
        elif field_name:
            fields[str(field_name)] = payload.decode("utf-8", errors="replace")
    return fields, files


def _decode_text_bytes(raw: bytes) -> tuple[str, str]:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def _extract_docx_text(blob_path: Path) -> str:
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines: list[str] = []
    with zipfile.ZipFile(blob_path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        root = ET.fromstring(zf.read("word/document.xml"))
        for p in root.findall(".//w:p", ns):
            texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
            if texts:
                lines.append("".join(texts))
    return "\n".join(lines)


def _extract_xlsx_text(blob_path: Path) -> str:
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns = {"s": ns_main}
    out_lines: list[str] = []
    with zipfile.ZipFile(blob_path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot.findall("s:si", ns):
                parts = [t.text or "" for t in si.findall(".//s:t", ns)]
                shared.append("".join(parts))

        sheet_names: list[str] = []
        if "xl/workbook.xml" in zf.namelist():
            wroot = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wroot.findall(".//s:sheet", ns):
                sheet_names.append(sh.attrib.get("name") or f"Sheet{len(sheet_names)+1}")

        sheet_files = sorted(
            [n for n in zf.namelist() if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)],
            key=lambda x: int(re.search(r"(\d+)", x).group(1)),
        )
        for idx, sf in enumerate(sheet_files):
            title = sheet_names[idx] if idx < len(sheet_names) else Path(sf).stem
            out_lines.append(f"=== {title} ===")
            root = ET.fromstring(zf.read(sf))
            for row in root.findall(".//s:row", ns):
                cells: list[str] = []
                for c in row.findall("s:c", ns):
                    ctype = c.attrib.get("t", "")
                    val = ""
                    v_el = c.find("s:v", ns)
                    is_el = c.find("s:is", ns)
                    if ctype == "s" and v_el is not None and v_el.text is not None:
                        si_idx = int(v_el.text)
                        val = shared[si_idx] if 0 <= si_idx < len(shared) else v_el.text
                    elif ctype == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.findall(".//s:t", ns))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    cells.append(val)
                if any(cells):
                    out_lines.append("\t".join(cells))
    return "\n".join(out_lines)


def _extract_pdf_text(blob_path: Path) -> tuple[str, dict[str, Any]]:
    meta: dict[str, Any] = {}
    pdfinfo_bin = shutil.which("pdfinfo")
    if pdfinfo_bin:
        try:
            r_info = subprocess.run([pdfinfo_bin, str(blob_path)], capture_output=True, text=True, timeout=10)
            if r_info.returncode == 0:
                for line in r_info.stdout.splitlines():
                    if line.startswith("Pages:"):
                        meta["pages"] = int(line.split(":", 1)[1].strip())
        except Exception:
            pass
    pdftotext_bin = shutil.which("pdftotext")
    if not pdftotext_bin:
        raise RuntimeError("pdftotext_unavailable")
    r_txt = subprocess.run(
        [pdftotext_bin, "-layout", str(blob_path), "-"],
        capture_output=True,
        timeout=20,
    )
    if r_txt.returncode != 0:
        raise RuntimeError(r_txt.stderr.decode("utf-8", errors="replace").strip() or "pdftotext_failed")
    return r_txt.stdout.decode("utf-8", errors="replace"), meta


class FileLibraryStore:
    """Durable SQLite + managed filesystem store for uploaded attachments and AI artifacts."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.db_path = self.data_dir / "file_library.db"
        self.blobs_dir = self.data_dir / "file_library" / "blobs"
        self.portal_workspace = self.data_dir / "workspace" / "portal_live"
        self.attachments_dir = self.portal_workspace / ".attachments"
        self.artifacts_dir = self.portal_workspace / ".artifacts"
        self._init_storage()

    def _init_storage(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.blobs_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS file_assets (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    safe_filename TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    extension TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    blob_path TEXT NOT NULL,
                    workspace_path TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    preview_kind TEXT NOT NULL,
                    session_id TEXT,
                    session_title TEXT,
                    message_id TEXT,
                    part_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_file_assets_session ON file_assets(session_id);
                CREATE INDEX IF NOT EXISTS idx_file_assets_sha ON file_assets(sha256);

                CREATE TABLE IF NOT EXISTS session_asset_links (
                    id TEXT PRIMARY KEY,
                    asset_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    session_title TEXT,
                    message_id TEXT,
                    direction TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(asset_id, session_id, direction, source)
                );
                CREATE INDEX IF NOT EXISTS idx_links_session ON session_asset_links(session_id);
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _session_total_bytes(self, conn: sqlite3.Connection, session_id: str) -> int:
        if not session_id:
            return 0
        row = conn.execute(
            "SELECT COALESCE(SUM(size_bytes), 0) AS total FROM file_assets WHERE session_id = ? AND status != 'deleted'",
            (session_id,),
        ).fetchone()
        return int(row["total"]) if row else 0

    def _row_to_record(
        self,
        row: sqlite3.Row,
        *,
        source_override: str | None = None,
        session_override: str | None = None,
        title_override: str | None = None,
        direction_override: str | None = None,
        message_override: str | None = None,
    ) -> dict[str, Any]:
        asset_id = str(row["id"])
        ws_rel = str(row["workspace_path"])
        abs_ws = (self.portal_workspace / ws_rel).resolve()
        return {
            "id": asset_id,
            "session_id": session_override if session_override is not None else row["session_id"],
            "session_title": title_override if title_override is not None else row["session_title"],
            "message_id": message_override if message_override is not None else row["message_id"],
            "part_id": row["part_id"],
            "filename": row["filename"],
            "mime_type": row["mime_type"],
            "extension": row["extension"],
            "size_bytes": int(row["size_bytes"]),
            "sha256": row["sha256"],
            "direction": direction_override or row["direction"],
            "source": source_override or row["source"],
            "status": row["status"],
            "created_at": row["created_at"],
            "preview_kind": row["preview_kind"],
            "workspace_path": ws_rel,
            "download_url": f"/api/library/files/{asset_id}/download",
            "preview_url": f"/api/library/files/{asset_id}/preview",
            "opencode_file_part": {
                "type": "file",
                "mime": row["mime_type"],
                "filename": row["filename"],
                "url": abs_ws.as_uri(),
            },
        }

    def _copy_to_workspace(self, blob_path: Path, dst_path: Path) -> None:
        """Copy (never hardlink) from immutable blob storage into writable workspace."""
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if not dst_path.exists():
            shutil.copyfile(blob_path, dst_path)
            if os.name == "posix":
                os.chmod(dst_path, 0o644)

    def save_uploaded_files(
        self,
        uploaded: list[dict[str, Any]],
        *,
        session_id: str | None = None,
        session_title: str | None = None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        items: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        sid = (session_id or "").strip() or None
        stitle = (session_title or "").strip() or None

        with self._connect() as conn:
            current_session_bytes = self._session_total_bytes(conn, sid or "")
            for entry in uploaded:
                raw_name = str(entry.get("filename") or "")
                data = entry.get("data")
                if not isinstance(data, (bytes, bytearray)):
                    data = b""
                data_bytes = bytes(data)

                if not raw_name.strip():
                    errors.append({"filename": raw_name, "error": "invalid_filename", "message": "Tên tệp không hợp lệ."})
                    continue

                if len(data_bytes) > MAX_FILE_BYTES:
                    errors.append({
                        "filename": raw_name,
                        "error": "file_too_large",
                        "message": f"Tệp vượt quá giới hạn {MAX_FILE_BYTES // (1024 * 1024)} MiB.",
                        "size_bytes": len(data_bytes),
                        "max_bytes": MAX_FILE_BYTES,
                    })
                    continue

                if sid and (current_session_bytes + len(data_bytes) > MAX_SESSION_BYTES):
                    errors.append({
                        "filename": raw_name,
                        "error": "session_quota_exceeded",
                        "message": f"Tổng dung lượng tệp của phiên vượt quá {MAX_SESSION_BYTES // (1024 * 1024)} MiB.",
                        "size_bytes": len(data_bytes),
                        "max_session_bytes": MAX_SESSION_BYTES,
                    })
                    continue

                safe_name = _sanitize_filename(raw_name)
                sha256 = hashlib.sha256(data_bytes).hexdigest()
                asset_id = f"file_{uuid.uuid4().hex[:12]}"
                mime, ext, preview_kind = _guess_mime_and_preview_kind(safe_name, entry.get("content_type"))

                blob_rel = f"{sha256[:2]}/{sha256}_{safe_name}"
                blob_path = (self.blobs_dir / blob_rel).resolve()
                blob_path.parent.mkdir(parents=True, exist_ok=True)
                if not blob_path.exists():
                    blob_path.write_bytes(data_bytes)
                    if os.name == "posix":
                        os.chmod(blob_path, 0o444)

                ws_rel = f".attachments/{asset_id}_{safe_name}"
                ws_abs = self.portal_workspace / ws_rel
                self._copy_to_workspace(blob_path, ws_abs)

                now = _utc_now_iso()
                conn.execute(
                    """
                    INSERT INTO file_assets (
                        id, filename, safe_filename, mime_type, extension, size_bytes, sha256,
                        blob_path, workspace_path, direction, source, status, preview_kind,
                        session_id, session_title, message_id, part_id, created_at, updated_at, meta_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'input', 'owner_upload', 'ready', ?, ?, ?, NULL, NULL, ?, ?, '{}')
                    """,
                    (
                        asset_id, Path(raw_name).name, safe_name, mime, ext, len(data_bytes), sha256,
                        str(blob_path), ws_rel, preview_kind, sid, stitle, now, now,
                    ),
                )
                if sid:
                    current_session_bytes += len(data_bytes)
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO session_asset_links
                        (id, asset_id, session_id, session_title, message_id, direction, source, created_at)
                        VALUES (?, ?, ?, ?, NULL, 'input', 'owner_upload', ?)
                        """,
                        (f"lnk_{uuid.uuid4().hex[:12]}", asset_id, sid, stitle, now),
                    )
                row = conn.execute("SELECT * FROM file_assets WHERE id = ?", (asset_id,)).fetchone()
                if row is not None:
                    items.append(self._row_to_record(row))

        return items, errors

    def list_files(
        self,
        *,
        session_id: str | None = None,
        direction: str | None = None,
        source: str | None = None,
        query: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(500, int(limit)))
        offset = max(0, int(offset))
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    """
                    SELECT DISTINCT fa.*,
                           CASE WHEN fa.session_id = ? THEN fa.session_id ELSE sal.session_id END AS eff_session_id,
                           CASE WHEN fa.session_id = ? THEN fa.session_title ELSE sal.session_title END AS eff_session_title,
                           CASE WHEN fa.session_id = ? THEN fa.direction ELSE sal.direction END AS eff_direction,
                           CASE WHEN fa.session_id = ? THEN fa.source ELSE sal.source END AS eff_source,
                           CASE WHEN fa.session_id = ? THEN fa.message_id ELSE COALESCE(sal.message_id, fa.message_id) END AS eff_message_id
                    FROM file_assets fa
                    LEFT JOIN session_asset_links sal ON sal.asset_id = fa.id AND sal.session_id = ?
                    WHERE fa.status != 'deleted'
                      AND (fa.session_id = ? OR sal.session_id = ?)
                    ORDER BY COALESCE(sal.created_at, fa.created_at) DESC
                    """,
                    (session_id, session_id, session_id, session_id, session_id, session_id, session_id, session_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT *, session_id AS eff_session_id, session_title AS eff_session_title, "
                    "direction AS eff_direction, source AS eff_source, message_id AS eff_message_id "
                    "FROM file_assets WHERE status != 'deleted' ORDER BY created_at DESC"
                ).fetchall()

        results: list[dict[str, Any]] = []
        q_low = (query or "").strip().lower()
        for r in rows:
            eff_dir = r["eff_direction"]
            eff_src = r["eff_source"]
            if direction and eff_dir != direction:
                continue
            if source and eff_src != source:
                continue
            if q_low and q_low not in str(r["filename"]).lower() and q_low not in str(r["sha256"]).lower():
                continue
            results.append(
                self._row_to_record(
                    r,
                    source_override=eff_src,
                    session_override=r["eff_session_id"],
                    title_override=r["eff_session_title"],
                    direction_override=eff_dir,
                    message_override=r["eff_message_id"],
                )
            )
        return results[offset : offset + limit]

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM file_assets WHERE id = ? AND status != 'deleted'",
                (asset_id,),
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def get_blob_info(self, asset_id: str) -> tuple[Path, dict[str, Any]] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM file_assets WHERE id = ? AND status != 'deleted'",
                (asset_id,),
            ).fetchone()
        if row is None:
            return None
        blob = Path(row["blob_path"]).resolve()
        try:
            blob.relative_to(self.blobs_dir.resolve())
        except ValueError:
            return None
        if not blob.is_file():
            return None
        return blob, self._row_to_record(row)

    def reuse_asset(
        self,
        asset_id: str,
        *,
        session_id: str,
        session_title: str | None = None,
    ) -> dict[str, Any] | None:
        sid = session_id.strip()
        if not sid:
            raise ValueError("session_id is required")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM file_assets WHERE id = ? AND status != 'deleted'",
                (asset_id,),
            ).fetchone()
            if row is None:
                return None
            now = _utc_now_iso()
            conn.execute(
                """
                INSERT OR IGNORE INTO session_asset_links
                (id, asset_id, session_id, session_title, message_id, direction, source, created_at)
                VALUES (?, ?, ?, ?, NULL, 'input', 'reused', ?)
                """,
                (f"lnk_{uuid.uuid4().hex[:12]}", asset_id, sid, session_title, now),
            )
            return self._row_to_record(row, source_override="reused", session_override=sid, title_override=session_title)

    def register_artifact(
        self,
        *,
        workspace_path: str,
        session_id: str | None = None,
        session_title: str | None = None,
        message_id: str | None = None,
        part_id: str | None = None,
        filename: str | None = None,
        target_workspace: Path | None = None,
    ) -> dict[str, Any]:
        rel = str(workspace_path or "").replace("\\", "/").lstrip("/")
        if not rel or ".." in Path(rel).parts:
            raise ValueError("forbidden_workspace_path")
        eff_ws = (Path(target_workspace) if target_workspace is not None else self.portal_workspace).resolve()
        is_custom_ws = eff_ws != self.portal_workspace.resolve()
        ws_root = (self.data_dir / "workspace").resolve()
        tool_out_root = (self.data_dir / "data" / "tool_outputs").resolve()
        raw_p = Path(workspace_path)
        if raw_p.is_absolute():
            candidate = raw_p.resolve()
        else:
            candidate = (eff_ws / rel).resolve()
            if not candidate.is_file() and not is_custom_ws:
                candidate_alt = (ws_root / rel).resolve()
                if candidate_alt.is_file():
                    candidate = candidate_alt
        allowed_roots = (eff_ws,) if is_custom_ws else (ws_root, tool_out_root)
        in_allowed_root = False
        for allowed_root in allowed_roots:
            try:
                candidate.relative_to(allowed_root)
                in_allowed_root = True
                break
            except ValueError:
                continue
        if not in_allowed_root:
            raise ValueError("forbidden_workspace_path")

        if not candidate.is_file():
            raise FileNotFoundError(f"artifact_not_found: {rel}")

        low_name = candidate.name.lower()
        if low_name in _FORBIDDEN_ARTIFACT_NAMES or low_name.endswith(_FORBIDDEN_ARTIFACT_SUFFIXES):
            raise ValueError("forbidden_secret_artifact")

        data_bytes = candidate.read_bytes()
        if len(data_bytes) > MAX_FILE_BYTES:
            raise ValueError("artifact_too_large")

        display_name = Path(filename or candidate.name).name
        safe_name = _sanitize_filename(display_name)
        sha256 = hashlib.sha256(data_bytes).hexdigest()
        asset_id = f"art_{uuid.uuid4().hex[:12]}"
        mime, ext, preview_kind = _guess_mime_and_preview_kind(safe_name)

        blob_rel = f"{sha256[:2]}/{sha256}_{safe_name}"
        blob_path = (self.blobs_dir / blob_rel).resolve()
        blob_path.parent.mkdir(parents=True, exist_ok=True)
        if not blob_path.exists():
            blob_path.write_bytes(data_bytes)
            if os.name == "posix":
                os.chmod(blob_path, 0o444)

        ws_rel = f".artifacts/{asset_id}_{safe_name}"
        ws_abs = eff_ws / ws_rel
        self._copy_to_workspace(blob_path, ws_abs)

        now = _utc_now_iso()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM file_assets WHERE status != 'deleted' AND direction = 'output' "
                "AND COALESCE(session_id, '') = COALESCE(?, '') "
                "AND sha256 = ? AND filename = ?",
                (session_id, sha256, display_name),
            ).fetchone()
            if existing is not None:
                return self._row_to_record(existing)
            conn.execute(
                """
                INSERT INTO file_assets (
                    id, filename, safe_filename, mime_type, extension, size_bytes, sha256,
                    blob_path, workspace_path, direction, source, status, preview_kind,
                    session_id, session_title, message_id, part_id, created_at, updated_at, meta_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'output', 'ai_generated', 'ready', ?, ?, ?, ?, ?, ?, ?, '{}')
                """,
                (
                    asset_id, display_name, safe_name, mime, ext, len(data_bytes), sha256,
                    str(blob_path), ws_rel, preview_kind, session_id, session_title, message_id, part_id, now, now,
                ),
            )
            if session_id:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO session_asset_links
                    (id, asset_id, session_id, session_title, message_id, direction, source, created_at)
                    VALUES (?, ?, ?, ?, ?, 'output', 'ai_generated', ?)
                    """,
                    (f"lnk_{uuid.uuid4().hex[:12]}", asset_id, session_id, session_title, message_id, now),
                )
            row = conn.execute("SELECT * FROM file_assets WHERE id = ?", (asset_id,)).fetchone()
        assert row is not None
        return self._row_to_record(row)

    @staticmethod
    def _build_text_preview_response(
        *,
        asset_id: str,
        rec: dict[str, Any],
        txt: str,
        offset: int,
        limit: int,
        is_derivative: bool,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        total_chars = len(txt)
        total_bytes = len(txt.encode("utf-8"))
        slice_txt = txt[offset : offset + limit]
        next_offset = offset + len(slice_txt)
        return {
            "ok": True,
            "id": asset_id,
            "filename": rec["filename"],
            "mime_type": rec["mime_type"],
            "preview_kind": "text",
            "is_derivative": is_derivative,
            "content": slice_txt,
            "offset": offset,
            "limit": limit,
            "next_offset": next_offset,
            "total_chars": total_chars,
            "total_bytes": total_bytes,
            "has_more": next_offset < total_chars,
            "sha256": rec["sha256"],
            "metadata": metadata,
        }

    def delete_asset(self, asset_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE file_assets SET status = 'deleted', updated_at = ? WHERE id = ? AND status != 'deleted'",
                (_utc_now_iso(), asset_id),
            )
            return cur.rowcount > 0

    def preview_asset(self, asset_id: str, *, offset: int = 0, limit: int = 65_536) -> dict[str, Any] | None:
        info = self.get_blob_info(asset_id)
        if info is None:
            return None
        blob_path, rec = info
        offset = max(0, int(offset))
        limit = max(1, min(262_144, int(limit)))
        ext = str(rec["extension"]).lower()
        pkind = rec["preview_kind"]

        if pkind == "image":
            meta: dict[str, Any] = {}
            try:
                from PIL import Image
                with Image.open(blob_path) as im:
                    meta = {"width": im.width, "height": im.height, "format": im.format, "mode": im.mode}
            except Exception:
                pass
            return {
                "ok": True,
                "id": asset_id,
                "filename": rec["filename"],
                "mime_type": rec["mime_type"],
                "preview_kind": "image",
                "is_derivative": False,
                "content": "",
                "download_url": rec["download_url"],
                "offset": 0,
                "limit": 0,
                "total_bytes": rec["size_bytes"],
                "has_more": False,
                "sha256": rec["sha256"],
                "metadata": meta,
            }

        if ext == ".pdf":
            try:
                txt, pdf_meta = _extract_pdf_text(blob_path)
                return self._build_text_preview_response(
                    asset_id=asset_id, rec=rec, txt=txt, offset=offset, limit=limit,
                    is_derivative=True, metadata=pdf_meta,
                )
            except Exception as exc:
                return {
                    "ok": True,
                    "id": asset_id,
                    "filename": rec["filename"],
                    "mime_type": rec["mime_type"],
                    "preview_kind": "binary",
                    "is_derivative": False,
                    "content": "",
                    "offset": 0,
                    "limit": limit,
                    "total_bytes": rec["size_bytes"],
                    "has_more": False,
                    "sha256": rec["sha256"],
                    "metadata": {"extract_error": str(exc)},
                }

        if ext == ".docx":
            txt = _extract_docx_text(blob_path)
            return self._build_text_preview_response(
                asset_id=asset_id, rec=rec, txt=txt, offset=offset, limit=limit,
                is_derivative=True, metadata={},
            )

        if ext == ".xlsx":
            txt = _extract_xlsx_text(blob_path)
            return self._build_text_preview_response(
                asset_id=asset_id, rec=rec, txt=txt, offset=offset, limit=limit,
                is_derivative=True, metadata={},
            )

        if pkind == "text":
            raw = blob_path.read_bytes()
            txt, enc_used = _decode_text_bytes(raw)
            return self._build_text_preview_response(
                asset_id=asset_id, rec=rec, txt=txt, offset=offset, limit=limit,
                is_derivative=False, metadata={"encoding": enc_used},
            )

        return {
            "ok": True,
            "id": asset_id,
            "filename": rec["filename"],
            "mime_type": rec["mime_type"],
            "preview_kind": "binary",
            "is_derivative": False,
            "content": "",
            "offset": 0,
            "limit": limit,
            "total_bytes": rec["size_bytes"],
            "has_more": False,
            "sha256": rec["sha256"],
            "metadata": {},
        }

    def stage_assets_for_session(self, asset_ids: list[str], session_workspace: Path) -> list[dict[str, Any]]:
        """Hardlink/copy requested assets into session_workspace/.attachments for native read/FilePartInput."""
        staged: list[dict[str, Any]] = []
        target_dir = session_workspace / ".attachments"
        target_dir.mkdir(parents=True, exist_ok=True)
        for aid in asset_ids:
            info = self.get_blob_info(aid)
            if info is None:
                continue
            blob_path, rec = info
            dst = target_dir / Path(rec["workspace_path"]).name
            self._copy_to_workspace(blob_path, dst)
            staged_rec = dict(rec)
            staged_rec["session_workspace_path"] = f".attachments/{dst.name}"
            staged_rec["opencode_file_part"] = {
                "type": "file",
                "mime": rec["mime_type"],
                "filename": rec["filename"],
                "url": dst.resolve().as_uri(),
            }
            staged.append(staged_rec)
        return staged

    def sync_session_artifacts(
        self,
        session_id: str,
        opencode_db_path: Path,
        *,
        session_title: str | None = None,
    ) -> list[dict[str, Any]]:
        """Discover AI-created files from OpenCode native tool parts (read-only) and register with exact provenance."""
        sid = session_id.strip()
        if not sid or not opencode_db_path.is_file():
            return []
        discovered: list[dict[str, Any]] = []
        conn = sqlite3.connect(f"file:{opencode_db_path}?mode=ro", uri=True, timeout=5.0)
        try:
            rows = conn.execute(
                "SELECT id, message_id, data FROM part WHERE session_id = ? ORDER BY rowid ASC",
                (sid,),
            ).fetchall()
        finally:
            conn.close()

        for pid, mid, raw_data in rows:
            try:
                pdata = json.loads(raw_data)
            except Exception:
                continue
            if not isinstance(pdata, dict) or pdata.get("type") != "tool":
                continue
            st = pdata.get("state") or {}
            if st.get("status") != "completed":
                continue
            tool_name = str(pdata.get("tool") or "").lower()
            inp = st.get("input") or {}
            candidate_paths: list[str] = []
            if tool_name in ("write", "edit"):
                fp = inp.get("filePath") or inp.get("path")
                if isinstance(fp, str) and fp.strip():
                    candidate_paths.append(fp.strip())
            elif tool_name == "bash":
                out_str = str(st.get("output") or "")
                for key in ("plan_xml_path", "raw_output_path"):
                    for m in re.finditer(rf'"{key}"\s*:\s*"([^"]+)"', out_str):
                        candidate_paths.append(m.group(1))
                for m in re.finditer(r'"path"\s*:\s*"([^"]+\.sqlplan)"', out_str):
                    candidate_paths.append(m.group(1))

            for cp in candidate_paths:
                try:
                    rec = self.register_artifact(
                        workspace_path=cp,
                        session_id=sid,
                        session_title=session_title,
                        message_id=str(mid),
                        part_id=str(pid),
                    )
                    discovered.append(rec)
                except (ValueError, FileNotFoundError):
                    continue
        return discovered
