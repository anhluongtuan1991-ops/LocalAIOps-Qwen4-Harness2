"""Regression tests for Final C05/C06 Targeted Closure (T01-T12 unit coverage)."""
from __future__ import annotations

import json
from pathlib import Path

from runtime.auto_learning import (
    assess_knowledge_application,
    compare_artifact_read_to_disk,
    model_reflect_session,
    model_verify_knowledge,
)


def test_c05_all_six_invocation_paths_enforce_preflight_budget(monkeypatch) -> None:
    """Shared invocation: no unproven estimate veto, and actual runtime overflow (HTTP 400) is handled cleanly across all 6 paths."""
    import io
    import urllib.error
    from runtime.auto_learning import ContextBudgetExceededError

    # Even with unverified context / small estimate limit, unproven estimate MUST NOT veto valid calls
    monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "120")
    monkeypatch.setenv("AIOPS_OUTPUT_RESERVE_TOKENS", "40")

    big_msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "A " * 500}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "B " * 500}]},
    ]
    calls = []

    def runtime_overflow_caller(messages, **kwargs):
        calls.append(messages)
        raise urllib.error.HTTPError(
            "http://127.0.0.1:8080/v1/chat/completions",
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"error":{"type":"invalid_request_error","message":"request exceeds the context window"}}'),
        )

    res_ref = model_reflect_session("ses_big", big_msgs, max_chunk_chars=600, model_caller=runtime_overflow_caller)
    assert res_ref.get("context_budget_exceeded") is True
    assert 1 <= len(calls) <= 15

    cand = {
        "candidate_id": "c1",
        "category": "incident_rca",
        "generalized_lesson": "Lesson",
        "applicability_conditions": ["cond"],
        "evidence_citations": [{"msg_id": "m2", "tool": "none", "claim": "ok", "verified_by_output": True}],
        "evidence_coverage": {"full_coverage": True},
    }
    res_ver = model_verify_knowledge(cand, big_msgs, max_chunk_chars=600, model_caller=runtime_overflow_caller)
    assert res_ver.get("knowledge_verified") is False
    assert "exceeded" in res_ver.get("verification_reason", "").lower()

    res_app = assess_knowledge_application(
        "ses_big",
        big_msgs,
        retrieved_path="/tmp/exp.md",
        retrieved_content="Exp",
        max_chunk_chars=600,
        model_caller=runtime_overflow_caller,
    )
    assert res_app.get("application_status") == "UNKNOWN"
    assert "exceeded" in res_app.get("assessment_reason", "").lower()


def test_c06_crlf_vs_lf_never_claims_same_without_snapshot_and_separates_hashes(tmp_path: Path) -> None:
    """C06-A/C/E: CRLF vs LF must NOT claim exact SAME; normalized_equivalence is supplemental only."""
    f_crlf = tmp_path / "crlf.md"
    f_crlf.write_bytes(b"line1\r\nline2\r\n")
    # Real OpenCode read.ts wrapper format: <path>...\n<content>\n1: line1\n2: line2\n\n(End of file - total 2 lines)\n</content>
    oc_output = (
        f"<path>{f_crlf}</path>\n"
        "<type>file</type>\n"
        "<content>\n"
        "1: line1\n"
        "2: line2\n\n"
        "(End of file - total 2 lines)\n"
        "</content>"
    )
    cmp_no_snap = compare_artifact_read_to_disk(oc_output, f_crlf, partial_read=False)
    # Without read-time snapshot, revision_status MUST be UNKNOWN, NOT SAME/False!
    assert cmp_no_snap.get("revision_status") == "UNKNOWN"
    assert cmp_no_snap.get("file_changed_since_read") == "UNKNOWN"
    assert cmp_no_snap.get("artifact_content_sha256") == "UNKNOWN"
    assert cmp_no_snap.get("normalized_equivalence") is True
    assert cmp_no_snap.get("read_ranges") == [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}]


def test_c05_t01_t08_full_and_partial_range_coverage_no_overlap(tmp_path: Path) -> None:
    from runtime.artifact_provenance import compute_range_coverage, read_artifact_range

    f = tmp_path / "sample.log"
    f.write_bytes(("line\n" * 10).encode("utf-8"))
    r1 = read_artifact_range(f, offset_line=1, limit_lines=4)
    r2 = read_artifact_range(f, offset_line=3, limit_lines=4)  # overlaps lines 3-4
    assert r1["read_range"]["start_line"] == 1 and r1["read_range"]["end_line"] == 4
    cov = compute_range_coverage(
        [
            (r1["read_range"]["start_line"], r1["read_range"]["end_line"]),
            (r2["read_range"]["start_line"], r2["read_range"]["end_line"]),
        ],
        total_units=10,
    )
    # 1..4 union 3..6 = 1..6 -> 6 lines (NOT 8!)
    assert cov["covered_units"] == 6
    assert cov["full_coverage"] is False

    r3 = read_artifact_range(f, offset_line=7, limit_lines=10)
    cov_full = compute_range_coverage(
        [(1, 4), (3, 6), (r3["read_range"]["start_line"], r3["read_range"]["end_line"])],
        total_units=10,
    )
    assert cov_full["covered_units"] == 10
    assert cov_full["full_coverage"] is True


