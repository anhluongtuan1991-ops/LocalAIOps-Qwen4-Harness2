"""Artifact Provenance, Full-File Range Reader, and Non-Overlapping Coverage (C05-C/F & C06)."""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

COVERAGE_STATUSES = (
    "STORED",
    "ACCESSIBLE",
    "READ",
    "SENT",
    "ANALYZED",
    "INCOMPLETE",
    "UNKNOWN",
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file_stream(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(1024 * 1024)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _detect_line_ending(raw: bytes) -> str:
    has_crlf = b"\r\n" in raw
    without_crlf = raw.replace(b"\r\n", b"")
    has_lf = b"\n" in without_crlf
    if has_crlf and has_lf:
        return "MIXED"
    if has_crlf:
        return "CRLF"
    if has_lf:
        return "LF"
    return "NONE"


def merge_ranges(ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge overlapping or adjacent inclusive (start, end) ranges so coverage is never double-counted."""
    clean = sorted((int(s), int(e)) for s, e in ranges if int(e) >= int(s))
    if not clean:
        return []
    merged: list[list[int]] = [[clean[0][0], clean[0][1]]]
    for s, e in clean[1:]:
        if s <= merged[-1][1] + 1:
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])
    return [(a, b) for a, b in merged]


def compute_range_coverage(ranges: list[tuple[int, int]], total_units: int | None) -> dict[str, Any]:
    """Compute non-overlapping covered units and coverage ratio."""
    merged = merge_ranges(ranges)
    covered = sum((e - s + 1) for s, e in merged)
    if total_units is None or total_units <= 0:
        return {
            "merged_ranges": [{"start": s, "end": e} for s, e in merged],
            "covered_units": covered,
            "total_units": total_units,
            "coverage_ratio": None,
            "full_coverage": False if covered == 0 else "UNKNOWN",
        }
    ratio = round(min(1.0, covered / total_units), 4)
    return {
        "merged_ranges": [{"start": s, "end": e} for s, e in merged],
        "covered_units": covered,
        "total_units": total_units,
        "coverage_ratio": ratio,
        "full_coverage": covered >= total_units,
    }


def read_artifact_range(
    path: Path,
    *,
    offset_line: int = 1,
    limit_lines: int = 2000,
    max_bytes: int = 50 * 1024,
) -> dict[str, Any]:
    """C05-C: Lossless windowed reader for any file size (>256K/>1M tokens) with full provenance."""
    if not path.is_file():
        return {"ok": False, "error": "file_not_found", "path": str(path)}

    st = path.stat()
    orig_sha = _sha256_file_stream(path)
    raw_sample = path.open("rb").read(min(65536, st.st_size))
    line_ending = _detect_line_ending(raw_sample)

    selected_lines: list[str] = []
    total_lines = 0
    byte_start = 0
    byte_end = 0
    cur_bytes = 0
    out_bytes = 0
    capped = False
    more = False

    with path.open("rb") as fh:
        for idx, raw_line in enumerate(fh, start=1):
            total_lines = idx
            line_len = len(raw_line)
            if idx < offset_line:
                cur_bytes += line_len
                continue
            if idx == offset_line:
                byte_start = cur_bytes
            if len(selected_lines) >= limit_lines:
                more = True
                cur_bytes += line_len
                continue
            if selected_lines and (out_bytes + line_len) > max_bytes:
                capped = True
                more = True
                cur_bytes += line_len
                continue
            selected_lines.append(raw_line.decode("utf-8", errors="replace").rstrip("\r\n"))
            out_bytes += line_len
            cur_bytes += line_len
            byte_end = cur_bytes

    end_line = (offset_line + len(selected_lines) - 1) if selected_lines else max(0, offset_line - 1)
    return {
        "ok": True,
        "path": str(path),
        "original_artifact_sha256": orig_sha,
        "artifact_size": st.st_size,
        "encoding": "utf-8",
        "line_ending": line_ending,
        "read_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "read_range": {
            "start_line": offset_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "byte_start": byte_start,
            "byte_end": byte_end,
            "truncated": bool(more or capped),
            "capped_by_bytes": capped,
        },
        "content": "\n".join(selected_lines),
    }


def parse_opencode_read_output(raw_output: str) -> dict[str, Any]:
    """Parse actual OpenCode `read.ts` output (<path>...<content>1: ...) AND legacy <file>00001| ..."""
    text = raw_output or ""
    lines = text.splitlines()
    if not lines:
        return {"recognized": False, "inner_text": None, "read_ranges": [], "partial_read": False}

    # Format 1: Current OpenCode read.ts (<path>...</path>\n<type>file</type>\n<content>\n1: ...\n</content>)
    if "<content>" in lines:
        try:
            c_start = lines.index("<content>") + 1
            c_end = lines.index("</content>") if "</content>" in lines[c_start:] else len(lines)
        except ValueError:
            c_start, c_end = 0, len(lines)
        inner_lines: list[str] = []
        parsed_line_nums: list[int] = []
        total_lines: int | None = None
        truncated = False
        for ln in lines[c_start:c_end]:
            m = re.match(r"^(\d+):\s(.*)$", ln)
            if m:
                parsed_line_nums.append(int(m.group(1)))
                inner_lines.append(m.group(2))
                continue
            m_eof = re.match(r"^\(End of file - total (\d+) lines\)$", ln.strip())
            if m_eof:
                total_lines = int(m_eof.group(1))
                continue
            m_more = re.match(r"^\(Showing lines (\d+)-(\d+) of (\d+)\.", ln.strip())
            if m_more:
                total_lines = int(m_more.group(3))
                truncated = True
                continue
            m_cap = re.match(r"^\(Output capped at .+ Showing lines (\d+)-(\d+)\.", ln.strip())
            if m_cap:
                truncated = True
                continue
        if parsed_line_nums:
            rng = {
                "start_line": parsed_line_nums[0],
                "end_line": parsed_line_nums[-1],
                "total_lines": total_lines,
                "truncated": truncated,
            }
            partial = truncated or parsed_line_nums[0] > 1
            return {
                "recognized": True,
                "format": "opencode_content_v2",
                "inner_text": "\n".join(inner_lines) + "\n",
                "read_ranges": [rng],
                "partial_read": partial,
            }

    # Format 2: Legacy <file>\n00001| ...
    start = 1 if lines[0].strip().startswith("<") else 0
    end = len(lines) - 1 if len(lines) > start and lines[-1].strip().startswith("</") else len(lines)
    inner_leg: list[str] = []
    leg_nums: list[int] = []
    for ln in lines[start:end]:
        m = re.match(r"^(\d{5})\|\s?(.*)$", ln)
        if m:
            leg_nums.append(int(m.group(1)))
            inner_leg.append(m.group(2))
        elif ln.strip().startswith("(End of file"):
            continue
        else:
            return {"recognized": False, "inner_text": None, "read_ranges": [], "partial_read": False}
    if leg_nums:
        rng = {"start_line": leg_nums[0], "end_line": leg_nums[-1], "total_lines": None, "truncated": False}
        return {
            "recognized": True,
            "format": "opencode_legacy_v1",
            "inner_text": "\n".join(inner_leg) + "\n",
            "read_ranges": [rng],
            "partial_read": leg_nums[0] > 1,
        }
    return {"recognized": False, "inner_text": None, "read_ranges": [], "partial_read": False}


def _normalize_lf_no_trailing(text: str) -> str:
    return (text or "").replace("\r\n", "\n").rstrip("\n")


def load_read_snapshot(snapshot_dir: Path | None, session_id: str, call_id: str) -> dict[str, Any] | None:
    if snapshot_dir is None or not session_id or not call_id:
        return None
    p = snapshot_dir / f"{session_id}_{call_id}.json"
    if not p.is_file():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def compare_artifact_read_to_disk(
    raw_output: str,
    disk_path: Path,
    *,
    partial_read: bool = False,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """C06: Strict separation of original/read-time/tool-output/current-disk/normalized hashes.

    NEVER claims revision_status='SAME' from normalized text equivalence or without a read-time snapshot.
    """
    tool_out_sha = _sha256_text(raw_output)
    parsed = parse_opencode_read_output(raw_output)
    read_ranges = parsed.get("read_ranges") or []
    is_partial = bool(partial_read or parsed.get("partial_read"))

    disk_exists = disk_path.is_file()
    disk_bytes = disk_path.read_bytes() if disk_exists else None
    disk_sha = _sha256_bytes(disk_bytes) if disk_bytes is not None else "UNKNOWN"
    artifact_size = (
        snapshot.get("artifact_size")
        if isinstance(snapshot, dict) and snapshot.get("artifact_size") is not None
        else (len(disk_bytes) if disk_bytes is not None else None)
    )

    inner_text = parsed.get("inner_text")
    norm_read_sha = _sha256_text(_normalize_lf_no_trailing(inner_text)) if inner_text is not None else "UNKNOWN"
    norm_disk_sha = (
        _sha256_text(_normalize_lf_no_trailing(disk_bytes.decode("utf-8", errors="replace")))
        if disk_bytes is not None
        else "UNKNOWN"
    )
    norm_eq: bool | str = (
        (norm_read_sha == norm_disk_sha)
        if (norm_read_sha != "UNKNOWN" and norm_disk_sha != "UNKNOWN" and not is_partial)
        else "UNKNOWN"
    )

    snap_read_sha = (
        str(snapshot.get("read_time_artifact_sha256") or "")
        if isinstance(snapshot, dict) and snapshot.get("read_time_artifact_sha256")
        else None
    )
    snap_orig_sha = (
        str(snapshot.get("original_artifact_sha256") or "")
        if isinstance(snapshot, dict) and snapshot.get("original_artifact_sha256")
        else None
    )

    if snap_read_sha and disk_sha != "UNKNOWN":
        revision_status = "SAME" if snap_read_sha == disk_sha else "CHANGED"
        file_changed: bool | str = (snap_read_sha != disk_sha)
        provenance_note = "read_time_snapshot_verified"
    else:
        revision_status = "UNKNOWN"
        file_changed = "UNKNOWN"
        provenance_note = "partial_read_no_snapshot" if is_partial else "no_read_time_snapshot"

    return {
        "original_artifact_sha256": snap_orig_sha or snap_read_sha or "UNKNOWN",
        "read_time_artifact_sha256": snap_read_sha or "UNKNOWN",
        "artifact_content_sha256": snap_read_sha or "UNKNOWN",
        "tool_output_sha256": tool_out_sha,
        "current_disk_sha256": disk_sha,
        "normalized_text_sha256": norm_read_sha,
        "normalized_equivalence": norm_eq,
        "revision_status": revision_status,
        "file_changed_since_read": file_changed,
        "read_ranges": read_ranges,
        "artifact_size": artifact_size,
        "read_coverage": {
            "status": "PARTIAL_READ" if is_partial else ("READ" if parsed.get("recognized") else "UNKNOWN"),
            "ranges": read_ranges,
        },
        "provenance_note": provenance_note,
    }
