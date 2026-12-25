"""Failing Regression Tests for Complete V13 Acceptance (Overflow Recovery & Multi-Range Provenance)."""
from __future__ import annotations

import hashlib
import io
import json
import urllib.error
from pathlib import Path

from runtime.artifact_provenance import compare_artifact_read_to_disk, store_cas_blob
from runtime.auto_learning import assess_knowledge_application, model_reflect_session, model_verify_knowledge


def test_v14_overflow_recovery_all_three_pipelines_and_telemetry_resilience(monkeypatch) -> None:
    """Overflow HTTP 400 on initial chunk/synthesis must trigger lossless re-chunking and complete all 3 pipelines."""
    import runtime.auto_learning as al

    # Telemetry failure must NEVER block Model invocation
    def broken_telemetry(*args, **kwargs):
        raise RuntimeError("telemetry_boom")

    monkeypatch.setattr(al, "count_chat_tokens", broken_telemetry)

    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check port 18404 " + ("A" * 2500)}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "tool-calls"}, "parts": [{"id": "p2", "type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"command": "curl -s http://127.0.0.1:18404/"}, "output": "404 " + ("B" * 2500)}}]},
        {"info": {"id": "m3", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p3", "type": "text", "text": "Fixed with /stats;csv " + ("C" * 2500)}]},
    ]

    # Simulate Strata HTTP 400 overflow whenever user payload > 4500 chars
    def size_bounded_caller(messages, **kwargs):
        u_len = len(messages[1]["content"])
        if u_len > 4500:
            raise urllib.error.HTTPError(
                "http://127.0.0.1:8080/v1/chat/completions",
                400,
                "Bad Request",
                {},
                io.BytesIO(b'{"error":{"type":"invalid_request_error","message":"request exceeds the context window"}}'),
            )
        sys_txt = messages[0]["content"]
        if "chunk" in sys_txt.lower() and ("return only json" in sys_txt.lower() or "return json:" in sys_txt.lower()) and "should_learn" not in sys_txt:
            return {"request_id": "r_c", "model": "qwen4", "content": json.dumps({"chunk_findings": ["checked 18404"], "cited_msg_ids": ["m2"], "chunk_observations": ["ok"], "notes": ["ok"]}), "prompt_tokens": 100, "completion_tokens": 20, "elapsed_s": 0.1}
        if "Knowledge Verification Auditor" in sys_txt:
            return {"request_id": "r_v", "model": "qwen4", "content": json.dumps({"knowledge_verified": True, "verification_reason": "verified", "verified_claims": ["404"], "hypotheses_or_recommendations": [], "unresolved_factual_claims": []}), "prompt_tokens": 100, "completion_tokens": 20, "elapsed_s": 0.1}
        if "Knowledge Application Auditor" in sys_txt:
            return {"request_id": "r_a", "model": "qwen4", "content": json.dumps({"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "applied", "cited_evidence": [{"msg_id": "m2", "part_id": "p2", "tool": "bash", "explanation": "used"}]}), "prompt_tokens": 100, "completion_tokens": 20, "elapsed_s": 0.1}
        return {
            "request_id": "r_f",
            "model": "qwen4",
            "content": json.dumps({
                "should_learn": True,
                "category": "error_self_corrected",
                "title": "HAProxy stats",
                "cue": "404 on stats",
                "applicability_conditions": ["haproxy"],
                "generalized_lesson": "Use /stats;csv",
                "ephemeral_observations": [],
                "evidence_citations": [{"msg_id": "m2", "tool": "bash", "claim": "404", "verified_by_output": True}],
                "semantic_relation": "unique",
                "target_id": None,
                "relation_reason": "new",
            }),
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "elapsed_s": 0.1,
        }

    # Initial max_chunk_chars=12000 will overflow (>4500), forcing adaptive re-chunking & recovery!
    res_ref = model_reflect_session("ses_ov", msgs, max_chunk_chars=12000, model_caller=size_bounded_caller)
    assert res_ref.get("eligible") is True
    assert res_ref.get("evidence_coverage", {}).get("overflow_recovered") is True

    res_ver = model_verify_knowledge(res_ref, msgs, max_chunk_chars=12000, model_caller=size_bounded_caller)
    assert res_ver.get("knowledge_verified") is True

    res_app = assess_knowledge_application("ses_ov", msgs, retrieved_path="/tmp/exp.md", retrieved_content="Use /stats;csv", max_chunk_chars=12000, model_caller=size_bounded_caller)
    assert res_app.get("application_status") == "APPLIED"


def test_v14_multi_range_mismatch_and_artifact_id_mismatch(tmp_path: Path) -> None:
    """D01/D02: All ranges (not just index 0) and artifact_id must match snapshot."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "multi.log"
    raw = b"L1\nL2\n"
    f.write_bytes(raw)
    cas_meta = store_cas_blob(cas_dir, f)
    sha = cas_meta["sha256"]
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n2: L2\n\n(End of file - total 2 lines)\n</content>"
    bad_art_snap = {
        "artifact_id": "wrong_id_00000000",
        "artifact_revision": f"1:1:{len(raw)}:{sha[:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": sha,
        "read_time_artifact_sha256": sha,
        "revision_verified": True,
        "cas_blob_path": cas_meta["blob_path"],
        "tool_output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-24T07:00:00Z",
    }
    res = compare_artifact_read_to_disk(out, f, snapshot=bad_art_snap, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res["revision_status"] == "UNKNOWN"

    # Also test valid artifact_id with multi-range / truncated / total_lines mismatch
    valid_art_id = hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16]
    multi_range_snap = dict(bad_art_snap)
    multi_range_snap["artifact_id"] = valid_art_id
    multi_range_snap["read_ranges"] = [
        {"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False},
        {"start_line": 2, "end_line": 2, "total_lines": 2, "truncated": False},
    ]
    res_mr = compare_artifact_read_to_disk(out, f, snapshot=multi_range_snap, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res_mr["revision_status"] == "UNKNOWN"

    trunc_mismatch_snap = dict(bad_art_snap)
    trunc_mismatch_snap["artifact_id"] = valid_art_id
    trunc_mismatch_snap["read_ranges"] = [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": True}]
    res_tr = compare_artifact_read_to_disk(out, f, snapshot=trunc_mismatch_snap, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert res_tr["revision_status"] == "UNKNOWN"
