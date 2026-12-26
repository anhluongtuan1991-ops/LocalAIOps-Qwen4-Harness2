"""Behavioral & stress tests for Checkpoint 1 (CP1-01 .. CP1-07)."""
from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from harness2.substrate.base import Install
from runtime.agent_loop import SessionStore
from runtime.harness_adapter import LabTask, NativeHarnessAdapter, run_opencode_native


class TestCP1Reliability(unittest.TestCase):
    def test_cp1_01_concurrent_multimegabyte_stdout_stderr_no_deadlock_no_truncation(self) -> None:
        script = (
            "import json, sys\n"
            "payload = 'X' * 2048\n"
            "for i in range(1100):\n"
            "    sys.stdout.write(json.dumps({'type': 'text', 'seq': i, 'part': {'text': payload}}) + '\\n')\n"
            "    sys.stderr.write(f'ERR_SEQ_{i:04d}_' + ('E' * 2048) + '\\n')\n"
            "sys.stdout.flush(); sys.stderr.flush()\n"
        )
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            traj = root / "traj.jsonl"
            t0 = time.monotonic()
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", return_value=[sys.executable, "-c", script]), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native("stress", ws, model="strata/qwen4-35b-a3b-compact", timeout=15, trajectory_out=traj)
            elapsed = time.monotonic() - t0
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["exit_code"], 0)
            self.assertFalse(res["timed_out"])
            self.assertLess(elapsed, 15.0)
            self.assertGreater(len(res["stdout"]), 2 * 1024 * 1024)
            self.assertGreater(len(res["stderr"]), 2 * 1024 * 1024)
            self.assertIn("ERR_SEQ_0000_", res["stderr"])
            self.assertIn("ERR_SEQ_1099_", res["stderr"])
            self.assertEqual(traj.read_text(encoding="utf-8"), res["stdout"])
            self.assertEqual(len(res["stdout"].splitlines()), 1100)

    def test_cp1_02_callback_exception_isolated_no_event_loss_and_ok_false(self) -> None:
        script = (
            "import json, sys\n"
            "for i in range(4):\n"
            "    print(json.dumps({'type': 'text', 'sessionID': 'ses_cb1', 'part': {'text': f'msg_{i}'}}), flush=True)\n"
        )
        seen: list[str] = []

        def _bad_cb(ev: dict) -> None:
            txt = (ev.get("part") or {}).get("text", "")
            seen.append(txt)
            if txt == "msg_1":
                raise RuntimeError("boom_on_event_1")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            traj = root / "traj.jsonl"
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", return_value=[sys.executable, "-c", script]), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native("cb", ws, model="strata/qwen4-35b-a3b-compact", timeout=10, trajectory_out=traj, on_event=_bad_cb)
            self.assertFalse(res["ok"])
            self.assertEqual(res["exit_code"], 0)
            self.assertEqual(seen, ["msg_0", "msg_1", "msg_2", "msg_3"])
            self.assertEqual(len(res["callback_errors"]), 1)
            self.assertIn("RuntimeError: boom_on_event_1", res["callback_errors"][0])
            persisted = traj.read_text(encoding="utf-8")
            for i in range(4):
                self.assertIn(f"msg_{i}", persisted)

    def test_cp1_03_timeout_kills_process_tree_holding_pipes_and_preserves_partial_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            traj = root / "traj.jsonl"
            pid_file = root / "child.pid"
            script = (
                "import json, subprocess, sys, time\n"
                f"pid_file = {repr(str(pid_file))}\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=sys.stdout, stderr=sys.stderr)\n"
                "open(pid_file, 'w').write(str(child.pid))\n"
                "print(json.dumps({'type': 'text', 'part': {'text': 'PARTIAL_BEFORE_TIMEOUT'}}), flush=True)\n"
                "sys.stderr.write('PARTIAL_STDERR_BEFORE_TIMEOUT\\n'); sys.stderr.flush()\n"
                "time.sleep(60)\n"
            )
            t0 = time.monotonic()
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", return_value=[sys.executable, "-c", script]), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native("hang_tree", ws, model="strata/qwen4-35b-a3b-compact", timeout=1, trajectory_out=traj)
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 8.0)
            self.assertFalse(res["ok"])
            self.assertTrue(res["timed_out"])
            self.assertEqual(res["exit_code"], -1)
            self.assertIn("PARTIAL_BEFORE_TIMEOUT", res["stdout"])
            self.assertIn("PARTIAL_BEFORE_TIMEOUT", traj.read_text(encoding="utf-8"))
            self.assertIn("PARTIAL_STDERR_BEFORE_TIMEOUT", res["stderr"])
            self.assertIn("timed out", res["stderr"])

            # Descendant holding pipe must be dead
            child_pid = int(pid_file.read_text(encoding="utf-8").strip())
            time.sleep(0.2)
            alive = True
            if os.name == "nt":
                import subprocess as _sp
                chk = _sp.run(["tasklist", "/FI", f"PID eq {child_pid}"], capture_output=True, text=True)
                alive = str(child_pid) in chk.stdout
            else:
                try:
                    os.kill(child_pid, 0)
                    alive = True
                except OSError:
                    alive = False
            self.assertFalse(alive, f"Descendant PID {child_pid} still alive after timeout!")

    def test_cp1_04_sync_existing_workspace_steps_16_to_120_preserves_other_settings(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws_old"
            ws.mkdir(parents=True)
            (ws / "notes.txt").write_text("keep_me", encoding="utf-8")
            (ws / "opencode.json").write_text(
                json.dumps({"theme": "dark", "agent": {"build": {"steps": 16, "custom_flag": True}, "plan": {"steps": 8}}}),
                encoding="utf-8",
            )
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", return_value=[sys.executable, "-c", "print('ok')"]), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native("check", ws, model="strata/qwen4-35b-a3b-compact", steps=120, timeout=10)
            self.assertTrue(res["ok"])
            cfg = json.loads((ws / "opencode.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["agent"]["build"]["steps"], 120)
            self.assertTrue(cfg["agent"]["build"]["custom_flag"])
            self.assertEqual(cfg["agent"]["plan"]["steps"], 8)
            self.assertEqual(cfg["theme"], "dark")
            self.assertEqual((ws / "notes.txt").read_text(encoding="utf-8"), "keep_me")

    def test_cp1_05_stdin_transport_avoids_argv_limit_and_uses_native_session(self) -> None:
        from runtime import web_server

        long_prompt = ("LONG_INPUT_" * 25000) + "TAIL_END_MARKER"  # > 275 KB (> MAX_ARG_STRLEN 128KB)
        seen_argv_prompts: list[str] = []
        seen_sessions: list[str | None] = []
        seen_stdin_prompts: list[str] = []

        def _fake_run_argv(prompt_arg, ws, model, *, title="adapt", variant=None, agent="", session=None):
            seen_argv_prompts.append(prompt_arg)
            seen_sessions.append(session)
            script = (
                "import json, sys\n"
                "data = sys.stdin.read()\n"
                "sid = sys.argv[1] or 'ses_native_oc_99'\n"
                "print(json.dumps({'type': 'step_start', 'sessionID': sid}), flush=True)\n"
                "print(json.dumps({'type': 'text', 'sessionID': sid, 'part': {'text': f'LEN={len(data)};TAIL={data[-15:]}'}}), flush=True)\n"
                "print(json.dumps({'type': 'step_finish', 'sessionID': sid, 'part': {'tokens': {'input': 10, 'output': 5}}}), flush=True)\n"
            )
            return [sys.executable, "-c", script, session or ""]

        # 1. Direct run_opencode_native > 256KB prompt via stdin, argv prompt is empty ""
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "ws"
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", side_effect=_fake_run_argv), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native(long_prompt, ws, model="strata/qwen4-35b-a3b-compact", timeout=15)
            self.assertTrue(res["ok"])
            self.assertEqual(seen_argv_prompts[-1], "")
            self.assertEqual(res["oc_session_id"], "ses_native_oc_99")
            self.assertIn(f"LEN={len(long_prompt)};TAIL=TAIL_END_MARKER", res["stdout"])

        # 2. Multi-turn Web Chat uses native --session without concatenating prior history
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            ses = store.create_session("CP1-05 test")
            sid = ses["id"]

            def _mock_run(prompt, ws, **kwargs):
                seen_stdin_prompts.append(prompt)
                seen_sessions.append(kwargs.get("session"))
                traj = kwargs["trajectory_out"]
                traj.parent.mkdir(parents=True, exist_ok=True)
                ev_sid = kwargs.get("session") or "ses_oc_turn1"
                traj.write_text(
                    json.dumps({"type": "text", "sessionID": ev_sid, "part": {"text": f"reply_to_{prompt}"}}) + "\n",
                    encoding="utf-8",
                )
                return {
                    "ok": True,
                    "exit_code": 0,
                    "stdout": traj.read_text(encoding="utf-8"),
                    "stderr": "",
                    "timed_out": False,
                    "callback_errors": [],
                    "oc_session_id": ev_sid,
                    "elapsed_s": 0.1,
                }

            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "STORE", store), \
                 mock.patch.object(web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"), \
                 mock.patch.object(web_server, "run_opencode_native", side_effect=_mock_run):
                from http.server import ThreadingHTTPServer
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    for msg in ("turn_one_alpha", "turn_two_beta"):
                        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                        conn.request("POST", f"/api/sessions/{sid}/chat", body=json.dumps({"message": msg}), headers={"Content-Type": "application/json"})
                        resp = conn.getresponse()
                        self.assertEqual(resp.status, 200)
                        _ = resp.read()
                        conn.close()
                finally:
                    srv.shutdown()
                    srv.server_close()

            self.assertEqual(seen_stdin_prompts, ["turn_one_alpha", "turn_two_beta"])
            self.assertEqual(seen_sessions[-2:], [None, "ses_oc_turn1"])
            msgs = store.get_messages(sid)
            self.assertEqual(len(msgs), 4)
            self.assertEqual(msgs[2]["content"], "turn_two_beta")

    def test_cp1_06_effective_timeout_3600_for_chat_and_ppc(self) -> None:
        from runtime import web_server

        self.assertEqual(web_server.DEFAULT_OPENCODE_TIMEOUT, 3600)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch("runtime.harness_adapter.get_active_model", return_value="qwen4-35b-a3b-compact"):
                adapter = NativeHarnessAdapter([LabTask("t1", "aiops", "check")], data_dir=root)
            self.assertEqual(adapter.spec.channels["proposer"].timeout, 3600)
            self.assertEqual(adapter.spec.channels["selector"].timeout, 3600)
            self.assertEqual(adapter.spec.channels["proposer"].steps, 120)

            store = SessionStore(root / "sessions.db")
            sid = store.create_session("CP1-06")["id"]
            observed_timeouts: list[int] = []

            def _mock_run(prompt, ws, **kwargs):
                observed_timeouts.append(kwargs["timeout"])
                traj = kwargs["trajectory_out"]
                traj.parent.mkdir(parents=True, exist_ok=True)
                traj.write_text(json.dumps({"type": "text", "sessionID": "ses_t", "part": {"text": "ok"}}) + "\n", encoding="utf-8")
                return {"ok": True, "exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "callback_errors": [], "oc_session_id": "ses_t", "elapsed_s": 0.05}

            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "STORE", store), \
                 mock.patch.object(web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"), \
                 mock.patch.object(web_server, "run_opencode_native", side_effect=_mock_run):
                from http.server import ThreadingHTTPServer
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    conn.request("POST", f"/api/sessions/{sid}/chat", body=json.dumps({"message": "hi"}), headers={"Content-Type": "application/json"})
                    _ = conn.getresponse().read()
                    conn.close()
                finally:
                    srv.shutdown()
                    srv.server_close()
            self.assertEqual(observed_timeouts, [3600])

    def test_cp1_07_recovery_reruns_failed_preserves_attempt_and_skips_valid_delivered(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch("runtime.harness_adapter.get_active_model", return_value="qwen4-35b-a3b-compact"):
                adapter = NativeHarnessAdapter([LabTask("t_rec", "aiops", "check host")], data_dir=root)
            install = Install(staging_dir=adapter.base_harness(), fingerprint="fp1", extras={})
            calls = 0

            def _mock_oc(prompt, ws, **kwargs):
                nonlocal calls
                calls += 1
                traj = kwargs["trajectory_out"]
                traj.parent.mkdir(parents=True, exist_ok=True)
                if calls == 1:
                    traj.write_text(json.dumps({"type": "text", "part": {"text": "partial_fail"}}) + "\n", encoding="utf-8")
                    return {"ok": False, "exit_code": -1, "stdout": "", "stderr": "killed", "timed_out": True, "callback_errors": [], "oc_session_id": "", "elapsed_s": 1.0}
                traj.write_text(json.dumps({"type": "text", "part": {"text": "clean_success"}}) + "\n", encoding="utf-8")
                return {"ok": True, "exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "callback_errors": [], "oc_session_id": "ses_ok", "elapsed_s": 0.5}

            with mock.patch("runtime.harness_adapter.run_opencode_native", side_effect=_mock_oc):
                from harness2.substrate.base import RunRequest
                req = RunRequest(task_ref="t_rec", run_ids=("r1",), timeout=60)
                run_dirs = adapter._native_launcher(req, install)
                self.assertFalse(adapter.delivered(run_dirs[0]))
                # Second call must NOT skip failed attempt; it must archive attempt1 and re-run
                run_dirs = adapter._native_launcher(req, install)
                self.assertTrue(adapter.delivered(run_dirs[0]))
                # Third call MUST skip re-running valid delivered run
                run_dirs = adapter._native_launcher(req, install)
                self.assertTrue(adapter.delivered(run_dirs[0]))

            self.assertEqual(calls, 2)
            self.assertTrue((run_dirs[0] / "trajectory.attempt1.jsonl").is_file())
            self.assertTrue((run_dirs[0] / "result.attempt1.json").is_file())
            self.assertEqual((run_dirs[0] / "answer.md").read_text(encoding="utf-8"), "clean_success")

    def test_cp1_03_parent_exit_with_descendant_holding_pipe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            traj = root / "traj.jsonl"
            pid_file = root / "grandchild.pid"
            script = (
                "import json, subprocess, sys, time\n"
                f"pid_file = {repr(str(pid_file))}\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], stdout=sys.stdout, stderr=sys.stderr)\n"
                "open(pid_file, 'w').write(str(child.pid))\n"
                "print(json.dumps({'type': 'text', 'part': {'text': 'PARENT_EXITED_OK'}}), flush=True)\n"
            )
            t0 = time.monotonic()
            with mock.patch("runtime.harness_adapter.OpencodeSubstrate.preflight", return_value=None), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_argv", return_value=[sys.executable, "-c", script]), \
                 mock.patch("runtime.harness_adapter.OpencodeSubstrate.run_env", return_value=dict(os.environ)):
                res = run_opencode_native("parent_exit", ws, model="strata/qwen4-35b-a3b-compact", timeout=15, trajectory_out=traj)
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 6.0)
            self.assertTrue(res["ok"])
            self.assertEqual(res["exit_code"], 0)
            self.assertIn("PARENT_EXITED_OK", res["stdout"])
            # Clean up leaked grandchild from test
            try:
                cpid = int(pid_file.read_text(encoding="utf-8").strip())
                if os.name == "nt":
                    import subprocess as _sp
                    _sp.run(["taskkill", "/F", "/PID", str(cpid)], capture_output=True)
                else:
                    os.kill(cpid, 9)
            except Exception:
                pass

    def test_cp1_05_oversize_single_turn_surfaces_context_overflow_error(self) -> None:
        from runtime import web_server

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            sid = store.create_session("CP1-05 overflow")["id"]

            def _mock_run(prompt, ws, **kwargs):
                traj = kwargs["trajectory_out"]
                traj.parent.mkdir(parents=True, exist_ok=True)
                traj.write_text(
                    json.dumps({
                        "type": "error",
                        "sessionID": "ses_ovf",
                        "error": {"name": "ContextOverflowError", "data": {"message": "prompt (90000 tokens) exceeds 65536"}},
                    }) + "\n",
                    encoding="utf-8",
                )
                return {"ok": True, "exit_code": 0, "stdout": "", "stderr": "", "timed_out": False, "callback_errors": [], "oc_session_id": "ses_ovf", "elapsed_s": 0.2}

            with mock.patch.object(web_server, "DEFAULT_DATA_DIR", root), \
                 mock.patch.object(web_server, "STORE", store), \
                 mock.patch.object(web_server, "get_active_model", return_value="qwen4-35b-a3b-compact"), \
                 mock.patch.object(web_server, "run_opencode_native", side_effect=_mock_run):
                from http.server import ThreadingHTTPServer
                srv = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
                port = srv.server_address[1]
                th = threading.Thread(target=srv.serve_forever, daemon=True)
                th.start()
                done_ev = None
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
                    conn.request("POST", f"/api/sessions/{sid}/chat", body=json.dumps({"message": "BIG_PAYLOAD"}).encode(), headers={"Content-Type": "application/json"})
                    raw = conn.getresponse().read().decode("utf-8")
                    conn.close()
                    for line in raw.splitlines():
                        if line.startswith("data: "):
                            ev = json.loads(line[6:])
                            if ev.get("type") == "done":
                                done_ev = ev
                finally:
                    srv.shutdown()
                    srv.server_close()

            self.assertIsNotNone(done_ev)
            self.assertEqual(done_ev["status"], "ERROR")
            self.assertIn("ContextOverflowError", done_ev["content"])
            msgs = store.get_messages(sid)
            self.assertEqual(msgs[0]["content"], "BIG_PAYLOAD")


if __name__ == "__main__":
    unittest.main()