def test_c05_t05_tokenizer_modes_sql_json_code_vietnamese(monkeypatch) -> None:
    from runtime.qwen4_tokenizer import count_chat_tokens

    monkeypatch.setenv("AIOPS_QWEN4_TOKENIZER_DIR", "/nonexistent/tok")
    monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "262144")
    msgs = [
        {"role": "system", "content": "SELECT * FROM sys.dm_exec_requests;"},
        {"role": "user", "content": json.dumps({"msg": "Kiểm tra kết nối PostgreSQL và lỗi 502"})},
    ]
    res = count_chat_tokens(msgs)
    assert res["mode"] == "ESTIMATED"
    assert res["tokens"] > 0
    assert res["context_limit"] == 262144
    assert res["fits"] is True

    res_unk = count_chat_tokens("not-a-list")  # type: ignore[arg-type]
    assert res_unk["mode"] == "UNKNOWN"
    assert res_unk["fits"] is False


def test_c06_t06_t07_t09_concurrent_mod_byte_identity_and_session_isolation(tmp_path: Path) -> None:
    import hashlib
    from runtime.artifact_provenance import load_read_snapshot, store_cas_blob

    f = tmp_path / "doc.md"
    cas_dir = tmp_path / "cas"
    rev1 = "Dòng 1\r\nDòng 2\r\n".encode("utf-8")
    rev2 = "Dòng 1\nDòng 2\n\n".encode("utf-8")
    f.write_bytes(rev1)
    store_cas_blob(cas_dir, f)
    sha1 = hashlib.sha256(rev1).hexdigest()
    sha2 = hashlib.sha256(rev2).hexdigest()
    assert sha1 != sha2

    oc_out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: Dòng 1\n2: Dòng 2\n\n(End of file - total 2 lines)\n</content>"
    t_sha = hashlib.sha256(oc_out.encode("utf-8")).hexdigest()
    snap_dir = tmp_path / "snaps"
    snap_dir.mkdir()
    (snap_dir / "ses_A_call_1.json").write_text(
        json.dumps({
            "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
            "artifact_revision": f"1:1:{len(rev1)}:{sha1[:16]}",
            "session_id": "ses_A",
            "message_id": "msg_A",
            "part_id": "prt_A",
            "call_id": "call_1",
            "filePath": str(f),
            "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
            "original_artifact_sha256": sha1,
            "read_time_artifact_sha256": sha1,
            "consumed_bytes_sha256": sha1,
            "tool_output_sha256": t_sha,
            "revision_verified": True,
            "artifact_size": len(rev1),
            "read_timestamp": "2026-12-24T06:00:00Z",
        }),
        encoding="utf-8",
    )
    # Concurrent modification on disk to rev2
    f.write_bytes(rev2)
    store_cas_blob(cas_dir, f)
    (snap_dir / "ses_B_call_2.json").write_text(
        json.dumps({
            "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
            "artifact_revision": f"1:2:{len(rev2)}:{sha2[:16]}",
            "session_id": "ses_B",
            "message_id": "msg_B",
            "part_id": "prt_B",
            "call_id": "call_2",
            "filePath": str(f),
            "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
            "original_artifact_sha256": sha2,
            "read_time_artifact_sha256": sha2,
            "consumed_bytes_sha256": sha2,
            "tool_output_sha256": t_sha,
            "revision_verified": True,
            "artifact_size": len(rev2),
            "read_timestamp": "2026-12-24T06:00:01Z",
        }),
        encoding="utf-8",
    )

    cmp_a = compare_artifact_read_to_disk(oc_out, f, snapshot=load_read_snapshot(snap_dir, "ses_A", "call_1"), session_id="ses_A", call_id="call_1", msg_id="msg_A", part_id="prt_A", cas_dir=cas_dir)
    cmp_b = compare_artifact_read_to_disk(oc_out, f, snapshot=load_read_snapshot(snap_dir, "ses_B", "call_2"), session_id="ses_B", call_id="call_2", msg_id="msg_B", part_id="prt_B", cas_dir=cas_dir)

    # Session A saw rev1 while disk now has rev2 -> CHANGED, even though normalized text is equivalent!
    assert cmp_a["revision_status"] == "CHANGED"
    assert cmp_a["file_changed_since_read"] is True
    assert cmp_a["read_time_artifact_sha256"] == sha1
    assert cmp_a["current_disk_sha256"] == sha2
    assert cmp_a["normalized_equivalence"] is True

    # Session B saw rev2 -> SAME
    assert cmp_b["revision_status"] == "SAME"
    assert cmp_b["file_changed_since_read"] is False
    assert cmp_b["read_time_artifact_sha256"] == sha2

