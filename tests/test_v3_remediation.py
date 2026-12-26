import json
from pathlib import Path

from runtime.auto_learning import AutoLearningStore
from runtime.inventory import InventoryStore
from runtime.knowledge_sync import refresh_portal_agents_pointers


def _make_sample_messages(n_msgs: int = 6):
    msgs = []
    for i in range(n_msgs):
        msgs.append(
            {
                "info": {"id": f"msg_{i}", "role": "user" if i % 2 == 0 else "assistant", **({"finish": "stop"} if i % 2 == 1 else {})},
                "parts": [
                    {
                        "id": f"part_{i}",
                        "type": "tool" if i % 2 == 1 else "text",
                        "text": f"Step {i} diagnostic output " + ("x" * 200),
                    }
                ],
            }
        )
    return msgs


def test_v3_al01_timeout_triggers_adaptive_lossless_chunk_split(tmp_path: Path):
    data_dir = tmp_path / "data"
    (data_dir / "harness_library" / "aiops" / "harnesses").mkdir(parents=True, exist_ok=True)
    (data_dir / "harness_library" / "aiops" / "INDEX.md").write_text("# Library — aiops\n\n", encoding="utf-8")

    calls = {"reflection_timeouts": 0, "total_calls": 0}

    def flaky_timeout_caller(messages):
        calls["total_calls"] += 1
        sys_txt = messages[0]["content"]
        user_txt = messages[-1]["content"]
        # Simulate TimeoutError when a Reflection/Verification/Assessment trace_chunk has > 2 message records
        try:
            u_obj = json.loads(user_txt)
        except Exception:
            u_obj = {}
        if isinstance(u_obj, dict) and len(u_obj.get("trace_chunk") or []) > 2:
            calls["reflection_timeouts"] += 1
            raise TimeoutError("timed out")
        if "should_learn" in sys_txt:
            return {
                "content": json.dumps(
                    {
                        "should_learn": True,
                        "title": "Fallback to ss when systemctl missing",
                        "category": "error_self_corrected",
                        "cue": "When systemctl returns 127, use ss -tulpn",
                        "generalized_lesson": "Use ss -tulpn and ps to verify listener state.",
                        "applicability_conditions": ["Minimal Linux container without systemd"],
                        "evidence_citations": [
                            {"msg_id": "msg_1", "part_id": "part_1", "claim": "Checked via ss -tulpn", "verified_by_output": True}
                        ],
                        "semantic_relation": "unique",
                        "target_id": None,
                    }
                ),
                "finish_reason": "stop",
                "request_id": f"req_{calls['total_calls']}",
            }
        if "chunk_findings" in sys_txt:
            return {
                "content": json.dumps(
                    {
                        "chunk_findings": [
                            {"msg_id": "msg_0", "part_id": "part_0", "finding": "Checked service with ss -tulpn"}
                        ]
                    }
                ),
                "finish_reason": "stop",
                "request_id": f"req_{calls['total_calls']}",
            }
        if "chunk_evidence" in sys_txt:
            return {
                "content": json.dumps(
                    {
                        "chunk_evidence": [
                            {"msg_id": "msg_0", "part_id": "part_0", "support": "supports"}
                        ]
                    }
                ),
                "finish_reason": "stop",
                "request_id": f"req_{calls['total_calls']}",
            }
        return {
            "content": json.dumps(
                {
                    "verified": True,
                    "knowledge_verified": True,
                    "reason": "Verified against trace msg_0..msg_5",
                    "verification_reason": "Verified against trace msg_0..msg_5",
                    "supported_claims": ["Use ss -tulpn when systemctl is absent"],
                    "unsupported_claims": [],
                    "citations": [{"msg_id": "msg_0", "part_id": "part_0"}],
                }
            ),
            "finish_reason": "stop",
            "request_id": f"req_{calls['total_calls']}",
        }

    store = AutoLearningStore(data_dir, model_caller=flaky_timeout_caller, auto_admit=True)
    res = store.record_from_session("ses_timeout_test", _make_sample_messages(6), session_title="Multi-tool timeout recovery", provenance_scope="operational")
    assert res["ok"] is True
    assert calls["reflection_timeouts"] >= 1
    assert res["candidate"]["admission_status"] == "ADMITTED"
    assert (data_dir / "harness_library" / "aiops" / "harnesses" / res["candidate"]["candidate_id"] / "EXPERIENCE.md").is_file()


