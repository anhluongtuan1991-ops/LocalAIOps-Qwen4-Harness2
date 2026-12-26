import hashlib
import json
from pathlib import Path

from runtime.artifact_provenance import compare_artifact_read_to_disk
from runtime.auto_learning import (
    AutoLearningStore,
    _extract_json_object,
    model_reflect_session,
)
from runtime.knowledge_sync import compute_harness_integrity, refresh_portal_agents_pointers


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _make_msgs(n: int = 4):
    msgs = []
    for i in range(n):
        msgs.append(
            {
                "info": {
                    "id": f"msg_{i}",
                    "role": "user" if i % 2 == 0 else "assistant",
                    **({"finish": "stop"} if i % 2 == 1 else {}),
                },
                "parts": [
                    {
                        "id": f"part_{i}",
                        "type": "tool" if i % 2 == 1 else "text",
                        "text": f"Diagnostic step {i}",
                    }
                ],
            }
        )
    return msgs


def test_al02_extract_json_handles_think_prose_and_trailing_commas():
    raw = (
        "<think>Thinking about {bad json} here</think>\n"
        "Here is the result:\n"
        "```json\n"
        '{"should_learn": true, "items": ["a", "b",],}\n'
        "```\n"
    )
    parsed = _extract_json_object(raw)
    assert parsed["should_learn"] is True
    assert parsed["items"] == ["a", "b"]


def test_al02_malformed_json_and_citation_repair_via_model(tmp_path: Path):
    data_dir = tmp_path / "data"
    (data_dir / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (data_dir / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    calls = {"reflect": 0, "json_repair": 0, "citation_repair": 0}

    def repair_caller(messages):
        sys_txt = messages[0]["content"]
        user_txt = messages[-1]["content"]
        if "Repair the malformed JSON" in sys_txt:
            calls["json_repair"] += 1
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": "Valid title after JSON repair",
                        "category": "error_self_corrected",
                        "cue": "SQL Server DMV check without cross-DB msdb error",
                        "generalized_lesson": "Verify schema before querying.",
                        "applicability_conditions": ["SQL Server"],
                        "evidence_citations": [
                            {"msg_id": "msg_wrong_id", "part_id": "part_1", "claim": "Checked DMV", "verified_by_output": True}
                        ],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": "req_rep_json",
            }
        if "should_learn" in sys_txt:
            calls["reflect"] += 1
            if "schema_error" in user_txt:
                calls["citation_repair"] += 1
                return {
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "title": "Valid title after citation repair",
                            "category": "error_self_corrected",
                            "cue": "SQL Server DMV check without cross-DB msdb error",
                            "generalized_lesson": "Verify schema before querying.",
                            "applicability_conditions": ["SQL Server"],
                            "evidence_citations": [
                                {"msg_id": "msg_1", "part_id": "part_1", "claim": "Checked DMV", "verified_by_output": True}
                            ],
                            "semantic_relation": "unique",
                            "target_id": None,
                        }
                    ),
                    "finish_reason": "stop",
                    "request_id": "req_rep_cite",
                }
            return {
                "content": "NOT_JSON_AT_ALL {{{",
                "finish_reason": "stop",
                "request_id": "req_bad_json",
            }
        return {
            "content": json.dumps(
                {
                    "knowledge_verified": True,
                    "verification_reason": "Verified against msg_1",
                    "unsupported_claims": [],
                }
            ),
            "finish_reason": "stop",
            "request_id": "req_ver",
        }

    store = AutoLearningStore(data_dir, model_caller=repair_caller, auto_admit=True)
    res = store.record_from_session("ses_repair", _make_msgs(4), session_title="Repair test")
    assert res["ok"] is True
    assert calls["json_repair"] == 1
    assert calls["citation_repair"] == 1
    assert res["candidate"]["admission_status"] == "ADMITTED"


