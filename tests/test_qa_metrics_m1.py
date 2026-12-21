"""Unit tests for M1 QA measurement parser (tool/SQL/traceback/retry/dedup/cache eviction)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from runtime.qa_metrics import parse_strata_engine_slice, parse_trajectory_events


def _write_traj(path: Path, events: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8")


def _tool_ev(call_id: str, tool: str, status: str, output: str, *, exit_code: int | None = 0, cmd: str = "echo hi", sid: str = "s1") -> dict:
    meta = {} if exit_code is None else {"exit": exit_code}
    return {
        "type": "tool_use",
        "sessionID": sid,
        "part": {
            "type": "tool",
            "tool": tool,
            "callID": call_id,
            "state": {
                "status": status,
                "input": {"command": cmd},
                "output": output,
                "metadata": meta,
                "time": {"start": 100, "end": 150},
            },
        },
    }


class TestQAMetricsM1(unittest.TestCase):
    def test_completed_with_python_traceback_and_sql_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "traj.jsonl"
            _write_traj(p, [
                _tool_ev("c1", "bash", "completed", "Traceback (most recent call last):\n  File \"x.py\", line 1\nKeyError: 'x'", exit_code=0),
                _tool_ev("c2", "bash", "completed", "Msg 207, Level 16, State 1, Line 1\nInvalid column name 'bad_col'.", exit_code=0),
                _tool_ev("c3", "bash", "completed", 'ERROR:  relation "missing_tbl" does not exist', exit_code=0),
            ])
            res = parse_trajectory_events(p)
        self.assertEqual(res["tool_calls"], 3)
        self.assertEqual(res["tool_status_completed"], 3)
        self.assertEqual(res["native_tool_errors"], 0)
        self.assertEqual(res["execution_errors"], 3)
        self.assertEqual(res["failed_attempts"], 3)

    def test_structured_ok_false_nonzero_exit_and_native_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "traj.jsonl"
            _write_traj(p, [
                _tool_ev("c1", "bash", "completed", json.dumps({"ok": False, "error": "ModuleNotFoundError: pytds"}), exit_code=0),
                _tool_ev("c2", "bash", "completed", "command failed", exit_code=2),
                _tool_ev("c3", "write", "error", "Permission denied outside workspace", exit_code=None),
            ])
            res = parse_trajectory_events(p)
        self.assertEqual(res["tool_calls"], 3)
        self.assertEqual(res["native_tool_errors"], 1)
        self.assertEqual(res["execution_errors"], 2)
        self.assertEqual(res["failed_attempts"], 3)

    def test_false_positive_guards_warnings_and_error_words_in_data(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "traj.jsonl"
            _write_traj(p, [
                _tool_ev("c1", "bash", "completed", "WARNING: deprecated flag\n0 errors found", exit_code=0),
                _tool_ev("c2", "bash", "completed", json.dumps({"systems": [{"last_check_status": "UNREACHABLE"}], "error_count": 0}), exit_code=0),
                _tool_ev("c3", "bash", "completed", "log_reuse_wait_desc: NOTHING\nstatus: OK", exit_code=0),
            ])
            res = parse_trajectory_events(p)
        self.assertEqual(res["tool_calls"], 3)
        self.assertEqual(res["execution_errors"], 0)
        self.assertEqual(res["domain_errors"], 0)
        self.assertEqual(res["failed_attempts"], 0)
        self.assertEqual(res["unknown_execution_status"], 0)

    def test_unknown_exit_and_retry_recovery_and_callid_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "traj.jsonl"
            _write_traj(p, [
                # Unknown exit (no metadata.exit, no structured ok)
                _tool_ev("c0", "bash", "completed", "plain output without exit code", exit_code=None, cmd="echo plain"),
                # Duplicate events for same callID c1 (only counted once)
                _tool_ev("c1", "bash", "completed", "Msg 207, Level 16, State 1\nInvalid column", exit_code=1, cmd="python3 -m runtime.inventory exec ep_1 'SELECT bad'"),
                _tool_ev("c1", "bash", "completed", "Msg 207, Level 16, State 1\nInvalid column", exit_code=1, cmd="python3 -m runtime.inventory exec ep_1 'SELECT bad'"),
                # Unrelated tool call in between (must NOT be counted as retry of c1)
                _tool_ev("c2", "bash", "completed", "ok", exit_code=0, cmd="docker ps"),
                # Actual retry of ep_1 that succeeds
                _tool_ev("c3", "bash", "completed", json.dumps({"ok": True, "rows": [[1]]}), exit_code=0, cmd="python3 -m runtime.inventory exec ep_1 'SELECT 1'"),
            ])
            res = parse_trajectory_events(p)
        self.assertEqual(res["tool_calls"], 4)
        self.assertEqual(res["unknown_execution_status"], 1)
        self.assertEqual(res["failed_attempts"], 1)
        self.assertEqual(res["retries"], 1)
        self.assertEqual(res["recovered_failures"], 1)

    def test_cache_eviction_counter_delta_reset_and_missing_baseline(self) -> None:
        log_same = "strata serve: conversation cache: parked=12 evictions=105\n" * 4
        r_same = parse_strata_engine_slice(log_same, baseline_evictions=105)
        self.assertEqual(r_same["eviction_delta"], 0)
        self.assertEqual(r_same["eviction_end"], 105)

        log_inc = "strata serve: evictions=100\nstrata serve: evictions=105\n"
        r_inc = parse_strata_engine_slice(log_inc, baseline_evictions=98)
        self.assertEqual(r_inc["eviction_delta"], 7)

        log_reset = "strata serve: evictions=105\nstrata serve: evictions=2\n"
        r_reset = parse_strata_engine_slice(log_reset, baseline_evictions=100)
        self.assertEqual(r_reset["eviction_delta"], "UNKNOWN")
        self.assertTrue(r_reset["eviction_reset_or_restart"])

        r_missing = parse_strata_engine_slice(log_inc, baseline_evictions=None)
        self.assertEqual(r_missing["eviction_delta"], "UNKNOWN")
        self.assertEqual(r_missing["eviction_cumulative_min"], 100)
        self.assertEqual(r_missing["eviction_cumulative_max"], 105)

        log_restart = "[strata] 2026-12-21 engine started: strata\nstrata serve: evictions=3\n"
        r_restart = parse_strata_engine_slice(log_restart, baseline_evictions=100)
        self.assertEqual(r_restart["eviction_delta"], "UNKNOWN")
        self.assertTrue(r_restart["eviction_reset_or_restart"])

        r_interleaved = parse_strata_engine_slice(log_inc, baseline_evictions=98, isolated=False)
        self.assertEqual(r_interleaved["eviction_delta"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
