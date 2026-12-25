"""Failing Regression Tests for Final Defect Closure D01-D04."""
from __future__ import annotations

import hashlib
import io
import json
import urllib.error
from pathlib import Path

from runtime.artifact_provenance import compare_artifact_read_to_disk, store_cas_blob
from runtime.auto_learning import assess_knowledge_application, model_reflect_session, model_verify_knowledge


def _http_400_overflow() -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "http://127.0.0.1:8080/v1/chat/completions",
        400,
        "Bad Request",
        {},
        io.BytesIO(b'{"error":{"type":"invalid_request_error","message":"request exceeds the context window"}}'),
    )


def test_d01_overflow_more_than_4_splits_preserves_prior_notes() -> None:
    """D01: >4 halvings (e.g. 64K -> 1.5K) must NOT fail at retry=4 and must NOT re-run already completed chunks."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check " + ("A" * 200)}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "tool-calls"}, "parts": [{"id": "p2", "type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"command": "curl"}, "output": "404 " + ("B" * 6000)}}]},
        {"info": {"id": "m3", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p3", "type": "text", "text": "Fixed"}]},
    ]
    chunk1_calls = {"m1_done": 0}

    def caller(messages, **kwargs):
        u = messages[1]["content"]
        # Overflow whenever user payload > 2000 chars (64000 -> 32000 -> 16000 -> 8000 -> 4000 -> 2000 -> 1000 = 6 splits > 4!)
        if len(u) > 2000:
            raise _http_400_overflow()
        sys_txt = messages[0]["content"]
        if "chunk" in sys_txt.lower() and "should_learn" not in sys_txt:
            if "m1" in u:
                chunk1_calls["m1_done"] += 1
            return {"request_id": "rc", "model": "qwen4", "content": json.dumps({"chunk_findings": ["f"], "cited_msg_ids": ["m2"]}), "prompt_tokens": 50, "completion_tokens": 10, "elapsed_s": 0.01}
        return {
            "request_id": "rf",
            "model": "qwen4",
            "content": json.dumps({
                "should_learn": True,
                "category": "error_self_corrected",
                "title": "T",
                "cue": "C",
                "applicability_conditions": ["a"],
                "generalized_lesson": "L",
                "ephemeral_observations": [],
                "evidence_citations": [{"msg_id": "m2", "tool": "bash", "claim": "404", "verified_by_output": True}],
                "semantic_relation": "unique",
                "target_id": None,
                "relation_reason": "r",
            }),
            "prompt_tokens": 50,
            "completion_tokens": 10,
            "elapsed_s": 0.01,
        }

    res = model_reflect_session("ses_d01_6splits", msgs, max_chunk_chars=64000, model_caller=caller)
    assert res.get("eligible") is True
    assert res.get("evidence_coverage", {}).get("overflow_retries", 0) > 4
    # Chunk 1 (m1) must NOT be re-executed multiple times after completing!
    assert chunk1_calls["m1_done"] <= 2


def test_d02_catalog_and_retrieved_content_overflow_recovery() -> None:
    """D02: Huge existing_catalog or retrieved_content causing final-step overflow must consolidate/split instead of failing."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Fix 502"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "Used /stats;csv"}]},
    ]
    huge_catalog = [{"candidate_id": f"c_{i}", "category": "incident_rca", "session_title": f"T{i}", "cue": "c", "applicability_conditions": ["x"], "generalized_lesson": "L" * 400, "admission_status": "ADMITTED"} for i in range(15)]

    def bounded_caller(messages, **kwargs):
        u = messages[1]["content"]
        if len(u) > 3000:
            raise _http_400_overflow()
        sys_txt = messages[0]["content"]
        if "chunk_findings" in sys_txt or "chunk_observations" in sys_txt or '"notes"' in sys_txt:
            return {"request_id": "rc", "model": "qwen4", "content": json.dumps({"chunk_findings": ["f"], "cited_msg_ids": ["m2"], "chunk_observations": ["o"], "notes": ["n"]}), "prompt_tokens": 30, "completion_tokens": 10, "elapsed_s": 0.01}
        if "consolidate" in sys_txt.lower() or "summarize" in sys_txt.lower():
            return {"request_id": "rs", "model": "qwen4", "content": json.dumps({"summary_items": ["condensed"]}), "prompt_tokens": 30, "completion_tokens": 10, "elapsed_s": 0.01}
        if "Knowledge Application Auditor" in sys_txt:
            return {"request_id": "ra", "model": "qwen4", "content": json.dumps({"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "ok", "cited_evidence": [{"msg_id": "m2", "part_id": "p2", "tool": "none", "explanation": "ok"}]}), "prompt_tokens": 30, "completion_tokens": 10, "elapsed_s": 0.01}
        return {
            "request_id": "rf",
            "model": "qwen4",
            "content": json.dumps({
                "should_learn": True,
                "category": "first_try_success",
                "title": "T",
                "cue": "C",
                "applicability_conditions": ["a"],
                "generalized_lesson": "L",
                "ephemeral_observations": [],
                "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "ok", "verified_by_output": True}],
                "semantic_relation": "unique",
                "target_id": None,
                "relation_reason": "r",
            }),
            "prompt_tokens": 30,
            "completion_tokens": 10,
            "elapsed_s": 0.01,
        }

    res_ref = model_reflect_session("ses_d02_cat", msgs, existing_catalog=huge_catalog, max_chunk_chars=2000, model_caller=bounded_caller)
    assert res_ref.get("eligible") is True

    huge_exp = "Lesson line.\n" * 400
    res_app = assess_knowledge_application("ses_d02_app", msgs, retrieved_path="/tmp/e.md", retrieved_content=huge_exp, max_chunk_chars=2000, model_caller=bounded_caller)
    assert res_app.get("application_status") == "APPLIED"


def test_d03_missing_snapshot_message_or_part_id_returns_unknown(tmp_path: Path) -> None:
    """D03: Caller msg_id/part_id MUST NOT substitute for missing snapshot message_id/part_id."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "id.log"
    raw = b"L1\n"
    f.write_bytes(raw)
    cas_meta = store_cas_blob(cas_dir, f)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n\n(End of file - total 1 lines)\n</content>"
    snap_null_ids = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:1:{len(raw)}:{cas_meta['sha256'][:16]}",
        "session_id": "ses_1",
        "message_id": None,
        "part_id": None,
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 1, "total_lines": 1, "truncated": False}],
        "original_artifact_sha256": cas_meta["sha256"],
        "read_time_artifact_sha256": cas_meta["sha256"],
        "consumed_bytes_sha256": cas_meta["sha256"],
        "revision_verified": True,
        "cas_blob_path": cas_meta["blob_path"],
        "tool_output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-24T07:30:00Z",
    }
    res = compare_artifact_read_to_disk(out, f, snapshot=snap_null_ids, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res["full_revision_verified"] is False
    assert res["revision_status"] == "UNKNOWN"


def test_d04_crlf_changed_and_aba_mismatch_unknown(tmp_path: Path) -> None:
    """D04: CRLF/LF mismatch -> CHANGED (or UNKNOWN without snapshot); A->B->A / output mismatch -> UNKNOWN."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "rev.txt"
    f.write_bytes(b"line1\r\nline2\r\n")
    cas_meta = store_cas_blob(cas_dir, f)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: line1\n2: line2\n\n(End of file - total 2 lines)\n</content>"
    snap_ok = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:2:{len(b'line1\r\nline2\r\n')}:{cas_meta['sha256'][:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": cas_meta["sha256"],
        "read_time_artifact_sha256": cas_meta["sha256"],
        "consumed_bytes_sha256": cas_meta["sha256"],
        "revision_verified": True,
        "cas_blob_path": cas_meta["blob_path"],
        "tool_output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
        "artifact_size": len(b"line1\r\nline2\r\n"),
        "read_timestamp": "2026-12-24T07:30:00Z",
    }
    # Disk changes from CRLF to LF -> CHANGED (never SAME)
    f.write_bytes(b"line1\nline2\n")
    res_changed = compare_artifact_read_to_disk(out, f, snapshot=snap_ok, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res_changed["revision_status"] == "CHANGED"
    assert res_changed["normalized_equivalence"] is True

    # Without snapshot -> UNKNOWN & full_revision_verified=False
    res_nosnap = compare_artifact_read_to_disk(out, f, snapshot=None, cas_dir=cas_dir)
    assert res_nosnap["revision_status"] == "UNKNOWN"
    assert res_nosnap["full_revision_verified"] is False

    # A->B->A / tool output mismatch against CAS -> UNKNOWN & full_revision_verified=False
    f.write_bytes(b"line1\r\nline2\r\n")
    tampered_out = out.replace("line2", "tampered")
    res_aba = compare_artifact_read_to_disk(tampered_out, f, snapshot=snap_ok, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res_aba["revision_status"] == "UNKNOWN"
    assert res_aba["full_revision_verified"] is False