def test_v3_al02_agents_md_includes_admitted_experience_catalog_and_refreshes(tmp_path: Path):
    data_dir = tmp_path / "data"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    lib = data_dir / "harness_library" / "aiops"
    exp_dir = lib / "harnesses" / "auto_ab4ed182be_r2"
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "EXPERIENCE.md").write_text("# Full Body\nSECRET_FULL_BODY_DO_NOT_STUFF\n", encoding="utf-8")
    (lib / "INDEX.md").write_text(
        "# Library — aiops\n\n"
        "## `harnesses/auto_ab4ed182be_r2/`\n"
        "- harness: `harnesses/auto_ab4ed182be_r2/EXPERIENCE.md` — error_self_corrected v2\n"
        "- why:     `harnesses/auto_ab4ed182be_r2/EXPERIENCE.md`\n"
        "- cue:     Avoid cross-DB msdb queries inside db_read when endpoint is scoped to OpsLabDB\n",
        encoding="utf-8",
    )
    (ws / "AGENTS.md").write_text("# OWNER CUSTOM HEADER\nKeep this untouched.\n", encoding="utf-8")
    store_v3 = AutoLearningStore(data_dir, auto_admit=True)
    st_v3 = store_v3._load()
    st_v3["candidates"]["auto_ab4ed182be_r2"] = {
        "candidate_id": "auto_ab4ed182be_r2",
        "admission_status": "ADMITTED",
        "lifecycle_state": "ADMITTED",
        "stale_flag": False,
        "provenance_scope": "operational",
        "category": "error_self_corrected",
        "cue": "Avoid cross-DB msdb queries inside db_read when endpoint is scoped to OpsLabDB",
    }
    store_v3._save(st_v3)

    changed = refresh_portal_agents_pointers(data_dir, ws, auto_learning_store=store_v3)
    assert changed["ok"] is True
    assert changed["updated"] is True
    updated = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "# OWNER CUSTOM HEADER" in updated
    assert "Keep this untouched." in updated
    assert "auto_ab4ed182be_r2" in updated
    assert "Avoid cross-DB msdb queries inside db_read" in updated
    assert "SECRET_FULL_BODY_DO_NOT_STUFF" not in updated


def test_v3_ui01_ssh_read_allows_pgrep_and_pidof():
    ok_pgrep = InventoryStore.classify_ssh_readonly_command("pgrep -af runtime.web_server")
    assert ok_pgrep["ok"] is True
    ok_pidof = InventoryStore.classify_ssh_readonly_command("pidof python3")
    assert ok_pidof["ok"] is True
    blocked = InventoryStore.classify_ssh_readonly_command("pgrep -af x && rm -rf /")
    assert blocked["ok"] is False


def test_v3_al01_http_400_context_overflow_caught_before_url_error():
    import io
    import urllib.error
    from runtime.auto_learning import ContextBudgetExceededError, StrataCallTimeoutError, _invoke_model_with_budget

    def raise_http_400(_msgs):
        raise urllib.error.HTTPError(
            "http://127.0.0.1:8080/v1/chat/completions",
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"error":"request exceeds context window"}'),
        )

    def raise_url_timeout(_msgs):
        raise urllib.error.URLError(TimeoutError("timed out"))

    try:
        _invoke_model_with_budget(raise_http_400, [{"role": "user", "content": "hi"}], stage="test")
        assert False, "Expected ContextBudgetExceededError"
    except ContextBudgetExceededError:
        pass

    try:
        _invoke_model_with_budget(raise_url_timeout, [{"role": "user", "content": "hi"}], stage="test")
        assert False, "Expected StrataCallTimeoutError"
    except StrataCallTimeoutError:
        pass


def test_v3_al02_scalable_catalog_no_cue_truncation_and_shards(tmp_path: Path):
    data_dir = tmp_path / "data"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    lib = data_dir / "harness_library" / "aiops"
    (lib / "harnesses").mkdir(parents=True, exist_ok=True)
    store = AutoLearningStore(data_dir, auto_admit=True)
    long_cue = "C" * 320 + "_FULL_CUE_END"
    idx_lines = ["# Library — aiops", ""]
    cands = {}
    for i in range(4):
        eid = f"auto_scale_{i}"
        d = lib / "harnesses" / eid
        d.mkdir(parents=True, exist_ok=True)
        (d / "EXPERIENCE.md").write_text(f"# {eid}\n", encoding="utf-8")
        idx_lines.extend([
            f"## `harnesses/{eid}/`",
            f"- harness: `harnesses/{eid}/EXPERIENCE.md` — linux_ops v1",
            f"- cue:     {long_cue}_{i}",
            "",
        ])
        cands[eid] = {
            "candidate_id": eid,
            "admission_status": "ADMITTED",
            "lifecycle_state": "STALE" if i == 3 else "ADMITTED",
            "stale_flag": (i == 3),
            "provenance_scope": "operational",
            "category": "linux_ops",
            "cue": f"{long_cue}_{i}",
        }
    (lib / "INDEX.md").write_text("\n".join(idx_lines), encoding="utf-8")
    st = store._load()
    st["candidates"] = cands
    store._save(st)
    (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")

    res = refresh_portal_agents_pointers(data_dir, ws, auto_learning_store=store, inline_limit=2)
    assert res["ok"] is True
    assert res["entry_count"] == 3  # excludes stale auto_scale_3
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert f"{long_cue}_1" in agents_txt  # full >200 char cue preserved
    assert "auto_scale_3" not in agents_txt
    shard = lib / "catalog_shards" / "linux_ops.md"
    assert shard.is_file()
    shard_txt = shard.read_text(encoding="utf-8")
    assert "auto_scale_0" in shard_txt and f"{long_cue}_0" in shard_txt


def test_v3_infra02_opencode_continue_loop_on_deny(tmp_path: Path):
    from runtime.knowledge_sync import ensure_portal_opencode_config

    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "opencode.json").write_text('{"permission":{"bash":{"*":"ask"}}}\n', encoding="utf-8")
    r1 = ensure_portal_opencode_config(ws, oc_url="http://127.0.0.1:19999")
    assert r1["persisted"] is True and r1["updated"] is True
    cfg = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
    assert cfg["experimental"]["continue_loop_on_deny"] is True
    assert cfg["permission"]["bash"]["*"] == "ask"


