import json
import tempfile
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from runtime import web_server
from runtime.harness_adapter import configure_portal_opencode_permissions
from runtime.knowledge_sync import _strip_exact_generated_pointer_lines


class TestNativePermissionsAndMetadata(unittest.TestCase):
    def _rand(self, prefix: str) -> str:
        return f"{prefix}_{uuid.uuid4().hex[:8]}"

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

            # B. configure_portal_opencode_permissions preserves scalar "deny" on edit/external_directory & explicit ask/deny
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

    def test_pending_permissions_preserves_model_metadata_and_tool_trace(self) -> None:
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
