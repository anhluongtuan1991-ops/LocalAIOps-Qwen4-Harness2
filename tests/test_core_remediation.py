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
from runtime.crypto_store import KeyMissingError, encrypt_secret, ensure_key, rotate_key
from runtime.harness_adapter import build_opencode_agents_md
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

            # 3. SQL Server SELECT executes (with mocked pytds) and reports read_only_enforced=False
            import sys
            fake_ms_cur = mock.MagicMock()
            fake_ms_cur.description = [("ver",)]
            fake_ms_cur.fetchall.return_value = [("SQL2022",)]
            fake_ms_conn = mock.MagicMock()
            fake_ms_conn.__enter__.return_value = fake_ms_conn
            fake_ms_conn.cursor.return_value.__enter__.return_value = fake_ms_cur
            fake_pytds = mock.MagicMock()
            fake_pytds.connect.return_value = fake_ms_conn
            with mock.patch.dict(sys.modules, {"pytds": fake_pytds}):
                res_ms = inv.exec_on_endpoint(ep_mssql["id"], "SELECT @@VERSION")
            self.assertTrue(res_ms["ok"])
            self.assertFalse(res_ms["read_only_enforced"])

            # 4. SSH check_endpoint distinguishes missing known_hosts vs real TCP UNREACHABLE, and exec fails closed without known_hosts
            chk_no_kh = inv.check_endpoint(ep_ssh["id"])
            self.assertEqual(chk_no_kh["status"], "HOST_KEY_VERIFICATION_FAILED")
            res_ssh2 = inv.exec_on_endpoint(ep_ssh["id"], "id")
            self.assertFalse(res_ssh2["ok"])
            self.assertEqual(res_ssh2["error_code"], "HOST_KEY_VERIFICATION_FAILED")
            kh_file = root / "ssh_known_hosts"
            kh_file.write_text("127.0.0.1 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIExample\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"AIOPS_SSH_KNOWN_HOSTS": str(kh_file)}):
                # Closed high port -> real TCP UNREACHABLE
                ep_ssh_closed = inv.create_or_update_endpoint(system_id=sid["id"], display_name="S2", protocol="SSH", address="127.0.0.1", port=1, credential_id=cred["id"])
                chk_closed = inv.check_endpoint(ep_ssh_closed["id"])
                self.assertEqual(chk_closed["status"], "UNREACHABLE")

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

            # 6. HTTP admin token boundary on :18000 (missing token outside exclusive MUST fail-closed 403)
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "INVENTORY", inv):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    with mock.patch.dict(os.environ, {"AIOPS_ADMIN_TOKEN": ""}):
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        c.request("POST", "/api/groups", body=b'{"name":"X"}', headers={"Content-Type": "application/json"})
                        r_unset = c.getresponse()
                        self.assertEqual(r_unset.status, 403)
                        self.assertEqual(json.loads(r_unset.read())["error"], "admin_token_not_configured")
                        c.close()

                    with mock.patch.dict(os.environ, {"AIOPS_ADMIN_TOKEN": "tok_secret_99"}):
                        for bad_hdr in ({}, {"X-Admin-Token": ""}, {"X-Admin-Token": "wrong_tok"}):
                            hdrs = {"Content-Type": "application/json", **bad_hdr}
                            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                            c.request("POST", "/api/groups", body=b'{"name":"X"}', headers=hdrs)
                            self.assertEqual(c.getresponse().status, 403)
                            c.close()

                        # Valid token works even when chat_live_exclusive.flag is active
                        (root / "data" / "chat_live_exclusive.flag").write_text("1", encoding="utf-8")
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        c.request("POST", "/api/groups", body=b'{"name":"OwnerGroup"}', headers={"Content-Type": "application/json", "X-Admin-Token": "tok_secret_99"})
                        self.assertEqual(c.getresponse().status, 200)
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

            # 2b. Well-formed WRONG Fernet key -> fail closed on key_id/ciphertext identity mismatch
            from cryptography.fernet import Fernet
            wrong_key = Fernet.generate_key()
            key_p.write_bytes(wrong_key)
            with self.assertRaises(KeyMissingError):
                inv.create_or_update_credential(label="ktest2", username="u2", secret_type="password", secret_value="NewSecret!2")
            self.assertEqual(key_p.read_bytes(), wrong_key)
            with contextlib.closing(inv._conn()) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM credentials").fetchone()[0], 1)
                self.assertEqual(conn.execute("SELECT encrypted_payload FROM credentials WHERE id=?", (c1["id"],)).fetchone()[0], orig_ct)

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


    def test_core04_non_utf8_binary_exact_bytes_and_premature_eof(self) -> None:
        non_utf8 = bytes([0xFF, 0xFE, 0x80]) * 5667 + b"\xFF\xFE"
        self.assertEqual(len(non_utf8), 17003)

        class _EdgeHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *a):
                return

            def do_GET(self):
                if self.path == "/bin":
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(non_utf8)))
                    self.end_headers()
                    self.wfile.write(non_utf8)
                elif self.path == "/premature":
                    self.send_response(200)
                    self.send_header("Content-Length", "18003")
                    self.end_headers()
                    self.wfile.write(b"X" * 17003)
                elif self.path == "/chunked_short":
                    self.send_response(200)
                    self.send_header("Content-Length", "5000")
                    self.end_headers()
                    self.wfile.write(b"A" * 2000)
                    self.wfile.flush()
                    self.wfile.write(b"B" * 3000)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _EdgeHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
                gid = inv.upsert_group("LAB", environment="LAB")["id"]
                sid = inv.create_or_update_system(group_id=gid, display_name="W", hostname="127.0.0.1")
                ep_bin = inv.create_or_update_endpoint(system_id=sid["id"], display_name="Bin", protocol="HTTP", address="127.0.0.1", port=port, default_path="/bin")
                ep_eof = inv.create_or_update_endpoint(system_id=sid["id"], display_name="Eof", protocol="HTTP", address="127.0.0.1", port=port, default_path="/premature")
                ep_short = inv.create_or_update_endpoint(system_id=sid["id"], display_name="Short", protocol="HTTP", address="127.0.0.1", port=port, default_path="/chunked_short")

                # 1. Non-UTF8 17,003 bytes preserved byte-for-byte with matching SHA-256
                r_bin = inv.exec_on_endpoint(ep_bin["id"], "", max_raw_bytes=100_000)
                self.assertTrue(r_bin["ok"])
                self.assertTrue(r_bin["raw_complete"])
                self.assertEqual(r_bin["raw_bytes"], 17003)
                self.assertEqual(r_bin["raw_sha256"], hashlib.sha256(non_utf8).hexdigest())
                saved_bytes = Path(r_bin["raw_output_path"]).read_bytes()
                self.assertEqual(len(saved_bytes), 17003)
                self.assertEqual(saved_bytes, non_utf8)

                # 2. Premature EOF (Content-Length 18,003 vs 17,003 received) -> ok=False, partial=True
                r_eof = inv.exec_on_endpoint(ep_eof["id"], "", max_raw_bytes=100_000)
                self.assertFalse(r_eof["ok"])
                self.assertTrue(r_eof["partial"])
                self.assertFalse(r_eof["raw_complete"])
                self.assertTrue(r_eof["premature_eof"])
                self.assertEqual(r_eof["expected_bytes"], 18003)
                self.assertEqual(r_eof["raw_bytes"], 17003)
                self.assertEqual(Path(r_eof["raw_output_path"]).stat().st_size, 17003)

                # 3. Short multi-flush read completes cleanly
                r_short = inv.exec_on_endpoint(ep_short["id"], "", max_raw_bytes=100_000)
                self.assertTrue(r_short["ok"])
                self.assertTrue(r_short["raw_complete"])
                self.assertEqual(r_short["raw_bytes"], 5000)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_agents_md_cleans_placeholders_and_points_to_library(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            staging = root / "harness_active"
            staging.mkdir()
            (staging / "systemprompt.md").write_text("Role: AIOps\nWS={workspace}\n{env_summary}", encoding="utf-8")
            lib_idx = root / "harness_library" / "aiops" / "INDEX.md"
            lib_idx.parent.mkdir(parents=True)
            lib_idx.write_text("# Library", encoding="utf-8")
            inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
            agents = build_opencode_agents_md(staging, inventory=inv)
            self.assertNotIn("{env_summary}", agents)
            self.assertNotIn("{workspace}", agents)
            self.assertIn("INDEX.md", agents)

    def test_strata_native_metrics_redacted_get_only(self) -> None:
        reqs_12 = [{"id": f"r{i}", "time": float(100 + (12 - i)), "prompt_tokens": 100 + i, "reused": 90, "secret_prompt": "DROP_ME"} for i in range(12)]
        fake_strata_payload = {
            "engine": {"model": "qwen4-35b-a3b-compact", "version": "0.1.84", "extra_engine_secret": "DROP_ME", "nested_bad": {"a": "DROP_ME"}},
            "live": {"state": "idle", "queued": 0, "raw_prompt_buf": "DROP_ME"},
            "conversation_cache": {"enabled": True, "budget_mib": 24576, "slots": 12, "parked": 4, "evictions": 0, "secret_cache_key": "DROP_ME"},
            "totals": {"requests": 5, "reused": 1000, "extra_total": "DROP_ME"},
            "hardware": {"gpu_temp": 35, "gpu_util": 0, "host_secret": "DROP_ME"},
            "hardware_static": {"gpu_name": "NVIDIA GeForce RTX 2070 SUPER", "gpu_count": 1, "cpu_name": "Xeon", "cores": 28, "extra_hw": {"x": "DROP_ME"}},
            "requests": reqs_12,
            "history": {"gpu_util": [0, 12.5, "DROP_ME"], "tok_s": [0.0, 42.1], "evil_key": [1, 2]},
            "time": 123456.0,
            "raw_control": "DROP_ME",
        }
        fake_resp = mock.MagicMock()
        fake_resp.read.return_value = json.dumps(fake_strata_payload).encode("utf-8")
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.__exit__.return_value = False
        with mock.patch("urllib.request.urlopen", return_value=fake_resp):
            srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", "/api/monitor/metrics")
                r = c.getresponse()
                body = json.loads(r.read().decode("utf-8"))
                c.close()
                self.assertEqual(r.status, 200)
                self.assertEqual(body["source"], "strata_native_metrics")
                self.assertNotIn("DROP_ME", json.dumps(body))
                self.assertEqual(body["engine"]["model"], "qwen4-35b-a3b-compact")
                self.assertNotIn("nested_bad", body["engine"])
                self.assertEqual(body["hardware_static"]["gpu_name"], "NVIDIA GeForce RTX 2070 SUPER")
                self.assertEqual(body["hardware_static"]["gpu_count"], 1)
                self.assertEqual(len(body["requests"]), 10)
                self.assertEqual(body["requests"][0]["time"], 103.0)
                self.assertEqual(body["history"]["gpu_util"], [0, 12.5])
                self.assertNotIn("evil_key", body["history"])

                c2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c2.request("POST", "/api/monitor/metrics", body=b"{}")
                self.assertEqual(c2.getresponse().status, 404)
                c2.close()
            finally:
                srv.shutdown()
                srv.server_close()

        # When Strata /v1/models is up but /metrics is unavailable, metrics_available MUST be False
        with mock.patch.object(web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"), \
             mock.patch.object(web_server, "collect_strata_native_metrics", return_value=None):
            tel = web_server.collect_telemetry()
            self.assertTrue(tel["strata_ok"])
            self.assertFalse(tel["metrics_available"])
            self.assertEqual(tel["metrics_status"], "metrics_unavailable")

        with tempfile.TemporaryDirectory() as td_st:
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", Path(td_st)), \
                 mock.patch.dict(os.environ, {"AIOPS_ADMIN_TOKEN": ""}):
                st = web_server.collect_admin_status()
                self.assertFalse(st["owner_ingress_verified"])
            sec_dir = Path(td_st) / "secrets"
            sec_dir.mkdir(parents=True)
            (sec_dir / "admin.token").write_text("tok_test_123\n", encoding="utf-8")
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", Path(td_st)):
                # Token file alone MUST NOT fake owner_ingress_verified=True without verified request headers
                st_no_hdr = web_server.collect_admin_status()
                self.assertFalse(st_no_hdr["owner_ingress_verified"])
                st_bad = web_server.collect_admin_status(headers={"X-Admin-Token": "wrong"})
                self.assertFalse(st_bad["owner_ingress_verified"])
                st2 = web_server.collect_admin_status(headers={"X-Admin-Token": "tok_test_123"})
                self.assertTrue(st2["owner_ingress_verified"])
                self.assertIn(st2["status"], ("idle", "degraded", "busy"))

    def test_inventory_http_crud_validation_and_masking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "data").mkdir(parents=True)
            inv = InventoryStore(root / "data" / "sessions.db", key_file=root / "fernet.key")
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "INVENTORY", inv), \
                 mock.patch.dict(os.environ, {"AIOPS_ADMIN_TOKEN": "owner_tok_42"}):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    def _post(path, payload, hdrs=None):
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        h = {"Content-Type": "application/json", **(hdrs or {})}
                        c.request("POST", path, body=json.dumps(payload).encode("utf-8"), headers=h)
                        r = c.getresponse()
                        b = json.loads(r.read().decode("utf-8"))
                        c.close()
                        return r.status, b

                    auth = {"X-Admin-Token": "owner_tok_42"}
                    # Cross-origin rejected
                    st_co, b_co = _post("/api/groups", {"name": "G1"}, {**auth, "Origin": "https://evil.example"})
                    self.assertEqual(st_co, 403)
                    self.assertEqual(b_co["error"], "cross_origin_forbidden")

                    # Create group, cred, system (default disabled), endpoint (default disabled)
                    st_g, g = _post("/api/groups", {"name": "LabGroup", "environment": "LAB"}, auth)
                    self.assertEqual(st_g, 200)
                    st_c, cred = _post("/api/credentials", {"label": "c_ro", "username": "ro_user", "secret_type": "password", "secret_value": "SuperSecret!99"}, auth)
                    self.assertEqual(st_c, 200)
                    self.assertEqual(cred["secret_masked"], "********")
                    self.assertNotIn("SuperSecret!99", json.dumps(cred))

                    st_s, sys_d = _post("/api/systems", {"group_id": g["id"], "display_name": "Web01", "hostname": "10.0.0.1", "aliases": ["w1"], "tags": ["nginx"]}, auth)
                    self.assertEqual(st_s, 200)
                    self.assertFalse(sys_d["enabled"])  # Default disabled for AI

                    st_e, ep_d = _post("/api/endpoints", {"system_id": sys_d["id"], "display_name": "HTTP", "protocol": "HTTP", "address": "10.0.0.1", "port": 8080, "credential_id": cred["id"]}, auth)
                    self.assertEqual(st_e, 200)
                    self.assertFalse(ep_d["enabled"])

                    # Disabled excluded from AI inventory
                    self.assertEqual(inv.list_systems(enabled_only=True), [])
                    self.assertFalse(inv.resolve_target("w1")["ok"])

                    # Update preserves omitted aliases/tags/enabled/credential_id
                    st_su, sys_u = _post("/api/systems", {"id": sys_d["id"], "group_id": g["id"], "display_name": "Web01-New", "hostname": "10.0.0.1"}, auth)
                    self.assertEqual(st_su, 200)
                    self.assertEqual(sys_u["aliases"], ["w1"])
                    self.assertEqual(sys_u["tags"], ["nginx"])
                    self.assertFalse(sys_u["enabled"])

                    st_eu, ep_u = _post("/api/endpoints", {"id": ep_d["id"], "system_id": sys_d["id"], "display_name": "HTTP-New", "protocol": "HTTP", "address": "10.0.0.1", "port": 8081}, auth)
                    self.assertEqual(st_eu, 200)
                    self.assertEqual(ep_u["credential_id"], cred["id"])

                    # Validation errors include {"error", "message"}
                    st_bad_port, b_bad_port = _post("/api/endpoints", {"system_id": sys_d["id"], "display_name": "Bad", "protocol": "HTTP", "address": "10.0.0.1", "port": 70000}, auth)
                    self.assertEqual(st_bad_port, 400)
                    self.assertIn("message", b_bad_port)
                    st_bad_grp, b_bad_grp = _post("/api/systems", {"group_id": "grp_missing", "display_name": "Bad", "hostname": "10.0.0.2"}, auth)
                    self.assertEqual(st_bad_grp, 400)
                    self.assertIn("message", b_bad_grp)

                    # /api/admin/* POST route aliases + check returning full InventoryEndpoint + masked_preview
                    st_ag, ag = _post("/api/admin/groups", {"name": "AdminGrp", "environment": "LAB", "description": "d"}, auth)
                    self.assertEqual(st_ag, 200)
                    st_ac, ac = _post("/api/admin/credentials", {"label": "c_adm", "username": "u_adm", "secret_type": "password", "secret_value": "Sec!123"}, auth)
                    self.assertEqual(st_ac, 200)
                    self.assertEqual(ac["masked_preview"], "********")
                    self.assertNotIn("Sec!123", json.dumps(ac))
                    st_as, asys = _post("/api/admin/systems", {"group_id": ag["id"], "display_name": "AdmSys", "hostname": "127.0.0.1", "enabled": False}, auth)
                    self.assertEqual(st_as, 200)
                    st_ae, aep = _post("/api/admin/endpoints", {"system_id": asys["id"], "display_name": "AdmEP", "protocol": "HTTP", "address": "127.0.0.1", "port": 1, "enabled": False}, auth)
                    self.assertEqual(st_ae, 200)
                    st_chk, achk = _post(f"/api/admin/endpoints/{aep['id']}/check", {}, auth)
                    self.assertEqual(st_chk, 200)
                    self.assertEqual(achk["id"], aep["id"])
                    self.assertIn("last_check_status", achk)
                    self.assertIn("last_check_detail", achk)

                    # Unauthenticated /api/admin/groups fails closed with 403 {"error", "message"}
                    st_unauth, b_unauth = _post("/api/admin/groups", {"name": "NoAuth"})
                    self.assertEqual(st_unauth, 403)
                    self.assertIn("message", b_unauth)
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_harness_library_file_readonly_and_traversal_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "data").mkdir(parents=True)
            exp_dir = root / "harness_library" / "aiops" / "harnesses" / "ses_051a9acd7181"
            exp_dir.mkdir(parents=True)
            (root / "harness_library" / "aiops" / "INDEX.md").write_text("# Index\n", encoding="utf-8")
            (exp_dir / "EXPERIENCE.md").write_text("# ses_051a9acd7181\nLesson body\n", encoding="utf-8")
            (root / "secrets").mkdir(parents=True)
            (root / "secrets" / "admin.token").write_text("SECRET_TOK\n", encoding="utf-8")

            inv = InventoryStore(root / "data" / "sessions.db", key_file=root / "fernet.key")
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "INVENTORY", inv):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    def _get(url_path):
                        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                        c.request("GET", url_path)
                        r = c.getresponse()
                        return r.status, json.loads(r.read().decode("utf-8"))

                    st1, b1 = _get("/api/harness/file?session_id=ses_051a9acd7181")
                    self.assertEqual(st1, 200)
                    self.assertIn("Lesson body", b1["content"])
                    self.assertEqual(b1["rel_path"], "harnesses/ses_051a9acd7181/EXPERIENCE.md")

                    st2, b2 = _get("/api/harness/file?rel_path=harness_library/aiops/INDEX.md")
                    self.assertEqual(st2, 200)
                    self.assertEqual(b2["content"].strip(), "# Index")

                    st_t1, _ = _get("/api/harness/file?session_id=../secrets")
                    self.assertEqual(st_t1, 403)
                    st_t2, _ = _get("/api/harness/file?rel_path=../../secrets/admin.token")
                    self.assertEqual(st_t2, 403)
                    st_miss, _ = _get("/api/harness/file?session_id=ses_missing")
                    self.assertEqual(st_miss, 404)
                finally:
                    srv.shutdown()
                    srv.server_close()

    def test_session_details_enriched_from_opencode_db_readonly(self) -> None:
        import contextlib
        import sqlite3
        from runtime.agent_loop import SessionStore
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "data").mkdir(parents=True)
            oc_dir = root / "workspace" / "portal_live" / ".ocdata" / "opencode"
            oc_dir.mkdir(parents=True)
            oc_db = oc_dir / "opencode-local.db"
            with contextlib.closing(sqlite3.connect(oc_db)) as c:
                c.execute("CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT, time_created INTEGER, data TEXT)")
                c.execute("CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT, session_id TEXT, time_created INTEGER, data TEXT)")
                c.execute(
                    "INSERT INTO message VALUES (?, ?, ?, ?)",
                    ("m1", "ses_oc_1", 1, json.dumps({"role": "assistant", "tokens": {"input": 100, "output": 50, "reasoning": 200, "cache": {"read": 900}}})),
                )
                c.execute(
                    "INSERT INTO part VALUES (?, ?, ?, ?, ?)",
                    ("p1", "m1", "ses_oc_1", 1, json.dumps({"type": "tool", "tool": "db_read", "state": {"status": "completed", "input": {"sql": "SELECT 1"}, "output": "ok"}})),
                )
                c.execute(
                    "INSERT INTO part VALUES (?, ?, ?, ?, ?)",
                    ("p2", "m1", "ses_oc_1", 2, json.dumps({"type": "text", "text": "Done"})),
                )
                c.commit()

            store = SessionStore(root / "data" / "sessions.db")
            ses = store.create_session("t")
            store.set_oc_session_id(ses["id"], "ses_oc_1")
            inv = InventoryStore(root / "data" / "sessions.db", key_file=root / "fernet.key")
            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "STORE", store), \
                 mock.patch.object(web_server, "INVENTORY", inv):
                res = web_server.enrich_session_details(ses["id"])
                self.assertTrue(res["telemetry_synced"])
                self.assertEqual(res["tokens"], {"input": 100, "cache_read": 900, "output": 50, "reasoning": 200})
                self.assertEqual(len(res["tool_calls"]), 1)
                self.assertEqual(res["tool_calls"][0]["tool"], "db_read")
                self.assertEqual(len(res["parts"]), 2)


if __name__ == "__main__":
    unittest.main()
