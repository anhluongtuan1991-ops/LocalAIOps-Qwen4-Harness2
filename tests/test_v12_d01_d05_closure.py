"""Failing Regression Tests for Final Core Remediation D01-D05."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from runtime.artifact_provenance import (
    compare_artifact_read_to_disk,
    resolve_cas_blob_path,
    store_cas_blob,
)
from runtime.qwen4_tokenizer import count_chat_tokens


def _make_oc_out(fp: Path, lines: list[str]) -> str:
    body = "\n".join(f"{i}: {ln}" for i, ln in enumerate(lines, start=1))
    return f"<path>{fp}</path>\n<type>file</type>\n<content>\n{body}\n\n(End of file - total {len(lines)} lines)\n</content>"


def test_d01_d02_aba_race_output_mismatch_range_and_corrupt_cas(tmp_path: Path) -> None:
    """D01/D02: A->B->A race (output differs from CAS A), wrong range, or corrupt CAS must yield UNKNOWN."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "aba.log"
    rev_a = b"LINE_A1\nLINE_A2\n"
    f.write_bytes(rev_a)
    cas_meta = store_cas_blob(cas_dir, f)
    sha_a = cas_meta["sha256"]

    # Case 1: A -> B -> A race: pre/post both saw A, but ReadTool actually returned B's output!
    out_b = _make_oc_out(f, ["LINE_B1", "LINE_B2"])
    snap_aba = {
        "artifact_id": "art_aba",
        "artifact_revision": f"1:1:{len(rev_a)}:{sha_a[:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": sha_a,
        "read_time_artifact_sha256": sha_a,
        "consumed_bytes_sha256": sha_a,
        "pre_sha256": sha_a,
        "post_sha256": sha_a,
        "revision_verified": True,
        "cas_blob_path": cas_meta["blob_path"],
        "tool_output_sha256": hashlib.sha256(out_b.encode("utf-8")).hexdigest(),
        "artifact_size": len(rev_a),
        "read_timestamp": "2026-12-24T06:25:00Z",
    }
    res_aba = compare_artifact_read_to_disk(
        out_b, f, snapshot=snap_aba, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir
    )
    assert res_aba["revision_status"] == "UNKNOWN"

    # Case 2: Range mismatch (snapshot claims lines 1-5 while output has 1-2)
    out_a = _make_oc_out(f, ["LINE_A1", "LINE_A2"])
    snap_bad_range = dict(snap_aba)
    snap_bad_range["tool_output_sha256"] = hashlib.sha256(out_a.encode("utf-8")).hexdigest()
    snap_bad_range["read_ranges"] = [{"start_line": 1, "end_line": 5, "total_lines": 5, "truncated": False}]
    res_rng = compare_artifact_read_to_disk(
        out_a, f, snapshot=snap_bad_range, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir
    )
    assert res_rng["revision_status"] == "UNKNOWN"

    # Case 3: Unrecognized/empty tool output fails closed to UNKNOWN
    raw_unparsed = "unwrapped plain output"
    snap_unparsed = dict(snap_aba)
    snap_unparsed["tool_output_sha256"] = hashlib.sha256(raw_unparsed.encode("utf-8")).hexdigest()
    res_unp = compare_artifact_read_to_disk(
        raw_unparsed, f, snapshot=snap_unparsed, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir
    )
    assert res_unp["revision_status"] == "UNKNOWN"

    # Case 4: Trailing blank line in read range still verifies SAME
    f_blank = tmp_path / "blank_end.log"
    rev_blank = b"L1\n\n"
    f_blank.write_bytes(rev_blank)
    cas_b = store_cas_blob(cas_dir, f_blank)
    out_blank = _make_oc_out(f_blank, ["L1", ""])
    snap_blank = {
        "artifact_id": hashlib.sha256(str(f_blank).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:1:{len(rev_blank)}:{cas_b['sha256'][:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f_blank),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": cas_b["sha256"],
        "read_time_artifact_sha256": cas_b["sha256"],
        "consumed_bytes_sha256": cas_b["sha256"],
        "pre_sha256": cas_b["sha256"],
        "post_sha256": cas_b["sha256"],
        "revision_verified": True,
        "cas_blob_path": cas_b["blob_path"],
        "tool_output_sha256": hashlib.sha256(out_blank.encode("utf-8")).hexdigest(),
        "artifact_size": len(rev_blank),
        "read_timestamp": "2026-12-24T06:25:00Z",
    }
    res_blank = compare_artifact_read_to_disk(
        out_blank, f_blank, snapshot=snap_blank, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir
    )
    # Case 5: Partial read verifies range_content_match=True while full_revision_verified=False & revision_status='UNKNOWN'
    out_partial = f"<path>{f_blank}</path>\n<type>file</type>\n<content>\n1: L1\n\n(Showing lines 1-1 of 2. Use offset=2 to continue.)\n</content>"
    snap_part = dict(snap_blank)
    snap_part["read_ranges"] = [{"start_line": 1, "end_line": 1, "total_lines": 2, "truncated": True}]
    snap_part["tool_output_sha256"] = hashlib.sha256(out_partial.encode("utf-8")).hexdigest()
    res_part = compare_artifact_read_to_disk(
        out_partial, f_blank, snapshot=snap_part, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir
    )
    assert res_part["range_content_match"] is True
    assert res_part["full_revision_verified"] is False
    assert res_part["revision_status"] == "UNKNOWN"

    assert res_blank["revision_status"] == "SAME"


def test_d03_proven_bound_and_unknown_safe_fit(monkeypatch) -> None:
    """D03: Ambiguous zone (token_estimate <= avail < proven_upper_bound) or unverified context must yield safe_fit='UNKNOWN'."""
    monkeypatch.delenv("AIOPS_CONTEXT_LIMIT", raising=False)
    monkeypatch.setenv("AIOPS_STRATA_MODELS_URL", "http://127.0.0.1:59999/v1/models")
    from runtime import qwen4_tokenizer as qt
    qt._RUNTIME_CTX_CACHE.clear()

    res = count_chat_tokens([{"role": "user", "content": "SELECT 1;"}])
    assert "proven_upper_bound" in res
    assert res.get("safe_fit") == "UNKNOWN"
    assert res["fits"] is False


def test_d04_export_historical_revision_after_file_deleted(tmp_path: Path, monkeypatch) -> None:
    """D04: Historical export from CAS + snapshot binding must succeed (200) even after original file is deleted."""
    import io
    import urllib.parse
    from runtime import web_server as ws

    ws_root = tmp_path / "workspace" / "portal_live"
    ws_root.mkdir(parents=True)
    snap_dir = tmp_path / "auto_learning" / "read_snapshots"
    cas_dir = tmp_path / "auto_learning" / "cas_blobs"
    snap_dir.mkdir(parents=True)

    f = ws_root / "deleted_later.log"
    rev_a = b"HISTORICAL_BYTES_A\r\n"
    f.write_bytes(rev_a)
    cas_meta = store_cas_blob(cas_dir, f)
    sha_a = cas_meta["sha256"]
    (snap_dir / "ses_1_call_1.json").write_text(
        json.dumps({"filePath": str(f), "read_time_artifact_sha256": sha_a, "revision_verified": True}),
        encoding="utf-8",
    )
    # Delete the original file!
    f.unlink()

    monkeypatch.setattr(ws, "DEFAULT_DATA_DIR", tmp_path)
    monkeypatch.setenv("AIOPS_READ_SNAPSHOT_DIR", str(snap_dir))
    monkeypatch.setenv("AIOPS_CAS_DIR", str(cas_dir))

    # Exercise handler helper directly
    body_bytes, status_code, headers = ws._resolve_artifact_export_response(str(f), sha_a)  # type: ignore[attr-defined]
    assert status_code == 200
    assert body_bytes == rev_a
    assert headers["X-Artifact-SHA256"] == sha_a


def test_d05_streaming_cas_existing_corrupt_repair(tmp_path: Path) -> None:
    """D05: Pre-existing corrupt CAS blob at target path must be detected and repaired atomically."""
    cas_dir = tmp_path / "cas"
    src = tmp_path / "src.bin"
    raw = b"VALID_CAS_BYTES_" * 100
    src.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()

    # Pre-seed corrupt blob at the CAS target path
    bp = resolve_cas_blob_path(cas_dir, sha)
    assert bp is not None
    bp.parent.mkdir(parents=True, exist_ok=True)
    bp.write_bytes(b"CORRUPTED_GARBAGE")

    # store_cas_blob must detect corruption of existing blob and repair it!
    meta = store_cas_blob(cas_dir, src)
    assert meta["sha256"] == sha
    assert bp.read_bytes() == raw
