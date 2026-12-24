import concurrent.futures
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.auto_learning import (
    AutoLearningStore,
    CorruptLearningMetadataError,
    _build_lossless_trace,
    _chunk_lossless_trace,
    assess_knowledge_application,
    reconstruct_lossless_trace,
)


def _make_msg(mid: str, role: str, text: str = "", *, finish: str = "", tools: list[dict] | None = None) -> dict:
    parts = []
    if text:
        parts.append({"type": "text", "text": text})
    for t in (tools or []):
        parts.append({"type": "tool", "tool": t["tool"], "state": t["state"]})
    return {"info": {"id": mid, "role": role, "finish": finish}, "parts": parts}


def _spy_caller(mode: str = "verified"):
    calls = []
    verify_count = 0

    def _call(messages, **kwargs):
        nonlocal verify_count
        calls.append(messages)
        sys_txt = messages[0]["content"]
        if "reading a multi-chunk lossless session trace" in sys_txt or "inspecting chunk" in sys_txt:
            u = json.loads(messages[1]["content"])
            txt_dump = json.dumps(u.get("trace_chunk"), ensure_ascii=False)
            body = {"chunk_findings": [f"len={len(txt_dump)}"], "cited_msg_ids": ["m1"]}
        elif "Knowledge Verification Auditor" in sys_txt:
            verify_count += 1
            if mode == "str_false":
                body = {"knowledge_verified": "false", "verification_reason": "bad type", "unsupported_claims": []}
            elif mode == "unverified":
                body = {"knowledge_verified": False, "verification_reason": "Unrelated tool succeeded.", "unsupported_claims": ["claim1"]}
            elif mode == "self_correct" and verify_count == 1:
                body = {"knowledge_verified": False, "verification_reason": "Remove unverified PID claim", "unsupported_claims": ["PID=999"]}
            else:
                body = {"knowledge_verified": True, "verification_reason": "Supported by lossless verified trace.", "unsupported_claims": []}
        else:
            u = json.loads(messages[1]["content"])
            cat_existing = u.get("existing_catalog") or []
            rel = "supersedes" if (mode == "supersede" and cat_existing) else "unique"
            tid = cat_existing[0]["candidate_id"] if (rel == "supersedes" and cat_existing) else None
            body = {
                "should_learn": True,
                "title": "HAProxy CSV URL Quoting",
                "category": "error_self_corrected",
                "cue": "Quote HAProxy /stats;csv URLs",
                "applicability_conditions": ["HAProxy stats CSV"],
                "generalized_lesson": "Always single-quote URLs containing semicolons; decisive tail token TAIL_FACT_OK verified.",
                "ephemeral_observations": ["pid=12345"],
                "evidence_citations": [{"msg_id": "m2", "tool": "ssh_read", "claim": "TAIL_FACT_OK seen", "verified_by_output": True}],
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
            "elapsed_s": 0.1,
        }

    return _call, calls


def test_long_tail_chunking_self_correction_and_tamper_guard(tmp_path: Path) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "iso_lib" / "aiops"
    caller, calls = _spy_caller("self_correct")
    # Small chunk budget forces multi-chunk lossless inspection so tail fact is verified!
    store = AutoLearningStore(data, library_root=lib_root, max_chunk_chars=600, model_caller=caller)

    long_prefix = "LOG_LINE " * 120
    msgs = [
        _make_msg("m1", "user", "Check HAProxy"),
        _make_msg(
            "m2",
            "assistant",
            "Checked HAProxy",
            finish="stop",
            tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "curl -s 'http://127.0.0.1:18404/stats;csv'"}, "output": long_prefix + " TAIL_FACT_OK"}}],
        ),
    ]
    res = store.record_from_session("ses_long", msgs, session_title="Long tail check")
    assert res["ok"] is True
    c = res["candidate"]
    assert c["evidence_coverage"]["chunks_total"] >= 2
    assert c["evidence_coverage"]["full_coverage"] is True
    assert c["self_correction_attempted"] is True
    assert c["knowledge_verified"] is True
    assert c["lifecycle_state"] == "KNOWLEDGE_VERIFIED"
    assert Path(c["provenance"]["lossless_trace_path"]).is_file()

    # Tamper artifact on disk -> admission MUST fail with VERIFIED_HASH_MISMATCH even if caller passes tampered hash!
    exp_file = Path(c["artifact_path"])
    tampered_bytes = exp_file.read_bytes() + b"\n# TAMPERED\n"
    exp_file.write_bytes(tampered_bytes)
    import hashlib
    tampered_sha = hashlib.sha256(tampered_bytes).hexdigest()
    tamper_res = store.review_candidate(c["candidate_id"], action="admit", expected_sha256=tampered_sha)
    assert tamper_res["ok"] is False and tamper_res["error_code"] == "VERIFIED_HASH_MISMATCH"


