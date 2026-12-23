"""Unit tests for K3-CORE Native Knowledge Materialization & API Contract."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from runtime.knowledge_sync import materialize_knowledge
from runtime import web_server


def test_knowledge_sync_dry_run_apply_and_idempotency(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "aiops_data"
    h_active = data_dir / "harness_active"
    h_active.mkdir(parents=True, exist_ok=True)
    (h_active / "LongTermMEMORY.md").write_text("# Live Facts\n- Keep CORE_SMOKE_42\n", encoding="utf-8")
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)

    dry = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=True)
    assert dry["dry_run"] is True
    assert dry["skills_count"] == 22
    assert dry["teacher_experiences_count"] == 34
    assert not (h_active / "skills").exists()

    applied = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
    assert applied["applied"] is True
    assert len(list((ws / ".opencode" / "skills").glob("*/SKILL.md"))) == 22
    ltm = (h_active / "LongTermMEMORY.md").read_text(encoding="utf-8")
    assert "CORE_SMOKE_42" in ltm
    assert "K1/K3 Compact Knowledge Invariants" in ltm

    # Idempotency: running a second time does not duplicate block
    applied2 = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)
    ltm2 = (h_active / "LongTermMEMORY.md").read_text(encoding="utf-8")
    assert ltm2.count("K1/K3 Compact Knowledge Invariants") == 1


def test_harness_api_and_knowledge_usage_enrichment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    data_dir = tmp_path / "data_api"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=ws, dry_run=False)

    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", data_dir)
    from runtime.agent_loop import SessionStore
    store = SessionStore(data_dir / "data" / "sessions.db")
    sid = store.create_session("K3 Test")["id"]
    store.set_oc_session_id(sid, "ses_k3_oc_1")
    monkeypatch.setattr(web_server, "STORE", store)

    oc_db = ws / ".ocdata" / "opencode" / "opencode-local.db"
    oc_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(oc_db) as conn:
        conn.execute("CREATE TABLE message (id TEXT, session_id TEXT, time_created INTEGER, data TEXT)")
        conn.execute("CREATE TABLE part (id TEXT, session_id TEXT, message_id TEXT, time_created INTEGER, data TEXT)")
        conn.execute("INSERT INTO message VALUES ('m1', 'ses_k3_oc_1', 1, ?)", (json.dumps({"role": "assistant", "tokens": {"input": 10, "output": 5}}),))
        conn.execute(
            "INSERT INTO part VALUES ('p1', 'ses_k3_oc_1', 'm1', 1, ?)",
            (json.dumps({"type": "tool", "tool": "skill", "state": {"status": "completed", "input": {"name": "nginx-reverse-proxy-diagnostics"}}}),),
        )
        conn.execute(
            "INSERT INTO part VALUES ('p2', 'ses_k3_oc_1', 'm1', 2, ?)",
            (json.dumps({"type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": "/data/knowledge_teacher/candidate_experiences/INDEX.md"}}}),),
        )

    enriched = web_server.enrich_session_details(sid)
    assert enriched["knowledge_usage"]["measured"] is True
    assert enriched["knowledge_usage"]["skill_calls"] == ["nginx-reverse-proxy-diagnostics"]
    assert len(enriched["knowledge_usage"]["experience_reads"]) == 1
