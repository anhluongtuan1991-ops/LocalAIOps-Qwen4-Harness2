import contextlib
import json
import os
import sqlite3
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
    run_tool_loop,
    verify_evidence_with_model,
)
from runtime.crypto_store import KeyMissingError
from runtime.harness_adapter import LabTask, OperationalLabAdapter
from runtime.inventory import InventoryStore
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

    def test_proposer_final_fallback_avoids_empty_reply(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td)
            replies = [
                ChatResult(
                    content="",
                    tool_calls=[{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "a.txt", "content": "ok"})}}],
                    finish_reason="tool_calls",
                ),
                ChatResult(content="<notes>kept -> a.txt -> verified</notes>", tool_calls=[], finish_reason="stop"),
            ]
            with mock.patch("runtime.agent_loop.stream_chat", side_effect=replies):
                out = run_tool_loop(
                    [{"role": "user", "content": "Do work"}],
                    ws,
                    max_steps=1,
                    final_fallback_prompt="Emit final <notes> now.",
                )
            self.assertEqual(out["status"], "DONE")
            self.assertIn("<notes>", out["content"])

    def test_model_evidence_verification_and_unfulfilled_deliverable(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = SessionStore(root / "sessions.db")
            ses = store.create_session("Reflection Gate")
            store.append_message(ses["id"], "user", "Check PG")
            store.append_message(ses["id"], "assistant", "All good", tool_traces=[])

            res = reflect_and_record(store, ses["id"], data_dir=root)
            self.assertFalse(res["ok"])
            self.assertIn("UNGROUNDED_REFLECTION", res["error"])

            traces = [{"step": 1, "name": "bash", "arguments": {"command": "psql -c 'SELECT version()'"}, "result": {"ok": True, "stdout": "PostgreSQL 14.25"}}]
            # False evidence with overlapping words ('PostgreSQL 99') rejected
            with mock.patch(
                "runtime.agent_loop.stream_chat",
                return_value=ChatResult(content='{"grounded": false, "reason": "Trace shows PostgreSQL 14.25, not PostgreSQL 99"}', finish_reason="stop"),
            ):
                ok_bad, msg_bad = verify_evidence_with_model("PostgreSQL 99 verified on lab-pg", traces)
            self.assertFalse(ok_bad)
            self.assertIn("UNGROUNDED_REFLECTION", msg_bad)

            # Accurate paraphrased evidence accepted
            with mock.patch(
                "runtime.agent_loop.stream_chat",
                return_value=ChatResult(content='{"grounded": true, "reason": "Matches PostgreSQL 14.25 in trace"}', finish_reason="stop"),
            ):
                ok_good, _ = verify_evidence_with_model("PG instance confirmed running version 14.25 via psql", traces)
            self.assertTrue(ok_good)

            # Adapter delivered() rejects missing expected_artifact in isolated rollout workspace
            with mock.patch("runtime.harness_adapter.get_active_model", return_value="qwen4-35b-a3b-compact"):
                adapter = OperationalLabAdapter([LabTask("t1", "aiops", "Create report", expected_artifact="missing.md")], data_dir=root)
            rdir = root / "harness_runs" / "rollouts" / "t1" / "r1"
            rdir.mkdir(parents=True)
            (rdir / "result.json").write_text(json.dumps({"status": "DONE", "content": "Done", "delivery_verified": True}), encoding="utf-8")
            self.assertFalse(adapter.delivered(rdir))
            iso_ws = rdir / "iso_data" / "workspace"
            iso_ws.mkdir(parents=True, exist_ok=True)
            (iso_ws / "missing.md").write_text("# Report", encoding="utf-8")
            self.assertTrue(adapter.delivered(rdir))

    def test_inventory_fernet_crud_rotation_disable_and_prompt_no_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_p = root / "sessions.db"
            key_p = root / "secrets" / "fernet.key"
            self.assertNotIn("OpsLabRoot", DEFAULT_SYSTEM_PROMPT)

            inv = InventoryStore(db_p, key_file=key_p)
            g1 = inv.upsert_group("Production", environment="Production")
            c1 = inv.create_or_update_credential(label="prod-pg-cred", username="pgadmin", secret_type="password", secret_value="SuperSecret!999")
            self.assertEqual(c1["secret_masked"], "********")
            self.assertNotIn("SuperSecret!999", json.dumps(inv.list_credentials()))

            # Verify ciphertext in SQLite is encrypted (not plaintext)
            with contextlib.closing(sqlite3.connect(db_p)) as raw_conn:
                raw_ct = raw_conn.execute("SELECT encrypted_payload FROM credentials WHERE id=?", (c1["id"],)).fetchone()[0]
            self.assertNotIn("SuperSecret!999", raw_ct)

            s1 = inv.create_or_update_system(group_id=g1["id"], display_name="Prod DB", hostname="10.0.0.5", aliases=["prod-pg"], os_type="Ubuntu")
            ep1 = inv.create_or_update_endpoint(system_id=s1["id"], display_name="PG", protocol="PostgreSQL", address="10.0.0.5", port=5432, database_name="appdb", credential_id=c1["id"])

            # Referential integrity blocks deleting credential in use
            ok_del, msg_del = inv.delete_credential(c1["id"])
            self.assertFalse(ok_del)
            self.assertIn("CREDENTIAL_IN_USE", msg_del)

            # Duplicate/ambiguous alias detection
            inv.create_or_update_system(group_id=g1["id"], display_name="Prod DB 2", hostname="10.0.0.6", aliases=["prod-pg"])
            amb = inv.resolve_target("prod-pg")
            self.assertFalse(amb["ok"])
            self.assertEqual(amb["error"], "AMBIGUOUS_SYSTEM")

            # Prompt metadata summary and build_system_prompt must never leak secret
            tree = ensure_default_harness(root / "harness_active", root / "workspace")
            lib = Library(root / "harness_library", "aiops", STRATA_SURFACE)
            lib.add(task_id="s_test", harness=tree, experience={"cue": "PG", "lesson": "Use primary check", "evidence": "PG 14"})
            prompt = build_system_prompt(root / "harness_active", root / "harness_library", root / "workspace", "aiops", inventory=inv)
            self.assertIn("Prod DB", prompt)
            self.assertIn("Use primary check", prompt)
            self.assertNotIn("SuperSecret!999", prompt)

            # Disable system blocks exec_on_endpoint
            inv.create_or_update_system(sid=s1["id"], group_id=g1["id"], display_name="Prod DB", hostname="10.0.0.5", enabled=False)
            with self.assertRaises(PermissionError):
                inv.exec_on_endpoint(ep1["id"], "SELECT 1")

            # Key rotation re-encrypts without losing data and persists across reopen
            rot = inv.rotate_encryption_key()
            self.assertEqual(rot["rotated_count"], 1)
            self.assertNotEqual(rot["old_key_id"], rot["new_key_id"])
            inv2 = InventoryStore(db_p, key_file=key_p)
            _, _, decrypted = inv2._decrypt_credential(c1["id"])
            self.assertEqual(decrypted, "SuperSecret!999")

            # Missing key file raises KeyMissingError instead of silently regenerating
            key_p.unlink()
            with self.assertRaises(KeyMissingError):
                inv2._decrypt_credential(c1["id"])

    def test_key_rotation_fault_injection_rollback_and_external_seed(self) -> None:
        from runtime.inventory import InventoryStore

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_p = root / "sessions.db"
            key_p = root / "fernet.key"
            inv = InventoryStore(db_p, key_file=key_p)
            # Without external seed file/env, seed_default_labs creates endpoints with no literal passwords in source
            old_seed_env = os.environ.get("AIOPS_SEED_CREDENTIALS_FILE")
            os.environ["AIOPS_SEED_CREDENTIALS_FILE"] = str(root / "missing_seed.json")
            try:
                inv.seed_default_labs()
            finally:
                if old_seed_env is None:
                    os.environ.pop("AIOPS_SEED_CREDENTIALS_FILE", None)
                else:
                    os.environ["AIOPS_SEED_CREDENTIALS_FILE"] = old_seed_env
            self.assertEqual(inv.list_credentials(), [])

            c1 = inv.create_or_update_credential(label="fault-test", username="u1", secret_type="password", secret_value="FaultSecret!42")
            with mock.patch.object(Path, "replace", side_effect=OSError("simulated disk error")):
                with self.assertRaises(OSError):
                    inv.rotate_encryption_key()
            # Rollback must keep DB + key_file consistent and decryptable
            _, _, pt = inv._decrypt_credential(c1["id"])
            self.assertEqual(pt, "FaultSecret!42")

    def test_ppc_inventory_workspace_isolation_and_delivery_gate(self) -> None:
        from runtime.harness_adapter import LabTask, OperationalLabAdapter
        from runtime.inventory import InventoryStore

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
            g1 = inv.upsert_group("LAB", environment="LAB")["id"]
            inv.create_or_update_system(group_id=g1, display_name="LiveLab", hostname="127.0.0.1", aliases=["livelab"])

            task = LabTask(task_id="t_iso", domain="aiops", prompt="Check inventory and write out.txt", expected_artifact="out.txt")
            with mock.patch("runtime.harness_adapter.get_active_model", return_value="qwen4-test"):
                adapter = OperationalLabAdapter([task], data_dir=root, inventory=inv)

            seen_inv_counts: list[int] = []

            def _fake_turn(store, sid, prompt, **kwargs):
                seen_inv = kwargs.get("inventory")
                seen_inv_counts.append(len(seen_inv.list_systems()) if seen_inv else -1)
                run_id = kwargs["data_dir"].parent.name
                if run_id == "base_run":
                    # Base writes artifact AND refuses/fails goal
                    (kwargs["data_dir"] / "workspace" / "out.txt").write_text("base artifact", encoding="utf-8")
                    return {"status": "DONE", "content": "Không thể truy cập danh mục nên chưa thực hiện nhiệm vụ.", "tool_traces": [], "stats": {}}
                # Candidate c1 does NOT write out.txt (must NOT inherit base's out.txt!)
                return {"status": "DONE", "content": "Done without artifact", "tool_traces": [{"tool": "inventory_list", "result": {"ok": True}}], "stats": {}}

            with mock.patch("runtime.harness_adapter.run_agent_turn", side_effect=_fake_turn), \
                 mock.patch("runtime.harness_adapter.verify_goal_with_model", return_value=(False, "refused")):
                base_dir = adapter.execute("t_iso", None, "base_run")
                self.assertFalse(adapter.delivered(base_dir))

            with mock.patch("runtime.harness_adapter.run_agent_turn", side_effect=_fake_turn), \
                 mock.patch("runtime.harness_adapter.verify_goal_with_model", return_value=(True, "ok")):
                c1_dir = adapter.execute("t_iso", None, "c1_run")
                self.assertFalse(adapter.delivered(c1_dir))
            self.assertEqual(seen_inv_counts, [1, 1])

    def test_long_evidence_tail_and_http_raw_output_preservation(self) -> None:
        from runtime.agent_loop import verify_evidence_with_model
        from runtime.inventory import InventoryStore

        # Tail marker beyond 14,000 chars must reach verify_evidence_with_model
        long_traces = [
            {"tool": "bash", "result": {"stdout": "A" * 16000}},
            {"tool": "bash", "result": {"stdout": "TAIL_MARKER_98765_VERIFIED"}},
        ]
        seen_prompts: list[str] = []

        def _fake_stream(msgs, **kwargs):
            seen_prompts.append(msgs[0]["content"])
            if "TAIL_MARKER_98765_VERIFIED" in msgs[0]["content"]:
                return mock.MagicMock(content='{"grounded": true, "reason": "found in tail chunk"}', reasoning="")
            return mock.MagicMock(content='{"grounded": false, "reason": "not in chunk 1"}', reasoning="")

        with mock.patch("runtime.agent_loop.stream_chat", side_effect=_fake_stream):
            ok, reason = verify_evidence_with_model("TAIL_MARKER_98765_VERIFIED", long_traces)
        self.assertTrue(ok)
        self.assertIn("tail", reason)
        self.assertTrue(any("TAIL_MARKER_98765_VERIFIED" in p for p in seen_prompts))

        # HTTP > 16000 chars preserves full raw output on disk with raw_output_path
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inv = InventoryStore(root / "sessions.db", key_file=root / "fernet.key")
            g1 = inv.upsert_group("LAB", environment="LAB")["id"]
            s1 = inv.create_or_update_system(group_id=g1, display_name="Web", hostname="127.0.0.1")
            ep = inv.create_or_update_endpoint(system_id=s1["id"], display_name="HTTP", protocol="HTTP", address="127.0.0.1", port=18080)
            big_body = ("X" * 18000) + "END_HTTP_MARKER_42"
            fake_resp = mock.MagicMock()
            fake_resp.status = 200
            fake_resp.read.return_value = big_body.encode("utf-8")
            fake_resp.__enter__.return_value = fake_resp
            fake_resp.__exit__.return_value = False
            with mock.patch("urllib.request.urlopen", return_value=fake_resp):
                res = inv.exec_on_endpoint(ep["id"], "")
            self.assertTrue(res["ok"])
            self.assertTrue(res["truncated"])
            self.assertTrue(Path(res["raw_output_path"]).is_file())
            self.assertIn("END_HTTP_MARKER_42", Path(res["raw_output_path"]).read_text(encoding="utf-8"))

    def test_ppc_selection_dict_lookup_and_ungrounded_experience_rejection(self) -> None:
        from harness2.core.selection import Selection
        from harness2.core.spec import RunView
        from harness2.core.tree import Tree
        from runtime.harness_adapter import run_propose_probe_compose

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            run_dir = root / "r_c1"
            run_dir.mkdir(parents=True)
            (run_dir / "result.json").write_text(
                json.dumps({"status": "DONE", "content": "ok", "delivery_verified": True, "tool_traces": [{"tool": "bash", "result": {"stdout": "5.15"}}]}),
                encoding="utf-8",
            )
            fake_view = RunView(label="c1", run_id="r1", run_dir=run_dir, ok=True, delivered=True, wall_s=1.0)
            fake_stage = mock.MagicMock(label="c1", dim="compose", kept_base=False, fell_back=False, error="")
            from harness2.core import tree as HT
            ensure_default_harness(root / "harness_active", root / "workspace")
            real_tree = HT.read_tree(STRATA_SURFACE, root / "harness_active")
            fake_seq = mock.MagicMock(ok=True, finals=["c1"], rollouts={"c1": fake_view}, trees={"c1": real_tree}, stages=[fake_stage], errors=[])
            fake_sel = Selection(task_id="t_ppc", mode="seq", k=1, chosen_label="c1", chosen_run_id="r1", chosen_is_base=False, why="better", ok=True)
            fake_exp = {"cue": "c", "lesson": "l", "evidence": "fake version 99.9"}

            with mock.patch("runtime.harness_adapter.get_active_model", return_value="qwen4-test"), \
                 mock.patch("runtime.harness_adapter.OperationalLabAdapter.execute", return_value=run_dir), \
                 mock.patch("runtime.harness_adapter.OperationalLabAdapter.delivered", return_value=True), \
                 mock.patch("runtime.harness_adapter.recursion.run_sequential", return_value=fake_seq), \
                 mock.patch("runtime.harness_adapter.selection.run_selection", return_value=fake_sel), \
                 mock.patch("runtime.harness_adapter.selection.reflect_adoption", return_value=fake_exp), \
                 mock.patch("runtime.harness_adapter.verify_evidence_with_model", return_value=(False, "UNGROUNDED_REFLECTION: mismatch")):
                out = run_propose_probe_compose("t_ppc", "Test PPC", data_dir=root)
            self.assertTrue(out["ok"])
            self.assertFalse(out["experience_stored"])
            self.assertIn("UNGROUNDED_REFLECTION", out["experience_rejected_reason"])


if __name__ == "__main__":
    unittest.main()