def test_v3_ui01_file_library_dedup_across_messages(tmp_path: Path):
    from runtime.file_library import FileLibraryStore

    fl = FileLibraryStore(tmp_path)
    src = tmp_path / "workspace" / "portal_live" / "scratch" / "proxy_chain_auditor.py"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("print('audit')\n", encoding="utf-8")
    r1 = fl.register_artifact(workspace_path="scratch/proxy_chain_auditor.py", session_id="ses_dup", message_id="msg_1", part_id="p_1")
    r2 = fl.register_artifact(workspace_path="scratch/proxy_chain_auditor.py", session_id="ses_dup", message_id="msg_2", part_id="p_2")
    assert r1["id"] == r2["id"]
    listed = fl.list_files(session_id="ses_dup")
    assert len(listed) == 1


def test_v3_al02_scale_81_and_1000_experiences(tmp_path: Path):
    for total_n in (81, 1000):
        d_root = tmp_path / f"scale_{total_n}"
        ws = d_root / "workspace" / "portal_live"
        ws.mkdir(parents=True, exist_ok=True)
        lib = d_root / "harness_library" / "aiops"
        (lib / "harnesses").mkdir(parents=True, exist_ok=True)
        store = AutoLearningStore(d_root, auto_admit=True)
        idx_lines = ["# Library — aiops", ""]
        cands = {}
        cats = ("linux_ops", "sql_diag", "network_proxy", "script_debug")
        for i in range(total_n):
            eid = f"auto_s{total_n}_{i:04d}"
            cat = cats[i % len(cats)]
            exp_d = lib / "harnesses" / eid
            exp_d.mkdir(parents=True, exist_ok=True)
            (exp_d / "EXPERIENCE.md").write_text(f"# {eid}\nLesson body {i}\n", encoding="utf-8")
            cue = f"Full cue for {eid} in {cat} with detail_" + ("Z" * 220)
            idx_lines.extend([
                f"## `harnesses/{eid}/`",
                f"- harness: `harnesses/{eid}/EXPERIENCE.md` — {cat} v1",
                f"- cue:     {cue}",
                "",
            ])
            cands[eid] = {
                "candidate_id": eid,
                "admission_status": "ADMITTED",
                "lifecycle_state": "ADMITTED",
                "stale_flag": False,
                "provenance_scope": "operational",
                "category": cat,
                "cue": cue,
            }
        (lib / "INDEX.md").write_text("\n".join(idx_lines), encoding="utf-8")
        st = store._load()
        st["candidates"] = cands
        store._save(st)
        (ws / "AGENTS.md").write_text("# Portal\n", encoding="utf-8")

        res = refresh_portal_agents_pointers(d_root, ws, auto_learning_store=store, inline_limit=80)
        assert res["ok"] is True
        assert res["entry_count"] == total_n
        agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
        # Bounded inline context (only 80 inline entries, not all 1000)
        assert agents_txt.count("sha256=") == 80
        # All entries preserved without truncation across shards
        total_in_shards = 0
        for cat in cats:
            sp = lib / "catalog_shards" / f"{cat}.md"
            assert sp.is_file()
            sp_txt = sp.read_text(encoding="utf-8")
            total_in_shards += sp_txt.count("sha256=")
        assert total_in_shards == total_n
        assert f"Full cue for auto_s{total_n}_0000" in (lib / "catalog_shards" / f"{cats[0]}.md").read_text(encoding="utf-8")


def test_v3_infra02_patch_error_observable_and_not_silent(tmp_path: Path):
    from runtime.knowledge_sync import ensure_portal_opencode_config

    ws = tmp_path / "ws_err"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "opencode.json").write_text('{"permission":{"bash":{"*":"ask"}}}\n', encoding="utf-8")
    res = ensure_portal_opencode_config(ws, oc_url="http://127.0.0.1:19999")
    assert res["persisted"] is True
    assert res["live_applied"] is False
    assert res["live_patch_error"] is not None
    assert res["ok"] is False
