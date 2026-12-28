"""Artifact Provenance, Full-File Range Reader, and Non-Overlapping Coverage (C05-C/F & C06)."""
from __future__ import annotations

import base64
import hashlib
import json
import os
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


def compute_range_coverage(
    ranges: list[tuple[int, int]],
    total_units: int | None,
    *,
    revision: str | None = None,
    expected_revision: str | None = None,
) -> dict[str, Any]:
    """C05-04: Compute non-overlapping covered units; reject out-of-bounds or mixed-revision ranges."""
    if revision is not None and expected_revision is not None and revision != expected_revision:
        raise ValueError(f"Revision mismatch in coverage calculation: {revision} != {expected_revision}")
    for s, e in ranges:
        si, ei = int(s), int(e)
        if si < 1 or ei < si:
            raise ValueError(f"Invalid range ({si}, {ei})")
        if total_units is not None and ei > total_units:
            raise ValueError(f"Out-of-bounds range ({si}, {ei}) > total_units={total_units}")
    merged = merge_ranges(ranges)
    covered = sum((e - s + 1) for s, e in merged)
    if total_units is None or total_units <= 0:
        return {
            "merged_ranges": [{"start": s, "end": e} for s, e in merged],
            "covered_units": covered,
            "total_units": total_units,
            "coverage_ratio": None,
            "full_coverage": False if covered == 0 else "UNKNOWN",
            "analysis_coverage": "UNKNOWN",
        }
    ratio = round(covered / total_units, 4)
    return {
        "merged_ranges": [{"start": s, "end": e} for s, e in merged],
        "covered_units": covered,
        "total_units": total_units,
        "coverage_ratio": ratio,
        "full_coverage": covered >= total_units,
        "analysis_coverage": "UNKNOWN",
    }


