"""K2-HW-R unit tests: thermal/RAM arm abort, context verification, concurrency isolation, permission."""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from knowledge.k2hw_followup.direct_256k import check_safety_thresholds, extract_marker_accuracy
from knowledge.k2hw_followup.parallel_runner import is_safe_k2hw_permission, run_concurrent_opencode_with_cancel


class TestK2HWFollowup(unittest.TestCase):
    def test_thermal_and_ram_guard_triggers_arm_stop(self) -> None:
        self.assertIsNone(check_safety_thresholds([{"idx": 0, "temp_c": 85}, {"idx": 1, "temp_c": 85}], 20000))
        self.assertIn("90C", check_safety_thresholds([{"idx": 0, "temp_c": 90}], 20000) or "")
        self.assertIn("92C", check_safety_thresholds([{"idx": 1, "temp_c": 92}], 20000) or "")
        self.assertIn("4096", check_safety_thresholds([{"idx": 0, "temp_c": 60}], 3500) or "")

    def test_direct_context_fact_accuracy_checker(self) -> None:
        facts = {"start": "TRC-111", "middle": "SID-222", "end": "ERR-333"}
        res_ok = extract_marker_accuracy("Found TRC-111, session SID-222, code ERR-333.", facts)
        self.assertEqual(res_ok["matched"], 3)
        self.assertEqual(res_ok["total"], 3)
        res_partial = extract_marker_accuracy("Only TRC-111 seen.", facts)
        self.assertEqual(res_partial["matched"], 1)

    def test_safe_permission_allows_awk_comparison_rejects_redirect(self) -> None:
        ok1, _ = is_safe_k2hw_permission({
            "permission": "bash",
            "metadata": {"command": "python3 -m runtime.inventory exec ep_42d07b7a \"awk -F'|' '$3 > 1.0 {print $1}' /tmp/log\""},
        })
        self.assertTrue(ok1)

        ok2, _ = is_safe_k2hw_permission({
            "permission": "bash",
            "metadata": {"command": "echo bad > /etc/passwd"},
        })
        self.assertFalse(ok2)

    def test_concurrent_cancellation_isolation_mock(self) -> None:
        aborted = []
        created = iter(["ses_1", "ses_2", "ses_3"])
        poll_count = 0

        def fake_req(self, method, path, body=None, timeout=30):
            nonlocal poll_count
            if path == "/session":
                return 200, {"id": next(created)}
            if path.endswith("/prompt_async"):
                return 204, None
            if path == "/permission":
                return 200, []
            if path.endswith("/abort"):
                aborted.append(path)
                return 200, True
            if path == "/session/status":
                poll_count += 1
                if poll_count < 3:
                    return 200, {"ses_1": {"type": "busy"}, "ses_2": {"type": "busy"}, "ses_3": {"type": "busy"}}
                return 200, {}
            if path == "/session/ses_1/message":
                return 200, [{"info": {"id": "m1", "role": "assistant", "finish": "cancelled", "time": {"created": 1, "completed": 2}}, "parts": []}]
            if path in ("/session/ses_2/message", "/session/ses_3/message"):
                sid = path.split("/")[2]
                return 200, [{"info": {"id": f"m_{sid}", "role": "assistant", "finish": "stop", "time": {"created": 1, "completed": 3}, "tokens": {"input": 10, "output": 5, "reasoning": 2, "cache": {"read": 0, "write": 0}}}, "parts": [{"type": "text", "text": f"OK_{sid}"}]}]
            return 404, None

        with patch("knowledge.k2r_eval.runner.OpenCodeClient.request", new=fake_req):
            res = run_concurrent_opencode_with_cancel(
                workspace_dir="/tmp/fake",
                prompts=[("T1", "p1"), ("T2", "p2"), ("T3", "p3")],
                cancel_index=0,
                cancel_after_s=0.01,
                poll_interval_s=0.01,
            )
        self.assertEqual(aborted, ["/session/ses_1/abort"])
        self.assertFalse(res["sessions"][0]["terminal_stop"])
        self.assertTrue(res["sessions"][1]["terminal_stop"])
        self.assertTrue(res["sessions"][2]["terminal_stop"])


if __name__ == "__main__":
    unittest.main()
