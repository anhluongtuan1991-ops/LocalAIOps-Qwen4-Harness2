"""Unit and HTTP regression tests for K3-FINAL-CORE (C-F1, C-F2, C-F3)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from runtime.knowledge_sync import (
    materialize_knowledge,
    reconcile_two_memories,
    rollback_knowledge_apply,
)
from runtime import web_server


def _start_test_http_server(tmp_path: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", data_dir)
    from runtime.agent_loop import SessionStore

    store = SessionStore(data_dir / "data" / "sessions.db")
    monkeypatch.setattr(web_server, "STORE", store)
    server = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, port, store


def _http_get_json(url: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


# ---------------------------------------------------------------------------
# C-F1: Library.entries() returns list[str] -> HTTP 200 for 0 and 3 entries
# ---------------------------------------------------------------------------

def test_cf1_http_harness_empty_and_three_local_entries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_cf1"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)

    server, port, _ = _start_test_http_server(tmp_path, data_dir, monkeypatch)
    try:
        # 1) Empty library (0 entries)
        code, body = _http_get_json(f"http://127.0.0.1:{port}/api/harness")
        assert code == 200
        assert body["library_entries"] == []
        assert body["local_experience_entries"] == []
        assert body["skills"]["installed_count"] == 22
        assert body["skills"]["workspace_staged_count"] == 22
        assert body["skills"]["runtime_discovery"]["status"] == "unknown"
        assert body["skills"]["runtime_discovery"]["count"] is None

        # 2) Populate 3 real synthetic entries in harness_library/aiops/harnesses/ + INDEX.md
        lib_root = data_dir / "harness_library" / "aiops"
        lib_harnesses = lib_root / "harnesses"
        lib_harnesses.mkdir(parents=True, exist_ok=True)
        (lib_root / "INDEX.md").write_text("# Index\n", encoding="utf-8")
        for sid in ("ses_cf1_alpha", "ses_cf1_beta", "ses_cf1_gamma"):
            d = lib_harnesses / sid
            d.mkdir(parents=True, exist_ok=True)
            (d / "EXPERIENCE.md").write_text(f"# Experience {sid}\nVerified synthetic entry.\n", encoding="utf-8")

        code2, body2 = _http_get_json(f"http://127.0.0.1:{port}/api/harness")
        assert code2 == 200
        assert body2["library_entries"] == ["ses_cf1_alpha", "ses_cf1_beta", "ses_cf1_gamma"]
        assert len(body2["local_experience_entries"]) == 3
        assert all(e["provenance"] == "local_learned" for e in body2["local_experience_entries"])

        # 3) Read each of the 3 entries via GET /api/harness/file
        for sid in ("ses_cf1_alpha", "ses_cf1_beta", "ses_cf1_gamma"):
            fc, fb = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?session_id={sid}")
            assert fc == 200
            assert fb["ok"] is True
            assert fb["provenance"] == "local_learned"
            assert f"Experience {sid}" in fb["content"]
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# C-F2: Memory reconciliation, AGENTS.md merge, dry-run drift, rollback
# ---------------------------------------------------------------------------

def test_cf2_memory_reconciliation_active_live_and_conflict() -> None:
    active = "# Active Header\n- ACTIVE_ONLY_FACT: keep me\n- SHARED_KEY: active_val\n- CORE_SMOKE_42: ok\n"
    live = "# Live Header\n- LIVE_ONLY_FACT: preserve me\n- SHARED_KEY: live_val\n"
    rec = reconcile_two_memories(active, live, "- COMPACT_RULE: preserved\n")
    merged = rec["merged_text"]
    assert "ACTIVE_ONLY_FACT: keep me" in merged
    assert "LIVE_ONLY_FACT: preserve me" in merged
    assert "CORE_SMOKE_42: ok" in merged
    assert "SHARED_KEY: active_val" in merged
    assert "SHARED_KEY: live_val" in merged
    assert len(rec["active_only_preserved"]) >= 2
    assert len(rec["live_only_preserved"]) >= 1
    assert len(rec["conflicts_preserved"]) == 1


def test_cf2_memory_reconciliation_lossless_when_marker_already_exists() -> None:
    from runtime.knowledge_sync import COMPACT_LTM_MARKER

    active = f"# Owner Rules\n- OWNER_RULE: keep\n{COMPACT_LTM_MARKER}\n- OLD_RULE: v1\n"
    live = f"# Owner Rules\n- OWNER_RULE: keep\n- LIVE_FACT: preserve\n{COMPACT_LTM_MARKER}\n- OLD_RULE: v1\n"
    v2_addendum = "# Compact LTM V2\n- OLD_RULE: v1\n- NEW_V2_RULE: lossless_add\n"
    rec = reconcile_two_memories(active, live, v2_addendum)
    merged = rec["merged_text"]
    assert merged.count(COMPACT_LTM_MARKER) == 1
    assert "OWNER_RULE: keep" in merged
    assert "LIVE_FACT: preserve" in merged
    assert "OLD_RULE: v1" in merged
    assert "NEW_V2_RULE: lossless_add" in merged
    # Idempotent on second pass
    rec2 = reconcile_two_memories(merged, merged, v2_addendum)
    assert rec2["merged_text"] == merged


def test_cf2_agents_md_preserves_owner_rules_and_idempotency(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_cf2"
    h_active = data_dir / "harness_active"
    h_active.mkdir(parents=True, exist_ok=True)
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)

    (h_active / "LongTermMEMORY.md").write_text("- ACTIVE_ONLY: alpha\n- CORE_SMOKE_42: yes\n", encoding="utf-8")
    (ws / "LongTermMEMORY.md").write_text("- LIVE_ONLY: beta\n", encoding="utf-8")
    (ws / "AGENTS.md").write_text("# Owner Rules\n- NEVER DROP PROD DB\n", encoding="utf-8")

    dry = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=True)
    assert dry["dry_run"] is True
    assert not (h_active / "skills").exists()

    res1 = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=data_dir,
        target_workspace=ws,
        dry_run=False,
        expected_hashes=dry["expected_hashes"],
    )
    assert res1["applied"] is True
    agents_txt = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "NEVER DROP PROD DB" in agents_txt
    assert "K3_KNOWLEDGE_POINTERS" in agents_txt
    ltm_active = (h_active / "LongTermMEMORY.md").read_text(encoding="utf-8")
    ltm_live = (ws / "LongTermMEMORY.md").read_text(encoding="utf-8")
    assert ltm_active == ltm_live
    assert "ACTIVE_ONLY: alpha" in ltm_active
    assert "LIVE_ONLY: beta" in ltm_active
    assert "CORE_SMOKE_42: yes" in ltm_active

    # Second apply is idempotent (no duplicated managed blocks)
    res2 = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
    assert res2["applied"] is True
    agents_txt2 = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert agents_txt2.count("<!-- BEGIN K3_KNOWLEDGE_POINTERS -->") == 1
    assert (h_active / "LongTermMEMORY.md").read_text(encoding="utf-8").count("K1/K3 Compact Knowledge Invariants") == 1


def test_cf2_stale_dry_run_abort_and_mid_apply_rollback(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_cf2_rb"
    h_active = data_dir / "harness_active"
    h_active.mkdir(parents=True, exist_ok=True)
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)

    orig_active = "# Orig Active\n- KEEP_ACTIVE: 1\n"
    orig_live = "# Orig Live\n- KEEP_LIVE: 2\n"
    orig_agents = "# Owner AGENTS\n- KEEP_OWNER: 3\n"
    (h_active / "LongTermMEMORY.md").write_text(orig_active, encoding="utf-8")
    (ws / "LongTermMEMORY.md").write_text(orig_live, encoding="utf-8")
    (ws / "AGENTS.md").write_text(orig_agents, encoding="utf-8")

    dry = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=True)

    # 1) Mutate live memory after dry-run -> expected_hashes mismatch must abort cleanly
    (ws / "LongTermMEMORY.md").write_text(orig_live + "- NEW_DRIFT: 99\n", encoding="utf-8")
    stale_res = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=data_dir,
        target_workspace=ws,
        dry_run=False,
        expected_hashes=dry["expected_hashes"],
    )
    assert stale_res["ok"] is False
    assert stale_res["applied"] is False
    assert stale_res["error_code"] == "STALE_DRY_RUN_ABORT"

    # 2) Fresh dry-run, then injected mid-apply failure -> rollback restores exact originals
    (ws / "LongTermMEMORY.md").write_text(orig_live, encoding="utf-8")
    dry2 = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=True)
    rb_res = materialize_knowledge(
        repo_root=repo_root,
        target_data_dir=data_dir,
        target_workspace=ws,
        dry_run=False,
        expected_hashes=dry2["expected_hashes"],
        _inject_failure_after_ltm=True,
    )
    assert rb_res["ok"] is False
    assert rb_res["applied"] is False
    assert rb_res["rolled_back"] is True
    assert "Injected mid-apply failure" in rb_res["error"]
    assert (h_active / "LongTermMEMORY.md").read_text(encoding="utf-8") == orig_active
    assert (ws / "LongTermMEMORY.md").read_text(encoding="utf-8") == orig_live
    assert (ws / "AGENTS.md").read_text(encoding="utf-8") == orig_agents


# ---------------------------------------------------------------------------
# C-F3: Whitelisted file endpoints & truthful knowledge_usage telemetry
# ---------------------------------------------------------------------------

def test_cf3_whitelisted_file_endpoints_and_traversal_blocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_cf3"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)

    server, port, _ = _start_test_http_server(tmp_path, data_dir, monkeypatch)
    try:
        # Read admitted SKILL.md
        c1, b1 = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=skills/nginx-reverse-proxy-diagnostics/SKILL.md")
        assert c1 == 200 and b1["provenance"] == "admitted_skill" and "nginx" in b1["content"].lower()

        # Read LongTermMEMORY.md
        c2, b2 = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=LongTermMEMORY.md")
        assert c2 == 200 and b2["provenance"] == "primary_memory" and "K1/K3" in b2["content"]

        # Read Memory Module (pick first actual module from /api/harness)
        hc, hb = _http_get_json(f"http://127.0.0.1:{port}/api/harness")
        assert hc == 200 and len(hb["memory"]["on_demand_modules"]) >= 1
        mod_name = hb["memory"]["on_demand_modules"][0]
        c3, b3 = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=memory/{mod_name}")
        assert c3 == 200 and b3["provenance"] == "memory_module"

        # Read Teacher Experience
        c4, b4 = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=teacher_experiences/INDEX.md")
        assert c4 == 200 and b4["provenance"] == "teacher_candidate"

        # Traversal & non-md rejection
        c5, _ = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=../../etc/passwd")
        assert c5 == 403
        c6, _ = _http_get_json(f"http://127.0.0.1:{port}/api/harness/file?rel_path=skills/missing/SKILL.md")
        assert c6 == 404
    finally:
        server.shutdown()
        server.server_close()


def test_cf3_knowledge_usage_status_and_legacy_unknown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_cf3_ku"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)

    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", data_dir)
    from runtime.agent_loop import SessionStore

    store = SessionStore(data_dir / "data" / "sessions.db")
    monkeypatch.setattr(web_server, "STORE", store)

    # 1) Session with completed + failed + running tool calls
    sid1 = store.create_session("K3 Status Test")["id"]
    store.set_oc_session_id(sid1, "ses_oc_status_1")
    oc_db = ws / ".ocdata" / "opencode" / "opencode-local.db"
    oc_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(oc_db) as conn:
        conn.execute("CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, data TEXT)")
        conn.execute("CREATE TABLE part (id TEXT, session_id TEXT, message_id TEXT, time_created INTEGER, data TEXT)")
        conn.execute("INSERT INTO message VALUES ('m1', 'ses_oc_status_1', 1, ?)", (json.dumps({"role": "assistant", "tokens": {"input": 10, "output": 5}}),))
        conn.execute(
            "INSERT INTO part VALUES ('p1', 'ses_oc_status_1', 'm1', 1, ?)",
            (json.dumps({"type": "tool", "tool": "skill", "state": {"status": "completed", "input": {"name": "nginx-reverse-proxy-diagnostics"}}}),),
        )
        conn.execute(
            "INSERT INTO part VALUES ('p2', 'ses_oc_status_1', 'm1', 2, ?)",
            (json.dumps({"type": "tool", "tool": "read", "state": {"status": "error", "error": "ENOENT", "input": {"filePath": "/tmp/missing/EXPERIENCE.md"}}}),),
        )
        conn.execute(
            "INSERT INTO part VALUES ('p3', 'ses_oc_status_1', 'm1', 3, ?)",
            (json.dumps({"type": "tool", "tool": "read", "state": {"status": "running", "input": {"filePath": "/data/harness_active/LongTermMEMORY.md"}}}),),
        )

    e1 = web_server.enrich_session_details(sid1)
    ku1 = e1["knowledge_usage"]
    assert ku1["measured"] is True
    assert ku1["retrieval_status"] == "measured"
    assert ku1["application_status"] == "not_evaluated_by_telemetry"
    assert ku1["completed_skill_calls"] == ["nginx-reverse-proxy-diagnostics"]
    assert ku1["completed_experience_reads"] == []  # failed read MUST NOT be counted as completed
    assert ku1["completed_memory_reads"] == []      # running read MUST NOT be counted as completed
    assert ku1["failed_or_pending_calls"] == 2
    assert ku1["experience_reads"][0]["status"] == "error"
    assert ku1["memory_reads"][0]["status"] == "running"

    # 2) Legacy / token-only session without native parts -> retrieval_status == "unknown"
    sid2 = store.create_session("Legacy Token Only")["id"]
    store.append_message(sid2, "assistant", "ok", stats={"tokens_in": 120, "tokens_out": 30})
    e2 = web_server.enrich_session_details(sid2)
    ku2 = e2["knowledge_usage"]
    assert ku2["measured"] is False
    assert ku2["retrieval_status"] == "unknown"


def test_v2_materialization_prompts_skills_refs_memory_and_routing_table(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_v2"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "opencode.json").write_text(
        json.dumps({"model": "strata/qwen4-35b-a3b-compact", "agent": {"build": {"steps": 120}}, "permission": {"bash": {"*": "ask"}}}),
        encoding="utf-8",
    )
    res = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
    assert res["ok"] and res["applied"]
    assert res["skills_count"] == 22
    assert res["teacher_experiences_count"] == 34

    ha = data_dir / "harness_active"
    assert len(list((ha / "skills").glob("*/SKILL.md"))) == 22
    assert len(list((ha / "skills").glob("*/REFERENCE.md"))) == 22
    assert len(list((ws / ".opencode" / "skills").glob("*/SKILL.md"))) == 22
    assert len(list((ws / ".opencode" / "skills").glob("*/REFERENCE.md"))) == 22
    assert "Chủ động điều tra" in (ha / "systemprompt.md").read_text(encoding="utf-8") or "chuyên gia AI AIOps" in (ha / "systemprompt.md").read_text(encoding="utf-8")
    assert "Phân biệt biên thực thi" in (ha / "tool_descriptions" / "tool_guidance.md").read_text(encoding="utf-8")

    oc = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
    assert oc["model"] == "strata/qwen4-35b-a3b-compact"
    assert oc["permission"] == {"bash": {"*": "ask"}}
    assert oc["agent"]["build"]["steps"] == 120
    assert "Không giới hạn câu trả lời theo số dòng" in oc["agent"]["build"]["prompt"]

    ltm = (ha / "LongTermMEMORY.md").read_text(encoding="utf-8")
    assert ltm.count("**Tra cứu nhanh Skill") == 1
    assert ltm.count("nginx-reverse-proxy-diagnostics") == 1
    assert ltm.count("sqlserver-backup-recovery-and-operational-safety") == 1
    assert (data_dir / "knowledge_teacher" / "candidate_experiences" / "transfer_sqlserver.md").is_file()


def test_v2_legacy_nonempty_workspace_refreshes_agents_offloads_history_and_protects_corrupt_opencode_json(tmp_path: Path) -> None:
    import uuid
    from runtime.harness_adapter import _sync_opencode_config
    from runtime.knowledge_sync import MANAGED_AGENTS_BEGIN, MANAGED_AGENTS_END

    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_legacy"
    ha = data_dir / "harness_active"
    ws = data_dir / "workspace" / "portal_live"
    ha.mkdir(parents=True, exist_ok=True)
    ws.mkdir(parents=True, exist_ok=True)

    rand_owner = f"OWNER_TOKEN_{uuid.uuid4().hex[:10]}"
    rand_active = f"ACTIVE_FACT_{uuid.uuid4().hex[:10]}"
    rand_live = f"LIVE_FACT_{uuid.uuid4().hex[:10]}"
    rand_obs = f"PRIOR_OBS_{uuid.uuid4().hex[:10]}"

    old_ltm = (
        "# Facts đã kiểm chứng của workspace này\n"
        "- Container (xem bằng `docker ps`): `lab-infra`, `lab-pg`, `lab-mssql` (cùng host, chạy qua Docker).\n"
        f"- (Ghi nhớ cho lượt sau) {rand_owner}\n\n"
        "## K1/K3 Compact Knowledge Invariants\n"
        "- Các số liệu sự cố cũ là HISTORICAL_NON_CURRENT_STATE.\n"
        "- Đọc SQL an toàn dùng native tool db_read.\n"
        "- Tài liệu chi tiết nằm ở memory/universal_*.md.\n"
    )
    (ha / "LongTermMEMORY.md").write_text(old_ltm + f"- {rand_active}: keep_active\n", encoding="utf-8")
    (ws / "LongTermMEMORY.md").write_text(old_ltm + f"- {rand_live}: keep_live\n", encoding="utf-8")
    (ws / "memory").mkdir(parents=True, exist_ok=True)
    (ws / "memory" / "workspace_observations_20261226.md").write_text(f"- {rand_obs}: existing_obs\n", encoding="utf-8")

    old_agents = "\n\n---\n\n".join(
        [
            "Bạn là AI AIOps/SRE/DBA nội bộ (legacy v1 prompt).",
            "Luôn kiểm chứng đầu ra lệnh/SQL thực tế trước khi kết luận.",
            old_ltm.strip(),
            "Đọc SQL an toàn dùng native tool `db_read(endpoint_id, sql)` (legacy tool guidance).",
            "# CONFIGURED INVENTORY\n- lab-infra (`sys_763807c9`)",
            f"{MANAGED_AGENTS_BEGIN}\n- old pointer\n{MANAGED_AGENTS_END}",
        ]
    )
    (ws / "AGENTS.md").write_text(old_agents, encoding="utf-8")

    # 1) Corrupt syntax AND non-object JSON root must NEVER be overwritten or reported as promote success
    for bad_raw in ("{not valid json", "[1, 2, 3]", '"just_a_string"'):
        (ws / "opencode.json").write_text(bad_raw, encoding="utf-8")
        _sync_opencode_config(ws / "opencode.json", 120)
        assert (ws / "opencode.json").read_text(encoding="utf-8") == bad_raw
        fail_res = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
        assert fail_res["ok"] is False and fail_res["applied"] is False
        assert "INVALID_OPENCODE_CONFIG" in str(fail_res.get("error") or "")
        assert (ws / "opencode.json").read_text(encoding="utf-8") == bad_raw

    # 2) Valid opencode.json -> full materialize succeeds, offloads history without losing random Owner/active/live/obs facts
    (ws / "opencode.json").write_text(json.dumps({"model": "strata/qwen4-35b-a3b-compact", "agent": {"build": {"steps": 120}}}), encoding="utf-8")
    res1 = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
    assert res1["ok"] and res1["applied"]

    new_agents = (ws / "AGENTS.md").read_text(encoding="utf-8")
    assert "Bạn là AI AIOps/SRE/DBA nội bộ (legacy v1 prompt)." not in new_agents
    assert "(legacy tool guidance)" not in new_agents
    assert "Bạn là chuyên gia AI AIOps/SRE/DBA nội bộ" in new_agents
    assert "Phân biệt biên thực thi:" in new_agents
    assert "# CONFIGURED INVENTORY" in new_agents
    assert rand_owner in new_agents
    assert new_agents.count("**Tra cứu nhanh Skill") == 1

    new_ltm = (ws / "LongTermMEMORY.md").read_text(encoding="utf-8")
    assert rand_owner in new_ltm
    assert f"{rand_active}: keep_active" in new_ltm
    assert f"{rand_live}: keep_live" in new_ltm
    assert "- Container (xem bằng `docker ps`): `lab-infra`, `lab-pg`, `lab-mssql`" not in new_ltm
    assert "Các số liệu sự cố cũ là HISTORICAL_NON_CURRENT_STATE." not in new_ltm

    obs_ws_1 = (ws / "memory" / "workspace_observations_20261226.md").read_text(encoding="utf-8")
    obs_ha_1 = (ha / "memory" / "workspace_observations_20261226.md").read_text(encoding="utf-8")
    assert "`lab-infra`, `lab-pg`, `lab-mssql`" in obs_ws_1 and "`lab-infra`, `lab-pg`, `lab-mssql`" in obs_ha_1
    assert rand_obs in obs_ws_1 and rand_obs in obs_ha_1

    # 3) Second and third materialize passes must preserve ALL offloaded/existing on-demand memory and be byte-identical
    for _ in range(2):
        res_n = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
        assert res_n["ok"] and res_n["applied"]
        assert (ws / "AGENTS.md").read_text(encoding="utf-8") == new_agents
        assert (ws / "LongTermMEMORY.md").read_text(encoding="utf-8") == new_ltm
        assert (ws / "memory" / "workspace_observations_20261226.md").read_text(encoding="utf-8") == obs_ws_1
        assert (ha / "memory" / "workspace_observations_20261226.md").read_text(encoding="utf-8") == obs_ha_1


def test_v2_offload_preserves_owner_note_in_snapshot_same_prefix_and_substring(tmp_path: Path) -> None:
    """QA-reproduced cases: Owner note present in snapshot, new fact sharing prefix, and literal substring must stay always-on."""
    import uuid
    from runtime.knowledge_sync import _offload_historical_snapshot_ltm

    repo_root = Path(__file__).resolve().parent.parent
    obs_text = (
        repo_root / "knowledge" / "k1_isolated" / "arms" / "arm2_memory_only" / "memory" / "workspace_observations_20261226.md"
    ).read_text(encoding="utf-8")

    # (a) Actual Owner note line that ALSO appears verbatim in workspace_observations_20261226.md
    owner_in_snapshot = "- (Ghi nhớ cho lượt sau) Mã smoke-test người dùng yêu cầu lưu: `CORE_SMOKE_42` — lưu theo yêu cầu người dùng, không phải số liệu đo từ lệnh."
    # (b) New operational fact sharing prefix with an old snapshot observation
    new_same_prefix = f"- Container (xem bằng `docker ps`): lab-infra, new-svc-{uuid.uuid4().hex[:8]}"
    # (c) Literal substring of a snapshot line (not a whole entry)
    literal_substr = "- HAProxy `:18081/` trả 404"
    # (d) Exact historical snapshot line from workspace_observations_20261226.md
    exact_hist = "- HAProxy `:18081/` trả 404 là đúng config (chỉ route `/health`, `/api/*`) — không phải lỗi."

    ltm = "\n".join(
        [
            "# Facts đã kiểm chứng của workspace này (mỗi dòng kèm lệnh đã chạy; chạy lại để xác nhận trước khi dùng — giá trị có thể đổi theo thời điểm)",
            exact_hist,
            owner_in_snapshot,
            new_same_prefix,
            literal_substr,
            "",
        ]
    )
    kept, offloaded = _offload_historical_snapshot_ltm(ltm, obs_text=obs_text)
    assert owner_in_snapshot in kept
    assert new_same_prefix in kept
    assert literal_substr in kept
    assert exact_hist not in kept
    assert any(exact_hist in x for x in offloaded)