def test_f01_preserve_full_title_and_cue_240_241_1000_4096_unicode_multiline(tmp_path: Path):
    for length in (240, 241, 1000, 4096):
        d = tmp_path / f"len_{length}"
        ws = d / "workspace" / "portal_live"
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
        (d / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
        (d / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

        long_title = ("Tiêu đề tiếng Việt có dấu — " * 200)[:length].strip()
        long_cue = ("Từ khóa ngữ nghĩa tiếng Việt\nDòng thứ hai: " * 200)[:length].strip()

        def caller(messages, _t=long_title, _c=long_cue):
            sys_txt = messages[0]["content"]
            if "should_learn" in sys_txt:
                return {
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "title": _t,
                            "category": "operational_experience",
                            "cue": _c,
                            "generalized_lesson": "Full preservation test.",
                            "applicability_conditions": ["Production"],
                            "evidence_citations": [
                                {"msg_id": "msg_1", "part_id": "part_1", "claim": "Observed", "verified_by_output": True}
                            ],
                            "semantic_relation": "unique",
                            "target_id": None,
                        },
                        ensure_ascii=False,
                    ),
                    "finish_reason": "stop",
                    "request_id": f"req_{length}",
                }
            return {
                "content": json.dumps(
                    {"knowledge_verified": True, "verification_reason": "OK", "unsupported_claims": []}
                ),
                "finish_reason": "stop",
                "request_id": f"req_v_{length}",
            }

        store = AutoLearningStore(d, model_caller=caller, auto_admit=True)
        res = store.record_from_session(f"ses_{length}", _make_msgs(4), session_title=long_title)
        assert res["ok"] is True
        assert res["candidate"]["session_title"] == long_title
        assert res["candidate"]["cue"] == long_cue
        exp_txt = Path(res["candidate"]["admitted_path"]).read_text(encoding="utf-8")
        assert long_cue in exp_txt
        # Isolated store reinitialization (Gate C persistence check)
        store2 = AutoLearningStore(d, auto_admit=True)
        cands2 = store2.list_candidates()
        assert len(cands2) == 1
        assert cands2[0]["session_title"] == long_title
        assert cands2[0]["cue"] == long_cue


def test_al_cas_null_message_id_snapshot_binding_and_consumed_bytes(tmp_path: Path):
    cas_dir = tmp_path / "cas_blobs"
    snap_dir = tmp_path / "read_snapshots"
    cas_dir.mkdir(parents=True, exist_ok=True)
    snap_dir.mkdir(parents=True, exist_ok=True)

    target = tmp_path / "EXPERIENCE.md"
    raw = b"line1\nline2\n"
    target.write_bytes(raw)
    sha = _sha256(raw)
    blob_p = cas_dir / sha[:2] / f"{sha}.blob"
    blob_p.parent.mkdir(parents=True, exist_ok=True)
    blob_p.write_bytes(raw)

    tool_out = (
        '<path>EXPERIENCE.md</path>\n<type>file</type>\n<content>\n1: line1\n2: line2\n\n'
        '(End of file - total 2 lines)\n</content>'
    )
    tool_out_sha = _sha256(tool_out.encode("utf-8"))
    art_id = hashlib.sha256(str(target).encode("utf-8")).hexdigest()[:16]

    # Exact OpenCode hook snapshot shape (message_id: None, part_id: None, consumed_bytes_sha256: sha)
    snap = {
        "artifact_id": art_id,
        "artifact_revision": f"1:100:{len(raw)}:{sha[:16]}",
        "session_id": "ses_cas_1",
        "message_id": None,
        "part_id": None,
        "call_id": "call_1",
        "filePath": str(target),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": sha,
        "read_time_artifact_sha256": sha,
        "consumed_bytes_sha256": sha,
        "revision_verified": True,
        "cas_blob_path": str(blob_p),
        "tool_output_sha256": tool_out_sha,
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-26T00:00:00Z",
    }
    (snap_dir / "ses_cas_1_call_1.json").write_text(json.dumps(snap), encoding="utf-8")

    res = compare_artifact_read_to_disk(
        tool_out,
        target,
        session_id="ses_cas_1",
        msg_id="msg_99",
        part_id="part_99",
        call_id="call_1",
        snapshot=snap,
        cas_dir=cas_dir,
    )
    assert res["cas_integrity_verified"] is True
    assert res["full_revision_verified"] is True
    assert res["revision_status"] == "SAME"
    assert res["provenance_note"] == "read_time_snapshot_verified"

    # Negative: tampered CAS blob must fail CAS integrity and full_revision_verified
    blob_p.write_bytes(b"tampered\n")
    res_tampered = compare_artifact_read_to_disk(
        tool_out,
        target,
        session_id="ses_cas_1",
        msg_id="msg_99",
        part_id="part_99",
        call_id="call_1",
        snapshot=snap,
        cas_dir=cas_dir,
    )
    assert res_tampered["cas_integrity_verified"] is False
    assert res_tampered["full_revision_verified"] is False
    assert res_tampered["revision_status"] == "UNKNOWN"

    # Negative: partial read (consumed_bytes_sha256: None) must NOT claim full_revision_verified
    blob_p.write_bytes(raw)
    snap_partial = dict(snap, consumed_bytes_sha256=None)
    res_partial = compare_artifact_read_to_disk(
        tool_out,
        target,
        session_id="ses_cas_1",
        msg_id="msg_99",
        part_id="part_99",
        call_id="call_1",
        snapshot=snap_partial,
        cas_dir=cas_dir,
    )
    assert res_partial["full_revision_verified"] is False
    assert res_partial["revision_status"] == "UNKNOWN"


