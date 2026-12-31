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
                        "claims": [{"claim_id": "C1", "statement": "Checked DMV", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_wrong_id", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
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
                            "claims": [{"claim_id": "C1", "statement": "Checked DMV", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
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
                    "claim_verdicts": [{"claim_id": "C1", "statement": "Checked DMV", "status": "supported", "reason": "Verified against msg_1", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
                    "unsupported_claims": [],
                }
            ),
            "finish_reason": "stop",
            "request_id": "req_ver",
        }

    store = AutoLearningStore(data_dir, model_caller=repair_caller, auto_admit=True)
    res = store.record_from_session("ses_repair", _make_msgs(4), session_title="Repair test", provenance_scope="operational")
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
                            "claims": [{"claim_id": "C1", "statement": "Observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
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
                    {"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "Observed", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}], "unsupported_claims": []}
                ),
                "finish_reason": "stop",
                "request_id": f"req_v_{length}",
            }

        store = AutoLearningStore(d, model_caller=caller, auto_admit=True)
        res = store.record_from_session(f"ses_{length}", _make_msgs(4), session_title=long_title, provenance_scope="operational")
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
        "exp_active": {"candidate_id": "exp_active", "admission_status": "ADMITTED", "lifecycle_state": "ADMITTED", "stale_flag": False, "provenance_scope": "operational", "cue": "Active cue", "applicability_conditions": ["Linux"]},
        "exp_stale": {"candidate_id": "exp_stale", "admission_status": "ADMITTED", "lifecycle_state": "STALE", "stale_flag": True, "provenance_scope": "operational", "cue": "Old cue"},
    }
    store._save(st)
    refresh_portal_agents_pointers(data_dir, ws, auto_learning_store=store)
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "scratch_unverified.md" in agents_txt
    assert "scratch/reusable_auditor.py" in (lib / "catalog_shards" / "scratch_unverified.md").read_text(encoding="utf-8")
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
        if "reading a multi-chunk lossless session trace" in sys_txt:
            return {"content": json.dumps({"chunk_findings": ["Diagnostic step 1"], "cited_msg_ids": ["msg_1"]}), "finish_reason": "stop", "request_id": "req_conc_c"}
        if "inspecting a chunk" in sys_txt:
            return {"content": json.dumps({"chunk_observations": ["Diagnostic step 1"]}), "finish_reason": "stop", "request_id": "req_conc_vc"}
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
                        "claims": [{"claim_id": "C1", "statement": "Observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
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
            "content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "Observed", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}], "unsupported_claims": []}),
            "finish_reason": "stop",
            "request_id": "req_conc_v",
        }

    store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=False)
    rec = store.record_from_session("ses_conc_same", _make_msgs(4), session_title="Concurrent HAProxy check", provenance_scope="operational")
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


def test_f08_string_aware_json_parser_and_outer_object_selection():
    from runtime.auto_learning import _extract_json_object

    # Literal ', }', ', ]', and '<think>x</think>' INSIDE a JSON string value must NOT be mutated
    raw = (
        '<think>internal reasoning {"nested_noise": true}</think>\n'
        '{"should_learn": true, "title": "Literal , } and , ] and <think>keep</think>", '
        '"nested": {"inner": 1}, "cue": "test cue", }\n'
    )
    parsed = _extract_json_object(raw, expected_keys=("should_learn",))
    assert parsed["should_learn"] is True
    assert parsed["title"] == "Literal , } and , ] and <think>keep</think>"
    assert parsed["nested"] == {"inner": 1}


def test_f02_swapped_identities_altered_output_and_same_length_mutation(tmp_path: Path):
    cas_dir = tmp_path / "cas"
    f = tmp_path / "sample.py"
    raw = b"alpha = 1\nbeta = 2\n"
    f.write_bytes(raw)
    sha = _sha256(raw)
    bp = cas_dir / sha[:2] / f"{sha}.blob"
    bp.parent.mkdir(parents=True, exist_ok=True)
    bp.write_bytes(raw)
    out = f"<path>{f}</path>\n<type>file</type>\n<content>\n1: alpha = 1\n2: beta = 2\n\n(End of file - total 2 lines)\n</content>"
    snap = {
        "artifact_id": hashlib.sha256(str(f).encode("utf-8")).hexdigest()[:16],
        "artifact_revision": f"1:1:{len(raw)}:{sha[:16]}",
        "session_id": "ses_1",
        "message_id": None,
        "part_id": None,
        "call_id": "call_1",
        "filePath": str(f),
        "read_ranges": [{"start_line": 1, "end_line": 2, "total_lines": 2, "truncated": False}],
        "original_artifact_sha256": sha,
        "read_time_artifact_sha256": sha,
        "consumed_bytes_sha256": sha,
        "revision_verified": True,
        "cas_blob_path": str(bp),
        "tool_output_sha256": _sha256(out.encode("utf-8")),
        "artifact_size": len(raw),
        "read_timestamp": "2026-12-26T00:00:00Z",
    }
    # Swapped call_id -> UNKNOWN
    r_swap = compare_artifact_read_to_disk(out, f, session_id="ses_1", call_id="call_OTHER", snapshot=snap, cas_dir=cas_dir)
    assert r_swap["full_revision_verified"] is False
    assert r_swap["revision_status"] == "UNKNOWN"

    # Empty string message_id in snapshot -> UNKNOWN
    r_empty = compare_artifact_read_to_disk(out, f, session_id="ses_1", call_id="call_1", msg_id="m1", snapshot={**snap, "message_id": ""}, cas_dir=cas_dir)
    assert r_empty["full_revision_verified"] is False

    # Altered tool_output -> UNKNOWN
    r_alt = compare_artifact_read_to_disk(out.replace("beta = 2", "beta = 3"), f, session_id="ses_1", call_id="call_1", snapshot=snap, cas_dir=cas_dir)
    assert r_alt["full_revision_verified"] is False

    # Same-length disk mutation (beta = 2 -> beta = 9) -> CHANGED
    f.write_bytes(b"alpha = 1\nbeta = 9\n")
    r_same_len = compare_artifact_read_to_disk(out, f, session_id="ses_1", call_id="call_1", snapshot=snap, cas_dir=cas_dir)
    assert r_same_len["full_revision_verified"] is True
    assert r_same_len["revision_status"] == "CHANGED"


def test_f03_and_f05_script_and_research_lifecycles_and_reconciliation(tmp_path: Path):
    from runtime.knowledge_sync import (
        discover_research_notes,
        discover_validated_scripts,
        merge_managed_agents_md,
        register_research_note,
        register_validated_script,
    )

    ws = tmp_path / "workspace" / "portal_live"
    (ws / "scratch").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    scr = ws / "scratch" / "check_haproxy.py"
    scr_txt = "print('ok')\n"
    scr.write_bytes(scr_txt.encode("utf-8"))
    scr_sha = _sha256(scr_txt.encode("utf-8"))
    cas_p = tmp_path / "auto_learning" / "cas_blobs" / scr_sha[:2] / f"{scr_sha}.blob"
    cas_p.parent.mkdir(parents=True, exist_ok=True)
    cas_p.write_bytes(scr_txt.encode("utf-8"))
    es_p = tmp_path / "auto_learning" / "exec_snapshots" / "ses_s1_call_1.json"
    es_p.parent.mkdir(parents=True, exist_ok=True)
    es_p.write_text(json.dumps({
        "session_id": "ses_s1", "call_id": "call_1", "command": "pytest tests/test_haproxy.py",
        "exit_code": 0, "tool_output_sha256": _sha256(b"2 passed in 0.12s\n"),
        "artifacts": [{"filePath": scr.as_posix(), "executed_artifact_sha256": scr_sha, "cas_blob_path": str(cas_p)}],
    }), encoding="utf-8")
    reg_s = register_validated_script(
        tmp_path,
        scr,
        cue="Check HAProxy socket and backend health",
        version="1.2.0",
        compatibility=["python>=3.10", "linux"],
        source_session_id="ses_s1",
        test_command="pytest tests/test_haproxy.py",
        test_passed=True,
        test_output_sha256="",
        exit_code=0,
        executed_artifact_sha256=scr_sha,
        raw_stdout="2 passed in 0.12s\n",
        raw_stderr="",
        test_results={"model_verified": True, "assertions_passed": True, "passed_count": 2, "failed_count": 0, "error_count": 0},
        trace_binding={"session_id": "ses_s1", "msg_id": "m1", "part_id": "p1", "call_id": "call_1", "exec_snapshot_path": str(es_p), "cas_blob_path": str(cas_p)},
    )
    assert reg_s["ok"] is True
    assert reg_s["script"]["auto_execute"] is False
    assert discover_validated_scripts(tmp_path)[0]["effective_status"] == "VALIDATED"

    # Mutate script -> becomes STALE_HASH_MISMATCH
    scr.write_text("print('modified')\n", encoding="utf-8")
    assert discover_validated_scripts(tmp_path)[0]["effective_status"] == "STALE_HASH_MISMATCH"

    # F05 research note: fresh vs expired TTL
    r_fresh = register_research_note(
        tmp_path,
        topic="PostgreSQL 16 checkpoint tuning",
        cue="pg16 checkpoint_timeout max_wal_size",
        sources=["https://www.postgresql.org/docs/16/wal-configuration.html"],
        verified_claims=["max_wal_size controls WAL size between checkpoints"],
        applicability_conditions=["PostgreSQL 16"],
        uncertainty=["Workload write-rate dependent"],
        freshness_ttl_days=30,
        version="1.0.0",
        verified_at="2026-12-26T00:00:00Z",
        claim_bindings=[{"claim": "max_wal_size controls WAL size between checkpoints", "source": "https://www.postgresql.org/docs/16/wal-configuration.html"}],
        verified_by_model=True,
    )
    assert r_fresh["ok"] is True
    assert r_fresh["research"]["verification_status"] == "VERIFIED"
    register_research_note(
        tmp_path,
        topic="Legacy HAProxy 2.0",
        cue="haproxy 2.0 stats",
        sources=["https://haproxy.org"],
        verified_claims=["Legacy note"],
        applicability_conditions=["HAProxy 2.0"],
        freshness_ttl_days=1,
        verified_at="2020-01-01T00:00:00Z",
        claim_bindings=[{"claim": "Legacy note", "source": "https://haproxy.org"}],
        verified_by_model=True,
    )
    notes = discover_research_notes(tmp_path, now_ts=1798243200.0)
    by_topic = {n["topic"]: n["freshness_status"] for n in notes}
    assert by_topic["PostgreSQL 16 checkpoint tuning"] == "FRESH"
    assert by_topic["Legacy HAProxy 2.0"] == "NEEDS_REVALIDATION"

    agents_txt = merge_managed_agents_md("# Portal\n", tmp_path)
    assert "check_haproxy.py" in agents_txt
    assert "auto_exec=False" in agents_txt
    assert "PostgreSQL 16 checkpoint tuning" in agents_txt or "pg16 checkpoint_timeout" in agents_txt


def test_f06_f07_actual_watcher_cycle_prescan_isolation_checkpoint_and_requeue(tmp_path: Path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from runtime import web_server

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    msgs_a = _make_msgs(4)
    msgs_a[1]["parts"].append({
        "id": "part_read_exp",
        "type": "tool",
        "tool": "read",
        "state": {
            "status": "completed",
            "callID": "call_read_exp",
            "input": {"filePath": str(tmp_path / "harness_library" / "aiops" / "harnesses" / "demo" / "EXPERIENCE.md")},
            "output": "# Demo Experience\n",
        },
    })
    state_flags = {"fail_b_prescan": True, "fail_a_assess": True, "yield_chat": False}

    class MockOC(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/session/status"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
            elif self.path.startswith("/session/ses_a/message"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(msgs_a).encode("utf-8"))
            elif self.path.startswith("/session/ses_b/message"):
                if state_flags["fail_b_prescan"]:
                    self.send_error(504, "Gateway Timeout")
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(msgs_a).encode("utf-8"))
            elif self.path.startswith("/session?"):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        [
                            {"id": "ses_a", "title": "Session A", "time": {"updated": 200}},
                            {"id": "ses_b", "title": "Session B", "time": {"updated": 100}},
                        ]
                    ).encode("utf-8")
                )
            else:
                self.send_error(404)

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockOC)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        def stub_caller(messages):
            sys_txt = messages[0]["content"]
            if "Knowledge Application Auditor" in sys_txt:
                return {
                    "content": json.dumps({
                        "application_status": "NOT_APPLIED",
                        "demonstrated_benefit": False,
                        "assessment_reason": "Stubbed",
                        "cited_evidence": [],
                    }),
                    "finish_reason": "stop",
                }
            if "should_learn" in sys_txt:
                return {
                    "content": json.dumps(
                        {
                            "should_learn": True,
                            "title": "Watcher test",
                            "category": "operational_experience",
                            "cue": "watcher test cue",
                            "generalized_lesson": "Lesson.",
                            "applicability_conditions": ["Linux"],
                            "claims": [{"claim_id": "C1", "statement": "Observed", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}],
                            "evidence_citations": [
                                {"msg_id": "msg_1", "part_id": "part_1", "claim": "Observed", "verified_by_output": True}
                            ],
                            "semantic_relation": "unique",
                            "target_id": None,
                        }
                    ),
                    "finish_reason": "stop",
                }
            return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "Observed", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Diagnostic step 1"}]}], "unsupported_claims": []}), "finish_reason": "stop"}

        store = AutoLearningStore(tmp_path, model_caller=stub_caller, auto_admit=True)
        orig_assess = store.assess_session_retrievals

        def flaky_assess(sid, msgs, session_title="", should_yield=None):
            if state_flags["fail_a_assess"] and sid == "ses_a":
                raise TimeoutError("timed out during assessment")
            return orig_assess(sid, msgs, session_title=session_title, should_yield=should_yield)

        store.assess_session_retrievals = flaky_assess
        monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
        monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", store)
        web_server.LEARNING_PER_SESSION_ERRORS.clear()
        web_server.LEARNING_FAILED_SESSION_REVS.clear()

        durable = web_server._load_durable_watcher_state()
        web_server._persist_session_scope("ses_adm", "operational", None)
        web_server._persist_session_scope("ses_reg", "operational", None)
        durations: list[float] = []
        idle_slots = lambda: {"status": "measured", "running": 0, "queued": 0}
        oc_url = f"http://127.0.0.1:{port}"
        qdir = "portal_live"

        # Cycle 1: ses_a reflection succeeds & checkpoints, assessment times out -> transient_backoff;
        # ses_b pre-scan fails -> must NOT bind to ses_a's trace_sha (uses __prescan__)
        web_server._run_watcher_cycle(oc_url, qdir, durable, durations, max_transient_retries=1, slot_status_fn=idle_slots)
        loaded = web_server._load_durable_watcher_state()
        assert loaded["sessions"]["ses_b"]["trace_sha"] == "__prescan__"
        assert loaded["sessions"]["ses_b"]["status"] == "transient_backoff"
        assert loaded["sessions"]["ses_a"]["status"] == "transient_backoff"
        assert loaded["sessions"]["ses_a"]["last_stage"] == "assessment"

        # Expire backoff & let ses_a hit deferred_error; verify all_backoff/deferred_pending sets ETA UNKNOWN & percent 0.0
        loaded["sessions"]["ses_a"]["next_retry_at"] = 0.0
        loaded["sessions"]["ses_b"]["next_retry_at"] = 9999999999.0
        web_server._save_durable_watcher_state(loaded)
        st2 = web_server._run_watcher_cycle(oc_url, qdir, loaded, durations, max_transient_retries=1, slot_status_fn=idle_slots)
        assert loaded["sessions"]["ses_a"]["status"] == "deferred_error"

        # Next cycle with ses_a deferred and ses_b in backoff -> all_backoff, percent=0.0, eta_status=UNKNOWN
        st3 = web_server._run_watcher_cycle(oc_url, qdir, loaded, durations, max_transient_retries=1, slot_status_fn=idle_slots)
        prog = web_server.get_watcher_progress()
        assert st3 in ("all_backoff", "partial_pending")
        assert prog["percent"] == 0.0
        assert prog["eta_seconds"] is None
        assert prog["eta_status"] == "UNKNOWN"
        assert prog["deferred_count"] == 1
        assert prog["retry_count"] == 1

        # Explicit recovery path: requeue deferred & recover
        req_res = web_server.requeue_deferred_sessions("ses_a")
        assert req_res["requeued_count"] == 1
        state_flags["fail_a_assess"] = False
        state_flags["fail_b_prescan"] = False
        loaded2 = web_server._load_durable_watcher_state()
        loaded2["sessions"]["ses_b"]["next_retry_at"] = 0.0
        st4 = web_server._run_watcher_cycle(oc_url, qdir, loaded2, durations, max_transient_retries=1, slot_status_fn=idle_slots)
        assert st4 == "idle"
        assert loaded2["sessions"]["ses_a"]["status"] == "completed"
    finally:
        srv.shutdown()


def test_f10_authoritative_script_and_research_validation_and_downgrade(tmp_path: Path):
    from runtime.knowledge_sync import (
        audit_and_downgrade_registries,
        discover_research_notes,
        discover_validated_scripts,
        register_research_note,
        register_validated_script,
    )

    ws = tmp_path / "workspace" / "portal_live"
    (ws / "scratch" / "a").mkdir(parents=True, exist_ok=True)
    (ws / "scratch" / "b").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")
    (tmp_path / "auto_learning" / "traces").mkdir(parents=True, exist_ok=True)
    (tmp_path / "auto_learning" / "exec_snapshots").mkdir(parents=True, exist_ok=True)

    def f10_caller(messages):
        sys_txt = messages[0]["content"]
        if "script verification engine" in sys_txt:
            payload = json.loads(messages[1]["content"])
            cmd = payload.get("command", "")
            if "echo " in cmd or "unrelated" in payload.get("raw_stdout", ""):
                return {
                    "content": json.dumps({
                        "script_verified": False,
                        "assertions_passed": False,
                        "goal_matched": False,
                        "test_method": "echo_only",
                        "verification_reason": "Not an actual script test",
                        "failed_checks": ["no_real_assertions"],
                    }),
                    "finish_reason": "stop",
                }
            return {
                "content": json.dumps({
                    "script_verified": True,
                    "assertions_passed": True,
                    "goal_matched": True,
                    "test_method": "operational_smoke_and_assert",
                    "verification_reason": "Operational script verified",
                    "failed_checks": [],
                }),
                "finish_reason": "stop",
            }
        if "research verification engine" in sys_txt:
            payload = json.loads(messages[1]["content"])
            srcs = payload.get("sources") or []
            if any("contradict" in s for s in srcs):
                return {
                    "content": json.dumps({
                        "research_verified": False,
                        "claim_bindings": [],
                        "contradictions": ["Source B contradicts Source A"],
                        "uncertainty": ["Needs revalidation"],
                    }),
                    "finish_reason": "stop",
                }
            return {
                "content": json.dumps({
                    "research_verified": True,
                    "claim_bindings": [
                        {"claim": payload["claims"][0], "source": srcs[-1], "msg_id": "m_r1", "part_id": "p_r1", "supported": True, "evidence_excerpt": "Confirmed in docs"}
                    ],
                    "contradictions": [],
                    "uncertainty": [],
                }),
                "finish_reason": "stop",
            }
        return {"content": "{}", "finish_reason": "stop"}

    store = AutoLearningStore(tmp_path, model_caller=f10_caller, auto_admit=False)
    long_cmd = "python3 " + ("-W ignore " * 25) + str((ws / "scratch" / "a" / "check_haproxy.py").as_posix())
    assert len(long_cmd) > 250

    def _run_trace_sync(rel_path: str, content: str, cmd: str, out: str, exit_code: int | None, *, with_exec_snap: bool = True):
        sp = ws / "scratch" / rel_path
        sp.write_bytes(content.encode("utf-8"))
        sha = _sha256(content.encode("utf-8"))
        sid = f"ses_{rel_path.replace('/', '_')}"
        cid = "c2"
        if with_exec_snap:
            cas_p = tmp_path / "auto_learning" / "cas_blobs" / sha[:2] / f"{sha}.blob"
            cas_p.parent.mkdir(parents=True, exist_ok=True)
            cas_p.write_bytes(content.encode("utf-8"))
            snap = {
                "session_id": sid,
                "call_id": cid,
                "command": cmd,
                "exit_code": exit_code,
                "tool_output_sha256": _sha256(out.encode("utf-8")),
                "artifacts": [{"filePath": sp.as_posix(), "pre_sha256": sha, "post_sha256": sha, "executed_artifact_sha256": sha, "cas_blob_path": str(cas_p)}],
            }
            (tmp_path / "auto_learning" / "exec_snapshots" / f"{sid}_{cid}.json").write_text(json.dumps(snap), encoding="utf-8")
        tp = tmp_path / "auto_learning" / "traces" / f"trace_{rel_path.replace('/', '_')}.json"
        msgs = [
            {"info": {"id": "m1", "role": "assistant"}, "parts": [{"id": "p1", "type": "tool", "tool": "write", "state": {"status": "completed", "callID": "c1", "input": {"filePath": sp.as_posix(), "content": content}, "output": "ok"}}]},
            {"info": {"id": "m2", "role": "assistant"}, "parts": [{"id": "p2", "type": "tool", "tool": "bash", "state": {"status": "completed", "callID": cid, "input": {"command": cmd}, "output": out, "metadata": {"exit": exit_code, "stderr": ""} if exit_code is not None else {}}}]},
        ]
        tp.write_text(json.dumps(msgs), encoding="utf-8")
        store._sync_admitted_registries({"candidate_id": f"cand_{sid}", "session_id": sid, "cue": f"cue {rel_path}", "provenance": {"lossless_trace_path": str(tp), "raw_trace_sha256": _sha256(tp.read_bytes())}})
        return sp

    # 1. Missing exec_snapshot (no fallback to write content or disk hash) -> UNVERIFIED
    _run_trace_sync("missing_snap.py", "print('ok')\n", "python3 missing_snap.py", "ok", 0, with_exec_snap=False)
    # 2. Non-zero exit code -> UNVERIFIED
    _run_trace_sync("nonzero.py", "print('ok')\n", "python3 nonzero.py", "no error string", 2)
    # 3. Same-name scripts in different paths (a/check_haproxy.py vs b/check_haproxy.py) get distinct IDs
    sp_a = _run_trace_sync("a/check_haproxy.py", "print('SOCKET_OK')\n", long_cmd, "SOCKET_OK\n", 0)
    sp_b = _run_trace_sync("b/check_haproxy.py", "print('B_OK')\n", f"python3 { (ws / 'scratch' / 'b' / 'check_haproxy.py').as_posix() }", "B_OK\n", 0)

    scripts = discover_validated_scripts(tmp_path)
    by_path = {s["path"]: s for s in scripts}
    assert by_path[(ws / "scratch" / "missing_snap.py").as_posix()]["effective_status"] == "UNVERIFIED"
    assert by_path[(ws / "scratch" / "nonzero.py").as_posix()]["effective_status"] == "UNVERIFIED"
    assert by_path[sp_a.as_posix()]["effective_status"] == "VALIDATED"
    assert by_path[sp_b.as_posix()]["effective_status"] == "VALIDATED"
    assert by_path[sp_a.as_posix()]["script_id"] != by_path[sp_b.as_posix()]["script_id"]
    assert by_path[sp_a.as_posix()]["test_evidence"]["test_command"] == long_cmd

    # 4. Tampered raw_stdout -> UNVERIFIED
    reg_p = tmp_path / "harness_library" / "aiops" / "scripts_registry.json"
    reg = json.loads(reg_p.read_text(encoding="utf-8"))
    b_id = by_path[sp_b.as_posix()]["script_id"]
    reg["scripts"][b_id]["test_evidence"]["raw_stdout"] = "TAMPERED"
    reg_p.write_text(json.dumps(reg), encoding="utf-8")
    assert {s["path"]: s for s in discover_validated_scripts(tmp_path)}[sp_b.as_posix()]["effective_status"] == "UNVERIFIED"

    # 5. F10.2 Multi-source research verification vs contradicting sources + duplicate-claim & unfetched-source negative controls
    tp_r = tmp_path / "auto_learning" / "traces" / "trace_res.json"
    tp_r.write_text(
        json.dumps([
            {
                "info": {"id": "m_r1", "role": "assistant"},
                "parts": [
                    {
                        "id": "p_r1",
                        "type": "tool",
                        "tool": "webfetch",
                        "state": {"status": "completed", "input": {"url": "https://src2.example"}, "output": "Confirmed in docs"},
                    }
                ],
            }
        ]),
        encoding="utf-8",
    )
    store._sync_admitted_registries({
        "candidate_id": "cand_res_ok",
        "session_id": "ses_res_ok",
        "category": "verified_research",
        "session_title": "Multi-source PG16",
        "cue": "pg16 wal",
        "sources": ["https://src1.example", "https://src2.example"],
        "generalized_lesson": "WAL max_wal_size controls checkpoints.",
        "knowledge_verified": True,
        "provenance": {"lossless_trace_path": str(tp_r), "raw_trace_sha256": _sha256(tp_r.read_bytes())},
    })
    store._sync_admitted_registries({
        "candidate_id": "cand_res_bad",
        "session_id": "ses_res_bad",
        "category": "verified_research",
        "session_title": "Contradicted note",
        "cue": "contradict",
        "sources": ["https://src1.example", "https://contradict.example"],
        "generalized_lesson": "Unsupported claim.",
        "knowledge_verified": True,
        "provenance": {"lossless_trace_path": str(tp_r), "raw_trace_sha256": _sha256(tp_r.read_bytes())},
    })
    r_by_topic = {r["topic"]: r for r in discover_research_notes(tmp_path)}
    assert r_by_topic["Multi-source PG16"]["effective_status"] == "FRESH"
    assert r_by_topic["Multi-source PG16"]["claim_bindings"][0]["source"] == "https://src2.example"
    assert r_by_topic["Contradicted note"]["effective_status"] == "UNVERIFIED"

    # Negative: duplicate-claim bypass & unfetched source MUST fail verification
    dup_res = store.model_verify_research_claims(
        sources=["https://src2.example", "https://unfetched.example"],
        claims=["Claim A", "Claim B"],
        trace_messages=[{"info": {"id": "m_r1"}, "parts": [{"id": "p_r1", "type": "tool", "tool": "webfetch", "state": {"status": "completed", "input": {"url": "https://src2.example"}, "output": "Confirmed in docs"}}]}],
        evidence_citations=[],
    )
    assert dup_res["research_verified"] is False

    # 6. Non-destructive downgrade of legacy forged VALIDATED entry
    dg = audit_and_downgrade_registries(tmp_path)
    assert b_id in dg["downgraded_scripts"]
    after_b = {s["path"]: s for s in discover_validated_scripts(tmp_path)}[sp_b.as_posix()]
    assert after_b["effective_status"] == "UNVERIFIED"
    assert any(a["action"] == "downgraded" for a in after_b["audit_history"])


def test_research_end_to_end_verified_research_category_via_record_from_session(tmp_path: Path):
    from runtime.knowledge_sync import discover_research_notes

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    def res_caller(messages):
        sys_txt = messages[0]["content"]
        if "should_learn" in sys_txt:
            return {
                "content": json.dumps({
                    "should_learn": True,
                    "title": "PG16 checkpoint_timeout docs",
                    "category": "verified_research",
                    "cue": "postgresql 16 checkpoint_timeout max_wal_size",
                    "applicability_conditions": ["PostgreSQL 16"],
                    "generalized_lesson": "checkpoint_timeout caps time between automatic WAL checkpoints.",
                    "sources": ["https://postgresql.org/docs/16/wal"],
                    "verified_claims": ["checkpoint_timeout caps time between automatic WAL checkpoints."],
                    "claims": [{"claim_id": "C1", "statement": "checkpoint_timeout caps time between automatic WAL checkpoints.", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Maximum time between automatic WAL checkpoints."}]}],
                    "evidence_citations": [{"msg_id": "msg_1", "part_id": "part_1", "claim": "Observed", "verified_by_output": True}],
                    "semantic_relation": "unique",
                    "target_id": None,
                }),
                "finish_reason": "stop",
                "request_id": "req_res_1",
            }
        if "research verification engine" in sys_txt:
            return {
                "content": json.dumps({
                    "research_verified": True,
                    "claim_bindings": [{
                        "claim": "checkpoint_timeout caps time between automatic WAL checkpoints.",
                        "source": "https://postgresql.org/docs/16/wal",
                        "msg_id": "msg_1",
                        "part_id": "part_1",
                        "supported": True,
                        "evidence_excerpt": "Maximum time between automatic WAL checkpoints.",
                    }],
                    "contradictions": [],
                    "uncertainty": [],
                }),
                "finish_reason": "stop",
                "request_id": "req_res_v2",
            }
        return {
            "content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "checkpoint_timeout caps time between automatic WAL checkpoints.", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Maximum time between automatic WAL checkpoints."}]}], "unsupported_claims": []}),
            "finish_reason": "stop",
            "request_id": "req_res_v1",
        }

    msgs = [
        {
            "info": {"id": "msg_1", "role": "assistant"},
            "parts": [{"id": "part_1", "type": "tool", "tool": "webfetch", "state": {"status": "completed", "input": {"url": "https://postgresql.org/docs/16/wal"}, "output": "Maximum time between automatic WAL checkpoints."}}],
        },
        {"info": {"id": "msg_2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "part_2", "type": "text", "text": "Done."}]},
    ]
    store = AutoLearningStore(tmp_path, model_caller=res_caller, auto_admit=True)
    rec = store.record_from_session("ses_res_e2e", msgs, session_title="PG16 checkpoint_timeout docs", provenance_scope="operational")
    assert rec["ok"] is True
    assert rec["outcome"] == "admitted"
    notes = discover_research_notes(tmp_path)
    assert len(notes) == 1
    assert notes[0]["effective_status"] == "FRESH"
    assert notes[0]["verification_status"] == "VERIFIED"


def test_watcher_mixed_recovery_required_and_backoff_never_reports_100_or_idle(tmp_path: Path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from runtime import web_server

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")
    msgs_a = _make_msgs(4)
    msgs_a[1]["parts"].append({
        "id": "part_read_exp",
        "type": "tool",
        "tool": "read",
        "state": {
            "status": "completed",
            "callID": "call_read_exp",
            "input": {"filePath": str(tmp_path / "harness_library" / "aiops" / "harnesses" / "demo" / "EXPERIENCE.md")},
            "output": "# Demo Experience\n",
        },
    })

    class MockOC(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/session/status"):
                self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
            elif self.path.startswith("/session/ses_fail/message") or self.path.startswith("/session/ses_back/message"):
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(msgs_a).encode("utf-8"))
            elif self.path.startswith("/session?"):
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps([{"id": "ses_fail", "title": "Fail", "time": {"updated": 200}}, {"id": "ses_back", "title": "Backoff", "time": {"updated": 100}}]).encode("utf-8"))
            else:
                self.send_error(404)
        def log_message(self, *args): pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockOC)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        store = AutoLearningStore(tmp_path, auto_admit=True)
        store.recovery_required = True
        store.recovery_error = "Corrupt tx journal"
        monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
        monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", store)
        web_server.LEARNING_PER_SESSION_ERRORS.clear()
        web_server.LEARNING_FAILED_SESSION_REVS.clear()
        trace_sha = hashlib.sha256(json.dumps(msgs_a, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
        durable = {"sessions": {"ses_back": {"trace_sha": trace_sha, "status": "transient_backoff", "retry_count": 1, "next_retry_at": 9999999999.0}}}
        web_server._save_durable_watcher_state(durable)
        st = web_server._run_watcher_cycle(f"http://127.0.0.1:{port}", "portal_live", durable, [], slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0})
        prog = web_server.get_watcher_progress()
        assert st == "partial_pending"
        assert prog["percent"] < 100.0
        assert prog["eta_status"] == "UNKNOWN"
        assert prog["failed_count"] >= 1
        assert prog["retry_count"] >= 1
        assert durable["sessions"]["ses_fail"]["status"] != "completed"
    finally:
        srv.shutdown()


def test_durable_admission_and_registry_sync_stage_recovery(tmp_path: Path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    from runtime import web_server

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")
    msgs = [
        {"info": {"id": "msg_1", "role": "assistant"}, "parts": [{"id": "part_1", "type": "tool", "tool": "webfetch", "state": {"status": "completed", "input": {"url": "https://postgresql.org/docs/16/wal"}, "output": "Maximum time between automatic WAL checkpoints."}}]},
        {"info": {"id": "msg_2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "part_2", "type": "text", "text": "Done."}]},
    ]
    flags = {"fail_admit": True, "fail_reg": True, "reflect_calls": 0}

    class MockOC(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/session/status"):
                self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
            elif "/message" in self.path:
                self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(msgs).encode("utf-8"))
            elif self.path.startswith("/session?"):
                self.send_response(200); self.end_headers()
                self.wfile.write(json.dumps([{"id": "ses_adm", "title": "AdmitFail", "time": {"updated": 200}}, {"id": "ses_reg", "title": "RegFail", "time": {"updated": 100}}]).encode("utf-8"))
            else:
                self.send_error(404)
        def log_message(self, *args): pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockOC)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        def caller(messages):
            sys_txt = messages[0]["content"]
            if "should_learn" in sys_txt:
                flags["reflect_calls"] += 1
                return {"content": json.dumps({"should_learn": True, "title": "PG16", "category": "verified_research", "cue": "pg16 wal", "applicability_conditions": ["PG16"], "generalized_lesson": "WAL caps checkpoints.", "sources": ["https://postgresql.org/docs/16/wal"], "verified_claims": ["WAL caps checkpoints."], "claims": [{"claim_id": "C1", "statement": "WAL caps checkpoints.", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Maximum time between automatic WAL checkpoints."}]}], "evidence_citations": [{"msg_id": "msg_1", "part_id": "part_1", "claim": "Observed", "verified_by_output": True}], "semantic_relation": "unique", "target_id": None}), "finish_reason": "stop", "request_id": f"r_{flags['reflect_calls']}"}
            if "Deduplication Auditor" in sys_txt:
                return {"content": json.dumps({"semantic_relation": "unique", "target_id": None, "relation_reason": "independent"}), "finish_reason": "stop", "request_id": "r_dedup"}
            if "research verification engine" in sys_txt:
                if flags["fail_reg"]:
                    raise TimeoutError("timed out")
                return {"content": json.dumps({"research_verified": True, "claim_bindings": [{"claim": "WAL caps checkpoints.", "source": "https://postgresql.org/docs/16/wal", "msg_id": "msg_1", "part_id": "part_1", "supported": True, "evidence_excerpt": "Maximum time between automatic WAL checkpoints."}], "contradictions": [], "uncertainty": []}), "finish_reason": "stop", "request_id": "r_res"}
            return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "WAL caps checkpoints.", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_1", "part_id": "part_1", "quote": "Maximum time between automatic WAL checkpoints."}]}], "unsupported_claims": []}), "finish_reason": "stop", "request_id": "r_ver"}

        store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=True)
        orig_review = store.review_candidate

        def flaky_review(cid, **kw):
            if flags["fail_admit"] and "ses_adm" in str(store.get_candidate(cid).get("session_id")):
                return {"ok": False, "error_code": "TIMEOUT", "error": "timed out"}
            return orig_review(cid, **kw)

        store.review_candidate = flaky_review
        monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
        monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", store)
        web_server.LEARNING_PER_SESSION_ERRORS.clear()
        web_server.LEARNING_FAILED_SESSION_REVS.clear()
        durable = web_server._load_durable_watcher_state()
        web_server._persist_session_scope("ses_adm", "operational", None)
        web_server._persist_session_scope("ses_reg", "operational", None)

        # Cycle 1: ses_adm fails admission, ses_reg fails registry_sync -> neither marked completed, not idle/100%
        st1 = web_server._run_watcher_cycle(f"http://127.0.0.1:{port}", "portal_live", durable, [], max_transient_retries=2, slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0})
        assert st1 in ("all_backoff", "partial_pending")
        assert durable["sessions"]["ses_adm"]["status"] == "transient_backoff"
        assert durable["sessions"]["ses_adm"]["last_stage"] == "admission"
        assert durable["sessions"]["ses_reg"]["status"] == "transient_backoff"
        assert durable["sessions"]["ses_reg"]["last_stage"] == "registry_sync"
        reflect_after_c1 = flags["reflect_calls"]

        # Cycle 2: fix failures & expire backoff -> resumes admission & registry_sync WITHOUT re-running reflection!
        flags["fail_admit"] = False
        flags["fail_reg"] = False
        durable["sessions"]["ses_adm"]["next_retry_at"] = 0.0
        durable["sessions"]["ses_reg"]["next_retry_at"] = 0.0
        st2 = web_server._run_watcher_cycle(f"http://127.0.0.1:{port}", "portal_live", durable, [], max_transient_retries=2, slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0})
        assert st2 == "idle"
        assert flags["reflect_calls"] == reflect_after_c1
        assert durable["sessions"]["ses_adm"]["status"] == "completed"
        assert durable["sessions"]["ses_reg"]["status"] == "completed"
        assert len(store.list_candidates()) == 2
    finally:
        srv.shutdown()


def test_research_claims_separated_from_generalized_lesson_verifies_research_note(tmp_path: Path):
    from runtime.knowledge_sync import discover_research_notes

    ws = tmp_path / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")
    (tmp_path / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (tmp_path / "harness_library" / "aiops" / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    msgs = [
        {"info": {"id": "msg_1", "role": "user"}, "parts": [{"id": "p0", "type": "text", "text": "Audit opencode.json"}]},
        {
            "info": {"id": "msg_2", "role": "assistant", "finish": "stop"},
            "parts": [
                {
                    "id": "part_r1",
                    "type": "tool",
                    "tool": "read",
                    "state": {
                        "status": "completed",
                        "input": {"filePath": "/etc/opencode/opencode.json"},
                        "output": '{"limit": {"context": 262144, "output": 16384}}',
                    },
                },
                {"id": "part_t1", "type": "text", "text": "Context limit is 262144."},
            ],
        },
    ]

    def caller(messages):
        sys_txt = messages[0]["content"]
        if "reading a multi-chunk lossless session trace" in sys_txt:
            return {"content": json.dumps({"chunk_findings": ["Diagnostic step 1"], "cited_msg_ids": ["msg_1"]}), "finish_reason": "stop", "request_id": "req_conc_c"}
        if "inspecting a chunk" in sys_txt:
            return {"content": json.dumps({"chunk_observations": ["Diagnostic step 1"]}), "finish_reason": "stop", "request_id": "req_conc_vc"}
        if "should_learn" in sys_txt:
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": "OpenCode limit audit",
                        "category": "verified_research",
                        "cue": "opencode config limit audit",
                        "applicability_conditions": ["opencode.json present"],
                        "generalized_lesson": "Meta-lesson mentioning token count 29820 and final phrasing.",
                        "research_claims": ["limit.context is 262144 and limit.output is 16384"],
                        "sources": ["/etc/opencode/opencode.json"],
                        "claims": [{"claim_id": "C1", "statement": "limit.context is 262144", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": "msg_2", "part_id": "part_r1", "quote": "262144"}]}],
                        "evidence_citations": [{"msg_id": "msg_2", "part_id": "part_r1", "claim": "limit.context is 262144", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": "r1",
            }
        if "research verification engine" in sys_txt:
            user_obj = json.loads(messages[1]["content"])
            assert user_obj["claims"] == ["limit.context is 262144 and limit.output is 16384"]
            return {
                "content": json.dumps(
                    {
                        "research_verified": True,
                        "claim_bindings": [
                            {
                                "claim": "limit.context is 262144 and limit.output is 16384",
                                "source": "/etc/opencode/opencode.json",
                                "msg_id": "msg_2",
                                "part_id": "part_r1",
                                "supported": True,
                                "evidence_excerpt": '{"limit": {"context": 262144, "output": 16384}}',
                            }
                        ],
                        "contradictions": [],
                        "uncertainty": [],
                    }
                ),
                "finish_reason": "stop",
                "request_id": "r2",
            }
        return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "limit.context is 262144", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": "msg_2", "part_id": "part_r1", "quote": "262144"}]}], "unsupported_claims": []}), "finish_reason": "stop", "request_id": "r3"}

    store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=True)
    rec = store.record_from_session("ses_rc_1", msgs, session_title="OpenCode limit audit", provenance_scope="operational")
    assert rec["ok"] and rec["candidate"]["admission_status"] == "ADMITTED"
    notes = discover_research_notes(tmp_path)
    assert len(notes) == 1
    assert notes[0]["verification_status"] == "VERIFIED"
    assert notes[0]["freshness_status"] == "FRESH"
    assert len(notes[0]["claim_bindings"]) == 1


def test_provenance_boundary_isolates_eval_and_unknown_without_deleting_data(tmp_path):
    """Randomized-ID regression: operational, evaluation_scope, and unknown provenance boundaries."""
    import uuid
    from runtime.knowledge_sync import (
        _collect_verified_experience_catalog,
        discover_research_notes,
        discover_validated_scripts,
        materialize_knowledge,
        merge_managed_agents_md,
        register_research_note,
        register_validated_script,
    )

    rnd = uuid.uuid4().hex[:8]
    op_ses = f"ses_op_{rnd}"
    eval_ses_a = f"ses_eval_a_{rnd}"
    eval_ses_b = f"ses_eval_b_{rnd}"
    unk_ses = f"ses_unk_{rnd}"
    eval_scope = f"qa_eval_{rnd}"
    op_title = f"Prod incident {rnd}"
    eval_title = f"Eval scenario {rnd}"
    unk_title = f"Unverified probe {rnd}"

    op_evidence = f"pg_stat_activity_check_{rnd}_pid_4412_idle_in_tx"
    eval_evidence = f"synthetic_eval_probe_{rnd}_port_9911_timeout"
    unk_evidence = f"ambiguous_probe_{rnd}_no_provenance"

    def make_msgs(ev_text: str):
        return [
            {
                "info": {"id": f"m1_{rnd}", "role": "user"},
                "parts": [{"id": f"p1_{rnd}", "type": "text", "text": f"Investigate {ev_text}"}],
            },
            {
                "info": {"id": f"m2_{rnd}", "role": "assistant", "finish": "stop"},
                "parts": [
                    {
                        "id": f"p2_{rnd}",
                        "type": "tool",
                        "tool": "ssh_read",
                        "callID": f"c1_{rnd}",
                        "state": {"status": "completed", "input": {"command": "ss -tulpn"}, "output": ev_text},
                    },
                    {"id": f"p3_{rnd}", "type": "text", "text": f"Observed {ev_text}."},
                ],
            },
        ]

    seen_catalog_prompts: list[str] = []

    def caller(messages):
        sys_txt = messages[0]["content"]
        user_txt = messages[1]["content"] if len(messages) > 1 else ""
        seen_catalog_prompts.append(user_txt)
        if "should_learn" in sys_txt:
            ev = op_evidence if op_evidence in user_txt else (eval_evidence if eval_evidence in user_txt else unk_evidence)
            scope_tag = "operational" if op_evidence in user_txt else ("eval" if eval_evidence in user_txt else "unknown")
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": f"Lesson_{scope_tag}_{rnd}",
                        "category": "first_try_success",
                        "cue": f"When seeing {ev}",
                        "applicability_conditions": [f"Observed {ev}"],
                        "generalized_lesson": f"Verify {ev} before acting",
                        "claims": [
                            {
                                "claim_id": "C1",
                                "statement": "Observed trace evidence",
                                "claim_type": "observed_fact",
                                "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": f"p3_{rnd}", "quote": "Observed"}],
                            }
                        ],
                        "evidence_citations": [
                            {
                                "msg_id": f"m2_{rnd}",
                                "part_id": f"p2_{rnd}",
                                "claim": f"Observed {ev}",
                                "verified_by_output": True,
                            }
                        ],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }
        return {
            "content": json.dumps({"knowledge_verified": True, "verification_reason": "Matched tool output", "claim_verdicts": [{"claim_id": "C1", "statement": "Observed trace evidence", "status": "supported", "reason": "Matched", "evidence_refs": [{"msg_id": f"m2_{rnd}", "part_id": f"p3_{rnd}", "quote": "Observed"}]}], "unsupported_claims": []}),
            "finish_reason": "stop",
            "request_id": f"v_{rnd}",
        }

    store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=True)

    # 1. Operational session -> admitted into operational INDEX.md & AGENTS.md
    op_rec = store.record_from_session(op_ses, make_msgs(op_evidence), session_title=op_title, provenance_scope="operational")
    assert op_rec["ok"], op_rec
    op_cid = op_rec["candidate"]["candidate_id"]
    assert op_rec["candidate"]["admission_status"] == "ADMITTED", op_rec
    assert op_rec["candidate"]["provenance_scope"] == "operational"

    # 2. Evaluation session A -> admitted into isolated eval_harnesses/<eval_scope>/, NOT operational INDEX.md
    ev_rec = store.record_from_session(
        eval_ses_a,
        make_msgs(eval_evidence),
        session_title=eval_title,
        provenance_scope="evaluation",
        evaluation_scope=eval_scope,
    )
    assert ev_rec["ok"], ev_rec
    ev_cid = ev_rec["candidate"]["candidate_id"]
    assert ev_rec["candidate"]["admission_status"] == "ADMITTED", ev_rec
    assert ev_rec["candidate"]["provenance_scope"] == "evaluation"
    assert ev_rec["candidate"]["evaluation_scope"] == eval_scope

    # 3. Unknown provenance session -> blocked from operational admission (remains pending, never admitted)
    unk_rec = store.record_from_session(unk_ses, make_msgs(unk_evidence), session_title=unk_title, provenance_scope="unknown")
    assert unk_rec["candidate"]["admission_status"] != "ADMITTED", unk_rec
    unk_cid = unk_rec["candidate"]["candidate_id"]
    assert unk_rec["candidate"]["admission_status"] != "ADMITTED"
    unk_sha = unk_rec["candidate"].get("content_sha256") or unk_rec["candidate"].get("sha256") or ""
    unk_rev = store.review_candidate(unk_cid, action="admit", expected_sha256=unk_sha)
    assert not unk_rev["ok"] and unk_rev.get("error_code") == "UNKNOWN_PROVENANCE_SCOPE", unk_rev

    # Operational INDEX.md, catalog, and AGENTS.md must contain op_cid and MUST NOT contain ev_cid or unk_cid
    op_index = (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")
    assert op_cid in op_index
    assert ev_cid not in op_index
    assert unk_cid not in op_index

    op_catalog, _ = _collect_verified_experience_catalog(tmp_path, auto_learning_store=store, scope="operational")
    op_cids = {row.get("candidate_id") or row.get("id") for row in op_catalog}
    assert op_cid in op_cids
    assert ev_cid not in op_cids
    assert unk_cid not in op_cids

    agents_text = merge_managed_agents_md("# Header\n", tmp_path, auto_learning_store=store)
    assert "INDEX.md" in agents_text
    assert f"Lesson_eval_{rnd}" not in agents_text
    assert ev_cid not in agents_text

    # Session B in the same evaluation_scope CAN retrieve Session A's evaluation experience,
    # while a different evaluation_scope CANNOT retrieve Session A's evaluation experience
    eval_catalog, _ = _collect_verified_experience_catalog(
        tmp_path, auto_learning_store=store, scope="evaluation", evaluation_scope=eval_scope
    )
    eval_cids = {row.get("candidate_id") or row.get("id") for row in eval_catalog}
    assert ev_cid in eval_cids
    assert unk_cid not in eval_cids
    other_eval_catalog, _ = _collect_verified_experience_catalog(
        tmp_path, auto_learning_store=store, scope="evaluation", evaluation_scope=f"other_{rnd}"
    )
    other_eval_cids = {row.get("candidate_id") or row.get("id") for row in other_eval_catalog}
    assert ev_cid not in other_eval_cids
    eval_exp_file = tmp_path / "harness_library" / "aiops" / "eval_harnesses" / eval_scope / ev_cid / "EXPERIENCE.md"
    assert eval_exp_file.is_file()

    # Consolidation on a second operational session must not receive evaluation experience in existing_catalog
    seen_catalog_prompts.clear()
    op_ses_2 = f"ses_op2_{rnd}"
    store.record_from_session(op_ses_2, make_msgs(op_evidence + "_2"), session_title=op_title + " 2", provenance_scope="operational")
    assert any(op_cid in p for p in seen_catalog_prompts)
    assert not any(ev_cid in p for p in seen_catalog_prompts)

    # Script & Research Registry scope isolation
    import hashlib
    op_scr_path = tmp_path / f"op_scr_{rnd}.py"
    ev_scr_path = tmp_path / f"ev_scr_{rnd}.py"
    op_scr_path.write_text(f"print('op_{rnd}')\n", encoding="utf-8")
    ev_scr_path.write_text(f"print('ev_{rnd}')\n", encoding="utf-8")
    op_scr_sha = hashlib.sha256(op_scr_path.read_bytes()).hexdigest()
    ev_scr_sha = hashlib.sha256(ev_scr_path.read_bytes()).hexdigest()

    op_scr = register_validated_script(
        tmp_path,
        op_scr_path,
        cue=f"Operational script {rnd}",
        source_session_id=op_ses,
        test_command=f"python {op_scr_path.name}",
        test_passed=True,
        exit_code=0,
        executed_artifact_sha256=op_scr_sha,
        raw_stdout=f"op_{rnd}\n",
        provenance_scope="operational",
    )
    ev_scr = register_validated_script(
        tmp_path,
        ev_scr_path,
        cue=f"Eval script {rnd}",
        source_session_id=eval_ses_a,
        test_command=f"python {ev_scr_path.name}",
        test_passed=True,
        exit_code=0,
        executed_artifact_sha256=ev_scr_sha,
        raw_stdout=f"ev_{rnd}\n",
        provenance_scope="evaluation",
        evaluation_scope=eval_scope,
    )
    assert op_scr["ok"] and ev_scr["ok"], (op_scr, ev_scr)
    op_scr_id = op_scr.get("script_id") or (op_scr.get("script") or {}).get("script_id") or (op_scr.get("entry") or {}).get("script_id")
    ev_scr_id = ev_scr.get("script_id") or (ev_scr.get("script") or {}).get("script_id") or (ev_scr.get("entry") or {}).get("script_id")
    assert {s["script_id"] for s in discover_validated_scripts(tmp_path, scope="operational")} == {op_scr_id}
    ev_disc_scripts = {s["script_id"] for s in discover_validated_scripts(tmp_path, scope="evaluation", evaluation_scope=eval_scope)}
    assert ev_scr_id in ev_disc_scripts
    assert op_scr_id in ev_disc_scripts
    assert ev_scr_id not in {s["script_id"] for s in discover_validated_scripts(tmp_path, scope="evaluation", evaluation_scope=f"other_{rnd}")}

    op_res = register_research_note(
        tmp_path,
        topic=f"Op topic {rnd}",
        cue=f"Op cue {rnd}",
        sources=["https://example.org/op"],
        verified_claims=[f"Op claim {rnd}"],
        applicability_conditions=["Linux prod"],
        claim_bindings=[{"claim": f"Op claim {rnd}", "source": "https://example.org/op", "supported": True, "evidence_excerpt": f"Op claim {rnd}"}],
        verified_by_model=True,
        provenance_scope="operational",
    )
    ev_res = register_research_note(
        tmp_path,
        topic=f"Eval topic {rnd}",
        cue=f"Eval cue {rnd}",
        sources=["https://example.org/ev"],
        verified_claims=[f"Eval claim {rnd}"],
        applicability_conditions=["Eval sandbox"],
        claim_bindings=[{"claim": f"Eval claim {rnd}", "source": "https://example.org/ev", "supported": True, "evidence_excerpt": f"Eval claim {rnd}"}],
        verified_by_model=True,
        provenance_scope="evaluation",
        evaluation_scope=eval_scope,
    )
    assert op_res["ok"] and ev_res["ok"], (op_res, ev_res)
    op_res_id = op_res.get("research_id") or (op_res.get("research") or {}).get("research_id") or (op_res.get("note") or {}).get("research_id") or (op_res.get("entry") or {}).get("research_id")
    ev_res_id = ev_res.get("research_id") or (ev_res.get("research") or {}).get("research_id") or (ev_res.get("note") or {}).get("research_id") or (ev_res.get("entry") or {}).get("research_id")
    assert {n["research_id"] for n in discover_research_notes(tmp_path, scope="operational")} == {op_res_id}
    ev_disc_notes = {n["research_id"] for n in discover_research_notes(tmp_path, scope="evaluation", evaluation_scope=eval_scope)}
    assert ev_res_id in ev_disc_notes
    assert ev_res_id not in {n["research_id"] for n in discover_research_notes(tmp_path, scope="evaluation", evaluation_scope=f"other_{rnd}")}

    # Reclassification dry-run, stale-hash abort, and transactional apply
    dry = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": eval_scope}},
        dry_run=True,
    )
    assert dry["ok"] and dry["dry_run"] and dry["applied"] is False and dry["changes_count"] == 1
    assert op_cid in (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")

    stale = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": eval_scope}},
        dry_run=False,
        expected_db_sha256="0" * 64,
    )
    assert not stale["ok"] and stale["error_code"] == "STALE_DB_HASH"

    applied = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": eval_scope}},
        dry_run=False,
        expected_db_sha256=dry["db_sha256_before"],
    )
    assert applied["ok"] and applied["applied"] is True
    assert op_cid not in (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")
    # Candidate and raw trace are preserved (no data deletion)
    cand_after = store.get_candidate(op_cid)
    assert cand_after is not None
    assert cand_after["provenance_scope"] == "evaluation"
    assert cand_after["evaluation_scope"] == eval_scope
    if cand_after.get("raw_trace_path"):
        assert Path(cand_after["raw_trace_path"]).is_file()

    # Materialize knowledge preserves provenance boundaries on live workspace
    repo_root = Path(__file__).resolve().parents[1]
    live_ws = tmp_path / "portal_live"
    live_ws.mkdir(parents=True, exist_ok=True)
    mat = materialize_knowledge(repo_root=repo_root, target_data_dir=tmp_path, target_workspace=live_ws, dry_run=False)
    assert mat["ok"] and mat["applied"]
    live_agents = (live_ws / "AGENTS.md").read_text(encoding="utf-8")
    assert f"Lesson_eval_{rnd}" not in live_agents
    assert op_cid not in live_agents


def test_p01_p03_end_to_end_session_scope_and_lossless_migration(tmp_path):
    """P01-P03 regression: fail-closed missing/invalid scope, no scratch leakage, full registry+AGENTS migration & rollback."""
    import hashlib
    import uuid
    from runtime import web_server
    from runtime.knowledge_sync import (
        _collect_verified_experience_catalog,
        discover_research_notes,
        discover_validated_scripts,
        merge_managed_agents_md,
        register_research_note,
        register_validated_script,
    )

    rnd = uuid.uuid4().hex[:8]
    ev_scope = f"eval_p03_{rnd}"
    miss_ses = f"ses_missing_{rnd}"
    ev_ses = f"ses_ev_{rnd}"
    bad_ev_ses = f"ses_badev_{rnd}"

    op_ses = f"ses_op_mig_{rnd}"

    def make_msgs(tag: str):
        return [
            {"info": {"id": f"m1_{tag}", "role": "user"}, "parts": [{"id": f"p1_{tag}", "type": "text", "text": f"Check {tag}"}]},
            {
                "info": {"id": f"m2_{tag}", "role": "assistant", "finish": "stop"},
                "parts": [
                    {
                        "id": f"p2_{tag}",
                        "type": "tool",
                        "tool": "ssh_read",
                        "callID": f"c1_{tag}",
                        "state": {"status": "completed", "input": {"command": "uptime"}, "output": f"out_{tag}"},
                    },
                    {"id": f"p3_{tag}", "type": "text", "text": f"Done {tag}"},
                ],
            },
        ]

    def caller(messages):
        sys_txt = messages[0]["content"]
        user_txt = messages[1]["content"] if len(messages) > 1 else ""
        if "should_learn" in sys_txt:
            tag = ev_ses if ev_ses in user_txt else (bad_ev_ses if bad_ev_ses in user_txt else (op_ses if op_ses in user_txt else miss_ses))
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": f"Title_{tag}",
                        "category": "first_try_success",
                        "cue": f"Cue_{tag}",
                        "applicability_conditions": [f"Cond_{tag}"],
                        "generalized_lesson": f"Lesson_{tag}",
                        "claims": [{"claim_id": "C1", "statement": "Observed trace evidence", "claim_type": "observed_fact", "evidence_refs": [{"msg_id": f"m2_{tag}", "part_id": f"p2_{tag}", "quote": f"out_{tag}"}]}],
                        "evidence_citations": [{"msg_id": f"m2_{tag}", "part_id": f"p2_{tag}", "claim": f"out_{tag}", "verified_by_output": True}],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": f"r_{rnd}",
            }
        tag_v = ev_ses if ev_ses in str(messages) else (bad_ev_ses if bad_ev_ses in str(messages) else (op_ses if op_ses in str(messages) else miss_ses))
        return {"content": json.dumps({"knowledge_verified": True, "verification_reason": "OK", "claim_verdicts": [{"claim_id": "C1", "statement": "Observed trace evidence", "status": "supported", "reason": "OK", "evidence_refs": [{"msg_id": f"m2_{tag_v}", "part_id": f"p2_{tag_v}", "quote": f"out_{tag_v}"}]}], "unsupported_claims": []}), "finish_reason": "stop", "request_id": f"v_{rnd}"}

    store = AutoLearningStore(tmp_path, model_caller=caller, auto_admit=True)

    # 1. Missing provenance_scope MUST fail-closed as 'unknown' (NOT default to 'operational')
    rec_missing = store.record_from_session(miss_ses, make_msgs(miss_ses), session_title=f"Missing {rnd}")
    assert rec_missing["candidate"]["provenance_scope"] == "unknown", rec_missing
    assert rec_missing["candidate"]["admission_status"] != "ADMITTED", rec_missing

    # 2. Invalid evaluation_scope (path traversal / empty) MUST fail-closed
    rec_bad = store.record_from_session(
        bad_ev_ses, make_msgs(bad_ev_ses), session_title=f"BadEval {rnd}", provenance_scope="evaluation", evaluation_scope="../escape"
    )
    assert rec_bad["candidate"]["provenance_scope"] == "unknown", rec_bad
    assert rec_bad["candidate"]["admission_status"] != "ADMITTED", rec_bad

    # 3. Valid evaluation_scope works and evaluation_scope=None MUST NOT wildcard-match it
    rec_ev = store.record_from_session(
        ev_ses, make_msgs(ev_ses), session_title=f"Eval {rnd}", provenance_scope="evaluation", evaluation_scope=ev_scope
    )
    assert rec_ev["ok"] and rec_ev["candidate"]["admission_status"] == "ADMITTED"
    ev_cid = rec_ev["candidate"]["candidate_id"]
    wildcard_cat, _ = _collect_verified_experience_catalog(tmp_path, auto_learning_store=store, scope="evaluation", evaluation_scope=None)
    assert ev_cid not in {r["id"] for r in wildcard_cat}

    # 4. Non-operational script in portal_live/scratch/ MUST NOT leak into operational AGENTS.md scratch_lines
    scratch_dir = tmp_path / "workspace" / "portal_live" / "scratch"
    scratch_dir.mkdir(parents=True, exist_ok=True)
    eval_script = scratch_dir / f"eval_only_{rnd}.py"
    eval_script.write_text(f"# Eval helper {rnd}\nprint('{rnd}')\n", encoding="utf-8")
    eval_sha = hashlib.sha256(eval_script.read_bytes()).hexdigest()
    reg_s = register_validated_script(
        tmp_path,
        eval_script,
        cue=f"Eval script {rnd}",
        source_session_id=ev_ses,
        test_command=f"python {eval_script.name}",
        test_passed=True,
        exit_code=0,
        executed_artifact_sha256=eval_sha,
        raw_stdout=f"{rnd}\n",
        provenance_scope="evaluation",
        evaluation_scope=ev_scope,
    )
    assert reg_s["ok"]
    eval_sid = reg_s["script"]["script_id"]
    op_agents = merge_managed_agents_md("# Op\n", tmp_path, auto_learning_store=store)
    assert eval_script.name not in op_agents

    # 5. Full lossless migration (candidate + script + research + AGENTS.md) + missing-ID abort + rollback
    rec_op = store.record_from_session(
        op_ses, make_msgs(op_ses), session_title=f"Op {rnd}", provenance_scope="operational"
    )
    assert rec_op["ok"] and rec_op["candidate"]["admission_status"] == "ADMITTED"
    op_cid = rec_op["candidate"]["candidate_id"]
    op_res = register_research_note(
        tmp_path,
        topic=f"OpRes {rnd}",
        cue=f"OpResCue {rnd}",
        sources=["https://example.org/r"],
        verified_claims=[f"Claim {rnd}"],
        applicability_conditions=["Linux"],
        claim_bindings=[{"claim": f"Claim {rnd}", "source": "https://example.org/r", "supported": True, "evidence_excerpt": f"Claim {rnd}"}],
        verified_by_model=True,
        provenance_scope="operational",
    )
    assert op_res["ok"]
    op_rid = op_res["research"]["research_id"]

    live_agents_path = tmp_path / "workspace" / "portal_live" / "AGENTS.md"
    live_agents_path.write_text(merge_managed_agents_md("# Op\n", tmp_path, auto_learning_store=store), encoding="utf-8")
    assert op_cid in live_agents_path.read_text(encoding="utf-8")

    # Missing ID must fail without mutating anything
    bad_mig = store.reclassify_candidate_provenance(
        {"auto_nonexistent_000": {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        dry_run=True,
    )
    assert not bad_mig["ok"] and bad_mig.get("error_code") == "INVALID_MIGRATION_INPUT"

    # Full migration dry-run & apply across candidate + research + AGENTS.md
    mig_dry = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        research_updates={op_rid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        target_workspace=tmp_path / "workspace" / "portal_live",
        dry_run=True,
    )
    assert mig_dry["ok"] and mig_dry["dry_run"] and mig_dry["changes_count"] == 1, mig_dry

    # Rollback test on injected failure
    rb_res = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        research_updates={op_rid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        target_workspace=tmp_path / "workspace" / "portal_live",
        dry_run=False,
        expected_db_sha256=mig_dry["db_sha256_before"],
        _inject_failure=True,
    )
    assert not rb_res["ok"] and rb_res.get("rolled_back") is True
    assert op_cid in (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")
    assert op_cid in live_agents_path.read_text(encoding="utf-8")

    # Successful apply updates candidate, research, INDEX.md, and AGENTS.md
    mig_ok = store.reclassify_candidate_provenance(
        {op_cid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        research_updates={op_rid: {"provenance_scope": "evaluation", "evaluation_scope": ev_scope}},
        target_workspace=tmp_path / "workspace" / "portal_live",
        dry_run=False,
        expected_db_sha256=mig_dry["db_sha256_before"],
    )
    assert mig_ok["ok"] and mig_ok["applied"] is True
    assert op_cid not in (tmp_path / "harness_library" / "aiops" / "INDEX.md").read_text(encoding="utf-8")
    assert op_cid not in live_agents_path.read_text(encoding="utf-8")
    assert {n["research_id"] for n in discover_research_notes(tmp_path, scope="operational")} == set()
    assert op_rid in {n["research_id"] for n in discover_research_notes(tmp_path, scope="evaluation", evaluation_scope=ev_scope)}
    assert eval_sid not in {s["script_id"] for s in discover_validated_scripts(tmp_path, scope="operational")}

    # 6. Watcher cycle must pass provenance_scope='unknown' when session_scopes has no entry for sid
    seen_scopes: list[tuple[str, str | None]] = []
    orig_rec = web_server.AUTO_LEARNING_STORE.record_from_session if web_server.AUTO_LEARNING_STORE else None
    assert callable(web_server._resolve_session_scope)
    assert web_server._resolve_session_scope({}, f"unregistered_{rnd}") == ("unknown", None)
    assert web_server._resolve_session_scope({f"reg_{rnd}": {"provenance_scope": "operational"}}, f"reg_{rnd}") == ("operational", None)


def test_qa_reproduced_runtime_bugs_and_ui_contract(tmp_path, monkeypatch):
    """Reproduce QA-identified bugs at 4f27de9: _WATCHER_STATE_LOCK, catalog leaks, review_candidate defaults, eval tx rollback, and UI API contract."""
    import uuid
    from runtime import web_server
    from runtime.knowledge_sync import _collect_verified_experience_catalog

    rnd = uuid.uuid4().hex[:8]
    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)

    # 1. _persist_session_scope MUST work without NameError and survive concurrent watcher save
    ses_ui = f"ses_ui_{rnd}"
    web_server._persist_session_scope(ses_ui, "operational", None)
    st_before = web_server._load_durable_watcher_state()
    assert st_before["session_scopes"][ses_ui]["provenance_scope"] == "operational"

    # Simulate stale watcher snapshot saved concurrently after a second session scope is persisted
    ses_ev = f"ses_ev_conc_{rnd}"
    web_server._persist_session_scope(ses_ev, "evaluation", f"eval_{rnd}")
    web_server._save_durable_watcher_state(st_before)  # stale snapshot without ses_ev
    st_after = web_server._load_durable_watcher_state()
    assert ses_ev in (st_after.get("session_scopes") or {}), "Stale watcher save clobbered concurrent session_scopes!"

    # 2. _collect_verified_experience_catalog with existing operational INDEX.md:
    #    - unlinked INDEX.md entry (missing from candidates.json) MUST NOT appear as operational
    #    - evaluation_scope=None MUST NOT leak evaluation candidates when operational INDEX.md exists
    lib = tmp_path / "harness_library" / "aiops"
    (lib / "harnesses" / f"unlinked_{rnd}").mkdir(parents=True, exist_ok=True)
    (lib / "harnesses" / f"unlinked_{rnd}" / "EXPERIENCE.md").write_text("# Unlinked\n", encoding="utf-8")
    (lib / "INDEX.md").write_text(f"# Library\n\n## `harnesses/unlinked_{rnd}/`\n- harness: `harnesses/unlinked_{rnd}/EXPERIENCE.md`\n- cue: unlinked cue\n", encoding="utf-8")
    ev_dir = lib / "eval_harnesses" / f"scope_{rnd}" / f"ev_cand_{rnd}"
    ev_dir.mkdir(parents=True, exist_ok=True)
    ev_art = ev_dir / "EXPERIENCE.md"
    ev_art.write_text("# Eval\n", encoding="utf-8")
    store = AutoLearningStore(tmp_path, auto_admit=True)
    cand_state = store._load()
    cand_state["candidates"][f"ev_cand_{rnd}"] = {
        "candidate_id": f"ev_cand_{rnd}",
        "admission_status": "ADMITTED",
        "lifecycle_state": "ADMITTED",
        "stale_flag": False,
        "provenance_scope": "evaluation",
        "evaluation_scope": f"scope_{rnd}",
        "admitted_path": str(ev_art),
        "cue": "eval cue",
    }
    store._save(cand_state)

    op_cat, op_skip = _collect_verified_experience_catalog(tmp_path, auto_learning_store=store, scope="operational")
    assert f"unlinked_{rnd}" not in {r["id"] for r in op_cat}, f"Unlinked INDEX entry leaked into operational: {op_cat}"
    assert any("unlinked_index_entry" in s for s in op_skip)

    ev_none_cat, _ = _collect_verified_experience_catalog(tmp_path, auto_learning_store=store, scope="evaluation", evaluation_scope=None)
    assert f"ev_cand_{rnd}" not in {r["id"] for r in ev_none_cat}, "evaluation_scope=None leaked evaluation candidate!"

    # 3. review_candidate MUST fail-closed when provenance_scope is missing or evaluation_scope is empty
    st2 = store._load()
    tr_path = tmp_path / "auto_learning" / "raw_traces" / f"tr_{rnd}.json"
    tr_path.parent.mkdir(parents=True, exist_ok=True)
    tr_bytes = b"[]"
    tr_path.write_bytes(tr_bytes)
    import hashlib
    tr_sha = hashlib.sha256(tr_bytes).hexdigest()
    art_raw = b"# Missing scope\n"
    art_sha = hashlib.sha256(art_raw).hexdigest()
    art_file = tmp_path / "auto_learning" / "candidates" / f"miss_rev_{rnd}" / "EXPERIENCE.md"
    art_file.parent.mkdir(parents=True, exist_ok=True)
    art_file.write_bytes(art_raw)
    st2["candidates"][f"miss_rev_{rnd}"] = {
        "candidate_id": f"miss_rev_{rnd}",
        "session_id": f"s_miss_{rnd}",
        "schema_valid": True,
        "knowledge_verified": True,
        "verified_artifact_sha256": art_sha,
        "verified_source_revision": tr_sha,
        "artifact_path": str(art_file),
        "artifact_markdown": art_raw.decode(),
        "provenance": {"lossless_trace_path": str(tr_path), "raw_trace_sha256": tr_sha},
    }
    store._save(st2)
    rev_miss = store.review_candidate(f"miss_rev_{rnd}", action="admit", expected_sha256=art_sha)
    assert not rev_miss["ok"] and rev_miss.get("error_code") == "UNKNOWN_PROVENANCE_SCOPE", rev_miss

    # 4. reclassify_candidate_provenance rollback MUST remove newly created eval_harnesses/<scope>/ files on failure!
    op_art_dir = lib / "harnesses" / f"op_rb_{rnd}"
    op_art_dir.mkdir(parents=True, exist_ok=True)
    (op_art_dir / "EXPERIENCE.md").write_text("# Op RB\n", encoding="utf-8")
    st3 = store._load()
    st3["candidates"][f"op_rb_{rnd}"] = {
        "candidate_id": f"op_rb_{rnd}",
        "admission_status": "ADMITTED",
        "lifecycle_state": "ADMITTED",
        "provenance_scope": "operational",
        "category": "first_try_success",
    }
    store._save(st3)
    rb_scope = f"rb_eval_{rnd}"
    rb_res = store.reclassify_candidate_provenance(
        {f"op_rb_{rnd}": {"provenance_scope": "evaluation", "evaluation_scope": rb_scope}},
        dry_run=False,
        _inject_failure=True,
    )
    assert not rb_res["ok"] and rb_res.get("rolled_back") is True
    assert not (lib / "eval_harnesses" / rb_scope / f"op_rb_{rnd}" / "EXPERIENCE.md").exists(), "Eval artifact survived rollback!"
    assert not (lib / "eval_harnesses" / rb_scope / "INDEX.md").exists(), "Eval INDEX survived rollback!"

    # 5. UI API contract: summary includes provenance breakdown without erasing stored counts
    summary = store.status_summary()
    assert "provenance_counts" in summary, summary
    assert summary["provenance_counts"]["total_stored_candidates"] == len(store.list_candidates())

    # 6. Real HTTP /api/opencode/session, /api/learning/session-scopes (idempotent + immutable), and /api/learning/candidates
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    import urllib.error
    import urllib.request

    class _MockOC(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            ln = int(self.headers.get("Content-Length") or "0")
            _ = self.rfile.read(ln) if ln > 0 else b""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"id": f"ses_oc_native_{rnd}"}).encode("utf-8"))

    oc_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
    oc_port = oc_srv.server_address[1]
    threading.Thread(target=oc_srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENCODE_SERVE_URL", f"http://127.0.0.1:{oc_port}")
    monkeypatch.setenv("AIOPS_ADMIN_TOKEN", f"adm_{rnd}")
    monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", store)

    api_srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    api_port = api_srv.server_address[1]
    threading.Thread(target=api_srv.serve_forever, daemon=True).start()
    try:
        # Normal Web UI native session creation via /api/opencode/session -> operational without manual input
        req_oc = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/opencode/session",
            data=b'{"title":"Normal UI chat"}',
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_oc, timeout=5) as r:
            oc_res = json.loads(r.read().decode("utf-8"))
            assert oc_res["id"] == f"ses_oc_native_{rnd}"
        st_oc = web_server._load_durable_watcher_state()
        assert st_oc["session_scopes"][f"ses_oc_native_{rnd}"]["provenance_scope"] == "operational"

        # Idempotent scope binding succeeds (admin-authenticated)
        req_idem = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/learning/session-scopes",
            data=json.dumps({"session_id": f"ses_oc_native_{rnd}", "provenance_scope": "operational"}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "X-Admin-Token": f"adm_{rnd}"},
        )
        with urllib.request.urlopen(req_idem, timeout=5) as r:
            assert json.loads(r.read().decode("utf-8")).get("idempotent") is True

        # Once a trace exists for ses_oc_native_{rnd}, mutating its scope MUST fail with 409 SCOPE_IMMUTABLE_AFTER_TRACE
        (tmp_path / "auto_learning" / "raw_traces" / f"ses_oc_native_{rnd}_abc.json").write_text("[]", encoding="utf-8")
        req_mut = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/learning/session-scopes",
            data=json.dumps({"session_id": f"ses_oc_native_{rnd}", "provenance_scope": "evaluation", "evaluation_scope": f"ev_{rnd}"}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "X-Admin-Token": f"adm_{rnd}"},
        )
        try:
            urllib.request.urlopen(req_mut, timeout=5)
            raise AssertionError("Expected 409 SCOPE_IMMUTABLE_AFTER_TRACE")
        except urllib.error.HTTPError as he:
            assert he.code == 409
            assert json.loads(he.read().decode("utf-8")).get("error_code") == "SCOPE_IMMUTABLE_AFTER_TRACE"

        # /api/learning/candidates returns provenance_scope='unknown' for missing scope (never 'operational')
        with urllib.request.urlopen(f"http://127.0.0.1:{api_port}/api/learning/candidates", timeout=5) as r:
            cands_resp = json.loads(r.read().decode("utf-8"))
            by_id = {c["candidate_id"]: c for c in cands_resp["candidates"]}
            assert by_id[f"miss_rev_{rnd}"]["provenance_scope"] == "unknown"
            assert by_id[f"ev_cand_{rnd}"]["provenance_scope"] == "evaluation"
    finally:
        api_srv.shutdown()
        oc_srv.shutdown()


def test_a1_a5_authoritative_scope_security_and_native_eval_loop(tmp_path, monkeypatch):
    """Reproduce A1-A5 at e43407f: stale watcher overwrite, legacy SID late-binding, admin auth bypass, and native eval A->B loop."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    import urllib.error
    import urllib.request
    import uuid
    from runtime import web_server

    rnd = uuid.uuid4().hex[:8]
    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
    monkeypatch.setenv("AIOPS_ADMIN_TOKEN", f"tok_{rnd}")

    # A1: Stale Watcher snapshot MUST NEVER overwrite a newly persisted scope (even for the same SID or after reload)
    sid_a1 = f"ses_a1_{rnd}"
    res_1 = web_server._persist_session_scope(sid_a1, "unknown", None)
    assert res_1["ok"]
    watcher_snap = web_server._load_durable_watcher_state()
    sid_a1_b = f"ses_a1b_{rnd}"
    res_2 = web_server._persist_session_scope(sid_a1_b, "evaluation", f"ev_{rnd}")
    assert res_2["ok"]
    # Watcher saves its stale snapshot (which only had sid_a1, not sid_a1_b)
    watcher_snap.setdefault("sessions", {})[sid_a1] = {"status": "completed"}
    web_server._save_durable_watcher_state(watcher_snap)
    reloaded = web_server._load_durable_watcher_state()
    assert reloaded["session_scopes"][sid_a1_b]["provenance_scope"] == "evaluation"
    # Even if watcher_snap had an old copy of session_scopes, saving watcher_snap MUST NOT revert session_scopes.json!
    assert (tmp_path / "auto_learning" / "session_scopes.json").is_file()

    # A2: Legacy SID that already has Watcher entry (completed) or raw trace WITHOUT scope MUST reject late scope assignment
    legacy_sid = f"ses_legacy_{rnd}"
    d_leg = web_server._load_durable_watcher_state()
    d_leg.setdefault("sessions", {})[legacy_sid] = {"status": "completed"}
    web_server._save_durable_watcher_state(d_leg)
    late_res = web_server._persist_session_scope(legacy_sid, "operational", None)
    assert not late_res["ok"] and late_res.get("error_code") == "SCOPE_IMMUTABLE_AFTER_TRACE", late_res

    # A3: Trusted ingress without relaxing admin auth:
    # - POST /api/learning/session-scopes MUST require admin token (even without Origin)
    # - POST /api/opencode/session without admin token MUST reject X-AIOPS-Provenance-Scope spoofing (403)
    # - POST /api/opencode/session without admin token and without X-AIOPS-* succeeds as normal Web UI operational ingress
    class _MockOC(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            ln = int(self.headers.get("Content-Length") or "0")
            _ = self.rfile.read(ln) if ln > 0 else b""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"id": f"ses_oc_ui_{rnd}"}).encode("utf-8"))

    oc_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
    oc_port = oc_srv.server_address[1]
    threading.Thread(target=oc_srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENCODE_SERVE_URL", f"http://127.0.0.1:{oc_port}")

    store = AutoLearningStore(tmp_path, auto_admit=True)
    monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", store)
    api_srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    api_port = api_srv.server_address[1]
    threading.Thread(target=api_srv.serve_forever, daemon=True).start()
    try:
        # Unauthenticated POST /api/learning/session-scopes MUST return 403
        req_unauth = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/learning/session-scopes",
            data=json.dumps({"session_id": f"ses_unauth_{rnd}", "provenance_scope": "operational"}).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req_unauth, timeout=5)
            raise AssertionError("Expected 403 for unauthenticated /api/learning/session-scopes")
        except urllib.error.HTTPError as he:
            assert he.code == 403

        # Unauthenticated POST /api/opencode/session with X-AIOPS-Provenance-Scope spoofing MUST return 403
        req_spoof = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/opencode/session",
            data=b'{"title":"Spoof"}',
            method="POST",
            headers={"Content-Type": "application/json", "X-AIOPS-Provenance-Scope": "evaluation", "X-AIOPS-Evaluation-Scope": f"ev_{rnd}"},
        )
        try:
            urllib.request.urlopen(req_spoof, timeout=5)
            raise AssertionError("Expected 403 for unauthenticated X-AIOPS-Provenance-Scope spoofing")
        except urllib.error.HTTPError as he:
            assert he.code == 403

        # Normal Web UI POST /api/opencode/session (no admin token, no X-AIOPS-*) succeeds & persists operational
        req_ui = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/opencode/session",
            data=b'{"title":"UI Normal Chat"}',
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req_ui, timeout=5) as r:
            assert json.loads(r.read().decode("utf-8"))["id"] == f"ses_oc_ui_{rnd}"
        assert web_server._resolve_session_scope(web_server._load_durable_watcher_state().get("session_scopes") or {}, f"ses_oc_ui_{rnd}") == ("operational", None)
    finally:
        api_srv.shutdown()
        oc_srv.shutdown()


def test_f1_f3_watcher_live_scope_legacy_migration_and_eval_directory(tmp_path, monkeypatch):
    """F1-F3 regression: Watcher reads live session_scopes.json, lossless legacy migration, and eval directory consistency."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import threading
    import urllib.error
    import urllib.parse
    import urllib.request
    import uuid
    from runtime import web_server

    rnd = uuid.uuid4().hex[:8]
    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", tmp_path)
    monkeypatch.setenv("AIOPS_ADMIN_TOKEN", f"tok_{rnd}")
    (tmp_path / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    (tmp_path / "workspace" / "portal_live" / "AGENTS.md").write_text("# Portal Live\n", encoding="utf-8")

    # F2: Legacy watcher_state.json has session_scopes (plus conflicting key with session_scopes.json);
    # first _save_durable_watcher_state MUST migrate legacy keys losslessly before stripping watcher_state.json,
    # keeping authoritative session_scopes.json precedence!
    leg_only_sid = f"ses_leg_only_{rnd}"
    conflict_sid = f"ses_conflict_{rnd}"
    auth_only_sid = f"ses_auth_only_{rnd}"
    (tmp_path / "auto_learning").mkdir(parents=True, exist_ok=True)
    (tmp_path / "auto_learning" / "session_scopes.json").write_text(
        json.dumps({
            conflict_sid: {"provenance_scope": "evaluation", "evaluation_scope": f"auth_ev_{rnd}"},
            auth_only_sid: {"provenance_scope": "operational", "evaluation_scope": None},
        }),
        encoding="utf-8",
    )
    (tmp_path / "auto_learning" / "watcher_state.json").write_text(
        json.dumps({
            "sessions": {},
            "session_scopes": {
                leg_only_sid: {"provenance_scope": "operational", "evaluation_scope": None},
                conflict_sid: {"provenance_scope": "unknown", "evaluation_scope": None},
            },
        }),
        encoding="utf-8",
    )
    # Normal first watcher save without any new session creation
    durable_f2 = web_server._load_durable_watcher_state()
    web_server._save_durable_watcher_state(durable_f2)
    persisted_scopes = web_server._load_session_scopes()
    assert leg_only_sid in persisted_scopes and persisted_scopes[leg_only_sid]["provenance_scope"] == "operational"
    assert persisted_scopes[conflict_sid]["provenance_scope"] == "evaluation"
    assert persisted_scopes[conflict_sid]["evaluation_scope"] == f"auth_ev_{rnd}"
    assert auth_only_sid in persisted_scopes

    # Corrupt session_scopes.json MUST fail closed (raise), not silently return {}
    (tmp_path / "auto_learning" / "session_scopes.json").write_text("{corrupt_json", encoding="utf-8")
    try:
        web_server._load_session_scopes()
        raise AssertionError("Expected fail-closed error on corrupt session_scopes.json")
    except Exception:
        pass
    # Restore valid session_scopes.json
    web_server._save_session_scopes(persisted_scopes)

    # F1 & F3: Running watcher (with stale durable) + real HTTP session creations + eval directory check
    seen_upstream_queries: list[str] = []
    op_sid = f"ses_f1_op_{rnd}"
    ev_sid = f"ses_f1_ev_{rnd}"
    unreg_sid = f"ses_f1_unreg_{rnd}"
    ev_scope = f"f3_ev_{rnd}"
    created_idx = {"n": 0}

    class _MockOC(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path.startswith("/session?"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps([
                    {"id": op_sid, "title": "Op F1"},
                    {"id": ev_sid, "title": "Ev F1"},
                    {"id": unreg_sid, "title": "Unreg F1"},
                ]).encode("utf-8"))
                return
            if "/message?" in self.path:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps([
                    {"info": {"id": "m1", "role": "user"}, "parts": [{"id": "p1", "type": "text", "text": "check"}]},
                    {"info": {"id": "m2", "role": "assistant", "finish": "stop"}, "parts": [{"id": "p2", "type": "text", "text": "ok"}]},
                ]).encode("utf-8"))
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

        def do_POST(self):
            ln = int(self.headers.get("Content-Length") or "0")
            _ = self.rfile.read(ln) if ln > 0 else b""
            seen_upstream_queries.append(self.path)
            created_idx["n"] += 1
            sid_out = op_sid if created_idx["n"] == 1 else ev_sid
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"id": sid_out}).encode("utf-8"))

    oc_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
    oc_port = oc_srv.server_address[1]
    threading.Thread(target=oc_srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENCODE_SERVE_URL", f"http://127.0.0.1:{oc_port}")

    recorded_scopes: dict[str, tuple[str | None, str | None]] = {}

    class _SpyStore(AutoLearningStore):
        def record_from_session(self, session_id, messages, *, session_title="", provenance_scope=None, evaluation_scope=None):
            recorded_scopes[session_id] = (provenance_scope, evaluation_scope)
            return {"ok": True, "outcome": "no_learning", "eligible": False}

    spy_store = _SpyStore(tmp_path, auto_admit=True)
    monkeypatch.setattr(web_server, "AUTO_LEARNING_STORE", spy_store)

    api_srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    api_port = api_srv.server_address[1]
    threading.Thread(target=api_srv.serve_forever, daemon=True).start()
    try:
        # Start Watcher snapshot BEFORE creating op_sid and ev_sid
        stale_watcher_durable = web_server._load_durable_watcher_state()

        # F3: Eval creation with conflicting directory=portal_live MUST be rejected (400)
        req_bad_dir = urllib.request.Request(
            f"http://127.0.0.1:{api_port}/api/opencode/session?directory=" + urllib.parse.quote(str(tmp_path / "workspace" / "portal_live")),
            data=b'{"title":"Bad dir"}',
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Admin-Token": f"tok_{rnd}",
                "X-AIOPS-Provenance-Scope": "evaluation",
                "X-AIOPS-Evaluation-Scope": ev_scope,
            },
        )
        try:
            urllib.request.urlopen(req_bad_dir, timeout=5)
            raise AssertionError("Expected 400 EVALUATION_DIRECTORY_MISMATCH")
        except urllib.error.HTTPError as he:
            assert he.code == 400
            assert json.loads(he.read().decode("utf-8")).get("error_code") == "EVALUATION_DIRECTORY_MISMATCH"

        # Create normal UI operational session & authenticated evaluation session via real HTTP
        with urllib.request.urlopen(
            urllib.request.Request(
                f"http://127.0.0.1:{api_port}/api/opencode/session",
                data=b'{"title":"Op"}',
                method="POST",
                headers={"Content-Type": "application/json"},
            ),
            timeout=5,
        ) as r:
            assert json.loads(r.read().decode("utf-8"))["id"] == op_sid

        with urllib.request.urlopen(
            urllib.request.Request(
                f"http://127.0.0.1:{api_port}/api/opencode/session",
                data=b'{"title":"Ev"}',
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "X-Admin-Token": f"tok_{rnd}",
                    "X-AIOPS-Provenance-Scope": "evaluation",
                    "X-AIOPS-Evaluation-Scope": ev_scope,
                },
            ),
            timeout=5,
        ) as r:
            ev_resp = json.loads(r.read().decode("utf-8"))
            assert ev_resp["id"] == ev_sid
            expected_eval_ws = str(tmp_path / "workspace" / "eval_scopes" / ev_scope)
            assert ev_resp.get("directory") == expected_eval_ws
            assert urllib.parse.quote(expected_eval_ws, safe="") in seen_upstream_queries[-1]

        # F1: Run watcher cycle using the STALE durable snapshot loaded before HTTP session creation!
        web_server._run_watcher_cycle(
            f"http://127.0.0.1:{oc_port}",
            urllib.parse.quote(str(tmp_path / "workspace" / "portal_live"), safe=""),
            stale_watcher_durable,
            [],
            slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0},
        )
        assert recorded_scopes[op_sid] == ("operational", None), f"F1 failed for op_sid: {recorded_scopes}"
        assert recorded_scopes[ev_sid] == ("evaluation", ev_scope), f"F1 failed for ev_sid: {recorded_scopes}"
        assert recorded_scopes[unreg_sid] == ("unknown", None), f"F1 failed for unreg_sid: {recorded_scopes}"
    finally:
        api_srv.shutdown()
        oc_srv.shutdown()


