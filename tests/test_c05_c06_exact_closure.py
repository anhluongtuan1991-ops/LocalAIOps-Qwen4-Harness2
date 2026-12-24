"""G1 Regression Tests for C05/C06 Exact Defect Closure."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import pytest

from runtime.artifact_provenance import (
    compare_artifact_read_to_disk,
    compute_range_coverage,
    read_artifact_range,
)
from runtime.qwen4_tokenizer import count_chat_tokens


def test_c05_01_exact_vs_margin_separated(monkeypatch) -> None:
    """C05-01: token_count must NOT include safety margin; margin/reserve/effective_context must be separate."""
    monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "262144")
    res = count_chat_tokens([{"role": "user", "content": "SELECT 1;"}])
    assert "token_count" in res
    assert "safety_margin" in res
    assert "output_reserve" in res
    assert "effective_context" in res
    assert "available_input_budget" in res
    assert res["available_input_budget"] == res["effective_context"] - res["output_reserve"] - res["safety_margin"]


def test_c05_02_conservative_bound_and_unverified_context(monkeypatch) -> None:
    """C05-02: Fallback estimator must bound 1-byte/token inputs (digits/punctuation/unicode); unverified context cannot claim verified."""
    monkeypatch.setenv("AIOPS_QWEN4_TOKENIZER_DIR", "/nonexistent/tok")
    monkeypatch.delenv("AIOPS_CONTEXT_LIMIT", raising=False)
    monkeypatch.setenv("AIOPS_STRATA_MODELS_URL", "http://127.0.0.1:59999/v1/models")

    # Force refresh of cached context capability
    from runtime import qwen4_tokenizer as qt
    qt._RUNTIME_CTX_CACHE.update({"ts": 0.0, "context_limit": None, "source": "uninitialized"})

    # 1000 digits -> in Qwen4 each digit is 1 token (>= 1000 tokens)!
    digits_msg = [{"role": "user", "content": "1234567890" * 100}]
    res = count_chat_tokens(digits_msg)
    assert res["mode"] == "ESTIMATED"
    assert res["token_count"] >= 1000
    assert res.get("context_verified") is False


def test_c05_03_no_skipped_lines_and_oversized_single_line(tmp_path: Path) -> None:
    """C05-03: 10KB, 45KB, 1KB lines with 50KB window must NOT skip line 2; oversized single line uses byte subrange."""
    f = tmp_path / "skip_test.log"
    l1 = b"A" * (10 * 1024) + b"\n"
    l2 = b"B" * (45 * 1024) + b"\n"
    l3 = b"C" * (1 * 1024) + b"\n"
    raw = l1 + l2 + l3
    f.write_bytes(raw)

    r1 = read_artifact_range(f, offset_line=1, limit_lines=100, max_bytes=50 * 1024)
    # Must stop after line 1 (NOT skip line 2 and read line 3!)
    assert r1["read_range"]["start_line"] == 1
    assert r1["read_range"]["end_line"] == 1
    assert r1["read_range"]["next_offset_line"] == 2
    assert r1["read_range"]["truncated"] is True

    # Line 2 (45KB) fits in next 50KB window; or if window is 20KB, byte subrange splits it losslessly
    r2_a = read_artifact_range(f, offset_line=2, limit_lines=100, max_bytes=20 * 1024)
    assert r2_a["raw"]["byte_start"] == len(l1)
    assert r2_a["read_range"]["truncated"] is True
    assert r2_a["read_range"]["next_byte_offset"] == len(l1) + 20 * 1024


def test_c05_04_lossless_raw_reconstruction_and_strict_coverage(tmp_path: Path) -> None:
    """C05-04: Must reconstruct exact raw SHA-256 across CRLF/LF/invalid UTF-8/no-trailing-nl/empty/EOF & reject invalid ranges."""
    # 1. Invalid UTF-8 + CRLF + LF + no trailing newline
    payload = b"hdr\r\n\xff\xfe\xfd\nbinary_tail_no_nl"
    f = tmp_path / "raw.bin"
    f.write_bytes(payload)

    chunks = []
    byte_off = 0
    while True:
        r = read_artifact_range(f, byte_offset=byte_off, max_bytes=10)
        chunks.append(base64.b64decode(r["raw"]["bytes_b64"]))
        if not r["read_range"]["truncated"]:
            break
        byte_off = r["read_range"]["next_byte_offset"]
    reconstructed = b"".join(chunks)
    assert hashlib.sha256(reconstructed).hexdigest() == hashlib.sha256(payload).hexdigest()

    # 2. Empty file
    f_empty = tmp_path / "empty.txt"
    f_empty.write_bytes(b"")
    re = read_artifact_range(f_empty, offset_line=1, limit_lines=10)
    assert re["ok"] is True
    assert re["artifact_size"] == 0
    assert re["raw"]["bytes_b64"] == ""

    # 3. Out-of-range offset
    ro = read_artifact_range(f, offset_line=999, limit_lines=10)
    assert ro["ok"] is False

    # 4. Coverage rejects out-of-bounds and mixed revisions (no silent clamping)
    with pytest.raises(ValueError):
        compute_range_coverage([(1, 10)], total_units=5)
    with pytest.raises(ValueError):
        compute_range_coverage([(1, 2)], total_units=5, revision="rev1", expected_revision="rev2")


def test_c06_02_snapshot_binding_verification(tmp_path: Path) -> None:
    """C06-02: Snapshot must bind session_id, call_id, filePath, and tool_output_sha256; mismatch yields UNKNOWN."""
    f = tmp_path / "x.md"
    raw = b"hello\n"
    f.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    oc_out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: hello\n\n(End of file - total 1 lines)\n</content>"
    bad_snap = {
        "session_id": "ses_other",
        "call_id": "call_1",
        "filePath": str(f),
        "read_time_artifact_sha256": sha,
        "tool_output_sha256": "deadbeef",
    }
    cmp_bad = compare_artifact_read_to_disk(oc_out, f, snapshot=bad_snap, session_id="ses_1", call_id="call_1")
    assert cmp_bad["revision_status"] == "UNKNOWN"
