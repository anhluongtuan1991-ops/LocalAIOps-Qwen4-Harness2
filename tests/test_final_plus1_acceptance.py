from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from runtime.artifact_provenance import compare_artifact_read_to_disk, store_cas_blob
from runtime.auto_learning import (
    _build_lossless_trace,
    _split_overflowing_chunk,
    model_reflect_session,
    reconstruct_lossless_trace,
)


def test_f01_no_arbitrary_100_180_char_floor_with_unicode_crlf_json() -> None:
    """F01: Splitting must not stop arbitrarily at 100 or 180 chars; Unicode/CRLF/JSON must reconstruct byte-for-byte."""
    msgs = [
        {
            "info": {"id": "m1", "role": "assistant", "finish": "stop"},
            "parts": [
                {"id": "p1", "type": "text", "text": "Lỗi tiếng Việt\r\n{\"k\":\"v\"}\r\n" + ("ă" * 40)},
            ],
        }
    ]
    full_trace, _, _, _ = _build_lossless_trace(msgs)
    # Force splitting even below 180 and 100 chars (down to <= 70 chars for raw_part_chunk)
    queue: list[list[dict[str, Any]]] = [full_trace]
    leaf: list[list[dict[str, Any]]] = []
    splits = 0
    while queue:
        ch = queue.pop(0)
        item = ch[0]
        if len(ch) == 1 and "raw_part_chunk" in item and len(str(item["raw_part_chunk"])) <= 15:
            leaf.append(ch)
            continue
        sp = _split_overflowing_chunk(ch)
        if sp is not None:
            splits += 1
            queue = [sp[0], sp[1]] + queue
        else:
            leaf.append(ch)
    assert splits >= 5  # >4 splits and went below 100/180 char thresholds
    assert reconstruct_lossless_trace(leaf) == full_trace


def test_f01_truncated_or_malformed_chunk_output_rejected() -> None:
    """F01: Truncated (finish='length') or malformed/empty chunk output must NOT count as analyzed_chunks."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "A" * 300}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "B" * 300}]},
    ]

    def truncated_caller(messages, **kwargs):
        return {
            "request_id": "r_trunc",
            "model": "qwen4",
            "finish": "length",
            "content": '{"chunk_findings": ["partial"]}',
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "elapsed_s": 0.01,
        }

    with pytest.raises(ValueError, match="truncated|incomplete|invalid"):
        model_reflect_session("ses_trunc", msgs, max_chunk_chars=350, model_caller=truncated_caller)

    def empty_dict_caller(messages, **kwargs):
        return {
            "request_id": "r_empty",
            "model": "qwen4",
            "finish": "stop",
            "content": "{}",
            "prompt_tokens": 10,
            "completion_tokens": 2,
            "elapsed_s": 0.01,
        }

    with pytest.raises(ValueError, match="empty|invalid|missing"):
        model_reflect_session("ses_empty", msgs, max_chunk_chars=350, model_caller=empty_dict_caller)

    def cancelled_caller(messages, **kwargs):
        return {"request_id": "r_can", "model": "qwen4", "finish": "cancel", "content": '{"chunk_observations": ["x"], "notes": ["x"]}', "prompt_tokens": 10, "completion_tokens": 2, "elapsed_s": 0.01}

    from runtime.auto_learning import assess_knowledge_application, model_verify_knowledge
    cand = {"candidate_id": "c1", "category": "first_try_success", "generalized_lesson": "L", "applicability_conditions": ["a"], "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "ok", "verified_by_output": True}], "evidence_coverage": {"full_coverage": True}}
    with pytest.raises(ValueError, match="truncated|incomplete"):
        model_verify_knowledge(cand, msgs, max_chunk_chars=350, model_caller=cancelled_caller)
    with pytest.raises(ValueError, match="truncated|incomplete"):
        assess_knowledge_application("ses_can", msgs, retrieved_path="/tmp/e.md", retrieved_content="Exp", max_chunk_chars=350, model_caller=cancelled_caller)


def test_f02_partial_read_normalized_range_match_and_deleted_file_export(tmp_path: Path) -> None:
    """F02: Partial read exposes normalized_range_match=True while full_revision_verified=False; deleted disk file still supports CAS."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "hist.log"
    raw = b"L1\r\nL2\r\nL3\r\n"
    f.write_bytes(raw)
    cm = store_cas_blob(cas_dir, f)

    # Partial read (lines 1-2 of 3)
    out_partial = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n2: L2\n\n(Showing lines 1-2 of 3. Use 'offset' to read beyond line 2)\n</content>"
    snap_partial = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:2:{len(raw)}:{cm['sha256'][:16]}",
        "session_id": "ses_p",
        "message_id": "m1",
        "part_id": "p1",
        "call_id": "c1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 3, "truncated": True}],
        "original_artifact_sha256": cm["sha256"],
        "read_time_artifact_sha256": cm["sha256"],
        "revision_verified": True,
        "cas_blob_path": cm["blob_path"],
        "tool_output_sha256": hashlib.sha256(out_partial.encode("utf-8")).hexdigest(),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-24T12:00:00Z",
    }
    res_p = compare_artifact_read_to_disk(out_partial, f, snapshot=snap_partial, session_id="ses_p", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_p["full_revision_verified"] is False
    assert res_p["revision_status"] == "UNKNOWN"
    assert res_p["normalized_range_match"] is True

    # Full read, then file deleted from disk -> historical export via CAS still works, revision_status=UNKNOWN
    out_full = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n2: L2\n3: L3\n\n(End of file - total 3 lines)\n</content>"
    snap_full = {
        **snap_partial,
        "artifact_revision": f"1:3:{len(raw)}:{cm['sha256'][:16]}",
        "consumed_bytes_sha256": cm["sha256"],
        "read_ranges": [{"start_line": 1, "end_line": 3, "total_lines": 3, "truncated": False}],
        "tool_output_sha256": hashlib.sha256(out_full.encode("utf-8")).hexdigest(),
    }
    f.unlink()
    res_del = compare_artifact_read_to_disk(out_full, f, snapshot=snap_full, session_id="ses_p", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_del["revision_status"] == "UNKNOWN"
    assert res_del["read_time_artifact_sha256"] == cm["sha256"]
    assert res_del["normalized_range_match"] is True