def test_integrity_archived_by_provenance_and_compact_agents(tmp_path):
    """Verify _verify_experience_library distinguishes ARCHIVED_BY_PROVENANCE from MISMATCH, and AGENTS.md stays compact."""
    import hashlib
    import uuid
    from runtime.harness_adapter import build_opencode_agents_md
    from runtime.knowledge_sync import _verify_experience_library, merge_managed_agents_md

    rnd = uuid.uuid4().hex[:8]
    lib = tmp_path / "harness_library" / "aiops"
    (lib / "harnesses" / f"ev_{rnd}").mkdir(parents=True, exist_ok=True)
    ev_art = lib / "harnesses" / f"ev_{rnd}" / "EXPERIENCE.md"
    ev_bytes = b"# Eval archived\n"
    ev_art.write_bytes(ev_bytes)
    ev_sha = hashlib.sha256(ev_bytes).hexdigest()
    (lib / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    store = AutoLearningStore(tmp_path, auto_admit=True)
    st = store._load()
    st["candidates"][f"ev_{rnd}"] = {
        "candidate_id": f"ev_{rnd}",
        "admission_status": "ADMITTED",
        "lifecycle_state": "ADMITTED",
        "stale_flag": False,
        "provenance_scope": "evaluation",
        "evaluation_scope": f"s_{rnd}",
        "verified_artifact_sha256": ev_sha,
    }
    store._save(st)

    res = _verify_experience_library(tmp_path, None, auto_learning_store=store)
    assert res["status"] == "MATCH", res
    assert res["entries"][0]["status"] == "ARCHIVED_BY_PROVENANCE"
    assert res["index_inconsistencies"] == []

    # Compact AGENTS.md check: no duplicate headers, compact on-demand pointers
    staging = tmp_path / "harness_active"
    staging.mkdir(parents=True, exist_ok=True)
    (staging / "systemprompt.md").write_text("## Mục tiêu\nAIOps\n", encoding="utf-8")
    (staging / "memory").mkdir(exist_ok=True)

    class _DummyInv:
        def list_systems(self):
            return [{"id": f"sys_{i}"} for i in range(30)]

    base_agents = build_opencode_agents_md(staging, inventory=_DummyInv())
    assert "# EXPERIENCE LIBRARY (ON-DEMAND)" not in base_agents
    assert "30 systems" in base_agents
    merged = merge_managed_agents_md(base_agents, tmp_path, auto_learning_store=store)
    assert "KNOWLEDGE SOURCES & ADMITTED EXPERIENCES (ON-DEMAND)" in merged
    assert len(merged.encode("utf-8")) < 4096


def test_qa_6d580b0_integrity_portal_materialize_and_eval_config(tmp_path):
    """Reproduce 3 QA findings at 6d580b0: eval missing artifact, eval in operational INDEX, legacy portal_live compaction, and eval opencode.json sync."""
    import hashlib
    import uuid
    from runtime import web_server
    from runtime.knowledge_sync import _verify_experience_library, materialize_knowledge

    rnd = uuid.uuid4().hex[:8]
    lib = tmp_path / "harness_library" / "aiops"
    (lib / "harnesses").mkdir(parents=True, exist_ok=True)
    (lib / "INDEX.md").write_text("# Library\n\n", encoding="utf-8")

    # 1a. ADMITTED evaluation candidate with expected SHA but NO artifact anywhere MUST NOT return MATCH!
    ev_miss_cid = f"ev_miss_{rnd}"
    store = AutoLearningStore(tmp_path, auto_admit=True)
    st = store._load()
    st["candidates"][ev_miss_cid] = {
        "candidate_id": ev_miss_cid,
        "admission_status": "ADMITTED",
        "lifecycle_state": "ADMITTED",
        "stale_flag": False,
        "provenance_scope": "evaluation",
        "evaluation_scope": f"s_{rnd}",
        "verified_artifact_sha256": "a" * 64,
    }
    store._save(st)
    r_miss = _verify_experience_library(tmp_path, None, auto_learning_store=store)
    assert r_miss["status"] != "MATCH", f"Missing eval artifact returned MATCH: {r_miss}"
    assert r_miss["missing_files"], f"Expected missing_files for {ev_miss_cid}: {r_miss}"

    # 1b. ADMITTED evaluation candidate appearing in operational INDEX.md MUST return MISMATCH!
    ev_leak_cid = f"ev_leak_{rnd}"
    ev_leak_dir = lib / "harnesses" / ev_leak_cid
    ev_leak_dir.mkdir(parents=True, exist_ok=True)
    ev_leak_bytes = b"# Eval leaked into operational INDEX\n"
    (ev_leak_dir / "EXPERIENCE.md").write_bytes(ev_leak_bytes)
    ev_leak_sha = hashlib.sha256(ev_leak_bytes).hexdigest()
    (lib / "INDEX.md").write_text(f"# Library\n\n## `harnesses/{ev_leak_cid}/`\n- harness: `harnesses/{ev_leak_cid}/EXPERIENCE.md`\n", encoding="utf-8")
    st["candidates"] = {
        ev_leak_cid: {
            "candidate_id": ev_leak_cid,
            "admission_status": "ADMITTED",
            "lifecycle_state": "ADMITTED",
            "stale_flag": False,
            "provenance_scope": "evaluation",
            "evaluation_scope": f"s_{rnd}",
            "verified_artifact_sha256": ev_leak_sha,
        }
    }
    store._save(st)
    r_leak = _verify_experience_library(tmp_path, None, auto_learning_store=store)
    assert r_leak["status"] == "MISMATCH", f"Eval artifact in operational INDEX returned {r_leak['status']}: {r_leak}"
    assert any("non_operational_in_operational_index" in x for x in r_leak["index_inconsistencies"])

    # 2. materialize_knowledge on legacy non-empty portal_live compacts duplicate headers & full inventory dump,
    #    updates build.prompt.md into opencode.json, preserves Owner facts, and is byte-idempotent!
    repo_root = Path(__file__).resolve().parents[1]
    ws = tmp_path / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    legacy_inv = "# CONFIGURED INVENTORY\n" + "\n".join(f"- sys_{i}: host=10.0.0.{i} port=5432" for i in range(30))
    legacy_agents = (
        "## Owner Custom Section\nKeep this Owner fact untouched.\n\n---\n\n"
        "# EXPERIENCE LIBRARY (ON-DEMAND)\nOld pointer\n\n---\n\n"
        "# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND, PROVENANCE=teacher_candidate)\nOld teacher\n\n---\n\n"
        "# ON-DEMAND MEMORY MODULES\nOld memory\n\n---\n\n"
        + legacy_inv
    )
    (ws / "AGENTS.md").write_text(legacy_agents, encoding="utf-8")
    (ws / "opencode.json").write_text(json.dumps({"permission": {"bash": {"*": "allow"}}, "agent": {"build": {"prompt": "old"}}}), encoding="utf-8")

    gen_lines = {f"- sys_{i}: host=10.0.0.{i} port=5432" for i in range(30)}
    m1 = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=tmp_path,
        target_workspace=ws,
        dry_run=False,
        generated_inventory_lines=gen_lines,
    )
    assert m1["ok"] and m1["applied"]
    agents_1 = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "Keep this Owner fact untouched." in agents_1
    assert "# EXPERIENCE LIBRARY (ON-DEMAND)" not in agents_1
    assert "10.0.0.29" not in agents_1
    assert "KNOWLEDGE SOURCES & ADMITTED EXPERIENCES (ON-DEMAND)" in agents_1

    oc_1 = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
    assert "trả lời trực tiếp" in oc_1["agent"]["build"]["prompt"]

    # Second pass must be byte-identical
    m2 = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=tmp_path,
        target_workspace=ws,
        dry_run=False,
        generated_inventory_lines=gen_lines,
    )
    assert m2["ok"] and (ws / "AGENTS.md").read_text(encoding="utf-8") == agents_1

    # 3. _sync_eval_workspace_opencode_config keeps existing/resumed eval_ws restrictive ask/deny permissions (never widens ask->allow)
    eval_ws = tmp_path / "eval_ws"
    eval_ws.mkdir(parents=True, exist_ok=True)
    (eval_ws / "opencode.json").write_text(json.dumps({"agent": {"build": {"prompt": "stale"}}, "permission": {"bash": {"*": "ask"}}}), encoding="utf-8")
    web_server._sync_eval_workspace_opencode_config(eval_ws, ws)
    ev_oc = json.loads((eval_ws / "opencode.json").read_text(encoding="utf-8"))
    assert ev_oc["agent"]["build"]["prompt"] == oc_1["agent"]["build"]["prompt"]
    assert ev_oc["permission"]["bash"]["*"] == "ask"


