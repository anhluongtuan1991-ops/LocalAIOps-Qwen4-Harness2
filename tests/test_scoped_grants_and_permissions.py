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

            # E. QA Case 1: Root wildcard {"*": "deny"} MUST NOT be overridden by db_read/ssh_read/edit allows
            ws_wc = root / "ws_wc_deny"
            ws_wc.mkdir()
            (ws_wc / "opencode.json").write_text(json.dumps({"permission": {"*": "deny"}}), encoding="utf-8")
            configure_portal_opencode_permissions(ws_wc, data_dir)
            out_wc = json.loads((ws_wc / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(out_wc["permission"], {"*": "deny"})

            # F. QA Case 2: Exact ordered pairs preserved on existing workspaces (both deny->allow exception and allow->deny exception)
            import fnmatch
            def _eval_oc(rules: dict, target: str) -> str:
                matched = "ask"
                for pat, act in rules.items():
                    if fnmatch.fnmatchcase(target, pat):
                        matched = act
                return matched

            # F1: deny -> allow exception ("scratch/*": "deny", "scratch/ok.txt": "allow") MUST stay ALLOW for scratch/ok.txt
            ws_exc_allow = root / "ws_exc_allow"
            ws_exc_allow.mkdir()
            orig_allow_exc = [("scratch/*", "deny"), ("scratch/ok.txt", "allow")]
            (ws_exc_allow / "opencode.json").write_text(
                json.dumps({"permission": {"edit": dict(orig_allow_exc)}}),
                encoding="utf-8",
            )
            configure_portal_opencode_permissions(ws_exc_allow, data_dir)
            out_exc_allow = json.loads((ws_exc_allow / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(list(out_exc_allow["permission"]["edit"].items()), orig_allow_exc)
            self.assertEqual(_eval_oc(out_exc_allow["permission"]["edit"], "scratch/ok.txt"), "allow")
            self.assertEqual(_eval_oc(out_exc_allow["permission"]["edit"], "scratch/other.txt"), "deny")

            # F2: allow -> deny exception ("scratch/*": "allow", "scratch/private.txt": "deny") MUST stay DENY for scratch/private.txt
            ws_exact = root / "ws_exact_deny"
            ws_exact.mkdir()
            orig_deny_exc = [("scratch/*", "allow"), ("scratch/private.txt", "deny")]
            (ws_exact / "opencode.json").write_text(
                json.dumps({"permission": {"edit": dict(orig_deny_exc)}}),
                encoding="utf-8",
            )
            configure_portal_opencode_permissions(ws_exact, data_dir)
            out_exact = json.loads((ws_exact / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(list(out_exact["permission"]["edit"].items()), orig_deny_exc)
            self.assertEqual(_eval_oc(out_exact["permission"]["edit"], "scratch/private.txt"), "deny")
            self.assertEqual(_eval_oc(out_exact["permission"]["edit"], "scratch/ok.txt"), "allow")

            # F3: Existing config WITHOUT "permission" key keeps "permission" absent (never invents defaults on refresh)
            ws_absent = root / "ws_absent_perm"
            ws_absent.mkdir()
            (ws_absent / "opencode.json").write_text(json.dumps({"agent": {"build": {"steps": 120}}}), encoding="utf-8")
            configure_portal_opencode_permissions(ws_absent, data_dir)
            out_absent = json.loads((ws_absent / "opencode.json").read_text(encoding="utf-8"))
            self.assertNotIn("permission", out_absent)

            # F4: Brand-new workspace (no opencode.json) bootstraps canonical Owner policy cleanly & is idempotent on refresh
            ws_brand_new = root / "ws_brand_new"
            ws_brand_new.mkdir()
            configure_portal_opencode_permissions(ws_brand_new, data_dir)
            out_new_1 = json.loads((ws_brand_new / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(out_new_1["permission"]["db_read"], "allow")
            self.assertEqual(out_new_1["permission"]["ssh_read"], "allow")
            self.assertEqual(_eval_oc(out_new_1["permission"]["edit"], "scratch/ok.txt"), "allow")
            self.assertEqual(_eval_oc(out_new_1["permission"]["edit"], "AGENTS.md"), "deny")
            configure_portal_opencode_permissions(ws_brand_new, data_dir)
            out_new_2 = json.loads((ws_brand_new / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(list(out_new_2["permission"].items()), list(out_new_1["permission"].items()))
            self.assertEqual(list(out_new_2["permission"]["edit"].items()), list(out_new_1["permission"]["edit"].items()))

            # G. QA Case 3: Corrupt portal opencode.json MUST NOT be overwritten and raises ValueError
            ws_bad = root / "ws_corrupt_portal"
            ws_bad.mkdir()
            (ws_bad / "opencode.json").write_text(corrupt_txt, encoding="utf-8")
            with self.assertRaises(ValueError):
                configure_portal_opencode_permissions(ws_bad, data_dir)
            self.assertEqual((ws_bad / "opencode.json").read_text(encoding="utf-8"), corrupt_txt)

            # H. QA Case 4: NEW eval_ws MUST preserve agent.build.permission from portal_live
            new_eval_ws = root / "eval_ws_brand_new"
            new_eval_ws.mkdir()
            web_server._sync_eval_workspace_opencode_config(new_eval_ws, portal_ws / "opencode.json")
            new_eval_cfg = json.loads((new_eval_ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(new_eval_cfg["permission"], portal_cfg["permission"])
            self.assertEqual(new_eval_cfg["agent"]["build"]["permission"], portal_cfg["agent"]["build"]["permission"])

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

    def test_evaluation_workspace_provisioning_parity_and_isolation(self) -> None:
        import hashlib
        from runtime.knowledge_sync import materialize_knowledge, provision_evaluation_workspace

        repo_root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data_dir = root / "data"
            portal_ws = data_dir / "workspace" / "portal_live"
            portal_ws.mkdir(parents=True, exist_ok=True)
            (portal_ws / "opencode.json").write_text(
                json.dumps(
                    {
                        "permission": {"db_read": "allow", "ssh_read": "allow", "bash": {"*": "ask"}},
                        "agent": {"build": {"steps": 120, "permission": {"edit": {"scratch/*": "allow"}}}},
                    }
                ),
                encoding="utf-8",
            )
            m_res = materialize_knowledge(repo_root=repo_root, target_data_dir=data_dir, target_workspace=portal_ws, dry_run=False)
            self.assertTrue(m_res["ok"] and m_res["applied"])

            # Seed an operational experience that MUST NOT leak into eval_ws
            op_exp = data_dir / "harness_library" / "aiops" / "harnesses" / "op_secret_1" / "EXPERIENCE.md"
            op_exp.parent.mkdir(parents=True, exist_ok=True)
            op_exp.write_text("# Operational Secret Lesson\n", encoding="utf-8")
            (data_dir / "harness_library" / "aiops" / "INDEX.md").write_text("- op_secret_1: Secret operational cue\n", encoding="utf-8")

            eval_scope = self._rand("eval_p1")
            eval_ws = data_dir / "workspace" / "eval_scopes" / eval_scope

            # 1. Brand-new eval workspace provisioning
            res1 = provision_evaluation_workspace(data_dir, eval_scope, eval_ws=eval_ws, repo_root=repo_root)
            web_server._sync_eval_workspace_opencode_config(eval_ws, portal_ws / "opencode.json")
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["skills_count"], 22)
            self.assertTrue((eval_ws / ".opencode" / "tools" / "db.ts").is_file())
            self.assertTrue((eval_ws / ".opencode" / "tools" / "ssh.ts").is_file())
            self.assertTrue((eval_ws / ".opencode" / "plugins" / "artifact-provenance-v3.ts").is_file())
            for rel, expected_sha in (
                (".opencode/tools/db.ts", hashlib.sha256((repo_root / "runtime" / "opencode_tools" / "db.ts").read_bytes()).hexdigest()),
                (".opencode/tools/ssh.ts", hashlib.sha256((repo_root / "runtime" / "opencode_tools" / "ssh.ts").read_bytes()).hexdigest()),
                (".opencode/plugins/artifact-provenance-v3.ts", hashlib.sha256((repo_root / "runtime" / "opencode_plugins" / "artifact-provenance.ts").read_bytes()).hexdigest()),
            ):
                self.assertEqual(res1["provisioned_hashes"][rel], expected_sha)
            agents_txt = (eval_ws / "AGENTS.md").read_text(encoding="utf-8")
            self.assertNotIn("op_secret_1", agents_txt)
            self.assertFalse((eval_ws / "harnesses" / "op_secret_1").exists())

            # 2. Resumed eval workspace preserves custom ordered permission untouched & is idempotent
            custom_perm = {"edit": {"scratch/*": "deny", "scratch/ok.txt": "allow"}}
            custom_agent_perm = {"bash": {"*": "deny"}}
            (eval_ws / "opencode.json").write_text(
                json.dumps({"permission": custom_perm, "agent": {"build": {"prompt": "old", "permission": custom_agent_perm}}}),
                encoding="utf-8",
            )
            res2 = provision_evaluation_workspace(data_dir, eval_scope, eval_ws=eval_ws, repo_root=repo_root)
            web_server._sync_eval_workspace_opencode_config(eval_ws, portal_ws / "opencode.json")
            self.assertTrue(res2["ok"])
            self.assertEqual(res2["skills_count"], 22)
            synced_cfg = json.loads((eval_ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(list(synced_cfg["permission"]["edit"].items()), [("scratch/*", "deny"), ("scratch/ok.txt", "allow")])
            self.assertEqual(synced_cfg["agent"]["build"]["permission"], custom_agent_perm)

            # 3. Missing approved asset fails closed before inference (never silently falls back)
            bad_repo = root / "bad_repo"
            bad_repo.mkdir()
            with self.assertRaises(RuntimeError):
                provision_evaluation_workspace(data_dir, self._rand("eval_fail"), repo_root=bad_repo)


if __name__ == "__main__":
    unittest.main()
