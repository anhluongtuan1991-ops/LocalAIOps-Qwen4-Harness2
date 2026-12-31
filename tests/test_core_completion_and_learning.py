from __future__ import annotations

import hashlib
import json
from pathlib import Path

from runtime.artifact_provenance import compare_artifact_read_to_disk, store_cas_blob
from runtime.auto_learning import AutoLearningStore


def test_a01_cas_and_norm_match_without_consumed_bytes_returns_unknown(tmp_path: Path) -> None:
    """A01: Valid CAS hash/size + normalized range match WITHOUT authoritative consumed_bytes_sha256 MUST return UNKNOWN."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "crlf.log"
    raw = b"L1\r\nL2\r\n"
    f.write_bytes(raw)
    cm = store_cas_blob(cas_dir, f)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n2: L2\n\n(End of file - total 2 lines)\n</content>"
    snap = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:2:{len(raw)}:{cm['sha256'][:16]}",
        "session_id": "ses_a01",
        "message_id": "m1",
        "part_id": "p1",
        "call_id": "c1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": cm["sha256"],
        "read_time_artifact_sha256": cm["sha256"],
        "pre_sha256": cm["sha256"],
        "post_sha256": cm["sha256"],
        "revision_verified": True,
        "cas_blob_path": cm["blob_path"],
        "tool_output_sha256": hashlib.sha256(out.encode("utf-8")).hexdigest(),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-25T01:00:00Z",
    }
    res = compare_artifact_read_to_disk(out, f, snapshot=snap, session_id="ses_a01", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res["cas_integrity_verified"] is True
    assert res["normalized_range_match"] is True
    assert res["full_revision_verified"] is False
    assert res["revision_status"] == "UNKNOWN"


def test_a01_authoritative_consumed_bytes_binding_verifies_exact_revision_and_catches_crlf_lf(tmp_path: Path) -> None:
    """A01: With consumed_bytes_sha256 binding, SAME/CHANGED are verified; ABA mismatch returns UNKNOWN."""
    cas_dir = tmp_path / "cas"
    f = tmp_path / "exact.log"
    raw_crlf = b"L1\r\nL2\r\n"
    f.write_bytes(raw_crlf)
    cm = store_cas_blob(cas_dir, f)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: L1\n2: L2\n\n(End of file - total 2 lines)\n</content>"
    snap = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:2:{len(raw_crlf)}:{cm['sha256'][:16]}",
        "session_id": "ses_a01",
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
        "artifact_size": len(raw_crlf),
        "read_timestamp": "2026-12-25T01:00:00Z",
    }
    res_same = compare_artifact_read_to_disk(out, f, snapshot=snap, session_id="ses_a01", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_same["full_revision_verified"] is True
    assert res_same["revision_status"] == "SAME"

    # Disk mutates CRLF -> LF (same normalized text, different bytes) -> CHANGED
    f.write_bytes(b"L1\nL2\n")
    res_changed = compare_artifact_read_to_disk(out, f, snapshot=snap, session_id="ses_a01", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_changed["full_revision_verified"] is True
    assert res_changed["revision_status"] == "CHANGED"
    assert res_changed["normalized_equivalence"] is True

    # ABA / consumed_bytes_sha256 mismatch -> UNKNOWN
    f.write_bytes(raw_crlf)
    snap_aba = {**snap, "consumed_bytes_sha256": hashlib.sha256(b"L1\nL2\n").hexdigest()}
    res_aba = compare_artifact_read_to_disk(out, f, snapshot=snap_aba, session_id="ses_a01", call_id="c1", msg_id="m1", part_id="p1", cas_dir=cas_dir)
    assert res_aba["full_revision_verified"] is False
    assert res_aba["revision_status"] == "UNKNOWN"


def test_b04_automatic_admission_policy_verified_vs_unverified(tmp_path: Path) -> None:
    """B04: auto_admit=True admits verified unique knowledge automatically and blocks unverified/duplicate knowledge."""
    lib_root = tmp_path / "lib"
    lib_root.mkdir()
    (lib_root / "INDEX.md").write_text("# Experience Index\n\n", encoding="utf-8")

    def caller(messages, **kwargs):
        sys_txt = messages[0]["content"]
        if "Knowledge Verification Auditor" in sys_txt:
            u = messages[1]["content"]
            kv = "BAD_UNVERIFIED" not in u
            return {
                "request_id": "rv",
                "model": "qwen4",
                "finish_reason": "stop",
                "content": json.dumps({
                    "knowledge_verified": kv,
                    "verification_reason": "verified" if kv else "contradicts",
                    "verified_claims": ["ok"] if kv else [],
                    "unresolved_factual_claims": [] if kv else ["contradicts"],
                    "claim_verdicts": [{"claim_id": "C1", "statement": "ok", "status": "supported" if kv else "contradicted", "reason": "ok", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "ok"}]}],
                    "hypotheses_or_recommendations": [],
                }),
                "prompt_tokens": 10,
                "completion_tokens": 10,
                "elapsed_s": 0.01,
            }
        u = messages[1]["content"]
        is_bad = "BAD_SESSION" in u
        return {
            "request_id": "rf",
            "model": "qwen4",
            "finish_reason": "stop",
            "content": json.dumps({
                "should_learn": True,
                "category": "first_try_success",
                "title": "Bad" if is_bad else "Good",
                "cue": "cue",
                "applicability_conditions": ["cond"],
                "generalized_lesson": "BAD_UNVERIFIED" if is_bad else "Use curl -fsS /health",
                "ephemeral_observations": [],
                "claims": [{"claim_id": "C1", "statement": "ok", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "m2", "part_id": "p2", "quote": "fail" if is_bad else "ok"}]}],
                "evidence_citations": [{"msg_id": "m2", "tool": "bash", "claim": "ok", "verified_by_output": True}],
                "semantic_relation": "unique",
                "target_id": None,
                "relation_reason": "new",
            }),
            "prompt_tokens": 10,
            "completion_tokens": 10,
            "elapsed_s": 0.01,
        }

    store = AutoLearningStore(tmp_path / "al", library_root=lib_root, model_caller=caller, auto_admit=True)
    good_msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "Check health"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "ok"}]},
    ]
    r_good = store.record_from_session("ses_good", good_msgs, provenance_scope="operational")
    assert r_good["candidate"]["admission_status"] == "ADMITTED"
    assert r_good["candidate"]["lifecycle_state"] == "ADMITTED"
    assert (lib_root / "harnesses" / r_good["candidate"]["candidate_id"] / "EXPERIENCE.md").is_file()
    assert r_good["candidate"]["candidate_id"] in (lib_root / "INDEX.md").read_text(encoding="utf-8")

    bad_msgs = [
        {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "BAD_SESSION"}]},
        {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "fail"}]},
    ]
    r_bad = store.record_from_session("ses_bad", bad_msgs, provenance_scope="operational")
    assert r_bad["candidate"]["admission_status"] == "VALIDATION_FAILED"
    assert not (lib_root / "harnesses" / r_bad["candidate"]["candidate_id"]).exists()

    # Default auto_admit=None (env unset -> OFF)
    store_default = AutoLearningStore(tmp_path / "al_def", library_root=lib_root, model_caller=caller)
    assert store_default.auto_admit is False
