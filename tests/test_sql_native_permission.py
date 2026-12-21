"""Tests for AST SQL safety classifier, db_read/db_write policy, and negative matrix."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from runtime.inventory import InventoryStore
from runtime.sql_safety import classify_sql_statement


class TestSqlNativePermission(unittest.TestCase):
    def test_ast_safe_reads_and_no_false_positives(self) -> None:
        safe_tsql = [
            "SELECT 1",
            "SELECT name, state_desc, is_read_only FROM sys.databases ORDER BY database_id",
            "WITH cte AS (SELECT database_id, name FROM sys.databases) SELECT * FROM cte",
            "SELECT d.name, mf.size FROM sys.master_files mf JOIN sys.databases d ON mf.database_id = d.database_id",
            "SELECT r.session_id, t.text FROM sys.dm_exec_requests r CROSS APPLY sys.dm_exec_sql_text(r.sql_handle) t",
            "SELECT 'UPDATE and DROP in string literal are safe' AS note",
            "-- DROP TABLE users;\nSELECT 'comment ignored' AS ok",
            "SELECT TOP 5 DB_NAME() AS db, SERVERPROPERTY('ProductVersion') AS ver",
        ]
        for q in safe_tsql:
            res = classify_sql_statement(q, "SQL Server")
            self.assertTrue(res["is_safe_read"], f"Expected safe read for: {q} -> {res}")
            self.assertEqual(res["operation_category"], "READ_SELECT")

        safe_pg = [
            "SELECT current_database(), pg_is_in_recovery()",
            "WITH t AS (SELECT tablename FROM pg_tables WHERE schemaname = 'public') SELECT count(*) FROM t",
        ]
        for q in safe_pg:
            res = classify_sql_statement(q, "PostgreSQL")
            self.assertTrue(res["is_safe_read"], f"Expected safe PG read for: {q} -> {res}")

    def test_ast_blocks_all_negative_matrix_vectors(self) -> None:
        unsafe_tsql = [
            "",
            "   ",
            "SELECT 1; DROP TABLE users;",
            "SELECT * INTO dbo.backup_tbl FROM sys.databases",
            "INSERT INTO dbo.t(a) VALUES (1)",
            "UPDATE dbo.t SET a = 2 WHERE id = 1",
            "DELETE FROM dbo.t WHERE id = 1",
            "DROP TABLE dbo.t",
            "TRUNCATE TABLE dbo.t",
            "EXEC xp_cmdshell 'whoami'",
            "EXECUTE sp_configure 'show advanced options', 1",
            "WITH c AS (SELECT 1 AS x) INSERT INTO dbo.t(a) SELECT x FROM c",
            "SELECT * FROM OPENROWSET('SQLNCLI', 'Server=x;', 'SELECT 1')",
            "SELECT * FROM LinkedSrv.OtherDB.dbo.Users",
            "SELECT * FROM dbo.t WITH (UPDLOCK)",
            "SELECT xp_cmdshell('id')",
            "SELECT 1 FROM",  # malformed
            "sElEcT 1; /* multi */ uPdAtE dbo.t SET a=1",
            "SELECT * FROM OtherDatabase.dbo.QA_Test",
            "SELECT dbo.my_custom_fn(1)",
        ]
        for q in unsafe_tsql:
            res = classify_sql_statement(q, "SQL Server", allowed_databases=["master"])
            self.assertFalse(res["is_safe_read"], f"Expected UNSAFE for T-SQL: {q!r} -> {res}")

        # Allowed 3-part within explicit allowed_databases
        res_3p_ok = classify_sql_statement("SELECT TOP 1 name FROM master.sys.databases", "SQL Server", allowed_databases=["master"])
        self.assertTrue(res_3p_ok["is_safe_read"])

        unsafe_pg = [
            "SELECT pg_sleep(5)",
            "SELECT * FROM dblink('host=1.2.3.4', 'SELECT 1') AS t(a int)",
            "SELECT pg_read_file('/etc/passwd')",
            "COPY users TO '/tmp/out.csv'",
            "SELECT public.now()",
        ]
        for q in unsafe_pg:
            res = classify_sql_statement(q, "PostgreSQL")
            self.assertFalse(res["is_safe_read"], f"Expected UNSAFE for PG: {q!r} -> {res}")

    def test_exec_db_read_policy_and_driver_spy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
            g_dev = inv.upsert_group("HINNODEV", environment="DEV")["id"]
            g_prod = inv.upsert_group("Production", environment="Production")["id"]
            c = inv.create_or_update_credential(label="dev_u", username="sa", secret_type="password", secret_value="pw")
            s_dev = inv.create_or_update_system(group_id=g_dev, display_name="DEV", hostname="127.0.0.1")["id"]
            s_prod = inv.create_or_update_system(group_id=g_prod, display_name="PROD", hostname="127.0.0.2")["id"]
            s_dis = inv.create_or_update_system(group_id=g_dev, display_name="DIS", hostname="127.0.0.3", enabled=False)["id"]
            ep_dev = inv.create_or_update_endpoint(system_id=s_dev, display_name="DEV-SQL", protocol="SQL Server", address="127.0.0.1", port=1485, database_name="master", credential_id=c["id"])
            ep_dev_unlisted = inv.create_or_update_endpoint(system_id=s_dev, display_name="DEV-UNLISTED", protocol="SQL Server", address="127.0.0.1", port=1486, database_name="master", credential_id=c["id"])
            ep_prod = inv.create_or_update_endpoint(system_id=s_prod, display_name="PROD-SQL", protocol="SQL Server", address="127.0.0.2", port=1433, database_name="prod", credential_id=c["id"])
            ep_dis = inv.create_or_update_endpoint(system_id=s_dis, display_name="DIS-SQL", protocol="SQL Server", address="127.0.0.3", port=1433, database_name="master", credential_id=c["id"])

            pol_file = root / "sql_pilot_policy.json"
            pol_file.write_text(json.dumps({
                "allowed_environments": ["LAB", "DEV"],
                "allowed_endpoints": [ep_dev["id"]],
                "allowed_databases": {ep_dev["id"]: ["master"]},
                "deny_environments": ["Production", "PROD"],
            }), encoding="utf-8")

            fake_cur = mock.MagicMock()
            fake_cur.description = [("x",)]
            fake_cur.fetchall.return_value = [(1,)]
            fake_conn = mock.MagicMock()
            fake_conn.__enter__.return_value = fake_conn
            fake_conn.cursor.return_value.__enter__.return_value = fake_cur
            fake_pytds = mock.MagicMock()
            fake_pytds.connect.return_value = fake_conn

            with mock.patch.dict("os.environ", {"AIOPS_SQL_PILOT_POLICY": str(pol_file)}), \
                 mock.patch.dict(sys.modules, {"pytds": fake_pytds}):
                # 1. Safe read on DEV allowed -> driver called
                r_ok = inv.exec_db_read(ep_dev["id"], "SELECT 1")
                self.assertTrue(r_ok["ok"])
                self.assertTrue(r_ok["ast_read_verified"])
                self.assertEqual(fake_pytds.connect.call_count, 1)

                # 2. Unsafe write/batch/DROP/cross-DB in exec_db_read -> BLOCKED BEFORE driver connect!
                for bad in ("INSERT INTO t VALUES (1)", "SELECT 1; DROP TABLE t", "SELECT * INTO #t FROM sys.databases", "SELECT * FROM OtherDB.dbo.Secret"):
                    r_bad = inv.exec_db_read(ep_dev["id"], bad)
                    self.assertFalse(r_bad["ok"])
                    self.assertEqual(r_bad["error_code"], "UNSAFE_OR_WRITE_SQL_BLOCKED")
                self.assertEqual(fake_pytds.connect.call_count, 1)  # driver NOT called on any blocked query

                # 3. Unlisted DEV, PROD & disabled endpoints blocked in both exec_db_read and exec_db_write
                r_unlisted = inv.exec_db_read(ep_dev_unlisted["id"], "SELECT 1")
                self.assertFalse(r_unlisted["ok"])
                self.assertEqual(r_unlisted["error_code"], "READ_NOT_ALLOWED_ON_ENDPOINT")
                r_prod = inv.exec_db_read(ep_prod["id"], "SELECT 1")
                self.assertFalse(r_prod["ok"])
                self.assertEqual(r_prod["error_code"], "READ_NOT_ALLOWED_ON_ENDPOINT")
                r_dis = inv.exec_db_read(ep_dis["id"], "SELECT 1")
                self.assertFalse(r_dis["ok"])
                self.assertEqual(r_dis["error_code"], "ENDPOINT_NOT_FOUND_OR_DISABLED")

                w_unlisted = inv.exec_db_write(ep_dev_unlisted["id"], "INSERT INTO t VALUES (1)")
                self.assertFalse(w_unlisted["ok"])
                self.assertEqual(w_unlisted["error_code"], "WRITE_NOT_ALLOWED_ON_ENDPOINT")
                w_prod = inv.exec_db_write(ep_prod["id"], "INSERT INTO t VALUES (1)")
                self.assertFalse(w_prod["ok"])
                self.assertEqual(w_prod["error_code"], "WRITE_NOT_ALLOWED_ON_ENDPOINT")
                self.assertEqual(fake_pytds.connect.call_count, 1)

            # 4. Missing or malformed policy file -> FAIL CLOSED
            with mock.patch.dict("os.environ", {"AIOPS_SQL_PILOT_POLICY": str(root / "missing_policy.json")}), \
                 mock.patch.dict(sys.modules, {"pytds": fake_pytds}):
                r_miss = inv.exec_db_read(ep_dev["id"], "SELECT 1")
                self.assertFalse(r_miss["ok"])
                self.assertEqual(r_miss["error_code"], "READ_NOT_ALLOWED_ON_ENDPOINT")

            bad_pol = root / "bad_policy.json"
            bad_pol.write_text("{NOT_JSON", encoding="utf-8")
            with mock.patch.dict("os.environ", {"AIOPS_SQL_PILOT_POLICY": str(bad_pol)}), \
                 mock.patch.dict(sys.modules, {"pytds": fake_pytds}):
                r_mal = inv.exec_db_read(ep_dev["id"], "SELECT 1")
                self.assertFalse(r_mal["ok"])
                self.assertEqual(r_mal["error_code"], "READ_NOT_ALLOWED_ON_ENDPOINT")

                # 4. inspect_sql_target returns accurate metadata for db_write popup
                meta = inv.inspect_sql_target(ep_dev["id"], "INSERT INTO dbo.test(a) VALUES (1)")
                self.assertTrue(meta["ok"])
                self.assertEqual(meta["endpoint_name"], "DEV-SQL")
                self.assertEqual(meta["database"], "master")
                self.assertEqual(meta["operation_category"], "WRITE_DML")


if __name__ == "__main__":
    unittest.main()
