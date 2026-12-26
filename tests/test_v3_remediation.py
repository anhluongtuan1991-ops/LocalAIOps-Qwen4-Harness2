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
    res = store.record_from_session("ses_timeout_test", _make_sample_messages(6), session_title="Multi-tool timeout recovery")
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

    changed = refresh_portal_agents_pointers(data_dir, ws)
    assert changed is True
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
