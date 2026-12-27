import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from runtime import web_server


class TestChatStatusAndTelemetryContract(unittest.TestCase):
    def test_collect_admin_status_busy_retry_pending_idle_and_unknown(self) -> None:
        scenarios = [
            (
                {"ses_1": {"type": "busy"}, "ses_2": {"type": "retry"}, "ses_3": {"type": "idle"}},
                [],
                "busy",
                2,
                0,
                3,
            ),
            (
                {"ses_1": {"type": "idle"}},
                [{"id": "per_1", "sessionID": "ses_1", "permission": "bash", "patterns": ["ls"], "metadata": {"description": "Check files"}, "tool": {"messageID": "m1", "callID": "c1"}}],
                "pending_interaction",
                0,
                1,
                1,
            ),
            (
                {"ses_1": {"type": "idle"}},
                [],
                "idle",
                0,
                0,
                1,
            ),
        ]

        for statuses, perms, exp_chat_st, exp_busy, exp_perm, exp_total_st in scenarios:
            class _MockOC(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    if self.path.startswith("/global/health"):
                        body = json.dumps({"healthy": True}).encode()
                    elif self.path.startswith("/permission"):
                        body = json.dumps(perms).encode()
                    elif self.path.startswith("/session/status"):
                        body = json.dumps(statuses).encode()
                    else:
                        body = b"{}"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOC)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                orig_urlopen = web_server.urllib.request.urlopen

                def _redir(url, *a, **kw):
                    if isinstance(url, str) and "127.0.0.1:4096" in url:
                        url = url.replace("127.0.0.1:4096", f"127.0.0.1:{port}")
                    return orig_urlopen(url, *a, **kw)

                with mock.patch.object(web_server.urllib.request, "urlopen", side_effect=_redir), mock.patch.object(
                    web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
                ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": 3}):
                    st = web_server.collect_admin_status()

                self.assertEqual(st["ai_chat_status"], exp_chat_st)
                self.assertEqual(st["chat_busy_count"], exp_busy)
                self.assertEqual(st["opencode_pending_permissions"]["count"], exp_perm)
                self.assertEqual(st["opencode_session_statuses"]["count"], exp_total_st)
                self.assertEqual(st["opencode_scope"], "portal_live")
                self.assertEqual(st["lock_status"], "idle")
                self.assertEqual(st["status"], "idle")
                self.assertEqual(st["parallel"], 3)
                self.assertTrue(st["checked_at"].endswith("Z"))
            finally:
                srv.shutdown()
                srv.server_close()

        # When OpenCode is unreachable, counts MUST be None and ai_chat_status MUST be "unknown" (never 0 / "idle")
        with mock.patch.object(web_server.urllib.request, "urlopen", side_effect=OSError("down")), mock.patch.object(
            web_server, "get_active_model", side_effect=OSError("down")
        ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": None}):
            st_down = web_server.collect_admin_status()
        self.assertEqual(st_down["ai_chat_status"], "unknown")
        self.assertIsNone(st_down["chat_busy_count"])
        self.assertIsNone(st_down["opencode_pending_permissions"]["count"])
        self.assertIsNone(st_down["parallel"])
        self.assertEqual(st_down["lock_status"], "degraded")
        self.assertEqual(st_down["status"], "degraded")

        # F01a: Partial failure: /session/status returns {} (chat_busy_count=0), /permission raises OSError -> ai_chat_status MUST be "unknown"
        class _MockOCPartialPermFail(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/global/health"):
                    body = json.dumps({"healthy": True}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path.startswith("/session/status"):
                    body = b"{}"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(500)
                    self.end_headers()

        srv_pf = ThreadingHTTPServer(("127.0.0.1", 0), _MockOCPartialPermFail)
        port_pf = srv_pf.server_address[1]
        threading.Thread(target=srv_pf.serve_forever, daemon=True).start()
        try:
            orig_urlopen = web_server.urllib.request.urlopen

            def _redir_pf(url, *a, **kw):
                if isinstance(url, str) and "127.0.0.1:4096" in url:
                    if "/permission" in url:
                        raise OSError("permission endpoint down")
                    url = url.replace("127.0.0.1:4096", f"127.0.0.1:{port_pf}")
                return orig_urlopen(url, *a, **kw)

            with mock.patch.object(web_server.urllib.request, "urlopen", side_effect=_redir_pf), mock.patch.object(
                web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
            ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": 3}):
                st_pf = web_server.collect_admin_status()
            self.assertEqual(st_pf["chat_busy_count"], 0)
            self.assertEqual(st_pf["opencode_pending_permissions"]["status"], "unknown")
            self.assertIsNone(st_pf["opencode_pending_permissions"]["count"])
            self.assertEqual(st_pf["ai_chat_status"], "unknown")
        finally:
            srv_pf.shutdown()
            srv_pf.server_close()

        # F01b: Unknown session status type (e.g. {"ses_x": {"type": "weird"}}) MUST NOT assert "idle"
        class _MockOCUnknownType(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path.startswith("/global/health"):
                    body = json.dumps({"healthy": True}).encode()
                elif self.path.startswith("/permission"):
                    body = b"[]"
                elif self.path.startswith("/session/status"):
                    body = json.dumps({"ses_x": {"type": "weird_state"}}).encode()
                else:
                    body = b"{}"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv_ut = ThreadingHTTPServer(("127.0.0.1", 0), _MockOCUnknownType)
        port_ut = srv_ut.server_address[1]
        threading.Thread(target=srv_ut.serve_forever, daemon=True).start()
        try:
            orig_urlopen = web_server.urllib.request.urlopen

            def _redir_ut(url, *a, **kw):
                if isinstance(url, str) and "127.0.0.1:4096" in url:
                    url = url.replace("127.0.0.1:4096", f"127.0.0.1:{port_ut}")
                return orig_urlopen(url, *a, **kw)

            with mock.patch.object(web_server.urllib.request, "urlopen", side_effect=_redir_ut), mock.patch.object(
                web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
            ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": 3}):
                st_ut = web_server.collect_admin_status()
            self.assertEqual(st_ut["chat_busy_count"], 0)
            self.assertEqual(st_ut["opencode_pending_permissions"]["count"], 0)
            self.assertEqual(st_ut["ai_chat_status"], "unknown")
        finally:
            srv_ut.shutdown()
            srv_ut.server_close()

    def test_collect_telemetry_slots_freshness_unknown_and_scope(self) -> None:
        now = time.time()
        # 1. Test 0/1/2/3 running & queued slots from Strata native /metrics + fresh timestamp
        for running, queued in ((0, 0), (1, 0), (2, 1), (3, 2)):
            sample = {
                "source": "strata_native_metrics",
                "time": now - 1.0,
                "engine": {"model": "qwen4-35b-a3b-compact"},
                "live": {"state": "generating" if running else "idle", "phase": "decode" if running else "idle", "parallel": 3, "running": running, "queued": queued, "tok_s": 24.5},
            }
            with mock.patch.object(web_server, "collect_strata_native_metrics", return_value=sample), mock.patch.object(
                web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
            ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": 3}), mock.patch.object(
                web_server.subprocess, "check_output", return_value="0, RTX 5000, 1000, 32768, 55, 40, 80.0, 4, 16\n"
            ):
                tel = web_server.collect_telemetry(use_cache=False)
            self.assertEqual(tel["telemetry_scope"], "global_engine")
            self.assertFalse(tel["session_correlation_supported"])
            self.assertFalse(tel["metrics_stale"])
            self.assertEqual(tel["metrics_status"], "ok")
            self.assertEqual(tel["strata_metrics"]["live"]["running"], running)
            self.assertEqual(tel["strata_metrics"]["live"]["queued"], queued)

        # 2. Stale metrics (>15s old) -> metrics_stale=True, metrics_status="stale"
        stale_sample = {"source": "strata_native_metrics", "time": now - 30.0, "live": {"running": 1, "queued": 0}}
        with mock.patch.object(web_server, "collect_strata_native_metrics", return_value=stale_sample), mock.patch.object(
            web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
        ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": None}), mock.patch.object(
            web_server.subprocess, "check_output", side_effect=OSError("no nvidia-smi")
        ):
            tel_stale = web_server.collect_telemetry(use_cache=False)
        self.assertTrue(tel_stale["metrics_stale"])
        self.assertEqual(tel_stale["metrics_status"], "stale")
        self.assertIsNone(tel_stale["parallel"])

        # 3. Missing metrics when Strata /v1/models OK -> metrics_unavailable; when Strata down -> strata_down
        with mock.patch.object(web_server, "collect_strata_native_metrics", return_value=None), mock.patch.object(
            web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
        ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": None}), mock.patch.object(
            web_server.subprocess, "check_output", side_effect=OSError("no nvidia-smi")
        ):
            tel_unavail = web_server.collect_telemetry(use_cache=False)
        self.assertEqual(tel_unavail["metrics_status"], "metrics_unavailable")
        self.assertFalse(tel_unavail["metrics_available"])

        # F02: Missing/unusable native source_time with available metrics -> metrics_available=True, metrics_stale=None, metrics_status="freshness_unknown"
        no_time_sample = {"source": "strata_native_metrics", "time": None, "live": {"running": 1, "queued": 0}}
        with mock.patch.object(web_server, "collect_strata_native_metrics", return_value=no_time_sample), mock.patch.object(
            web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"
        ), mock.patch.object(web_server, "_detect_strata_runtime_config", return_value={"parallel": 3}), mock.patch.object(
            web_server.subprocess, "check_output", side_effect=OSError("no nvidia-smi")
        ):
            tel_notime = web_server.collect_telemetry(use_cache=False)
        self.assertTrue(tel_notime["metrics_available"])
        self.assertIsNone(tel_notime["source_time"])
        self.assertIsNone(tel_notime["metrics_stale"])
        self.assertEqual(tel_notime["metrics_status"], "freshness_unknown")

    def test_persisted_native_message_reconciliation_on_sse_drop(self) -> None:
        # Simulate UI recovering a turn when SSE missed the final event via native persisted /session/<id>/message
        ws_dir = "/data/aiops-qwen4/workspace/portal_live"
        for finish_val in ("stop", "error", "abort"):
            sid = f"ses_reconcile_{finish_val}"
            other_sid = "ses_other_isolation"
            persisted_by_sid = {
                sid: [{"info": {"id": "m2", "sessionID": sid, "role": "assistant", "finish": finish_val}, "parts": [{"type": "text", "text": f"Final persisted ({finish_val})"}]}],
                other_sid: [{"info": {"id": "m9", "sessionID": other_sid, "role": "assistant", "finish": "stop"}, "parts": [{"type": "text", "text": "OTHER_SECRET"}]}],
            }

            class _MockOCMsg(BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    if f"/session/{sid}/message" in self.path and "directory=" in self.path:
                        body = json.dumps(persisted_by_sid[sid]).encode()
                    elif self.path.startswith("/session/status"):
                        body = json.dumps({sid: {"type": "idle"}}).encode()
                    elif self.path.startswith("/permission"):
                        body = b"[]"
                    else:
                        body = b"[]"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

            srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockOCMsg)
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                import urllib.parse, urllib.request
                q_ws = urllib.parse.quote(ws_dir, safe="")
                msgs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/session/{sid}/message?directory={q_ws}").read())
                self.assertEqual(len(msgs), 1)
                self.assertEqual(msgs[0]["info"]["sessionID"], sid)
                self.assertEqual(msgs[0]["info"]["finish"], finish_val)
                self.assertNotIn("OTHER_SECRET", json.dumps(msgs))
            finally:
                srv.shutdown()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
