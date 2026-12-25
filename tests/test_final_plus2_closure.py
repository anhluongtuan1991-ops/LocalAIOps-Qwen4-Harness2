from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import pytest

from runtime.artifact_provenance import compare_artifact_read_to_disk, store_cas_blob
from runtime.auto_learning import (
    assess_knowledge_application,
    default_strata_model_caller,
    model_reflect_session,
    model_verify_knowledge,
)


class _FakeHttpResp:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_f01_production_caller_forwards_finish_reason_and_raw_response(monkeypatch) -> None:
    """F01: default_strata_model_caller must forward finish_reason and preserve raw_response."""
    strata_resp = {
        "id": "chatcmpl-f01",
        "model": "qwen4-35b-a3b-compact",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": '{"ok": true}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 4},
    }
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(strata_resp))
    out = default_strata_model_caller([{"role": "user", "content": "hi"}])
    assert out["finish_reason"] == "stop"
    assert out["raw_response"] == strata_resp


def test_f01_production_caller_rejects_length_missing_finish_and_invalid_json(monkeypatch) -> None:
    """F01: Reflection, Verification, Assessment via default_strata_model_caller must reject length/missing finish_reason/invalid JSON."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "Done"}]},
    ]
    cand = {
        "candidate_id": "c1",
        "category": "first_try_success",
        "generalized_lesson": "L",
        "applicability_conditions": ["a"],
        "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "Done", "verified_by_output": True}],
        "evidence_coverage": {"full_coverage": True},
    }
    valid_ref = json.dumps({
        "should_learn": True, "category": "first_try_success", "title": "T", "cue": "C",
        "applicability_conditions": ["a"], "generalized_lesson": "L", "ephemeral_observations": [],
        "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "Done", "verified_by_output": True}],
        "semantic_relation": "unique", "target_id": None, "relation_reason": "r",
    })
    valid_ver = json.dumps({
        "knowledge_verified": True, "verification_reason": "ok",
        "verified_claims": ["Done"], "unsupported_claims": [], "hypotheses_or_recommendations": [],
    })
    valid_app = json.dumps({
        "application_status": "APPLIED", "demonstrated_benefit": True,
        "assessment_reason": "ok", "cited_evidence": [{"msg_id": "m2", "part_id": "p2", "tool": "none", "explanation": "ok"}],
    })

    # 1. Valid JSON but finish_reason="length" -> MUST reject across all 3 pipelines
    for fn_call, body in (
        (lambda: model_reflect_session("s1", msgs, max_chunk_chars=64000), valid_ref),
        (lambda: model_verify_knowledge(cand, msgs, max_chunk_chars=64000), valid_ver),
        (lambda: assess_knowledge_application("s1", msgs, retrieved_path="/tmp/e.md", retrieved_content="Exp", max_chunk_chars=64000), valid_app),
    ):
        resp = {"id": "c1", "model": "qwen4", "choices": [{"message": {"content": body}, "finish_reason": "length"}], "usage": {}}
        monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300, r=resp: _FakeHttpResp(r))
        with pytest.raises(ValueError, match="finish_reason|truncated|incomplete"):
            fn_call()

    # 2. Missing finish_reason -> MUST reject
    resp_missing = {"id": "c2", "model": "qwen4", "choices": [{"message": {"content": valid_ref}}], "usage": {}}
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(resp_missing))
    with pytest.raises(ValueError, match="finish_reason"):
        model_reflect_session("s2", msgs, max_chunk_chars=64000)

    # 3. Invalid JSON with finish_reason="stop" -> MUST reject
    resp_bad_json = {"id": "c3", "model": "qwen4", "choices": [{"message": {"content": "not json"}, "finish_reason": "stop"}], "usage": {}}
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(resp_bad_json))
    with pytest.raises(ValueError, match="valid JSON"):
        model_reflect_session("s3", msgs, max_chunk_chars=64000)


def test_f02_full_revision_verified_requires_cas_byte_size_and_no_norm_conflation(tmp_path: Path) -> None:
    """F02: full_revision_verified requires authoritative CAS byte/size binding, never normalized range match alone."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "exact.txt"
    raw = b"alpha\r\nbeta\r\n"
    f.write_bytes(raw)
    cm = store_cas_blob(cas_dir, f)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: alpha\n2: beta\n\n(End of file - total 2 lines)\n</content>"
    snap = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:2:{len(raw)}:{cm['sha256'][:16]}",
        "session_id": "s1",
        "message_id": "m1",
        "part_id": "p1",
        "call_id": "c1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": cm["sha256"],
        "read_time_artifact_sha256": cm["sha256"],
        "consumed_bytes_sha256": cm["sha256"],
        "revision_verified": True,
        "cas_blob_path": cm["blob_path"],
        "tool_output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-24T13:00:00Z",
    }
    res_ok = compare_artifact_read_to_disk(out, f, snapshot=snap, session_id="s1", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_ok["full_revision_verified"] is True
    assert res_ok["revision_status"] == "SAME"
    assert res_ok["normalized_range_match"] is True

    # Tampered artifact_size (byte-size mismatch against CAS blob) -> MUST fail closed to UNKNOWN
    snap_bad_sz = {**snap, "artifact_size": len(raw) + 1}
    res_bad_sz = compare_artifact_read_to_disk(out, f, snapshot=snap_bad_sz, session_id="s1", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_bad_sz["full_revision_verified"] is False
    assert res_bad_sz["revision_status"] == "UNKNOWN"
