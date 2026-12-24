"""Regression tests proving C01-C06 defects before/after targeted closure."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.auto_learning import (
    AutoLearningStore,
    _build_lossless_trace,
    _chunk_lossless_trace,
    _strip_opencode_read_wrapper,
    assess_knowledge_application,
    reconstruct_lossless_trace,
)


def test_c01_two_experiences_in_same_message_get_distinct_assessments(tmp_path: Path) -> None:
    data = tmp_path / "data"
    calls = []

    def _caller(messages, **kwargs):
        calls.append(messages)
        u = json.loads(messages[1]["content"])
        fp = u.get("retrieved_path", "")
        if "exp_A" in fp:
            body = {"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "Used A", "cited_evidence": [{"msg_id": "m2", "part_id": "p_act", "tool": "ssh_read", "explanation": "Applied A"}]}
        else:
            body = {"application_status": "NOT_APPLIED", "demonstrated_benefit": False, "assessment_reason": "Did not use B", "cited_evidence": []}
        return {"request_id": f"r_{len(calls)}", "model": "qwen4-35b-a3b-compact", "content": json.dumps(body), "prompt_tokens": 10, "completion_tokens": 10, "elapsed_s": 0.1}

    store = AutoLearningStore(data, model_caller=_caller)
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p_u", "type": "text", "text": "Do task"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [
            {"id": "p_read_a", "type": "tool", "tool": "read", "state": {"status": "completed", "callID": "call_a", "input": {"filePath": "/tmp/exp_A/EXPERIENCE.md"}, "output": "<file>\n00001| Rule A\n</file>"}},
            {"id": "p_read_b", "type": "tool", "tool": "read", "state": {"status": "completed", "callID": "call_b", "input": {"filePath": "/tmp/exp_B/EXPERIENCE.md"}, "output": "<file>\n00001| Rule B\n</file>"}},
            {"id": "p_act", "type": "tool", "tool": "ssh_read", "state": {"status": "completed", "callID": "call_act", "input": {"command": "df -h"}, "output": "ok"}},
        ]},
    ]
    res = store.assess_session_retrievals("ses_two_exp", msgs, session_title="Two Exp")
    assert len(res) == 2
    assert res[0]["assessment_key"] != res[1]["assessment_key"]
    assert res[0]["application_status"] == "APPLIED"
    assert res[1]["application_status"] == "NOT_APPLIED"


def test_c02_cross_message_part_id_rejected(tmp_path: Path) -> None:
    msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p_in_m1", "type": "text", "text": "Q"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [
            {"id": "p_read", "type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": "/tmp/EXPERIENCE.md"}, "output": "rule"}},
            {"id": "p_in_m2", "type": "tool", "tool": "ssh_read", "state": {"status": "completed", "input": {"command": "uptime"}, "output": "up"}},
        ]},
    ]
    def _bad_cross_msg_caller(messages, **kwargs):
        # Cites m2 with p_in_m1 (part belongs to m1, NOT m2!)
        return {"request_id": "r_x", "model": "qwen4", "content": json.dumps({"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "cross-msg", "cited_evidence": [{"msg_id": "m2", "part_id": "p_in_m1", "tool": "none", "explanation": "wrong part"}]}), "prompt_tokens": 10, "completion_tokens": 10, "elapsed_s": 0.1}

    res = assess_knowledge_application("ses_c02", msgs, retrieved_path="/tmp/EXPERIENCE.md", retrieved_content="rule", read_msg_index=1, read_part_index=0, model_caller=_bad_cross_msg_caller)
    assert res["application_status"] == "UNKNOWN"


def test_c03_corrupt_journal_triggers_recovery_required_and_preserves_journal(tmp_path: Path) -> None:
    data = tmp_path / "data"
    (data / "auto_learning").mkdir(parents=True)
    jpath = data / "auto_learning" / "tx_journal.json"
    jpath.write_text("{CORRUPT_JOURNAL", encoding="utf-8")

    store = AutoLearningStore(data)
    assert store.recovery_required is True
    assert jpath.is_file()  # Original journal preserved!
    assert list((data / "auto_learning").glob("tx_journal.json.corrupt.*.bak"))
    # Mutating operations blocked with RECOVERY_REQUIRED
    msgs = [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "Hi"}]}, {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"type": "text", "text": "Ok"}]}]
    r = store.record_from_session("ses_rec", msgs)
    assert r["ok"] is False and r["error_code"] == "RECOVERY_REQUIRED"


def test_c04_empty_parts_and_oversized_info_and_top_level_fields_reconstruct(tmp_path: Path) -> None:
    huge_meta = "M" * 900
    msgs = [
        {"info": {"id": "m1", "role": "user", "big_meta": huge_meta}, "custom_top_key": {"k": "v"}, "parts": []},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "Done"}]},
    ]
    full_t, _, _, _ = _build_lossless_trace(msgs)
    chunks = _chunk_lossless_trace(full_t, max_chunk_chars=500)
    rec = reconstruct_lossless_trace(chunks)
    assert rec[0]["info"]["big_meta"] == huge_meta
    assert rec[0]["extra_fields"]["custom_top_key"] == {"k": "v"}
    assert rec[0]["parts"] == []


def test_c06_crlf_and_no_trailing_newline_not_flagged_changed(tmp_path: Path) -> None:
    f_crlf = tmp_path / "crlf.md"
    f_crlf.write_bytes(b"line1\r\nline2\r\n")
    wrapped_crlf = "<file>\n00001| line1\n00002| line2\n(End of file)\n</file>"
    assert _strip_opencode_read_wrapper(wrapped_crlf) is not None

    f_no_nl = tmp_path / "no_nl.md"
    f_no_nl.write_bytes(b"line1\nline2")
    # Compare normalized LF without assuming trailing newline
    from runtime.auto_learning import compare_artifact_read_to_disk
    cmp1 = compare_artifact_read_to_disk(wrapped_crlf, f_crlf, partial_read=False)
    assert cmp1["file_changed_since_read"] is False
    cmp2 = compare_artifact_read_to_disk(wrapped_crlf, f_no_nl, partial_read=False)
    assert cmp2["file_changed_since_read"] is False