def test_fa14c19_permission_monotonicity_and_lossless_owner_facts(tmp_path):
    """F1 & F2 regression at fa14c19: permission monotonicity (deny>ask>allow) and lossless Owner facts inside legacy sections."""
    import uuid
    from runtime import web_server
    from runtime.knowledge_sync import materialize_knowledge

    rnd = uuid.uuid4().hex[:8]
    portal_ws = tmp_path / "portal_live"
    portal_ws.mkdir(parents=True, exist_ok=True)
    portal_cfg = {
        "provider": {"strata": {"models": {"qwen4": {}}}},
        "agent": {"build": {"prompt": "canonical_prompt"}},
        "experimental": {"continue_loop_on_deny": True},
        "permission": {
            "bash": {"*": "allow"},
            "read": {"*": "deny"},
            "external_directory": {"*": "ask"},
        },
    }
    (portal_ws / "opencode.json").write_text(json.dumps(portal_cfg), encoding="utf-8")

    # F1a: Existing eval_ws with deny/ask MUST NOT be widened to allow; canonical tightening (allow->deny) MUST apply
    eval_ws = tmp_path / "eval_ws_existing"
    eval_ws.mkdir(parents=True, exist_ok=True)
    eval_cfg = {
        "agent": {"build": {"prompt": "old"}},
        "permission": {
            "bash": {"*": "deny"},
            "read": {"*": "allow"},
            "external_directory": {"/lab/*": "allow"},
        },
    }
    (eval_ws / "opencode.json").write_text(json.dumps(eval_cfg), encoding="utf-8")
    web_server._sync_eval_workspace_opencode_config(eval_ws, portal_ws)
    synced = json.loads((eval_ws / "opencode.json").read_text(encoding="utf-8"))
    assert synced["permission"] == eval_cfg["permission"], synced
    assert synced["agent"]["build"]["prompt"] == "canonical_prompt"

    # F1b: Corrupt eval_ws/opencode.json MUST fail closed without overwriting
    corrupt_ws = tmp_path / "eval_ws_corrupt"
    corrupt_ws.mkdir(parents=True, exist_ok=True)
    (corrupt_ws / "opencode.json").write_text("{corrupt", encoding="utf-8")
    try:
        web_server._sync_eval_workspace_opencode_config(corrupt_ws, portal_ws)
        raise AssertionError("Expected ValueError on corrupt eval opencode.json")
    except ValueError:
        pass
    assert (corrupt_ws / "opencode.json").read_text(encoding="utf-8") == "{corrupt"

    # F1c: New eval_ws inherits canonical portal_live/opencode.json
    new_ws = tmp_path / "eval_ws_new"
    new_ws.mkdir(parents=True, exist_ok=True)
    web_server._sync_eval_workspace_opencode_config(new_ws, portal_ws)
    assert json.loads((new_ws / "opencode.json").read_text(encoding="utf-8"))["permission"] == portal_cfg["permission"]

    # F2: Owner facts embedded INSIDE legacy # CONFIGURED INVENTORY and the 3 pointer sections MUST be preserved!
    repo_root = Path(__file__).resolve().parents[1]
    owner_inv = f"Owner constraint inside inventory {rnd}: never touch db_{rnd} on holidays."
    owner_exp = f"Owner note inside exp pointer {rnd}: check HAProxy first."
    owner_tea = f"Owner note inside teacher pointer {rnd}: verify PG16."
    owner_mem = f"Owner note inside memory pointer {rnd}: keep read-only."
    legacy_agents = (
        f"# EXPERIENCE LIBRARY (ON-DEMAND)\n"
        f"Khi gặp tác vụ mới hoặc sự cố phức tạp, có thể chủ động đọc `/data/aiops-qwen4/harness_library/aiops/INDEX.md` (và các file `EXPERIENCE.md` liên quan) bằng công cụ `read` trước khi thực thi.\n"
        f"{owner_exp}\n\n---\n\n"
        f"# TEACHER CANDIDATE EXPERIENCES (ON-DEMAND, PROVENANCE=teacher_candidate)\n"
        f"Tham khảo thêm hồ sơ thực chiến ứng viên tại `/data/aiops-qwen4/knowledge_teacher/candidate_experiences/INDEX.md` bằng công cụ `read` khi cần đối chiếu sự cố phức tạp.\n"
        f"{owner_tea}\n\n---\n\n"
        f"# ON-DEMAND MEMORY MODULES\n"
        f"Các module quy tắc chi tiết nằm trong thư mục `memory/` (`universal_*.md`, `scoped_enterprise_ha_patterns.md`) — chỉ đọc bằng `read` khi tác vụ liên quan.\n"
        f"{owner_mem}\n\n---\n\n"
        f"# CONFIGURED INVENTORY\n"
        f"- Exact generated sys line {rnd}\n"
        f"{owner_inv}\n"
        f"Truy cập danh mục và kết nối qua tài khoản mã hóa (không lộ mật khẩu):\n"
        f"- Danh mục / kiểm tra / SSH / HTTP: `python3 -m runtime.inventory list|get|test|exec`"
    )
    (portal_ws / "AGENTS.md").write_text(legacy_agents, encoding="utf-8")
    m1 = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=tmp_path,
        target_workspace=portal_ws,
        dry_run=False,
        generated_inventory_lines={f"- Exact generated sys line {rnd}"},
    )
    assert m1["ok"] and m1["applied"]
    out_agents = (portal_ws / "AGENTS.md").read_text(encoding="utf-8")
    assert owner_inv in out_agents, "Owner constraint inside # CONFIGURED INVENTORY was deleted!"
    assert owner_exp in out_agents, "Owner note inside # EXPERIENCE LIBRARY was deleted!"
    assert owner_tea in out_agents, "Owner note inside # TEACHER CANDIDATE EXPERIENCES was deleted!"
    assert owner_mem in out_agents, "Owner note inside # ON-DEMAND MEMORY MODULES was deleted!"
    assert f"- Exact generated sys line {rnd}" not in out_agents
    assert "Khi gặp tác vụ mới hoặc sự cố phức tạp" not in out_agents
    # Idempotent 2nd pass
    m2 = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=tmp_path,
        target_workspace=portal_ws,
        dry_run=False,
        generated_inventory_lines={f"- Exact generated sys line {rnd}"},
    )
    assert m2["ok"] and (portal_ws / "AGENTS.md").read_text(encoding="utf-8") == out_agents