def read_artifact_range(
    path: Path,
    *,
    offset_line: int = 1,
    limit_lines: int = 2000,
    byte_offset: int | None = None,
    max_bytes: int = 50 * 1024,
) -> dict[str, Any]:
    """C05-03/C05-04/C06-01: Single-FD revision-consistent lossless reader.

    Never skips lines or bytes; stops at max_bytes boundary and returns exact next cursor.
    Supports byte_offset subranges for arbitrary binary/invalid-UTF8/oversized single lines.
    Separates lossless `raw` bytes (`bytes_b64`) from lossy `model_view` text.
    """
    if not path.is_file():
        return {"ok": False, "error": "file_not_found", "path": str(path)}

    with path.open("rb") as fh:
        st_before = os.fstat(fh.fileno())
        h_full = hashlib.sha256()
        sample = b""
        while True:
            buf = fh.read(1024 * 1024)
            if not buf:
                break
            if len(sample) < 65536:
                sample += buf[: 65536 - len(sample)]
            h_full.update(buf)
        orig_sha = h_full.hexdigest()
        line_ending = _detect_line_ending(sample)

        if byte_offset is not None:
            if byte_offset < 0 or (byte_offset > st_before.st_size) or (byte_offset == st_before.st_size and st_before.st_size > 0):
                return {"ok": False, "error": "byte_offset_out_of_range", "path": str(path), "artifact_size": st_before.st_size}
            fh.seek(byte_offset)
            chunk = fh.read(max_bytes)
            st_after = os.fstat(fh.fileno())
            consistent = (st_before.st_ino, st_before.st_size, st_before.st_mtime_ns) == (st_after.st_ino, st_after.st_size, st_after.st_mtime_ns)
            byte_end = byte_offset + len(chunk)
            trunc = byte_end < st_before.st_size
            mv_text = chunk.decode("utf-8", errors="replace")
            return {
                "ok": True,
                "path": str(path),
                "original_artifact_sha256": orig_sha if consistent else "UNKNOWN",
                "revision_consistent": consistent,
                "artifact_size": st_before.st_size,
                "line_ending": line_ending,
                "read_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "raw": {
                    "bytes_b64": base64.b64encode(chunk).decode("ascii"),
                    "byte_start": byte_offset,
                    "byte_end": byte_end,
                    "chunk_sha256": _sha256_bytes(chunk),
                    "encoding_preserved": True,
                },
                "model_view": {
                    "text": mv_text,
                    "transformation": "utf-8_replace_lossy_view",
                    "lossless_raw_available": True,
                },
                "read_range": {
                    "byte_start": byte_offset,
                    "byte_end": byte_end,
                    "next_byte_offset": byte_end if trunc else None,
                    "truncated": trunc,
                },
                "content": mv_text,
            }

        # Line-based sequential read (strictly contiguous, no skipped lines!)
        if st_before.st_size == 0:
            if offset_line != 1:
                return {"ok": False, "error": "offset_out_of_range", "path": str(path), "total_lines": 0}
            st_after = os.fstat(fh.fileno())
            consistent = (st_before.st_ino, st_before.st_size, st_before.st_mtime_ns) == (st_after.st_ino, st_after.st_size, st_after.st_mtime_ns)
            return {
                "ok": True,
                "path": str(path),
                "original_artifact_sha256": orig_sha if consistent else "UNKNOWN",
                "revision_consistent": consistent,
                "artifact_size": 0,
                "line_ending": "NONE",
                "read_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "raw": {"bytes_b64": "", "byte_start": 0, "byte_end": 0, "chunk_sha256": _sha256_bytes(b""), "encoding_preserved": True},
                "model_view": {"text": "", "transformation": "utf-8_replace_lossy_view", "lossless_raw_available": True},
                "read_range": {"start_line": 1, "end_line": 0, "total_lines": 0, "byte_start": 0, "byte_end": 0, "next_offset_line": None, "next_byte_offset": None, "truncated": False},
                "content": "",
            }

        fh.seek(0)
        selected_raw = bytearray()
        selected_lines_text: list[str] = []
        total_lines = 0
        byte_start = 0
        cur_bytes = 0
        truncated = False
        next_offset_line: int | None = None
        next_byte_offset: int | None = None
        capped_single_line = False

        for idx, raw_line in enumerate(fh, start=1):
            total_lines = idx
            line_len = len(raw_line)
            if idx < offset_line:
                cur_bytes += line_len
                continue
            if idx == offset_line:
                byte_start = cur_bytes
            if not truncated:
                if len(selected_lines_text) >= limit_lines:
                    truncated = True
                    next_offset_line = idx
                    next_byte_offset = cur_bytes
                elif selected_raw and (len(selected_raw) + line_len) > max_bytes:
                    # C05-03: STOP immediately at boundary instead of skipping this line!
                    truncated = True
                    next_offset_line = idx
                    next_byte_offset = cur_bytes
                elif not selected_raw and line_len > max_bytes:
                    # C05-03: Single line > max_bytes -> return byte subrange of this line
                    sub = raw_line[:max_bytes]
                    selected_raw.extend(sub)
                    selected_lines_text.append(sub.decode("utf-8", errors="replace").rstrip("\r\n"))
                    truncated = True
                    capped_single_line = True
                    next_offset_line = idx
                    next_byte_offset = cur_bytes + len(sub)
                else:
                    selected_raw.extend(raw_line)
                    selected_lines_text.append(raw_line.decode("utf-8", errors="replace").rstrip("\r\n"))
            cur_bytes += line_len

        st_after = os.fstat(fh.fileno())
        consistent = (st_before.st_ino, st_before.st_size, st_before.st_mtime_ns) == (st_after.st_ino, st_after.st_size, st_after.st_mtime_ns)

    if offset_line < 1 or offset_line > total_lines:
        return {"ok": False, "error": "offset_out_of_range", "path": str(path), "total_lines": total_lines}

    raw_bytes = bytes(selected_raw)
    byte_end = byte_start + len(raw_bytes)
    end_line = offset_line if capped_single_line else (offset_line + len(selected_lines_text) - 1)
    mv_text = "\n".join(selected_lines_text)
    return {
        "ok": True,
        "path": str(path),
        "original_artifact_sha256": orig_sha if consistent else "UNKNOWN",
        "revision_consistent": consistent,
        "artifact_size": st_before.st_size,
        "encoding": "utf-8",
        "line_ending": line_ending,
        "read_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "raw": {
            "bytes_b64": base64.b64encode(raw_bytes).decode("ascii"),
            "byte_start": byte_start,
            "byte_end": byte_end,
            "chunk_sha256": _sha256_bytes(raw_bytes),
            "encoding_preserved": True,
        },
        "model_view": {
            "text": mv_text,
            "transformation": "utf-8_replace_lossy_view",
            "lossless_raw_available": True,
        },
        "read_range": {
            "start_line": offset_line,
            "end_line": end_line,
            "total_lines": total_lines,
            "byte_start": byte_start,
            "byte_end": byte_end,
            "next_offset_line": next_offset_line,
            "next_byte_offset": next_byte_offset,
            "truncated": truncated,
            "capped_single_line": capped_single_line,
        },
        "content": mv_text,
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
                body_ln = m.group(2)
                inner_lines.append(body_ln)
                if re.fullmatch(r"\.\.\.\s*\(line truncated to \d+ chars\)", body_ln[2000:] if len(body_ln) > 2000 else ""):
                    truncated = True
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


