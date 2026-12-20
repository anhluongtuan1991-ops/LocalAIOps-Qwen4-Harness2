import json
import tempfile
import unittest
from pathlib import Path

from harness2.core.library import Library
from runtime.agent_loop import SessionStore, ensure_default_harness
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

    def test_session_store_and_library(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            ses = store.create_session("Test Ops")
            store.append_message(ses["id"], "user", "Check PG")
            msgs = store.get_messages(ses["id"])
            self.assertEqual(len(msgs), 1)
            self.assertEqual(msgs[0]["content"], "Check PG")

            tree = ensure_default_harness(root / "harness", root / "ws")
            lib = Library(root / "lib", "aiops", STRATA_SURFACE)
            lib.add(
                task_id=ses["id"],
                harness=tree,
                experience={"cue": "PG check", "lesson": "Use psql -c SELECT version();", "evidence": "PostgreSQL 14"},
            )
            self.assertTrue(lib.exists())
            self.assertIn("PG check", lib.index.read_text(encoding="utf-8"))
            self.assertIn("PostgreSQL 14", (lib.entry_dir(ses["id"]) / "EXPERIENCE.md").read_text(encoding="utf-8"))

    def test_tools_write_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            w = execute_tool("write_file", {"path": "note.txt", "content": "hello\nworld"}, ws)
            self.assertTrue(w["ok"])
            r = execute_tool("read_file", {"path": "note.txt", "start_line": 1, "end_line": 2}, ws)
            self.assertTrue(r["ok"])
            self.assertIn("2: world", r["content"])


if __name__ == "__main__":
    unittest.main()
