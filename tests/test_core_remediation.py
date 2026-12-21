"""Behavioral & negative tests for CORE-01 .. CORE-04 remediation."""
from __future__ import annotations

import concurrent.futures
import hashlib
import http.client
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from runtime import web_server
from runtime.crypto_store import KeyMissingError, encrypt_secret, ensure_key
from runtime.inventory import InventoryStore


class TestCoreRemediation(unittest.TestCase):
    def test_core01_path_isolation_blocks_sibling_traversal_encoded_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "workspace"
            sib = root / "workspace_secret"
            ws.mkdir()
            sib.mkdir()
            (ws / "ok.txt").write_text("VALID_OK", encoding="utf-8")
            (sib / "leak.txt").write_text("SECRET_SIBLING", encoding="utf-8")
            (root / "outside.txt").write_text("SECRET_OUTSIDE", encoding="utf-8")
            sym_link = ws / "sym_out.txt"
            sym_created = False
            try:
                sym_link.symlink_to(root / "outside.txt")
                sym_created = True
            except OSError:
                pass

            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    def _get(p: str):
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        c.request("GET", p)
                        r = c.getresponse()
                        body = r.read()
                        c.close()
                        return r.status, body

                    st, b = _get("/api/files/ok.txt")
                    self.assertEqual(st, 200)
                    self.assertEqual(b, b"VALID_OK")

                    for bad in (
                        "/api/files/../workspace_secret/leak.txt",
                        "/api/files/%2e%2e/workspace_secret/leak.txt",
                        "/api/files/../outside.txt",
                    ):
                        st_b, _ = _get(bad)
                        self.assertEqual(st_b, 404, f"Expected 404 for {bad}")

                    if sym_created:
                        st_s, _ = _get("/api/files/sym_out.txt")
                        self.assertEqual(st_s, 404)
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_core02_admin_boundary_and_connector_read_only_enforcement(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "data").mkdir(parents=True)
            inv = InventoryStore(root / "data" / "sessions.db", key_file=root / "fernet.key")
            gid = inv.upsert_group("LAB", environment="LAB")["id"]
            sid = inv.create_or_update_system(group_id=gid, display_name="LabSys", hostname="127.0.0.1")
            cred = inv.create_or_update_credential(label="c", username="u", secret_type="password", secret_value="pw")
            ep_http = inv.create_or_update_endpoint(system_id=sid["id"], display_name="H", protocol="HTTP", address="127.0.0.1", port=18080)
            ep_mssql = inv.create_or_update_endpoint(system_id=sid["id"], display_name="M", protocol="SQL Server", address="127.0.0.1", port=1433, credential_id=cred["id"])
            ep_ssh = inv.create_or_update_endpoint(system_id=sid["id"], display_name="S", protocol="SSH", address="127.0.0.1", port=2222, credential_id=cred["id"])
            ep_pg = inv.create_or_update_endpoint(system_id=sid["id"], display_name="P", protocol="PostgreSQL", address="127.0.0.1", port=5432, credential_id=cred["id"])

            # 1. Bypass forbidden
            res_byp = inv.exec_on_endpoint(ep_http["id"], "", _bypass_enabled_check=True)
            self.assertFalse(res_byp["ok"])
            self.assertEqual(res_byp["error_code"], "BYPASS_FORBIDDEN")

            # 2. HTTP mutation blocked in default read-only
            res_http_post = inv.exec_on_endpoint(ep_http["id"], "{}", http_method="POST")
            self.assertFalse(res_http_post["ok"])
            self.assertEqual(res_http_post["error_code"], "HTTP_MUTATION_BLOCKED")

            # 3. SQL Server sysadmin read-only unenforceable -> fail-closed
            res_ms = inv.exec_on_endpoint(ep_mssql["id"], "SELECT 1")
            self.assertFalse(res_ms["ok"])
            self.assertEqual(res_ms["error_code"], "WRITE_UNENFORCEABLE_ON_SYSADMIN")

            # 4. SSH blocked by default, and missing known_hosts fails closed even with allow_write=True
            res_ssh1 = inv.exec_on_endpoint(ep_ssh["id"], "id")
            self.assertFalse(res_ssh1["ok"])
            self.assertEqual(res_ssh1["error_code"], "SSH_EXEC_APPROVAL_REQUIRED")
            res_ssh2 = inv.exec_on_endpoint(ep_ssh["id"], "id", allow_write=True)
            self.assertFalse(res_ssh2["ok"])
            self.assertEqual(res_ssh2["error_code"], "HOST_KEY_VERIFICATION_FAILED")

            # 5. PostgreSQL enforces SET TRANSACTION READ ONLY & rollback
            import sys
            fake_cur = mock.MagicMock()
            fake_cur.description = [("x",)]
            fake_cur.fetchall.return_value = [(1,)]
            fake_conn = mock.MagicMock()
            fake_conn.cursor.return_value = fake_cur
            fake_pg = mock.MagicMock()
            fake_pg.connect.return_value = fake_conn
            with mock.patch.dict(sys.modules, {"pg8000": fake_pg}):
                res_pg = inv.exec_on_endpoint(ep_pg["id"], "SELECT 1")
            self.assertTrue(res_pg["ok"])
            self.assertTrue(res_pg["read_only_enforced"])
            self.assertFalse(fake_conn.autocommit)
            fake_cur.execute.assert_any_call("SET TRANSACTION READ ONLY")
            fake_conn.rollback.assert_called_once()

            # 6. HTTP admin token boundary on :18000
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "INVENTORY", inv), \
                 mock.patch.dict(os.environ, {"AIOPS_ADMIN_TOKEN": "tok_secret_99"}):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    c.request("POST", "/api/groups", body=b'{"name":"X"}', headers={"Content-Type": "application/json"})
                    self.assertEqual(c.getresponse().status, 403)
                    c.close()

                    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    c.request("GET", "/api/systems")
                    self.assertEqual(c.getresponse().status, 200)
                    c.close()
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_core03_missing_or_corrupt_master_key_fails_closed_without_overwrite(self) -> None:
        import contextlib
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            key_p = root / "fernet.key"
            inv = InventoryStore(root / "sessions.db", key_file=key_p)
            c1 = inv.create_or_update_credential(label="ktest", username="u", secret_type="password", secret_value="OrigSecret!1")
            # Record original ciphertext from DB
            with contextlib.closing(inv._conn()) as conn:
                orig_ct = conn.execute("SELECT encrypted_payload FROM credentials WHERE id=?", (c1["id"],)).fetchone()[0]

            # 1. Missing key file when encrypted secrets exist -> fail closed, key file NOT recreated
            key_p.unlink()
            with self.assertRaises(KeyMissingError):
                inv.create_or_update_credential(label="ktest2", username="u2", secret_type="password", secret_value="NewSecret!2")
            self.assertFalse(key_p.exists())
            with contextlib.closing(inv._conn()) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM credentials").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT encrypted_payload FROM credentials WHERE id=?", (c1["id"],)).fetchone()[0], orig_ct)

            # 2. Corrupt key file -> fail closed, corrupt bytes untouched
            key_p.write_bytes(b"NOT_A_VALID_FERNET_KEY")
            with self.assertRaises(KeyMissingError):
                inv.create_or_update_credential(label="ktest2", username="u2", secret_type="password", secret_value="NewSecret!2")
            self.assertEqual(key_p.read_bytes(), b"NOT_A_VALID_FERNET_KEY")

            # 3. Concurrent ensure_key on fresh path yields identical key_id
            fresh_key = root / "fresh.key"
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                ids = list(ex.map(lambda _: ensure_key(fresh_key, has_existing_secrets=False)[1], range(4)))
            self.assertEqual(len(set(ids)), 1)

    def test_core04_http_raw_streaming_over_2mb_and_quota_partial(self) -> None:
        payload_big = (b"A" * (2 * 1024 * 1024 + 50000)) + b"END_OVER_2MB_MARKER"

        class _BigHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *a):
                return

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload_big)))
                self.end_headers()
                self.wfile.write(payload_big)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _BigHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
                gid = inv.upsert_group("LAB", environment="LAB")["id"]
                sid = inv.create_or_update_system(group_id=gid, display_name="W", hostname="127.0.0.1")
                ep = inv.create_or_update_endpoint(system_id=sid["id"], display_name="Big", protocol="HTTP", address="127.0.0.1", port=port)

                # 1. Full >2 MiB preserved completely when within quota
                res_full = inv.exec_on_endpoint(ep["id"], "", max_raw_bytes=5 * 1024 * 1024)
                self.assertTrue(res_full["ok"])
                self.assertTrue(res_full["raw_complete"])
                self.assertFalse(res_full["raw_truncated"])
                self.assertEqual(res_full["raw_bytes"], len(payload_big))
                self.assertEqual(res_full["raw_sha256"], hashlib.sha256(payload_big).hexdigest())
                saved = Path(res_full["raw_output_path"]).read_bytes()
                self.assertEqual(saved, payload_big)
                self.assertIn("END_OVER_2MB_MARKER", res_full["preview"])

                # 2. Exceeding quota marks partial / incomplete honestly
                res_part = inv.exec_on_endpoint(ep["id"], "", max_raw_bytes=100_000)
                self.assertFalse(res_part["ok"])
                self.assertTrue(res_part["partial"])
                self.assertFalse(res_part["raw_complete"])
                self.assertTrue(res_part["raw_truncated"])
                self.assertEqual(res_part["raw_bytes"], 100_000)
                self.assertEqual(Path(res_part["raw_output_path"]).stat().st_size, 100_000)
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
