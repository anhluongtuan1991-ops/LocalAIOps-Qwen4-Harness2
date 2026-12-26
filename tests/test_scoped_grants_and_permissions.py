import http.client
import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from runtime import web_server
from runtime.harness_adapter import configure_portal_opencode_permissions
from runtime.inventory import InventoryStore
from runtime.knowledge_sync import _strip_exact_generated_pointer_lines


class TestScopedGrantsAndPermissions(unittest.TestCase):
    def _rand(self, prefix: str) -> str:
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

    def test_scoped_grants_lifecycle_across_targets_and_restarts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "inventory.db"
            policy_path = root / "sql_pilot_policy.json"
            db_name = self._rand("db")
            other_db = self._rand("otherdb")
            grp_in = self._rand("grp_in")
            grp_out = self._rand("grp_out")

            # Seed systems and endpoints in two groups + a PRODUCTION system
            store = InventoryStore(db_path, key_file=root / "fernet.key")
            g_in = store.upsert_group(grp_in, environment="DEV")
            g_out = store.upsert_group(grp_out, environment="DEV")
            g_prod = store.upsert_group(self._rand("grp_prod"), environment="Production")

            cred = store.create_or_update_credential(label=self._rand("cred"), username="sa", secret_type="password", secret_value="pw")
            sys_a = store.create_or_update_system(group_id=g_in["id"], display_name=self._rand("sysA"), hostname="127.0.0.1")
            sys_b = store.create_or_update_system(group_id=g_in["id"], display_name=self._rand("sysB"), hostname="127.0.0.2")
            sys_c = store.create_or_update_system(group_id=g_out["id"], display_name=self._rand("sysC"), hostname="127.0.0.3")
            sys_p = store.create_or_update_system(group_id=g_prod["id"], display_name=self._rand("sysP"), hostname="127.0.0.4")

            ep_a = store.create_or_update_endpoint(system_id=sys_a["id"], display_name="A-SQL", protocol="SQL Server", address="127.0.0.1", port=1433, database_name=db_name, credential_id=cred["id"])
            ep_b = store.create_or_update_endpoint(system_id=sys_b["id"], display_name="B-SQL", protocol="SQL Server", address="127.0.0.2", port=1433, database_name=db_name, credential_id=cred["id"])
            ep_c = store.create_or_update_endpoint(system_id=sys_c["id"], display_name="C-SQL", protocol="SQL Server", address="127.0.0.3", port=1433, database_name=db_name, credential_id=cred["id"])
            ep_p = store.create_or_update_endpoint(system_id=sys_p["id"], display_name="P-SQL", protocol="SQL Server", address="127.0.0.4", port=1433, database_name=db_name, credential_id=cred["id"])

            policy_path.write_text(
                json.dumps(
                    {
                        "allowed_environments": ["LAB", "DEV"],
                        "allowed_endpoints": [ep_a["id"], ep_b["id"], ep_c["id"]],
                        "allowed_databases": {
                            ep_a["id"]: [db_name],
                            ep_b["id"]: [db_name],
                            ep_c["id"]: [db_name],
                        },
                        "deny_environments": ["Production", "PROD"],
                    }
                ),
                encoding="utf-8",
            )

            fake_cur = mock.MagicMock()
            fake_cur.description = [("affected",)]
            fake_cur.fetchall.return_value = [(1,)]
            fake_cur.nextset.return_value = False
            fake_conn = mock.MagicMock()
            fake_conn.__enter__.return_value = fake_conn
            fake_conn.cursor.return_value.__enter__.return_value = fake_cur
            fake_pytds = mock.MagicMock()
            fake_pytds.connect.return_value = fake_conn

            with mock.patch.dict(os.environ, {"AIOPS_SQL_PILOT_POLICY": str(policy_path)}), mock.patch.dict("sys.modules", {"pytds": fake_pytds}):
                # 1. Read executes with 0 grant/popup
                r_read = store.exec_db_read(ep_a["id"], "SELECT 1 AS ok")
                self.assertTrue(r_read["ok"], msg=r_read)

                # 2. Without grant, require_grant=True blocks write ("once" not granted)
                w_no_grant = store.exec_db_write(ep_a["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True)
                self.assertFalse(w_no_grant["ok"])
                self.assertEqual(w_no_grant["error_code"], "SCOPED_GRANT_REQUIRED")

                # 3. Create reusable group grant for grp_in (WRITE_DML on db_name)
                grant = store.create_scoped_grant(
                    capability="db_write",
                    group_ids=[g_in["id"]],
                    allowed_databases=[db_name],
                    allowed_operations=["WRITE_DML"],
                    reason="Owner reusable pilot grant",
                )
                self.assertTrue(grant["is_active"])

                # 4. Target A and Target B both succeed without new prompt
                w_a = store.exec_db_write(ep_a["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True)
                self.assertTrue(w_a["ok"], msg=w_a)
                self.assertEqual(w_a["grant_id"], grant["id"])

                # Simulate new session / server restart via fresh InventoryStore instance
                restarted_store = InventoryStore(db_path, key_file=root / "fernet.key")
                w_b = restarted_store.exec_db_write(ep_b["id"], f"UPDATE {db_name}.dbo.t SET x = 2 WHERE id = 1", require_grant=True)
                self.assertTrue(w_b["ok"], msg=w_b)
                self.assertEqual(w_b["grant_id"], grant["id"])

                # 5. Out-of-scope Target C (different group) is blocked
                w_c = restarted_store.exec_db_write(ep_c["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True)
                self.assertFalse(w_c["ok"])
                self.assertEqual(w_c["error_code"], "SCOPED_GRANT_REQUIRED")

                # 6. DDL is blocked even with active WRITE_DML grant
                w_ddl = restarted_store.exec_db_write(ep_a["id"], f"CREATE TABLE {db_name}.dbo.rogue(id INT)", require_grant=True)
                self.assertFalse(w_ddl["ok"])
                self.assertEqual(w_ddl["error_code"], "GRANT_OPERATION_NOT_ALLOWED")

                # 7. Cross-DB is blocked
                w_xdb = restarted_store.exec_db_write(ep_a["id"], f"INSERT INTO {other_db}.dbo.t VALUES (1)", require_grant=True)
                self.assertFalse(w_xdb["ok"])
                self.assertIn(w_xdb["error_code"], ("CROSS_DATABASE_BLOCKED", "GRANT_DATABASE_NOT_ALLOWED"))

                # 8. PRODUCTION endpoint is NEVER widened even if a grant explicitly references it
                prod_grant = restarted_store.create_scoped_grant(
                    capability="db_write",
                    endpoint_ids=[ep_p["id"]],
                    group_ids=[g_prod["id"]],
                    allowed_databases=[db_name],
                    allowed_operations=["WRITE_DML"],
                )
                self.assertTrue(prod_grant["is_active"])
                w_prod = restarted_store.exec_db_write(ep_p["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True)
                self.assertFalse(w_prod["ok"])
                self.assertEqual(w_prod["error_code"], "WRITE_NOT_ALLOWED_ON_ENDPOINT")

                # 9. Revoked grant blocks Target A
                rev = restarted_store.revoke_scoped_grant(grant["id"])
                self.assertTrue(rev["ok"])
                w_rev = restarted_store.exec_db_write(ep_a["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True)
                self.assertFalse(w_rev["ok"])
                self.assertEqual(w_rev["error_code"], "GRANT_REVOKED")

                # 10. Expired grant blocks Target A
                exp_grant = restarted_store.create_scoped_grant(
                    capability="db_write",
                    endpoint_ids=[ep_a["id"]],
                    allowed_databases=[db_name],
                    allowed_operations=["WRITE_DML"],
                    expires_at=time.time() - 10.0,
                )
                self.assertFalse(exp_grant["is_active"])
                w_exp = restarted_store.exec_db_write(ep_a["id"], f"INSERT INTO {db_name}.dbo.t VALUES (1)", require_grant=True, grant_id=exp_grant["id"])
                self.assertFalse(w_exp["ok"])
                self.assertEqual(w_exp["error_code"], "GRANT_EXPIRED")

                # 11. Wildcard global grants are rejected
                with self.assertRaises(ValueError):
                    restarted_store.create_scoped_grant(capability="db_write", group_ids=["*"], allowed_databases=[db_name])
                with self.assertRaises(ValueError):
                    restarted_store.create_scoped_grant(capability="db_write")

    def test_permission_sync_preserves_scalar_wildcard_agent_override_and_rejects_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data_dir = root / "data"
            portal_ws = root / "portal_ws"
            eval_ws = root / "eval_ws"
            data_dir.mkdir()
            portal_ws.mkdir()
            eval_ws.mkdir()

            # A. configure_portal_opencode_permissions preserves scalar root "deny" / "ask"
            for scalar in ("deny", "ask"):
                ws_s = root / f"ws_{scalar}"
                ws_s.mkdir()
                (ws_s / "opencode.json").write_text(json.dumps({"permission": scalar}), encoding="utf-8")
                configure_portal_opencode_permissions(ws_s, data_dir)
                out_cfg = json.loads((ws_s / "opencode.json").read_text(encoding="utf-8"))
                self.assertEqual(out_cfg["permission"], scalar)

            # B. configure_portal_opencode_permissions preserves scalar "deny" on edit/external_directory & explicit deny on scratch/*
            ws_sub = root / "ws_sub"
            ws_sub.mkdir()
            (ws_sub / "opencode.json").write_text(
                json.dumps({"permission": {"edit": "deny", "external_directory": "deny", "db_read": "ask"}}),
                encoding="utf-8",
            )
            configure_portal_opencode_permissions(ws_sub, data_dir)
            out_sub = json.loads((ws_sub / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(out_sub["permission"]["edit"], "deny")
            self.assertEqual(out_sub["permission"]["external_directory"], "deny")
            self.assertEqual(out_sub["permission"]["db_read"], "ask")

            # C. _sync_eval_workspace_opencode_config never mutates existing permission or copies agent.build.permission
            portal_cfg = {
                "$schema": "https://opencode.ai/config.json",
                "provider": {"strata": {"options": {"baseURL": "http://127.0.0.1:8080/v1"}}},
                "experimental": {"hook": True},
                "permission": {"bash": {"*": "allow"}, "db_read": "allow"},
                "agent": {
                    "build": {
                        "prompt": "NEW_PROMPT_V2",
                        "steps": 40,
                        "permission": {"bash": {"*": "allow"}},
                    }
                },
            }
            (portal_ws / "opencode.json").write_text(json.dumps(portal_cfg), encoding="utf-8")

            existing_eval_perm = {
                "bash": {"*": "ask", "rm -rf /*": "deny"},
                "edit": "deny",
                "db_read": "ask",
            }
            existing_agent_perm = {"bash": {"*": "deny"}}
            (eval_ws / "opencode.json").write_text(
                json.dumps(
                    {
                        "permission": existing_eval_perm,
                        "agent": {"build": {"prompt": "OLD", "steps": 10, "permission": existing_agent_perm}},
                    }
                ),
                encoding="utf-8",
            )
            web_server._sync_eval_workspace_opencode_config(eval_ws, portal_ws / "opencode.json")
            synced = json.loads((eval_ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(synced["permission"], existing_eval_perm)
            self.assertEqual(synced["agent"]["build"]["permission"], existing_agent_perm)
            self.assertEqual(synced["agent"]["build"]["prompt"], "NEW_PROMPT_V2")
            self.assertEqual(synced["agent"]["build"]["steps"], 40)

            # D. Corrupt eval_ws/opencode.json raises ValueError and is NOT overwritten
            corrupt_txt = "{not valid json"
            (eval_ws / "opencode.json").write_text(corrupt_txt, encoding="utf-8")
            with self.assertRaises(ValueError):
                web_server._sync_eval_workspace_opencode_config(eval_ws, portal_ws / "opencode.json")
            self.assertEqual((eval_ws / "opencode.json").read_text(encoding="utf-8"), corrupt_txt)

    def test_owner_suffix_retention_and_multipass_idempotence(self) -> None:
        suffix = f"OWNER_NOTE_{self._rand('keep')}"
        sec = "\n".join(
            [
                "# EXPERIENCE LIBRARY (ON-DEMAND)",
                "Khi gặp tác vụ mới hoặc sự cố phức tạp, có thể chủ động đọc `harness_library/aiops/INDEX.md` để tra cứu kinh nghiệm thực chiến đã kiểm chứng theo nhóm tác vụ.",
                f"Khi gặp tác vụ mới hoặc sự cố phức tạp, có thể chủ động đọc custom/path.md — {suffix}",
                f"Tham khảo thêm hồ sơ thực chiến ứng viên tại internal/runbook.md — {suffix}",
            ]
        )
        pass1 = _strip_exact_generated_pointer_lines(sec)
        self.assertIsNotNone(pass1)
        pass2 = _strip_exact_generated_pointer_lines(pass1 or "")
        self.assertEqual(pass1, pass2)
        self.assertIn(suffix, pass2 or "")
        self.assertNotIn("harness_library/aiops/INDEX.md", pass2 or "")

    def test_http_grants_api_contract(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "inventory.db"
            tmp_inv = InventoryStore(db_path, key_file=Path(td) / "fernet.key")
            grp = tmp_inv.upsert_group(self._rand("grp_api"), environment="DEV")

            def _req(port: int, method: str, req_path: str, body: str | None = None) -> tuple[int, dict]:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    hdrs = {"Content-Type": "application/json"} if body is not None else {}
                    c.request(method, req_path, body=body, headers=hdrs)
                    r = c.getresponse()
                    return r.status, json.loads(r.read().decode("utf-8"))
                finally:
                    c.close()

            with mock.patch.object(web_server, "INVENTORY", tmp_inv), mock.patch.object(
                web_server, "_is_admin_mutation_allowed", return_value=(True, 200, {})
            ):
                srv = web_server.ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    payload = json.dumps(
                        {
                            "capability": "db_write",
                            "group_ids": [grp["id"]],
                            "allowed_databases": ["master"],
                            "allowed_operations": ["WRITE_DML"],
                            "reason": "API contract test",
                        }
                    )
                    st, created = _req(port, "POST", "/api/grants", payload)
                    self.assertEqual(st, 200)
                    self.assertTrue(created["ok"])
                    gid = created["grant"]["id"]

                    st_l, listed = _req(port, "GET", "/api/grants?active_only=1")
                    self.assertEqual(st_l, 200)
                    self.assertEqual(listed["contract_version"], "v1")
                    self.assertEqual(len(listed["grants"]), 1)
                    self.assertEqual(listed["grants"][0]["id"], gid)

                    st_r, revoked = _req(port, "POST", f"/api/grants/{gid}/revoke", "{}")
                    self.assertEqual(st_r, 200)
                    self.assertTrue(revoked["ok"])

                    st_e, listed_after = _req(port, "GET", "/api/grants?active_only=1")
                    self.assertEqual(st_e, 200)
                    self.assertEqual(listed_after["count"], 0)
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_pending_permissions_preserves_model_metadata_and_tool_trace(self) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        rnd = self._rand("perm")
        reason_txt = f"Cap nhat bang tam {rnd} de doi chieu ton dong; khong anh huong bang chinh."
        mock_items = [
            {
                "id": f"per_{rnd}_1",
                "sessionID": f"ses_{rnd}",
                "permission": "bash",
                "patterns": ["python3 -m runtime.inventory exec-rw ep_1 \"INSERT INTO dbo._tmp VALUES (1)\""],
                "always": ["python3 -m runtime.inventory exec-rw ep_1 *"],
                "metadata": {"description": reason_txt},
                "tool": {"messageID": f"msg_{rnd}", "callID": f"call_{rnd}"},
            },
            {
                "id": f"per_{rnd}_2",
                "sessionID": f"ses_{rnd}",
                "permission": "bash",
                "patterns": ["ls -la"],
                "always": [],
                "tool": {"messageID": f"msg_{rnd}_2", "callID": f"call_{rnd}_2"},
            },
        ]

        class _MockOCPerm(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/global/health"):
                    body = json.dumps({"healthy": True}).encode("utf-8")
                elif self.path.startswith("/permission"):
                    body = json.dumps(mock_items).encode("utf-8")
                else:
                    body = json.dumps({}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOCPerm)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            orig_urlopen = web_server.urllib.request.urlopen

            def _redir_urlopen(url, *args, **kwargs):
                if isinstance(url, str) and "127.0.0.1:4096" in url:
                    url = url.replace("127.0.0.1:4096", f"127.0.0.1:{port}")
                return orig_urlopen(url, *args, **kwargs)

            with mock.patch.object(web_server.urllib.request, "urlopen", side_effect=_redir_urlopen):
                status = web_server.collect_admin_status()
            items = status["opencode_pending_permissions"]["items"]
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0]["metadata"].get("description"), reason_txt)
            self.assertEqual(items[0]["tool"], {"messageID": f"msg_{rnd}", "callID": f"call_{rnd}"})
            self.assertEqual(items[0]["always"], ["python3 -m runtime.inventory exec-rw ep_1 *"])
            # Missing metadata must stay empty rather than fabricated
            self.assertEqual(items[1]["metadata"], {})
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
