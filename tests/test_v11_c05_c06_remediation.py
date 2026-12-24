"""G1 Failing Regression Tests for Final Targeted C05/C06 Remediation."""
from __future__ import annotations

import hashlib
import http.server
import json
import threading
from pathlib import Path

from runtime.artifact_provenance import compare_artifact_read_to_disk
from runtime.qwen4_tokenizer import count_chat_tokens, get_runtime_context_capability


def test_c06_mandatory_binding_rejects_incomplete_or_mismatched(tmp_path: Path) -> None:
    """C06-P0-2: Snapshot missing message_id/part_id/read_timestamp/revision_verified must yield UNKNOWN."""
    f = tmp_path / "bind.md"
    raw = b"line1\nline2\n"
    f.write_bytes(raw)
    sha = hashlib.sha256(raw).hexdigest()
    oc_out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: line1\n2: line2\n\n(End of file - total 2 lines)\n</content>"
    tool_sha = hashlib.sha256(oc_out.encode("utf-8")).hexdigest()

    # Missing message_id, part_id, revision_verified, read_timestamp, artifact_id, artifact_revision
    incomplete_snap = {
        "session_id": "ses_1",
        "call_id": "call_1",
        "filePath": str(f),
        "read_time_artifact_sha256": sha,
        "tool_output_sha256": tool_sha,
        "artifact_size": len(raw),
    }
    res = compare_artifact_read_to_disk(
        oc_out,
        f,
        snapshot=incomplete_snap,
        session_id="ses_1",
        call_id="call_1",
        msg_id="msg_1",
        part_id="prt_1",
    )
    assert res["revision_status"] == "UNKNOWN"


def test_c06_race_between_read_and_after_hook_never_claims_B(tmp_path: Path) -> None:
    """C06-P0-1: If snapshot has revision_verified=False (A!=B race), revision_status MUST be UNKNOWN."""
    f = tmp_path / "race.log"
    rev_b = b"REV_B\n"
    f.write_bytes(rev_b)
    sha_a = hashlib.sha256(b"REV_A\n").hexdigest()
    sha_b = hashlib.sha256(rev_b).hexdigest()
    oc_out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: REV_A\n\n(End of file - total 1 lines)\n</content>"
    tool_sha = hashlib.sha256(oc_out.encode("utf-8")).hexdigest()

    race_snap = {
        "artifact_id": "art_1",
        "artifact_revision": f"1:1:6:{sha_a[:16]}",
        "session_id": "ses_1",
        "message_id": "msg_1",
        "part_id": "prt_1",
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 1}],
        "original_artifact_sha256": sha_a,
        "read_time_artifact_sha256": sha_b,  # even if corrupted/raced
        "pre_sha256": sha_a,
        "post_sha256": sha_b,
        "revision_verified": False,
        "tool_output_sha256": tool_sha,
        "artifact_size": 6,
        "read_timestamp": "2026-12-24T06:00:00Z",
    }
    res = compare_artifact_read_to_disk(
        oc_out,
        f,
        snapshot=race_snap,
        session_id="ses_1",
        call_id="call_1",
        msg_id="msg_1",
        part_id="prt_1",
    )
    assert res["revision_status"] == "UNKNOWN"


def test_c06_immutable_cas_dedup_crlf_binary_and_streaming(tmp_path: Path) -> None:
    """C06-P0-3: CAS stores exact bytes atomically, verifies SHA-256, deduplicates, preserves CRLF/binary."""
    from runtime.artifact_provenance import load_cas_blob, store_cas_blob

    cas_dir = tmp_path / "cas_blobs"
    raw = b"CRLF\r\n\xff\xfe\x00no_trailing_nl"
    src = tmp_path / "bin.dat"
    src.write_bytes(raw)
    meta1 = store_cas_blob(cas_dir, src)
    meta2 = store_cas_blob(cas_dir, src)
    assert meta1["sha256"] == hashlib.sha256(raw).hexdigest()
    assert meta1["blob_path"] == meta2["blob_path"]
    loaded = load_cas_blob(cas_dir, meta1["sha256"])
    assert loaded == raw


def test_c05_context_capability_multi_model_missing_field_and_env(monkeypatch) -> None:
    """C05-P1-1: Must match active model_id, mark missing context field unverified, and mark env_override unverified."""
    from runtime import qwen4_tokenizer as qt

    payloads = [
        {"data": [{"id": "other-small", "context_length": 4096}, {"id": "qwen4-35b-a3b-compact", "limit": {"context": 262144}}]},
        {"data": [{"id": "qwen4-35b-a3b-compact"}]},  # missing context field!
    ]
    idx = {"i": 0}

    class _H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payloads[idx["i"]]).encode("utf-8"))

        def log_message(self, *a, **kw):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), _H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        monkeypatch.delenv("AIOPS_CONTEXT_LIMIT", raising=False)
        monkeypatch.setenv("AIOPS_STRATA_MODELS_URL", f"http://127.0.0.1:{srv.server_address[1]}/v1/models")
        qt._RUNTIME_CTX_CACHE.clear()

        cap1 = get_runtime_context_capability(force_refresh=True, model_id="qwen4-35b-a3b-compact")
        assert cap1["context_limit"] == 262144
        assert cap1["context_verified"] is True

        idx["i"] = 1
        cap2 = get_runtime_context_capability(force_refresh=True, model_id="qwen4-35b-a3b-compact")
        assert cap2["context_verified"] is False

        monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "131072")
        cap_env = get_runtime_context_capability(force_refresh=True, model_id="qwen4-35b-a3b-compact")
        assert cap_env["context_limit"] == 131072
        assert cap_env["context_verified"] is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_c05_token_budget_full_request_structured_tools(monkeypatch) -> None:
    """C05-P1-2: Token budget must account for structured tool schemas & tool_calls, separating estimate & safety_bound."""
    monkeypatch.setenv("AIOPS_QWEN4_TOKENIZER_DIR", "/nonexistent/tok")
    monkeypatch.setenv("AIOPS_CONTEXT_LIMIT", "262144")
    msgs = [
        {"role": "user", "content": "Check DB"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {"name": "db_read", "arguments": "{\"sql\": \"SELECT 1\"}"}}]},
    ]
    tools = [{"type": "function", "function": {"name": "db_read", "description": "Read SQL " * 50}}]
    res_no_tools = count_chat_tokens(msgs)
    res_with_tools = count_chat_tokens(msgs, tools=tools)
    assert "safety_bound" in res_with_tools
    assert res_with_tools["token_count"] > res_no_tools["token_count"]