def _is_sha256(val: Any) -> bool:
    return isinstance(val, str) and len(val) == 64 and all(c in "0123456789abcdef" for c in val.lower())


def resolve_cas_blob_path(cas_dir: Path, sha256_hex: str) -> Path | None:
    if not _is_sha256(sha256_hex):
        return None
    return cas_dir / sha256_hex[:2] / f"{sha256_hex}.blob"


def store_cas_blob(cas_dir: Path, src_path: Path) -> dict[str, Any]:
    """D05: Atomic, streaming, content-addressed immutable raw byte storage with pre-existing & post-write verify."""
    if not src_path.is_file():
        raise FileNotFoundError(str(src_path))
    cas_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = cas_dir / "_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp_file = tmp_dir / f"{os.getpid()}_{int(time.time() * 1000)}.tmp"
    h = hashlib.sha256()
    size = 0
    try:
        with src_path.open("rb") as rf:
            st_before = os.fstat(rf.fileno())
            with tmp_file.open("wb") as wf:
                while True:
                    buf = rf.read(1024 * 1024)
                    if not buf:
                        break
                    h.update(buf)
                    wf.write(buf)
                    size += len(buf)
                wf.flush()
                os.fsync(wf.fileno())
            st_after = os.fstat(rf.fileno())
            if (st_before.st_ino, st_before.st_size, st_before.st_mtime_ns) != (st_after.st_ino, st_after.st_size, st_after.st_mtime_ns):
                raise RuntimeError("TOCTOU_source_changed_during_cas_store")
        sha = h.hexdigest()
        sub = cas_dir / sha[:2]
        sub.mkdir(parents=True, exist_ok=True)
        final_p = sub / f"{sha}.blob"
        # D05: Verify pre-existing CAS blob integrity; repair atomically if corrupt!
        needs_replace = (not final_p.exists()) or (_sha256_file_stream(final_p) != sha)
        if needs_replace:
            os.replace(tmp_file, final_p)
            if _sha256_file_stream(final_p) != sha:
                final_p.unlink(missing_ok=True)
                raise RuntimeError("CAS_post_write_sha256_mismatch")
        else:
            tmp_file.unlink(missing_ok=True)
        return {"sha256": sha, "size": size, "blob_path": str(final_p)}
    finally:
        if tmp_file.exists():
            tmp_file.unlink(missing_ok=True)


def verify_cas_blob(cas_dir: Path, sha256_hex: str) -> Path | None:
    """D05: Stream-verify CAS blob without loading whole file into RAM."""
    bp = resolve_cas_blob_path(cas_dir, sha256_hex)
    if bp is None or not bp.is_file():
        return None
    if _sha256_file_stream(bp) != sha256_hex:
        return None
    return bp


def load_cas_blob(cas_dir: Path, sha256_hex: str) -> bytes | None:
    bp = verify_cas_blob(cas_dir, sha256_hex)
    return bp.read_bytes() if bp is not None else None


def _verify_cas_lines_match_output(cas_blob_path: Path, inner_text: str, start_line: int, end_line: int) -> bool:
    """D01/D02: Stream CAS blob lines [start_line..end_line] and verify they match tool output text."""
    stripped_one = inner_text[:-1] if inner_text.endswith("\n") else inner_text
    out_lines = stripped_one.split("\n") if stripped_one != "" else []
    if not out_lines or end_line < start_line:
        return False
    cas_lines: list[str] = []
    with cas_blob_path.open("rb") as fh:
        for idx, raw_line in enumerate(fh, start=1):
            if idx < start_line:
                continue
            if idx > end_line:
                break
            cas_lines.append(raw_line.decode("utf-8", errors="replace").rstrip("\r\n"))
    if len(cas_lines) != len(out_lines):
        return False
    for cas_ln, out_ln in zip(cas_lines, out_lines):
        if cas_ln == out_ln:
            continue
        if len(cas_ln) > 2000 and out_ln.startswith(cas_ln[:2000]) and re.fullmatch(r"\.\.\.\s*\(line truncated to \d+ chars\)", out_ln[2000:]):
            continue
        return False
    return True


