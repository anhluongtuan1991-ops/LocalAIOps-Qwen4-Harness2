"""Regression tests for BLACKBOX-20261223-CORE REMEDIATION (Workstreams A-E)."""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

from runtime.harness_adapter import configure_portal_opencode_permissions
from runtime.inventory import InventoryStore
from runtime.sql_safety import classify_sql_statement


def _make_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    store = InventoryStore(tmp_path / "sessions.db", key_file=tmp_path / "key.bin")
    gid = store.upsert_group("LAB", environment="LAB")["id"]
    sid = store.create_or_update_system(group_id=gid, display_name="Lab Host", hostname="127.0.0.1")["id"]
    cid = store.create_or_update_credential(label="lab-cred", username="sa", secret_type="password", secret_value="pw")["id"]
    ep_ssh = store.create_or_update_endpoint(
        system_id=sid, display_name="SSH", protocol="SSH", address="127.0.0.1", port=2222, credential_id=cid,
    )["id"]
    ep_pg = store.create_or_update_endpoint(
        system_id=sid, display_name="PG", protocol="PostgreSQL", address="127.0.0.1", port=5432, database_name="opslab_pg", credential_id=cid,
    )["id"]
    ep_ms = store.create_or_update_endpoint(
        system_id=sid, display_name="MSSQL", protocol="SQL Server", address="127.0.0.1", port=1433, database_name="OpsLabDB", credential_id=cid,
    )["id"]
    pol_path = tmp_path / "sql_pilot_policy.json"
    pol_path.write_text(
        json.dumps({
            "allowed_environments": ["LAB"],
            "allowed_endpoints": [ep_pg, ep_ms],
            "allowed_databases": {ep_pg: ["opslab_pg"], ep_ms: ["OpsLabDB"]},
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("AIOPS_SQL_PILOT_POLICY", str(pol_path))
    return store, ep_ssh, ep_pg, ep_ms


def test_ws_a_and_e_opencode_permissions_narrow_read_and_protect_shared_knowledge(tmp_path: Path) -> None:
    data_dir = tmp_path / "aiops"
    ws = data_dir / "workspace" / "portal_live"
    ws.mkdir(parents=True, exist_ok=True)
    (ws / "opencode.json").write_text(json.dumps({"agent": {"build": {"steps": 120}}}), encoding="utf-8")

    cfg_path = configure_portal_opencode_permissions(ws, data_dir)
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    ext = cfg["permission"]["external_directory"]
    assert ext["*"] == "ask"
    assert any("harness_library/aiops" in k and v == "allow" for k, v in ext.items())
    assert any("knowledge_teacher/candidate_experiences" in k and v == "allow" for k, v in ext.items())

    edit = cfg["permission"]["edit"]
    assert edit["*"] == "ask"
    assert edit["references/**"] == "deny"
    assert edit["memory/**"] == "deny"
    assert edit[".opencode/skills/**"] == "deny"
    assert edit["LongTermMEMORY.md"] == "deny"
    assert edit["AGENTS.md"] == "deny"
    assert edit["scratch/**"] == "allow"


def test_ws_b_ssh_not_sent_to_sql_error_and_db_read_blocks_all_mutations(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, ep_ssh, ep_pg, ep_ms = _make_store(tmp_path, monkeypatch)

    # SSH inspect must return is_sql_endpoint=False, NON_SQL_COMMAND (never "Protocol SSH is not a SQL endpoint")
    ins = store.inspect_sql_target(ep_ssh, "systemctl status nginx")
    assert ins["ok"] is True
    assert ins["is_sql_endpoint"] is False
    assert ins["protocol"] == "SSH"
    assert ins["operation_category"] == "NON_SQL_COMMAND"
    assert ins["reason"] is None

    # db_read must block mutations, SELECT INTO, EXEC, multi-statement, CTE DML, COPY
    for bad_pg in (
        "INSERT INTO incidents VALUES (1)",
        "WITH x AS (DELETE FROM incidents RETURNING *) SELECT * FROM x",
        "SELECT 1; DROP TABLE incidents",
        "COPY incidents TO '/tmp/out.csv'",
        "SELECT pg_sleep(10)",
    ):
        r = store.exec_db_read(ep_pg, bad_pg)
        assert r["ok"] is False and r["status"] == "BLOCKED", bad_pg

    for bad_ms in (
        "SELECT * INTO dbo.tmp_copy FROM dbo.Orders",
        "EXEC sp_who2",
        "SELECT 1; DELETE FROM dbo.Orders",
        "UPDATE dbo.Orders SET status='x'",
    ):
        r = store.exec_db_read(ep_ms, bad_ms)
        assert r["ok"] is False and r["status"] == "BLOCKED", bad_ms


def test_ws_c_single_resultset_no_duplicate_rows_in_db_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, _, ep_pg, ep_ms = _make_store(tmp_path, monkeypatch)

    class FakePgCur:
        description = [("id", int), ("name", str)]
        def execute(self, sql): pass
        def fetchall(self): return [(1, "alpha"), (2, "beta")]
    class FakePgConn:
        autocommit = False
        notices = []
        def cursor(self): return FakePgCur()
        def rollback(self): pass
        def close(self): pass
    monkeypatch.setitem(sys.modules, "pg8000", types.SimpleNamespace(connect=lambda **kw: FakePgConn()))

    res_pg = store.exec_db_read(ep_pg, "SELECT id, name FROM t")
    assert res_pg["ok"] is True
    assert res_pg["rows"] == [[1, "alpha"], [2, "beta"]]
    assert res_pg["result_set_count"] == 1
    assert "result_sets" not in res_pg  # zero duplicate rows!
    assert res_pg["ast_read_only_enforced"] is True
    assert res_pg["engine_read_only_enforced"] is True

    class FakeMsCur:
        description = [("ping", int)]
        messages = []
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def execute(self, sql): pass
        def fetchall(self): return [(1,)]
        def nextset(self): return False
    class FakeMsConn:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def cursor(self): return FakeMsCur()
    monkeypatch.setitem(sys.modules, "pytds", types.SimpleNamespace(connect=lambda **kw: FakeMsConn()))

    res_ms = store.exec_db_read(ep_ms, "SELECT 1 AS ping")
    assert res_ms["ok"] is True
    assert res_ms["rows"] == [[1]]
    assert res_ms["result_set_count"] == 1
    assert "result_sets" not in res_ms  # zero duplicate rows!
    assert res_ms["ast_read_only_enforced"] is True
    assert res_ms["engine_read_only_enforced"] is False
