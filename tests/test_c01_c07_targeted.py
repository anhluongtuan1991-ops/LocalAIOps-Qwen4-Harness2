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


def test_c01_two_experiences_in_same_message_get_distinct_assessments(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "262144")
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
    import hashlib
    f_crlf = tmp_path / "crlf.md"
    raw_bytes = b"line1\r\nline2\r\n"
    f_crlf.write_bytes(raw_bytes)
    wrapped_crlf = "<file>\n00001| line1\n00002| line2\n(End of file)\n</file>"
    assert _strip_opencode_read_wrapper(wrapped_crlf) is not None

    from runtime.artifact_provenance import store_cas_blob
    from runtime.auto_learning import compare_artifact_read_to_disk
    cas_dir = tmp_path / "cas"
    store_cas_blob(cas_dir, f_crlf)
    # Without read-time snapshot, revision_status is UNKNOWN while normalized_equivalence is supplemental True
    cmp_no_snap = compare_artifact_read_to_disk(wrapped_crlf, f_crlf, partial_read=False)
    assert cmp_no_snap["file_changed_since_read"] == "UNKNOWN"
    assert cmp_no_snap["normalized_equivalence"] is True

    # With exact read-time snapshot matching disk bytes & all mandatory binding fields, revision_status is SAME
    sha_crlf = hashlib.sha256(raw_bytes).hexdigest()
    snap = {
        "artifact_id": hashlib.sha256(str(f_crlf).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:1:{len(raw_bytes)}:{sha_crlf[:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f_crlf),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": None, "truncated": False}],
        "original_artifact_sha256": sha_crlf,
        "read_time_artifact_sha256": sha_crlf,
        "consumed_bytes_sha256": sha_crlf,
        "tool_output_sha256": hashlib.sha256(wrapped_crlf.encode("utf-8")).hexdigest(),
        "revision_verified": True,
        "artifact_size": len(raw_bytes),
        "read_timestamp": "2026-12-24T06:00:00Z",
    }
    cmp_with_snap = compare_artifact_read_to_disk(wrapped_crlf, f_crlf, partial_read=False, snapshot=snap, session_id="ses_1", call_id="call_1", msg_id="msg_1", part_id="prt_1", cas_dir=cas_dir)
    assert cmp_with_snap["revision_status"] == "SAME"
    assert cmp_with_snap["file_changed_since_read"] is False


def test_c01_collect_opencode_retrieval_evidence_part_identity(tmp_path: Path) -> None:
    import http.server
    import json
    import threading
    from runtime.auto_learning import collect_opencode_retrieval_evidence

    exp1 = tmp_path / "experiences" / "e1" / "EXPERIENCE.md"
    exp2 = tmp_path / "experiences" / "e2" / "EXPERIENCE.md"
    exp1.parent.mkdir(parents=True, exist_ok=True)
    exp2.parent.mkdir(parents=True, exist_ok=True)
    exp1.write_text("# E1\n", encoding="utf-8")
    exp2.write_text("# E2\n", encoding="utf-8")

    msgs = [
        {
            "info": {"id": "msg_1", "role": "assistant"},
            "parts": [
                {"id": "prt_1", "type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": str(exp1)}, "output": "# E1\n"}},
                {"id": "prt_2", "type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": str(exp2)}, "output": "# E2\n"}},
            ],
        }
    ]

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            if self.path.startswith("/session/ses_1/message"):
                self.wfile.write(json.dumps(msgs).encode("utf-8"))
            else:
                self.wfile.write(json.dumps([{"id": "ses_1"}]).encode("utf-8"))

        def log_message(self, *args, **kwargs):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        ev = collect_opencode_retrieval_evidence(f"http://127.0.0.1:{srv.server_address[1]}", str(tmp_path))
        assert len(ev) == 2
        assert ev[0]["part_id"] == "prt_1"
        assert ev[1]["part_id"] == "prt_2"
        assert ev[0]["assessment_key"] != ev[1]["assessment_key"]
    finally:
        srv.shutdown()
        srv.server_close()
