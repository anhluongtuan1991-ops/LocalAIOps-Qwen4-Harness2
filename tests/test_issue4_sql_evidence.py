"""Unit tests for Issue #4 C3 SQL multi-resultset, typed NULL, TDS info & plan capture."""
from __future__ import annotations

import datetime
import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

from runtime.inventory import InventoryStore


def _setup_store(tmp_path: Path, proto: str, monkeypatch: pytest.MonkeyPatch) -> tuple[InventoryStore, str]:
    import json
    store = InventoryStore(tmp_path / "sessions.db", key_file=tmp_path / "key.bin")
    gid = store.upsert_group("LAB", environment="LAB")["id"]
    sid = store.create_or_update_system(group_id=gid, display_name="DB Lab", hostname="127.0.0.1")["id"]
    cid = store.create_or_update_credential(label=f"cred-{proto}", username="tester", secret_type="password", secret_value="pw")["id"]
    eid = store.create_or_update_endpoint(
        system_id=sid,
        display_name=proto,
        protocol=proto,
        address="127.0.0.1",
        port=1433 if proto == "SQL Server" else 5432,
        database_name="labdb",
        credential_id=cid,
    )["id"]
    pol_path = tmp_path / "sql_pilot_policy.json"
    pol_path.write_text(
        json.dumps(
            {
                "allowed_environments": ["LAB"],
                "allowed_endpoints": [eid],
                "allowed_databases": {eid: ["labdb"]},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("AIOPS_SQL_PILOT_POLICY", str(pol_path))
    return store, eid


def test_mssql_multi_resultset_typed_null_tds_messages_and_actual_plan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, eid = _setup_store(tmp_path, "SQL Server", monkeypatch)
    executed_sql: list[str] = []

    class FakeCursor:
        def __init__(self) -> None:
            self._sets = [
                {
                    "desc": [("id", int), ("label", str), ("amount", Decimal), ("dt", datetime.date)],
                    "rows": [(1, None, Decimal("123456789012345678.123456789"), datetime.date(2026, 12, 23))],
                    "msgs": [(object, types.SimpleNamespace(message="Table 'Orders'. Scan count 1, logical reads 42."))],
                },
                {
                    "desc": [("Microsoft SQL Server 2005 XML Showplan", str)],
                    "rows": [("<ShowPlanXML><Stmt1 /></ShowPlanXML>",)],
                    "msgs": [(object, types.SimpleNamespace(message="Table 'Orders'. Scan count 1, logical reads 42."))],
                },
                {
                    "desc": [("total_rows", int)],
                    "rows": [(99,)],
                    "msgs": [
                        (object, types.SimpleNamespace(message="Table 'Orders'. Scan count 1, logical reads 42.")),
                        (object, types.SimpleNamespace(message="SQL Server Execution Times:\n   CPU time = 15 ms, elapsed time = 20 ms.")),
                    ],
                },
                {
                    "desc": [("Microsoft SQL Server 2005 XML Showplan", str)],
                    "rows": [("<ShowPlanXML><Stmt2 /></ShowPlanXML>",)],
                    "msgs": [
                        (object, types.SimpleNamespace(message="Table 'Orders'. Scan count 1, logical reads 42.")),
                        (object, types.SimpleNamespace(message="Table 'Orders'. Scan count 1, logical reads 42.")),
                        (object, types.SimpleNamespace(message="SQL Server Execution Times:\n   CPU time = 15 ms, elapsed time = 20 ms.")),
                    ],
                },
            ]
            self._idx = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str) -> None:
            executed_sql.append(sql)

        @property
        def description(self):
            if 0 <= self._idx < len(self._sets):
                return self._sets[self._idx]["desc"]
            return None

        @property
        def messages(self):
            if self._sets:
                idx = min(self._idx, len(self._sets) - 1)
                return self._sets[idx]["msgs"]
            return []

        def fetchall(self):
            return self._sets[self._idx]["rows"]

        def nextset(self) -> bool:
            self._idx += 1
            return self._idx < len(self._sets)

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    fake_pytds = types.SimpleNamespace(connect=lambda **kwargs: FakeConn())
    monkeypatch.setitem(sys.modules, "pytds", fake_pytds)

    res = store.exec_db_read(eid, "SELECT 1", plan_mode="actual", stats_io_time=True)
    assert res["ok"] is True
    assert res["result_set_count"] == 2
    # Exact Decimal precision + typed NULL preserved (I4-06)
    assert res["result_sets"][0]["rows"][0] == [1, None, "123456789012345678.123456789", "2026-12-23"]
    assert res["result_sets"][1]["rows"][0] == [99]
    assert res["has_plan_xml"] is True
    assert res["plan_count"] == 2
    assert len(res["plans"]) == 2
    assert "<ShowPlanXML>" in res["plan_xml_preview"]
    assert res["plan_xml_path"] and Path(res["plan_xml_path"]).is_file()
    # Repeated identical messages from separate statements are preserved in order
    assert sum(1 for m in res["info_messages"] if "logical reads 42" in m) == 2
    assert any("CPU time = 15 ms" in m for m in res["info_messages"])
    # Verify session settings were turned OFF in finally
    assert any("SET STATISTICS XML OFF" in s for s in executed_sql)


def test_postgres_explain_analyze_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, eid = _setup_store(tmp_path, "PostgreSQL", monkeypatch)
    executed_sql: list[str] = []

    class FakePgCursor:
        description = [("QUERY PLAN", dict)]

        def execute(self, sql: str) -> None:
            executed_sql.append(sql)

        def fetchall(self):
            return [([{"Plan": {"Node Type": "Seq Scan", "Actual Total Time": 1.23}}],)]

    class FakePgConn:
        autocommit = False
        notices = ["NOTICE: test notice"]

        def cursor(self):
            return FakePgCursor()

        def rollback(self):
            pass

        def close(self):
            pass

    fake_pg8000 = types.SimpleNamespace(connect=lambda **kwargs: FakePgConn())
    monkeypatch.setitem(sys.modules, "pg8000", fake_pg8000)

    res = store.exec_db_read(eid, "SELECT * FROM t", plan_mode="actual")
    assert res["ok"] is True
    assert res["plan_mode"] == "actual"
    assert any(s.startswith("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) ") for s in executed_sql)
    assert res["plan_json"][0]["Plan"]["Node Type"] == "Seq Scan"
    assert res["info_messages"] == ["NOTICE: test notice"]


def test_procedural_sql_scope_allows_single_db_exec_in_write_and_blocks_cross_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    store, eid = _setup_store(tmp_path, "SQL Server", monkeypatch)

    class FakeCursor:
        description = [("ok", int)]
        messages = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql: str) -> None:
            pass

        def fetchall(self):
            return [(1,)]

        def nextset(self) -> bool:
            return False

    class FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    monkeypatch.setitem(sys.modules, "pytds", types.SimpleNamespace(connect=lambda **kwargs: FakeConn()))

    # db_read still blocks EXEC
    r_ro = store.exec_db_read(eid, "EXEC dbo.usp_test @Year=2025")
    assert r_ro["ok"] is False

    # db_write allows single-DB EXEC and CREATE OR ALTER PROCEDURE
    r_exec = store.exec_db_write(eid, "EXEC dbo.usp_test @Year=2025, @Month=6")
    assert r_exec["ok"] is True
    r_proc = store.exec_db_write(eid, "CREATE OR ALTER PROCEDURE dbo.usp_test AS BEGIN DECLARE @x INT = 1; SELECT @x; END")
    assert r_proc["ok"] is True

    # db_write still blocks cross-DB EXEC / USE / dynamic SQL
    r_cross = store.exec_db_write(eid, "EXEC OtherDB.dbo.usp_test")
    assert r_cross["ok"] is False and r_cross["error_code"] == "CROSS_DATABASE_BLOCKED"
    r_use = store.exec_db_write(eid, "USE master; EXEC dbo.usp_test")
    assert r_use["ok"] is False and r_use["error_code"] == "CROSS_DATABASE_BLOCKED"
    r_dyn = store.exec_db_write(eid, "EXEC('SELECT 1')")
    assert r_dyn["ok"] is False and r_dyn["error_code"] == "DB_SCOPE_UNVERIFIED"