def compare_artifact_read_to_disk(
    raw_output: str,
    disk_path: Path,
    *,
    partial_read: bool = False,
    snapshot: dict[str, Any] | None = None,
    session_id: str | None = None,
    call_id: str | None = None,
    msg_id: str | None = None,
    part_id: str | None = None,
    cas_dir: Path | None = None,
) -> dict[str, Any]:
    """C06: Strict separation of original/read-time/tool-output/current-disk/normalized hashes.

    Enforces mandatory snapshot binding (artifact_id, artifact_revision, session_id, message_id,
    part_id, call_id, filePath, read_ranges, artifact_size, raw_sha256, tool_output_sha256,
    read_timestamp, revision_verified=True) and optional CAS blob hash verification.
    """
    tool_out_sha = _sha256_text(raw_output)
    parsed = parse_opencode_read_output(raw_output)
    read_ranges = parsed.get("read_ranges") or []
    is_partial = bool(partial_read or parsed.get("partial_read"))

    disk_exists = disk_path.is_file()
    disk_sha = _sha256_file_stream(disk_path) if disk_exists else "UNKNOWN"
    disk_size = disk_path.stat().st_size if disk_exists else None

    inner_text = parsed.get("inner_text")
    norm_read_sha = _sha256_text(_normalize_lf_no_trailing(inner_text)) if inner_text is not None else "UNKNOWN"
    if disk_exists and disk_size is not None and disk_size <= 16 * 1024 * 1024:
        norm_disk_sha = _sha256_text(_normalize_lf_no_trailing(disk_path.read_text(encoding="utf-8", errors="replace")))
    else:
        norm_disk_sha = "UNKNOWN"
    norm_eq: bool | str = (
        (norm_read_sha == norm_disk_sha)
        if (norm_read_sha != "UNKNOWN" and norm_disk_sha != "UNKNOWN" and not is_partial)
        else "UNKNOWN"
    )

    # C06-P0-2: Mandatory snapshot binding verification
    snap_valid = isinstance(snapshot, dict)
    if snap_valid:
        req_str = (
            "artifact_id",
            "artifact_revision",
            "session_id",
            "call_id",
            "filePath",
            "read_timestamp",
        )
        if any(not isinstance(snapshot.get(k), str) or not str(snapshot.get(k)).strip() for k in req_str):
            snap_valid = False
        if snapshot.get("revision_verified") is not True:
            snap_valid = False
        if not _is_sha256(snapshot.get("read_time_artifact_sha256")) or not _is_sha256(snapshot.get("original_artifact_sha256")):
            snap_valid = False
        if snapshot.get("read_time_artifact_sha256") != snapshot.get("original_artifact_sha256"):
            snap_valid = False
        if not _is_sha256(snapshot.get("tool_output_sha256")) or snapshot.get("tool_output_sha256") != tool_out_sha:
            snap_valid = False
        if not isinstance(snapshot.get("artifact_size"), int) or int(snapshot["artifact_size"]) < 0:
            snap_valid = False
        snap_ranges = snapshot.get("read_ranges")
        if not isinstance(snap_ranges, list) or not snap_ranges:
            snap_valid = False
        snap_msg_id = snapshot.get("message_id")
        snap_part_id = snapshot.get("part_id")
        snap_sid = str(snapshot.get("session_id") or "").strip()
        snap_cid = str(snapshot.get("call_id") or "").strip()
        if not snap_sid or not snap_cid:
            snap_valid = False
        if snap_msg_id is not None:
            if not isinstance(snap_msg_id, str) or not snap_msg_id.strip():
                snap_valid = False
            elif msg_id is not None and snap_msg_id != msg_id:
                snap_valid = False
        if snap_part_id is not None:
            if not isinstance(snap_part_id, str) or not snap_part_id.strip():
                snap_valid = False
            elif part_id is not None and snap_part_id != part_id:
                snap_valid = False
        if not session_id or snap_sid != session_id:
            snap_valid = False
        if not call_id or snap_cid != call_id:
            snap_valid = False
        if str(snapshot.get("filePath")) != str(disk_path):
            snap_valid = False
        expected_art_id = _sha256_text(str(disk_path))[:16]
        if snapshot.get("artifact_id") != expected_art_id:
            snap_valid = False

    if snap_valid:
        # D01/D02: Fail closed if tool output has no parsed ranges/inner_text or ANY range disagrees with snapshot
        if not read_ranges or inner_text is None or len(read_ranges) != len(snap_ranges):
            snap_valid = False
        else:
            for r_cur, s_cur in zip(read_ranges, snap_ranges):
                if (
                    r_cur.get("start_line") != s_cur.get("start_line")
                    or r_cur.get("end_line") != s_cur.get("end_line")
                    or r_cur.get("total_lines") != s_cur.get("total_lines")
                    or bool(r_cur.get("truncated")) != bool(s_cur.get("truncated"))
                ):
                    snap_valid = False
                    break

    range_match: bool | str = "UNKNOWN"
    cas_verified = False
    authoritative_consumed_bytes_bound = False
    if snap_valid and (cas_dir is not None or snapshot.get("cas_blob_path")):
        bp = resolve_cas_blob_path(cas_dir, str(snapshot["read_time_artifact_sha256"])) if cas_dir is not None else Path(str(snapshot["cas_blob_path"]))
        if bp is None or not bp.is_file() or _sha256_file_stream(bp) != snapshot["read_time_artifact_sha256"] or bp.stat().st_size != int(snapshot["artifact_size"]):
            snap_valid = False
        else:
            cas_verified = True
            consumed_sha = snapshot.get("consumed_bytes_sha256")
            if consumed_sha is not None:
                if _is_sha256(consumed_sha) and consumed_sha == snapshot.get("read_time_artifact_sha256"):
                    authoritative_consumed_bytes_bound = True
                else:
                    snap_valid = False
            range_match = all(
                _verify_cas_lines_match_output(bp, inner_text, int(r_cur["start_line"]), int(r_cur["end_line"]))
                for r_cur in read_ranges
            )
            if not range_match:
                snap_valid = False

    # Exact byte revision requires authoritative native consumed-bytes binding + CAS byte/size binding + full read.
    full_revision_verified = bool(snap_valid and cas_verified and authoritative_consumed_bytes_bound and not is_partial)
    snap_read_sha = str(snapshot.get("read_time_artifact_sha256")) if full_revision_verified else None
    snap_orig_sha = str(snapshot.get("original_artifact_sha256")) if full_revision_verified else None
    artifact_size = int(snapshot["artifact_size"]) if snap_valid else disk_size

    if full_revision_verified and snap_read_sha and disk_sha != "UNKNOWN":
        revision_status = "SAME" if snap_read_sha == disk_sha else "CHANGED"
        file_changed: bool | str = (snap_read_sha != disk_sha)
        provenance_note = "read_time_snapshot_verified"
    else:
        revision_status = "UNKNOWN"
        file_changed = "UNKNOWN"
        if is_partial and range_match is True:
            provenance_note = "partial_read_range_verified_full_revision_unknown"
        elif cas_verified and not authoritative_consumed_bytes_bound and snap_valid:
            provenance_note = "cas_and_normalized_range_verified_exact_consumed_bytes_unknown"
        elif full_revision_verified and disk_sha == "UNKNOWN":
            provenance_note = "read_time_snapshot_verified_disk_file_missing"
        elif isinstance(snapshot, dict) and not snap_valid:
            provenance_note = "snapshot_binding_failed"
        elif is_partial:
            provenance_note = "partial_read_no_snapshot"
        else:
            provenance_note = "no_read_time_snapshot"

    return {
        "original_artifact_sha256": snap_orig_sha or "UNKNOWN",
        "read_time_artifact_sha256": snap_read_sha or "UNKNOWN",
        "artifact_content_sha256": snap_read_sha or "UNKNOWN",
        "tool_output_sha256": tool_out_sha,
        "current_disk_sha256": disk_sha,
        "normalized_text_sha256": norm_read_sha,
        "normalized_equivalence": norm_eq,
        "cas_integrity_verified": cas_verified,
        "normalized_range_match": (range_match is True),
        "range_content_match": range_match,
        "full_revision_verified": full_revision_verified,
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
