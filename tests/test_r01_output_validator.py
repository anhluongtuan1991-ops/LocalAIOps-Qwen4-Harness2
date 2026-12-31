from __future__ import annotations

import json
from pathlib import Path

import pytest

from runtime.auto_learning import (
    AutoLearningStore,
    _validate_model_invocation_output,
    assess_knowledge_application,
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


def test_r01_validator_required_list_key_cases() -> None:
    """R01: When required_list_key is set, missing/null/non-list MUST raise; valid/empty list & optional fields pass."""
    # Missing required field
    with pytest.raises(ValueError, match="chunk_findings"):
        _validate_model_invocation_output({"finish_reason": "stop", "content": '{"other": ["x"]}'}, required_list_key="chunk_findings")
    # Null required field
    with pytest.raises(ValueError, match="chunk_findings"):
        _validate_model_invocation_output({"finish_reason": "stop", "content": '{"chunk_findings": null}'}, required_list_key="chunk_findings")
    # Invalid field type
    with pytest.raises(ValueError, match="chunk_findings"):
        _validate_model_invocation_output({"finish_reason": "stop", "content": '{"chunk_findings": "not_a_list"}'}, required_list_key="chunk_findings")
    # Valid non-empty list + optional field
    ok1 = _validate_model_invocation_output(
        {"finish_reason": "stop", "content": '{"chunk_findings": ["f1"], "optional_note": "ok"}'},
        required_list_key="chunk_findings",
    )
    assert ok1["chunk_findings"] == ["f1"]
    assert ok1["optional_note"] == "ok"
    # Valid empty list (permitted by contract)
    ok2 = _validate_model_invocation_output(
        {"finish_reason": "stop", "content": '{"chunk_findings": []}'},
        required_list_key="chunk_findings",
    )
    assert ok2["chunk_findings"] == []
    # Optional fields when required_list_key is None
    ok3 = _validate_model_invocation_output({"finish_reason": "stop", "content": '{"should_learn": false}'})
    assert ok3["should_learn"] is False


def test_r01_production_caller_and_all_three_chains_reject_missing_chunk_field(monkeypatch, tmp_path: Path) -> None:
    """R01: Missing required_list_key on intermediate chunk MUST fail Reflection, Verification, Assessment & block Admission."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "A" * 260}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "B" * 260}]},
    ]
    cand = {
        "candidate_id": "c_r01",
        "category": "first_try_success",
        "generalized_lesson": "L",
        "applicability_conditions": ["a"],
        "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "ok", "verified_by_output": True}],
        "evidence_coverage": {"full_coverage": True},
    }

    # Production caller returns valid JSON with finish_reason="stop" but MISSING chunk_findings / chunk_observations / notes
    resp_missing_key = {
        "id": "chatcmpl-r01",
        "model": "qwen4",
        "choices": [{"message": {"content": '{"unexpected": ["x"]}'}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(resp_missing_key))

    with pytest.raises(ValueError, match="chunk_findings"):
        model_reflect_session("ses_r01_ref", msgs, max_chunk_chars=300)
    with pytest.raises(ValueError, match="chunk_observations"):
        model_verify_knowledge(cand, msgs, max_chunk_chars=300)
    with pytest.raises(ValueError, match="notes"):
        assess_knowledge_application("ses_r01_app", msgs, retrieved_path="/tmp/e.md", retrieved_content="Exp", max_chunk_chars=300)

    # AutoLearningStore must NOT admit when reflection raises on invalid chunk output
    lib_root = tmp_path / "lib"
    lib_root.mkdir()
    (lib_root / "INDEX.md").write_text("# Index\n\n", encoding="utf-8")
    store = AutoLearningStore(tmp_path / "al", library_root=lib_root, max_chunk_chars=300, auto_admit=True)
    with pytest.raises(ValueError, match="chunk_findings"):
        store.record_from_session("ses_r01_store", msgs)
    assert store.list_candidates() == []
    assert "c_r01" not in (lib_root / "INDEX.md").read_text(encoding="utf-8")

    # Also verify length and missing finish_reason via production caller
    resp_len = {
        "id": "chatcmpl-len",
        "model": "qwen4",
        "choices": [{"message": {"content": '{"chunk_findings": ["x"]}'}, "finish_reason": "length"}],
        "usage": {},
    }
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(resp_len))
    with pytest.raises(ValueError, match="finish_reason|truncated"):
        model_reflect_session("ses_r01_len", msgs, max_chunk_chars=300)

    resp_no_fr = {
        "id": "chatcmpl-nofr",
        "model": "qwen4",
        "choices": [{"message": {"content": '{"chunk_findings": ["x"]}'}}],
        "usage": {},
    }
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=300: _FakeHttpResp(resp_no_fr))
    with pytest.raises(ValueError, match="finish_reason"):
        model_reflect_session("ses_r01_nofr", msgs, max_chunk_chars=300)


def test_r01_length_truncation_recovers_by_splitting_large_chunk() -> None:
    """When finish_reason=length occurs on a large chunk, pipeline splits chunk smaller and completes."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check " + ("A" * 1200)}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "Fixed " + ("B" * 1200)}]},
    ]

    def len_bounded_caller(messages, **kwargs):
        u = messages[1]["content"]
        if len(u) > 1200:
            return {"request_id": "r_len", "model": "qwen4", "finish_reason": "length", "content": '{"partial":', "prompt_tokens": 100, "completion_tokens": 16384, "elapsed_s": 0.1}
        sys_txt = messages[0]["content"]
        if "chunk_findings" in sys_txt:
            return {"request_id": "rc", "model": "qwen4", "finish_reason": "stop", "content": json.dumps({"chunk_findings": ["ok"], "cited_msg_ids": ["m2"]}), "prompt_tokens": 50, "completion_tokens": 10, "elapsed_s": 0.01}
        return {
            "request_id": "rf",
            "model": "qwen4",
            "finish_reason": "stop",
            "content": json.dumps({
                "should_learn": True, "category": "first_try_success", "title": "T", "cue": "C",
                "applicability_conditions": ["a"], "generalized_lesson": "L", "ephemeral_observations": [],
                "claims": [{"claim_id": "C1", "statement": "Fixed observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "Fixed"}]}],
                "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "ok", "verified_by_output": True}],
                "semantic_relation": "unique", "target_id": None, "relation_reason": "r",
            }),
            "prompt_tokens": 50, "completion_tokens": 10, "elapsed_s": 0.01,
        }

    res = model_reflect_session("ses_len_recover", msgs, max_chunk_chars=64000, model_caller=len_bounded_caller)
    assert res["eligible"] is True
    assert res["evidence_coverage"]["overflow_recovered"] is True
    assert res["evidence_coverage"]["full_coverage"] is True