def test_strict_types_supersede_only_on_admission_and_concurrent_lock(tmp_path: Path) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "iso_lib" / "aiops"

    # 1. Strict JSON boolean check: string "false" must raise ValueError (not coerce to True!)
    caller_str, _ = _spy_caller("str_false")
    store_str = AutoLearningStore(data, library_root=lib_root, model_caller=caller_str)
    msgs = [_make_msg("m1", "user", "Hi"), _make_msg("m2", "assistant", "Done", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "date"}, "output": "Thu"}}])]
    with pytest.raises(ValueError, match="Strict schema type mismatch"):
        store_str.record_from_session("ses_str", msgs)

    # 2. Supersession ONLY on authorized admission (never before!)
    caller_ok, _ = _spy_caller("verified")
    store = AutoLearningStore(data, library_root=lib_root, model_caller=caller_ok)
    r1 = store.record_from_session("ses_s1", msgs)
    c1 = r1["candidate"]
    assert store.review_candidate(c1["candidate_id"], action="admit", expected_sha256=c1["sha256"])["ok"] is True

    caller_sup, _ = _spy_caller("supersede")
    store.model_caller = caller_sup
    r2 = store.record_from_session("ses_s2", msgs)
    c2 = r2["candidate"]
    assert c2["supersedes"] == c1["candidate_id"]
    # Before c2 admission, c1 MUST still be ADMITTED (not stale!) and still in INDEX.md!
    assert store.get_candidate(c1["candidate_id"])["lifecycle_state"] == "ADMITTED"
    assert c1["candidate_id"] in (lib_root / "INDEX.md").read_text(encoding="utf-8")

    # After c2 admission succeeds, c1 becomes STALE and removed from INDEX.md!
    assert store.review_candidate(c2["candidate_id"], action="admit", expected_sha256=c2["sha256"])["ok"] is True
    assert store.get_candidate(c1["candidate_id"])["lifecycle_state"] == "STALE"
    assert c1["candidate_id"] not in (lib_root / "INDEX.md").read_text(encoding="utf-8")
    assert c2["candidate_id"] in (lib_root / "INDEX.md").read_text(encoding="utf-8")

    # 3. Concurrent revision on same session_id allocates distinct _r2 without overwriting
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(store.record_from_session, "ses_race", msgs)
        f2 = ex.submit(store.record_from_session, "ses_race", msgs)
        a1, a2 = f1.result(), f2.result()
    assert a1["candidate"]["candidate_id"] != a2["candidate"]["candidate_id"]


def test_corrupt_metadata_raises_and_quarantine_reconciled(tmp_path: Path) -> None:
    data = tmp_path / "data"
    caller, _ = _spy_caller("unverified")
    store = AutoLearningStore(data, model_caller=caller)
    store.db_path.write_text("{CORRUPT", encoding="utf-8")
    with pytest.raises(CorruptLearningMetadataError):
        store.list_candidates()
    assert list(store.root.glob("candidates.json.corrupt.*.bak"))


