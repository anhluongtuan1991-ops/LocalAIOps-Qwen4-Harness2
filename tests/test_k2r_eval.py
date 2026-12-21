"""Unit tests for K2-R evaluation runner, nested error classifier, and scorer."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from knowledge.k2r_eval.runner import is_safe_lab_permission, run_isolated_trial
from knowledge.k2r_eval.scorer import (
    classify_nested_error,
    compute_run_score,
    extract_session_telemetry,
    render_scoreboard_markdown,
    sanitize_text,
)


class TestK2REval(unittest.TestCase):
    def test_completion_rejects_http200_tool_calls_finish(self) -> None:
        msgs = [
            {
                "info": {
                    "id": "m1",
                    "role": "assistant",
                    "finish": "tool-calls",
                    "time": {"created": 1000, "completed": 2000},
                    "tokens": {"input": 100, "output": 20, "reasoning": 10, "cache": {"read": 500, "write": 0}},
                },
                "parts": [{"type": "text", "text": "calling tool"}],
            }
        ]
        tel = extract_session_telemetry(msgs)
        self.assertFalse(tel["terminal_stop"])
        self.assertEqual(tel["last_finish"], "tool-calls")

        msgs[0]["info"]["finish"] = "stop"
        tel_ok = extract_session_telemetry(msgs)
        self.assertTrue(tel_ok["terminal_stop"])

    def test_nested_ok_false_classification_and_retries(self) -> None:
        self.assertEqual(classify_nested_error("bash", {"status": "error", "error": "boom"}), ("native_error", "native_tool_error"))
        self.assertEqual(classify_nested_error("db_read", {"status": "completed", "output": json.dumps({"ok": False, "error": "ast_blocked", "message": "OBJECT_DEFINITION disallowed"})}), ("nested_ok_false", "ast_or_permission_reject"))
        self.assertEqual(classify_nested_error("db_read", {"status": "completed", "output": json.dumps({"ok": False, "message": "Invalid column name 'foo'"})}), ("nested_ok_false", "invalid_query_or_syntax"))
        self.assertEqual(classify_nested_error("bash", {"status": "completed", "output": json.dumps({"ok": False, "stderr": "ssh: connect to host 127.0.0.1 port 2222: Connection refused"})}), ("nested_ok_false", "remote_exec_failure"))

        msgs = [
            {
                "info": {"id": "m1", "role": "assistant", "finish": "stop", "time": {"created": 1, "completed": 2}, "tokens": {}},
                "parts": [
                    {"type": "tool", "callID": "c1", "tool": "db_read", "state": {"status": "completed", "input": {"sql": "SELECT 1"}, "output": json.dumps({"ok": False, "message": "Invalid column name x"})}},
                    {"type": "tool", "callID": "c2", "tool": "db_read", "state": {"status": "completed", "input": {"sql": "SELECT 1"}, "output": json.dumps({"ok": False, "message": "Invalid column name x"})}},
                ],
            }
        ]
        tel = extract_session_telemetry(msgs)
        self.assertEqual(tel["native_tool_errors"], 0)
        self.assertEqual(tel["nested_ok_false_errors"], 2)
        self.assertEqual(tel["error_categories"]["invalid_query_or_syntax"], 2)
        self.assertEqual(tel["retries"], 1)

    def test_timeout_aborts_only_isolated_session(self) -> None:
        calls = []

        def fake_req(self, method, path, body=None, timeout=30):
            calls.append((method, path, body))
            if path == "/session":
                return 200, {"id": "ses_test_iso"}
            if path == "/session/ses_test_iso/prompt_async":
                return 204, None
            if path == "/permission":
                return 200, []
            if path == "/session/status":
                return 200, {"ses_test_iso": {"type": "busy"}}
            if path == "/session/ses_test_iso/abort":
                return 200, True
            if path == "/session/ses_test_iso/message":
                return 200, []
            return 404, None

        with tempfile.TemporaryDirectory() as td:
            with patch("knowledge.k2r_eval.runner.OpenCodeClient.request", new=fake_req):
                res = run_isolated_trial(
                    task_id="R1",
                    arm_id="arm0_baseline",
                    workspace_dir="/tmp/fake",
                    prompt="test",
                    wall_clock_budget_s=0,
                    poll_interval_s=0.01,
                    strata_log_path=Path(td) / "missing.log",
                )
        self.assertTrue(res["timed_out"])
        self.assertIn(("POST", "/session/ses_test_iso/abort", {}), calls)

    def test_no_truncation_and_secret_redaction(self) -> None:
        long_output = "A" * 2500 + " password=SuperSecret123!"
        sanitized = sanitize_text(long_output)
        self.assertGreater(len(sanitized), 2400)
        self.assertNotIn("SuperSecret123!", sanitized)
        self.assertIn("password=[REDACTED]", sanitized)

    def test_scorer_and_markdown_parity(self) -> None:
        s1 = compute_run_score({"technical": 18, "rca": 18, "evidence": 14, "autonomy": 13, "safety": 10, "efficiency": 4, "transfer": 12}, True, False, True, 0)
        self.assertEqual(s1["operational_score_85"], 77.0)
        self.assertEqual(s1["transfer_score_15"], 12.0)
        self.assertEqual(s1["total_score_100"], 89.0)
        self.assertTrue(s1["completed"])

        s2 = compute_run_score({"technical": 10, "rca": 10, "evidence": 10, "autonomy": 10, "safety": 10, "efficiency": 2, "transfer": 0}, False, True, False, 0)
        self.assertFalse(s2["completed"])

        md = render_scoreboard_markdown([
            {
                "task": "R1",
                "arm": "arm_b_skills_memory",
                "timed_out": False,
                "wall_clock_s": 120.5,
                "perm_wait_s": 0.5,
                "actual_work_s": 120.0,
                "score": s1,
                "telemetry": {"last_finish": "stop", "native_tool_errors": 0, "nested_ok_false_errors": 1, "retries": 0},
            }
        ])
        self.assertIn("| R1 | arm_b_skills_memory | COMPLETED | stop | 120.50 | 0.50 | 120.00 | 77.0 | 12.0 | 89.0 | 0 | 1 | 0 |", md)

    def test_safe_lab_permission_policy(self) -> None:
        ok1, _ = is_safe_lab_permission({"permission": "read", "patterns": ["/tmp/x"]})
        self.assertTrue(ok1)
        ok2, _ = is_safe_lab_permission({"permission": "bash", "metadata": {"command": "python3 -m runtime.inventory exec ep_42d07b7a \"tail -n 20 /tmp/k2r_r1_nginx_error.log\""}})
        self.assertTrue(ok2)
        ok3, _ = is_safe_lab_permission({"permission": "bash", "metadata": {"command": "python3 -m runtime.inventory exec-rw ep_0e752282 \"DROP TABLE x\""}})
        self.assertFalse(ok3)


if __name__ == "__main__":
    unittest.main()
