from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

from runtime.auto_learning import (
    ContextBudgetExceededError,
    _build_lossless_trace,
    _chunk_lossless_trace,
    _invoke_model_with_budget,
    _split_overflowing_chunk,
    assess_knowledge_application,
    model_reflect_session,
    model_verify_knowledge,
    reconstruct_lossless_trace,
)


def _http_400_overflow(body_text: str = '{"error":{"type":"invalid_request_error","message":"request exceeds the context window"}}') -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        "http://127.0.0.1:8080/v1/chat/completions",
        400,
        "Bad Request",
        {},
        io.BytesIO(body_text.encode("utf-8")),
    )


def test_fp_a1_source_manifest_and_5stage_coverage() -> None:
    """FP-A1: Coverage must come from immutable source_manifest vs analyzed_manifest, never tautological chunk count."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check " + ("A" * 200)}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "tool-calls"}, "parts": [{"id": "p2", "type": "tool", "tool": "bash", "state": {"status": "completed", "input": {"command": "ls"}, "output": "ok " + ("B" * 2000)}}]},
        {"info": {"id": "m3", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p3", "type": "text", "text": "Done"}]},
    ]

    def caller(messages, **kwargs):
        sys_txt = messages[0]["content"]
        if "chunk" in sys_txt.lower() and "should_learn" not in sys_txt:
            return {"request_id": "rc", "model": "qwen4", "content": json.dumps({"chunk_findings": ["f1"], "cited_msg_ids": ["m2"]}), "prompt_tokens": 10, "completion_tokens": 5, "elapsed_s": 0.01}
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
                "claims": [{"claim_id": "C1", "statement": "ok", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "ok"}]}],
                "evidence_citations": [{"msg_id": "m2", "tool": "bash", "claim": "ok", "verified_by_output": True}],
                "semantic_relation": "unique",
                "target_id": None,
                "relation_reason": "r",
            }),
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "elapsed_s": 0.01,
        }

    res = model_reflect_session("ses_fp_a1", msgs, max_chunk_chars=600, model_caller=caller)
    cov = res["evidence_coverage"]
    assert "source_manifest" in cov
    assert "analyzed_manifest" in cov
    assert "pipeline_stages" in cov
    assert cov["source_manifest"]["msg_ids"] == ["m1", "m2", "m3"]
    assert cov["analyzed_manifest"]["exact_source_match"] is True
    assert cov["analyzed_manifest"]["missing_msg_ids"] == []
    assert cov["analyzed_manifest"]["duplicate_msg_ids"] == []
    assert cov["analyzed_manifest"]["order_preserved"] is True
    assert cov["pipeline_stages"]["dispatched_chunks"] >= 2
    assert cov["pipeline_stages"]["model_invocations_succeeded"] >= 2
    assert cov["pipeline_stages"]["synthesized"] is True
    assert cov["semantic_summary_lossless"] is False


def test_fp_a2_nested_split_lossless_reconstruction() -> None:
    """FP-A2: Multi-part message + 3-level nested _split_overflowing_chunk must reconstruct exact full_trace without (mid, ps) collision."""
    msgs = [
        {
            "info": {"id": "m1", "role": "assistant", "finish": "stop"},
            "parts": [
                {"id": "p1", "type": "tool", "tool": "bash", "state": {"status": "completed", "output": "X" * 1800}},
                {"id": "p2", "type": "tool", "tool": "read", "state": {"status": "completed", "output": "Y" * 1800}},
            ],
        }
    ]
    full_trace, _, _, _ = _build_lossless_trace(msgs)
    for start_max in (900, 3000):
        chunks = _chunk_lossless_trace(full_trace, start_max)
        # Recursively split every chunk down to <= 350 chars (forces multi-part + nested slice splits)
        leaf_chunks: list[list[dict[str, Any]]] = []
        queue = list(chunks)
        while queue:
            ch = queue.pop(0)
            if len(json.dumps(ch, ensure_ascii=False)) > 350:
                sp = _split_overflowing_chunk(ch)
                if sp is not None:
                    queue = [sp[0], sp[1]] + queue
                    continue
            leaf_chunks.append(ch)
        reconstructed = reconstruct_lossless_trace(leaf_chunks)
        assert reconstructed == full_trace


def test_fp_a3_full_error_body_preserved() -> None:
    """FP-A3: HTTP 400 error body >400 chars must NOT be silently truncated to 400 chars."""
    long_msg = "context length exceeded: " + ("E" * 1200)
    full_body = json.dumps({"error": {"type": "invalid_request_error", "message": long_msg}})

    def caller(messages, **kwargs):
        raise _http_400_overflow(full_body)

    try:
        _invoke_model_with_budget(caller, [{"role": "user", "content": "hi"}], stage="test_err")
        assert False, "Expected ContextBudgetExceededError"
    except ContextBudgetExceededError as exc:
        assert exc.budget["runtime_overflow_error"] == full_body
        assert len(exc.budget["runtime_overflow_error"]) > 1200
        assert "runtime_overflow_error_sha256" in exc.budget


def test_fp_b_all_pipelines_manifest_coverage() -> None:
    """FP-B: Verification and Assessment also emit manifest-verified evidence_coverage."""
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Fix 502"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "Fixed"}]},
    ]
    cand = {"candidate_id": "c1", "category": "first_try_success", "generalized_lesson": "L", "applicability_conditions": ["a"], "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "Fixed", "verified_by_output": True}], "evidence_coverage": {"full_coverage": True}}

    def caller(messages, **kwargs):
        sys_txt = messages[0]["content"]
        if "chunk" in sys_txt.lower() and ("chunk_observations" in sys_txt or '"notes"' in sys_txt):
            return {"request_id": "rc", "model": "qwen4", "content": json.dumps({"chunk_observations": ["ok"], "notes": ["ok"]}), "prompt_tokens": 10, "completion_tokens": 5, "elapsed_s": 0.01}
        if "Knowledge Verification Auditor" in sys_txt:
            return {"request_id": "rv", "model": "qwen4", "content": json.dumps({"knowledge_verified": True, "verification_reason": "ok", "verified_claims": ["Fixed"], "unsupported_claims": [], "hypotheses_or_recommendations": []}), "prompt_tokens": 10, "completion_tokens": 5, "elapsed_s": 0.01}
        return {"request_id": "ra", "model": "qwen4", "content": json.dumps({"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "ok", "cited_evidence": [{"msg_id": "m2", "part_id": "p2", "tool": "none", "explanation": "ok"}]}), "prompt_tokens": 10, "completion_tokens": 5, "elapsed_s": 0.01}

    ver = model_verify_knowledge(cand, msgs, max_chunk_chars=250, model_caller=caller)
    app = assess_knowledge_application("ses_fp_b", msgs, retrieved_path="/tmp/e.md", retrieved_content="Exp", max_chunk_chars=250, model_caller=caller)
    assert ver["evidence_coverage"]["analyzed_manifest"]["exact_source_match"] is True
    assert app["evidence_coverage"]["analyzed_manifest"]["exact_source_match"] is True

    # Negative: overflow failure must report full_coverage=False and missing_msg_ids
    def always_overflow(messages, **kwargs):
        raise _http_400_overflow()

    ver_fail = model_verify_knowledge(cand, msgs, max_chunk_chars=250, model_caller=always_overflow)
    assert ver_fail["knowledge_verified"] is False
    assert ver_fail["evidence_coverage"]["full_coverage"] is False
    assert ver_fail["evidence_coverage"]["analyzed_manifest"]["missing_msg_ids"] == ["m1", "m2"]

    # Positive & Negative knowledge verification + extra_fields preservation across oversized part split
    msgs_extra = [
        {"info": {"id": "m1", "role": "user"}, "custom_meta": {"host": "10.0.0.1"}, "parts": [{"id": "p1", "type": "text", "text": "X" * 1000}]},
    ]
    ft_extra, _, _, _ = _build_lossless_trace(msgs_extra)
    assert reconstruct_lossless_trace(_chunk_lossless_trace(ft_extra, 500)) == ft_extra
