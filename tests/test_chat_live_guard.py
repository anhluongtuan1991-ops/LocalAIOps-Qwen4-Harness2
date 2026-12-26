"""Tests for reversible CHAT_LIVE_EXCLUSIVE guard and /api/status contract."""
from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from runtime import web_server
from runtime.agent_loop import SessionStore


class TestChatLiveGuard(unittest.TestCase):
    def test_exclusive_flag_holds_old_chat_and_ppc_while_preserving_reads(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "data").mkdir(parents=True)
            flag = root / "data" / "chat_live_exclusive.flag"
            flag.write_text("enabled_for_chat_live_8443\n", encoding="utf-8")
            store = SessionStore(root / "data" / "sessions.db")
            sid = store.create_session("Guard Test")["id"]

            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "CHAT_LIVE_FLAG", flag), \
                 mock.patch.object(web_server, "STORE", store), \
                 mock.patch.object(web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"):
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    # 1. GET /api/status returns 200 with chat_live_exclusive=True
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", "/api/status")
                    r = conn.getresponse()
                    self.assertEqual(r.status, 200)
                    st = json.loads(r.read().decode("utf-8"))
                    self.assertTrue(st["chat_live_exclusive"])
                    self.assertEqual(st["mode"], "chat_live_exclusive")
                    self.assertEqual(st["parallel"], 1)
                    conn.close()

                    # 2. GET /api/sessions still works (200)
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", "/api/sessions")
                    self.assertEqual(conn.getresponse().status, 200)
                    conn.close()

                    # 3. POST /api/sessions/{sid}/chat is blocked (409 CHAT_LIVE_EXCLUSIVE)
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", f"/api/sessions/{sid}/chat", body=b'{"message":"hi"}', headers={"Content-Type": "application/json"})
                    r = conn.getresponse()
                    self.assertEqual(r.status, 409)
                    body = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(body["error_code"], "CHAT_LIVE_EXCLUSIVE")
                    conn.close()

                    # 4. POST /api/harness/improve is blocked (409 CHAT_LIVE_EXCLUSIVE)
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("POST", "/api/harness/improve", body=b'{"prompt":"hi"}', headers={"Content-Type": "application/json"})
                    r = conn.getresponse()
                    self.assertEqual(r.status, 409)
                    body = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(body["error_code"], "CHAT_LIVE_EXCLUSIVE")
                    conn.close()

                    # 5. Rollback: removing flag restores normal mode
                    flag.unlink()
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    conn.request("GET", "/api/status")
                    st2 = json.loads(conn.getresponse().read().decode("utf-8"))
                    self.assertFalse(st2["chat_live_exclusive"])
                    self.assertEqual(st2["mode"], "normal")
                    conn.close()
                finally:
                    srv.shutdown()
                    srv.server_close()


if __name__ == "__main__":
    unittest.main()
