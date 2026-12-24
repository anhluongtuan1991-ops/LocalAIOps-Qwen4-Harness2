import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.auto_learning import AutoLearningStore, CorruptLearningMetadataError


def _make_msg(mid: str, role: str, text: str = "", *, finish: str = "", tools: list[dict] | None = None) -> dict:
    parts = []
    if text:
        parts.append({"type": "text", "text": text})
    for t in (tools or []):
        parts.append({"type": "tool", "tool": t["tool"], "state": t["state"]})
    return {"info": {"id": mid, "role": role, "finish": finish}, "parts": parts}


def _spy_model_caller(mode: str = "verified"):
    calls = []

    def _call(messages, **kwargs):
        calls.append(messages)
        sys_txt = messages[0]["content"]
        if "Knowledge Verification Auditor" in sys_txt:
            if mode == "unverified":
                body = {"knowledge_verified": False, "verification_reason": "Unrelated tool succeeded; original error unresolved.", "unsupported_claims": ["claim1"]}
            else:
                body = {"knowledge_verified": True, "verification_reason": "Supported by verified tool output.", "unsupported_claims": []}
        else:
            user_obj = json.loads(messages[1]["content"])
            cat_existing = user_obj.get("existing_catalog") or []
            rel = "supersedes" if (mode == "supersede" and cat_existing) else "unique"
            tid = cat_existing[0]["candidate_id"] if (rel == "supersedes" and cat_existing) else None
            body = {
                "should_learn": True,
                "title": "HAProxy CSV URL Quoting",
                "category": "error_self_corrected",
                "cue": "Quote HAProxy /stats;csv URLs in shell commands",
                "applicability_conditions": ["HAProxy stats CSV endpoint", "SSH inspection"],
                "generalized_lesson": "Always single-quote URLs containing semicolons so shell does not split the command.",
                "ephemeral_observations": ["pid=12345"],
                "evidence_citations": [{"msg_id": "m2", "tool": "ssh_read", "claim": "Quoted URL returned CSV header", "verified_by_output": True}],
                "semantic_relation": rel,
                "target_id": tid,
                "relation_reason": "Semantic match" if rel == "supersedes" else "New pattern",
            }
        return {
            "request_id": f"req_{len(calls)}",
            "model": "qwen4-35b-a3b-compact",
            "content": json.dumps(body),
            "prompt_tokens": 120,
            "completion_tokens": 60,
            "elapsed_s": 0.2,
        }

    return _call, calls


def test_model_driven_lifecycle_revision_admission_and_stale_exclusion(tmp_path: Path) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "iso_lib" / "aiops"
    caller, calls = _spy_model_caller("verified")
    store = AutoLearningStore(data, library_root=lib_root, model_caller=caller)

    # 1. Incomplete/ongoing session -> retry_pending=True, needs_reflection stays True
    inc_msgs = [_make_msg("m1", "user", "Check HAProxy"), _make_msg("m2", "assistant", "", finish="tool-calls")]
    r_inc = store.record_from_session("ses_1", inc_msgs)
    assert r_inc["ok"] is False
    assert store.needs_reflection("ses_1", inc_msgs) is True

    # 2. Completed session -> reflected via Model (reflection + verification = 2 calls)
    msgs = [
        _make_msg("m1", "user", "Check HAProxy stats"),
        _make_msg("m2", "assistant", "Quoted URL returned CSV", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "curl -s 'http://127.0.0.1:18404/stats;csv'"}, "output": "# pxname,svname"}}]),
    ]
    assert store.needs_reflection("ses_1", msgs) is True
    r1 = store.record_from_session("ses_1", msgs, session_title="HAProxy check")
    assert r1["ok"] is True
    assert len(calls) == 2
    c1 = r1["candidate"]
    assert c1["lifecycle_state"] == "KNOWLEDGE_VERIFIED"
    assert c1["schema_valid"] is True and c1["knowledge_verified"] is True
    assert store.needs_reflection("ses_1", msgs) is False

    # 3. Session revision (new message added) -> needs_reflection becomes True again!
    msgs_v2 = [*msgs, _make_msg("m3", "user", "Check PG too"), _make_msg("m4", "assistant", "PG primary", finish="stop")]
    assert store.needs_reflection("ses_1", msgs_v2) is True

    # 4. Mandatory SHA-256 on review + admission + stale exclusion from INDEX.md
    no_sha = store.review_candidate(c1["candidate_id"], action="admit", expected_sha256="")
    assert no_sha["ok"] is False and no_sha["error_code"] == "SHA256_REQUIRED"

    bad_sha = store.review_candidate(c1["candidate_id"], action="admit", expected_sha256="deadbeef")
    assert bad_sha["ok"] is False and bad_sha["error_code"] == "SHA256_MISMATCH"

    ok_adm = store.review_candidate(c1["candidate_id"], action="admit", expected_sha256=c1["sha256"])
    assert ok_adm["ok"] is True and ok_adm["candidate"]["lifecycle_state"] == "ADMITTED"
    assert c1["candidate_id"] in (lib_root / "INDEX.md").read_text(encoding="utf-8")

    # Mark stale -> removed from INDEX.md discovery, artifact preserved, cannot re-admit
    ok_stale = store.review_candidate(c1["candidate_id"], action="mark_stale", expected_sha256=c1["sha256"])
    assert ok_stale["ok"] is True and ok_stale["candidate"]["lifecycle_state"] == "STALE"
    assert c1["candidate_id"] not in (lib_root / "INDEX.md").read_text(encoding="utf-8")
    assert (lib_root / "harnesses" / c1["candidate_id"] / "EXPERIENCE.md").is_file()
    re_adm = store.review_candidate(c1["candidate_id"], action="admit", expected_sha256=c1["sha256"])
    assert re_adm["ok"] is False and re_adm["error_code"] == "STALE_CANDIDATE_BLOCKED"


def test_negative_unverified_and_corrupt_metadata_and_supersede(tmp_path: Path) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "iso_lib" / "aiops"

    # Unverified candidate (e.g. unrelated tool after error) blocked from admission
    caller_bad, _ = _spy_model_caller("unverified")
    store_bad = AutoLearningStore(data, library_root=lib_root, model_caller=caller_bad)
    msgs = [
        _make_msg("m1", "user", "Fix nginx"),
        _make_msg("m2", "assistant", "Checked date instead", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "date"}, "output": "Thu"}}]),
    ]
    r_bad = store_bad.record_from_session("ses_bad", msgs)
    assert r_bad["ok"] is True
    c_bad = r_bad["candidate"]
    assert c_bad["knowledge_verified"] is False
    assert c_bad["admission_status"] == "VALIDATION_FAILED"
    adm_bad = store_bad.review_candidate(c_bad["candidate_id"], action="admit", expected_sha256=c_bad["sha256"])
    assert adm_bad["ok"] is False and adm_bad["error_code"] == "UNVERIFIED_CANDIDATE_BLOCKED"

    # Corrupt candidates.json must raise CorruptLearningMetadataError and backup (never silent empty)
    store_bad.db_path.write_text("{CORRUPT_JSON", encoding="utf-8")
    with pytest.raises(CorruptLearningMetadataError):
        store_bad.list_candidates()
    assert list(store_bad.root.glob("candidates.json.corrupt.*.bak"))