def test_single_oversized_part_lossless_reconstruction_and_application_assessment(tmp_path: Path) -> None:
    # 1. Single oversized tool output (> max_chunk_chars) must reconstruct byte-for-byte
    huge_output = "".join(f"LINE_{i:04d}_PAYLOAD\n" for i in range(250))
    msgs = [
        _make_msg("m1", "user", "Check huge log"),
        _make_msg("m2", "assistant", "Done", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "cat /var/log/huge.log"}, "output": huge_output}}]),
    ]
    full_trace, _, _ = _build_lossless_trace(msgs)
    chunks = _chunk_lossless_trace(full_trace, max_chunk_chars=600)
    assert len(chunks) >= 5
    reconstructed = reconstruct_lossless_trace(chunks)
    assert reconstructed[1]["parts"][0]["text"] == "Done"
    assert reconstructed[1]["parts"][1]["output"] == huge_output

    # 2. Model-driven assess_knowledge_application (unrelated tool vs conceptual 0-tool application)
    def _app_caller(messages, **kwargs):
        u = json.loads(messages[1]["content"])
        if u.get("partial_read") or "unrelated_date" in json.dumps(u.get("trace")):
            body = {"application_status": "NOT_APPLIED", "demonstrated_benefit": False, "assessment_reason": "Partial read or unrelated tool.", "cited_evidence": []}
        else:
            body = {"application_status": "APPLIED", "demonstrated_benefit": True, "assessment_reason": "Conceptual answer applied lesson.", "cited_evidence": [{"msg_id": "m2", "tool": "none", "explanation": "Cited quoting rule"}]}
        return {"request_id": "req_app", "model": "qwen4-35b-a3b-compact", "content": json.dumps(body), "prompt_tokens": 50, "completion_tokens": 30, "elapsed_s": 0.1}

    unrelated_msgs = [_make_msg("m1", "user", "Q"), _make_msg("m2", "assistant", "Checked date", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "unrelated_date"}, "output": "Thu"}}])]
    r_unrel = assess_knowledge_application("s_unrel", unrelated_msgs, retrieved_path="EXPERIENCE.md", retrieved_content="Quote URLs", model_caller=_app_caller)
    assert r_unrel["application_status"] == "NOT_APPLIED"

    conceptual_msgs = [_make_msg("m1", "user", "Why quote ; in curl?"), _make_msg("m2", "assistant", "Because shell splits on unquoted semicolon.", finish="stop")]
    r_conc = assess_knowledge_application("s_conc", conceptual_msgs, retrieved_path="EXPERIENCE.md", retrieved_content="Quote URLs", model_caller=_app_caller)
    assert r_conc["application_status"] == "APPLIED" and r_conc["demonstrated_benefit"] is True


def test_admission_failure_injection_rollback_preserves_old_entry(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "iso_lib" / "aiops"
    caller_ok, _ = _spy_caller("verified")
    store = AutoLearningStore(data, library_root=lib_root, model_caller=caller_ok)
    msgs = [_make_msg("m1", "user", "Hi"), _make_msg("m2", "assistant", "Done", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"command": "date"}, "output": "Thu"}}])]
    c1 = store.record_from_session("ses_old", msgs)["candidate"]
    assert store.review_candidate(c1["candidate_id"], action="admit", expected_sha256=c1["sha256"])["ok"] is True
    old_idx = (lib_root / "INDEX.md").read_text(encoding="utf-8")

    caller_sup, _ = _spy_caller("supersede")
    store.model_caller = caller_sup
    c2 = store.record_from_session("ses_new", msgs)["candidate"]

    # Inject write failure when updating INDEX.md
    orig_replace = Path.replace
    def _boom(self, target):
        if str(self).endswith("INDEX.md.tmp") or str(target).endswith("INDEX.md"):
            raise OSError("Injected disk error")
        return orig_replace(self, target)

    monkeypatch.setattr(Path, "replace", _boom)
    fail_adm = store.review_candidate(c2["candidate_id"], action="admit", expected_sha256=c2["sha256"])
    assert fail_adm["ok"] is False and fail_adm["error_code"] == "ADMISSION_ROLLBACK"
    assert (lib_root / "INDEX.md").read_text(encoding="utf-8") == old_idx
    assert store.get_candidate(c1["candidate_id"])["lifecycle_state"] == "ADMITTED"
    assert not (lib_root / "harnesses" / c2["candidate_id"]).exists()
