import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness2.core.library import Library
from runtime.agent_loop import (
    DEFAULT_SYSTEM_PROMPT,
    SessionStore,
    build_system_prompt,
    ensure_default_harness,
    reflect_and_record,
    run_agent_turn,
    verify_evidence_against_traces,
)
from runtime.harness_adapter import OperationalLabAdapter
from runtime.strata_client import ChatResult
from runtime.strata_substrate import STRATA_SURFACE, StrataSubstrate
from runtime.tools import execute_tool


class TestRuntimeAndHarness2(unittest.TestCase):
    def test_harness_tree_and_materialise(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            hdir = root / "harness"
            ws = root / "ws"
            tree = ensure_default_harness(hdir, ws)
            self.assertIn("systemprompt.md", tree)
            sub = StrataSubstrate()
            inst = sub.materialise(hdir, None, {})
            self.assertTrue((inst.staging_dir / "systemprompt.md").is_file())

    def test_empty_bash_rejected_and_tools_rw(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            bad = execute_tool("bash", {"command": ""}, ws)
            self.assertFalse(bad["ok"])
            self.assertIn("EMPTY_COMMAND", bad["error"])

            w = execute_tool("write_file", {"path": "note.txt", "content": "hello\nworld"}, ws)
            self.assertTrue(w["ok"])
            r = execute_tool("read_file", {"path": "note.txt", "start_line": 1, "end_line": 2}, ws)
            self.assertTrue(r["ok"])
            self.assertIn("2: world", r["content"])

    def test_invalid_tool_json_does_not_execute_empty_bash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            ses = store.create_session("Bad JSON Test")
            replies = [
                ChatResult(
                    content="",
                    tool_calls=[{"id": "c1", "type": "function", "function": {"name": "bash", "arguments": "{bad_json"}}],
                    finish_reason="tool_calls",
                ),
                ChatResult(content="Fixed and verified.", tool_calls=[], finish_reason="stop"),
            ]
            with mock.patch("runtime.agent_loop.stream_chat", side_effect=replies):
                out = run_agent_turn(store, ses["id"], "Test", data_dir=root, max_steps=4)
            self.assertEqual(out["status"], "DONE")
            self.assertFalse(out["tool_traces"][0]["result"]["ok"])
            self.assertIn("INVALID_TOOL_JSON", out["tool_traces"][0]["result"]["error"])

    def test_length_truncation_continues_and_marks_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            ses = store.create_session("Length Test")
            replies = [
                ChatResult(content="Part 1...", tool_calls=[], finish_reason="length"),
                ChatResult(content="Part 2...", tool_calls=[], finish_reason="length"),
            ]
            with mock.patch("runtime.agent_loop.stream_chat", side_effect=replies):
                out = run_agent_turn(store, ses["id"], "Long task", data_dir=root, max_continuations=1)
            self.assertEqual(out["status"], "INCOMPLETE")
            self.assertEqual(out["stats"]["continuations"], 1)

    def test_experience_injection_and_trace_grounded_reflection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # Ensure default prompt does not hardcode lab passwords
            self.assertNotIn("OpsLabRoot", DEFAULT_SYSTEM_PROMPT)
            self.assertNotIn("OpsLabMssql", DEFAULT_SYSTEM_PROMPT)

            env_cfg = root / "envs.json"
            env_cfg.write_text(json.dumps({"environments": [{"name": "lab-pg", "port": 5432}]}), encoding="utf-8")

            store = SessionStore(root / "sessions.db")
            ses = store.create_session("Reflection Gate")
            store.append_message(ses["id"], "user", "Check PG")
            store.append_message(ses["id"], "assistant", "All good", tool_traces=[])

            # 0 tool traces must be rejected
            res = reflect_and_record(store, ses["id"], data_dir=root)
            self.assertFalse(res["ok"])
            self.assertIn("UNGROUNDED_REFLECTION", res["error"])

            # Trace verification rejects fabricated evidence and accepts grounded evidence
            traces = [{"step": 1, "name": "bash", "arguments": {"command": "psql -c 'SELECT version()'"}, "result": {"ok": True, "stdout": "PostgreSQL 14.25"}}]
            ok_bad, _ = verify_evidence_against_traces("invented unrelated claim", traces)
            self.assertFalse(ok_bad)
            ok_good, _ = verify_evidence_against_traces("Ran psql -c 'SELECT version()' -> PostgreSQL 14.25", traces)
            self.assertTrue(ok_good)

            # Library lesson must appear in build_system_prompt of a new session
            tree = ensure_default_harness(root / "harness_active", root / "workspace")
            lib = Library(root / "harness_library", "aiops", STRATA_SURFACE)
            lib.add(
                task_id=ses["id"],
                harness=tree,
                experience={"cue": "PG check", "lesson": "Verify primary via pg_is_in_recovery()", "evidence": "PostgreSQL 14.25"},
            )
            prompt = build_system_prompt(root / "harness_active", root / "harness_library", root / "workspace", "aiops", env_config_path=env_cfg)
            self.assertIn("Verify primary via pg_is_in_recovery()", prompt)
            self.assertIn("lab-pg", prompt)


if __name__ == "__main__":
    unittest.main()
