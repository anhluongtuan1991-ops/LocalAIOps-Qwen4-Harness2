"""Targeted regression tests for K4-CORE Native Experience Learning contract & guards."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from runtime import harness_adapter, web_server


def _start_server(data_dir: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(web_server, "DEFAULT_DATA_DIR", data_dir)
    from runtime.agent_loop import SessionStore

    store = SessionStore(data_dir / "data" / "sessions.db")
    monkeypatch.setattr(web_server, "STORE", store)
    server = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server, port, store


def _req(url: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    r = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_k4_retrospective_reflect_returns_501_truthfully(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_501"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    server, port, store = _start_server(data_dir, monkeypatch)
    try:
        sid = store.create_session("K4 Reflect 501")["id"]
        code, body = _req(f"http://127.0.0.1:{port}/api/sessions/{sid}/reflect", method="POST", body={})
        assert code == 501
        assert body["ok"] is False
        assert body["error_code"] == "NATIVE_INCOMPATIBLE"
        assert body["supported_mode"] == "task_scoped_ppc"
        assert body["ppc_endpoint"] == "/api/harness/improve"
        assert body["candidate_only_default"] is True
        assert body["k"] == 1
    finally:
        server.shutdown()
        server.server_close()


def test_k4_improve_guards_parallel_candidate_duplicate_and_busy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_guards"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    (data_dir / "data").mkdir(parents=True, exist_ok=True)
    (data_dir / "data" / "chat_live_exclusive.flag").write_text("1", encoding="utf-8")

    # Existing live entry to verify duplicate protection across live & candidate
    live_entry = data_dir / "harness_library" / "aiops" / "harnesses" / "ses_existing_live"
    live_entry.mkdir(parents=True, exist_ok=True)
    (live_entry / "EXPERIENCE.md").write_text("# Live\n", encoding="utf-8")
    (data_dir / "harness_library" / "aiops" / "INDEX.md").write_text("# Index\n", encoding="utf-8")

    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        # 1) When parallel < 2 and chat_live_exclusive is active -> 409 CHAT_LIVE_EXCLUSIVE
        monkeypatch.setattr(web_server, "_current_strata_slots", lambda: (1, 0))
        c1, b1 = _req(f"http://127.0.0.1:{port}/api/harness/improve", method="POST", body={"task_id": "t1", "prompt": "check"})
        assert c1 == 409 and b1["error_code"] == "CHAT_LIVE_EXCLUSIVE"

        # 2) When parallel == 3 -> guard allows PPC
        monkeypatch.setattr(web_server, "_current_strata_slots", lambda: (3, 0))

        # 2a) candidate_only=False is always forbidden on /improve -> 403
        c2, b2 = _req(
            f"http://127.0.0.1:{port}/api/harness/improve",
            method="POST",
            body={"task_id": "t2", "prompt": "check", "candidate_only": False},
        )
        assert c2 == 403 and b2["error_code"] == "CANDIDATE_ONLY_REQUIRED"

        # 2a-bis) All Strata slots busy -> 409 SLOTS_BUSY
        monkeypatch.setattr(web_server, "_current_strata_slots", lambda: (3, 3))
        cb, bb = _req(
            f"http://127.0.0.1:{port}/api/harness/improve",
            method="POST",
            body={"task_id": "t_slots", "prompt": "check"},
        )
        assert cb == 409 and bb["error_code"] == "SLOTS_BUSY"
        monkeypatch.setattr(web_server, "_current_strata_slots", lambda: (3, 0))

        # 2b) Invalid task_id -> 400
        c3, b3 = _req(
            f"http://127.0.0.1:{port}/api/harness/improve",
            method="POST",
            body={"task_id": "../bad", "prompt": "check"},
        )
        assert c3 == 400 and b3["error_code"] == "INVALID_TASK_ID"

        # 2c) Duplicate task_id matching live library -> 409 DUPLICATE_TASK_ID
        c4, b4 = _req(
            f"http://127.0.0.1:{port}/api/harness/improve",
            method="POST",
            body={"task_id": "ses_existing_live", "prompt": "check"},
        )
        assert c4 == 409 and b4["error_code"] == "DUPLICATE_TASK_ID"

        # 2d) Concurrent PPC lock held -> 409 PPC_ALREADY_RUNNING
        assert web_server.PPC_LOCK.acquire(blocking=False)
        try:
            c5, b5 = _req(
                f"http://127.0.0.1:{port}/api/harness/improve",
                method="POST",
                body={"task_id": "t_busy", "prompt": "check"},
            )
            assert c5 == 409 and b5["error_code"] == "PPC_ALREADY_RUNNING"
        finally:
            web_server.PPC_LOCK.release()
    finally:
        server.shutdown()
        server.server_close()


def test_k4_candidate_experience_listing_review_accept_and_reject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_cand"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    for tid, conf in (("k4_lab_pilot_1", "medium"), ("k4_lab_pilot_2", "low")):
        cand_dir = data_dir / "harness_library_candidates" / "aiops" / "harnesses" / tid
        cand_dir.mkdir(parents=True, exist_ok=True)
        (cand_dir / "EXPERIENCE.md").write_text(
            f"# {tid}\n- adopted: `c1`  (run `op/c1`)\n- **cue**: pg lock\n- **lesson**: check pg_stat_activity\n- **evidence**: row_count=1\n- **confidence**: {conf}\n",
            encoding="utf-8",
        )

    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        ch, bh = _req(f"http://127.0.0.1:{port}/api/harness")
        assert ch == 200
        assert bh["reflection_status"]["task_scoped_ppc_available"] is True
        assert len(bh["candidate_experience_entries"]) == 2
        e0 = bh["candidate_experience_entries"][0]
        assert e0["provenance"] == "ppc_candidate"
        assert e0["status"] == "pending_review"
        assert e0["confidence"] == "medium"
        assert e0["run_id"] == "op/c1"
        assert bh["local_experience_entries"] == []

        cf, bf = _req(f"http://127.0.0.1:{port}/api/harness/file?rel_path=candidate_experiences/k4_lab_pilot_1/EXPERIENCE.md")
        assert cf == 200 and bf["provenance"] == "ppc_candidate" and "pg_stat_activity" in bf["content"]

        # Accept k4_lab_pilot_1 -> selectively copies EXPERIENCE.md to live library
        ca, ba = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/k4_lab_pilot_1/accept",
            method="POST",
            body={"review_note": "Verified on Lab"},
        )
        assert ca == 200 and ba["status"] == "accepted"
        assert (data_dir / "harness_library" / "aiops" / "harnesses" / "k4_lab_pilot_1" / "EXPERIENCE.md").is_file()
        # Duplicate accept blocked with 409
        cad, bad = _req(f"http://127.0.0.1:{port}/api/harness/candidates/k4_lab_pilot_1/accept", method="POST", body={})
        assert cad == 409 and bad["error_code"] == "DUPLICATE_LIVE_ENTRY"

        # Reject k4_lab_pilot_2 -> marks rejected, does NOT touch live library
        cr, br = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/k4_lab_pilot_2/reject",
            method="POST",
            body={"reason": "Low confidence"},
        )
        assert cr == 200 and br["status"] == "rejected"
        assert not (data_dir / "harness_library" / "aiops" / "harnesses" / "k4_lab_pilot_2").exists()

        ct, _ = _req(f"http://127.0.0.1:{port}/api/harness/file?rel_path=candidate_experiences/../../etc/passwd")
        assert ct == 403
    finally:
        server.shutdown()
        server.server_close()