def test_al_experience_library_reports_active_vs_stale_archived_counts(tmp_path: Path):
    repo_root = tmp_path / "repo"
    data_dir = tmp_path / "data"
    ws = data_dir / "workspace" / "portal_live"
    (repo_root / "harness2").mkdir(parents=True, exist_ok=True)
    (repo_root / "runtime").mkdir(parents=True, exist_ok=True)
    (repo_root / "runtime" / "harness2_upstream_manifest.json").write_text('{"files":{}}', encoding="utf-8")
    (data_dir / "harness_active" / "skills").mkdir(parents=True, exist_ok=True)
    (data_dir / "harness_active" / "LongTermMEMORY.md").write_text("# LTM\n", encoding="utf-8")
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "LongTermMEMORY.md").write_text("# LTM\n", encoding="utf-8")
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    lib = data_dir / "harness_library" / "aiops"
    (lib / "harnesses" / "exp_active").mkdir(parents=True, exist_ok=True)
    (lib / "harnesses" / "exp_active" / "EXPERIENCE.md").write_text("# active\n", encoding="utf-8")
    (lib / "harnesses" / "exp_stale").mkdir(parents=True, exist_ok=True)
    (lib / "harnesses" / "exp_stale" / "EXPERIENCE.md").write_text("# stale\n", encoding="utf-8")
    (lib / "INDEX.md").write_text("- `exp_active`: Active cue\n", encoding="utf-8")
    (ws / "scratch").mkdir(parents=True, exist_ok=True)
    (ws / "scratch" / "reusable_auditor.py").write_text('"""Audit cross-tier HTTP/HAProxy parity."""\n', encoding="utf-8")

    store = AutoLearningStore(data_dir, auto_admit=True)
    st = store._load()
    st["candidates"] = {
        "exp_active": {"candidate_id": "exp_active", "admission_status": "ADMITTED", "lifecycle_state": "ADMITTED", "stale_flag": False, "cue": "Active cue", "applicability_conditions": ["Linux"]},
        "exp_stale": {"candidate_id": "exp_stale", "admission_status": "ADMITTED", "lifecycle_state": "STALE", "stale_flag": True, "cue": "Old cue"},
    }
    store._save(st)
    refresh_portal_agents_pointers(data_dir, ws, auto_learning_store=store)
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "scratch/reusable_auditor.py" in agents_txt
    assert "Áp dụng: Linux" in agents_txt

    ig = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws, auto_learning_store=store)
    exp_ig = ig["experience_library"]
    assert exp_ig["status"] == "MATCH"
    assert exp_ig["index_entry_count"] == 1
    assert exp_ig["active_artifact_count"] == 1
    assert exp_ig["stale_archived_count"] == 1
    assert exp_ig["artifact_count"] == 2


def test_al_watcher_durable_state_and_transient_error_classification(tmp_path: Path, monkeypatch):
    from runtime import web_server

    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
    state = {"sessions": {"ses_1": {"trace_sha": "abc", "status": "transient_backoff", "retry_count": 2, "next_retry_at": 9999999999.0}}}
    web_server._save_durable_watcher_state(state)
    loaded = web_server._load_durable_watcher_state()
    assert loaded["sessions"]["ses_1"]["retry_count"] == 2
    assert web_server._is_transient_watcher_error(TimeoutError("timed out")) is True
    assert web_server._is_transient_watcher_error(ValueError("bad json")) is False


def test_al_concurrent_duplicate_admission_idempotency(tmp_path: Path):
    import threading

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    def caller(messages):
        sys_txt = messages[0]["content"]
        if "should_learn" in sys_txt:
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": "Concurrent HAProxy check",
                        "category": "operational_experience",
                        "cue": "haproxy reload socket permission check",
                        "generalized_lesson": "Verify HAProxy stats socket permissions before reload.",
                        "applicability_conditions": ["HAProxy"],
                        "evidence_citations": [
                            {"msg_id": "msg_1", "part_id": "part_1", "claim": "Observed", "verified_by_output": True}
                        ],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": "req_conc",
            }
        return {
            "content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "unsupported_claims": []}),
            "finish_reason": "stop",
            "request_id": "req_conc_v",
        }

    store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=False)
    rec = store.record_from_session("ses_conc_same", _make_msgs(4), session_title="Concurrent HAProxy check")
    assert rec["ok"] is True
    cid = rec["candidate"]["candidate_id"]
    sha = rec["candidate"]["sha256"]

    results: list[dict] = []
    lock = threading.Lock()

    def worker():
        r = store.review_candidate(cid, action="admit", expected_sha256=sha, review_note="concurrent admit")
        with lock:
            results.append(r)

    t1 = threading.Thread(target=worker)
    t2 = threading.Thread(target=worker)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert len(results) == 2
    assert all(r["ok"] for r in results)
    # Only one active admitted artifact should exist in INDEX.md
    idx_txt = (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")
    admitted = [c for c in store.list_candidates() if c.get("admission_status") == "ADMITTED" and not c.get("stale_flag")]
    assert len(admitted) == 1
    assert idx_txt.count(f"## `harnesses/{cid}/`") == 1
