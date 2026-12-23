"""Comprehensive regression tests for K4-FINAL-REMEDIATION (K4-01..K4-10)."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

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


def _write_cand(data_dir: Path, tid: str, content: str) -> str:
    d = data_dir / "harness_library_candidates" / "aiops" / "harnesses" / tid
    d.mkdir(parents=True, exist_ok=True)
    p = d / "EXPERIENCE.md"
    raw = content.encode("utf-8")
    p.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


# ---------------------------------------------------------------------------
# K4-08/09/10: Retrospective reflect 501
# ---------------------------------------------------------------------------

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
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# K4-01/02: Checksum validation (missing, invalid, stale, exact) for accept & reject
# ---------------------------------------------------------------------------

def test_k4_01_02_review_checksum_validation_and_stale_abort(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_sha"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    sha1 = _write_cand(data_dir, "cand_sha_1", "# cand_sha_1\n- **cue**: c\n- **lesson**: l\n")
    sha2 = _write_cand(data_dir, "cand_sha_2", "# cand_sha_2\n- **cue**: c\n- **lesson**: l\n")

    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        for action in ("accept", "reject"):
            # Missing checksum -> 400
            c0, b0 = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_sha_1/{action}", method="POST", body={})
            assert c0 == 400 and b0["error_code"] == "MISSING_CHECKSUM"
            # Invalid checksum -> 400
            c1, b1 = _req(
                f"http://127.0.0.1:{port}/api/harness/candidates/cand_sha_1/{action}",
                method="POST",
                body={"expected_sha256": "not-a-sha"},
            )
            assert c1 == 400 and b1["error_code"] == "INVALID_CHECKSUM"

        # Mutate cand_sha_1 after Owner viewed sha1 -> stale 409 for both accept & reject
        new_sha1 = _write_cand(data_dir, "cand_sha_1", "# cand_sha_1\n- **cue**: c\n- **lesson**: modified\n")
        assert new_sha1 != sha1
        for action in ("accept", "reject"):
            cs, bs = _req(
                f"http://127.0.0.1:{port}/api/harness/candidates/cand_sha_1/{action}",
                method="POST",
                body={"expected_sha256": sha1},
            )
            assert cs == 409 and bs["error_code"] == "STALE_CHECKSUM"
            assert bs["actual_sha256"] == new_sha1
        assert not (data_dir / "harness_library" / "aiops" / "harnesses" / "cand_sha_1").exists()

        # Exact hash succeeds
        ca, ba = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/cand_sha_1/accept",
            method="POST",
            body={"expected_sha256": new_sha1, "review_note": "Verified"},
        )
        assert ca == 200 and ba["status"] == "accepted" and ba["sha256"] == new_sha1
        cr, br = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/cand_sha_2/reject",
            method="POST",
            body={"expected_sha256": sha2, "reason": "No"},
        )
        assert cr == 200 and br["status"] == "rejected" and br["sha256"] == sha2
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# K4-03/04: State consistency, concurrency, rollback, corrupt metadata, missing lesson
# ---------------------------------------------------------------------------

def test_k4_03_04_state_consistency_concurrency_rollback_and_corrupt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_rb"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    sha_a = _write_cand(data_dir, "cand_a", "# cand_a\n- **cue**: c\n- **lesson**: l\n")
    sha_r = _write_cand(data_dir, "cand_r", "# cand_r\n- **cue**: c\n- **lesson**: l\n")
    sha_race = _write_cand(data_dir, "cand_race", "# cand_race\n- **cue**: c\n- **lesson**: l\n")
    sha_bad = _write_cand(data_dir, "cand_no_lesson", "# cand_no_lesson\n- **cue**: c\n")

    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        # Missing lesson -> 422
        cl, bl = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/cand_no_lesson/accept",
            method="POST",
            body={"expected_sha256": sha_bad},
        )
        assert cl == 422 and bl["error_code"] == "INVALID_CANDIDATE_EXPERIENCE"

        # Inject failure during rebuild_index -> 500 PROMOTION_ROLLBACK, clean state, retry succeeds
        orig_rebuild = web_server.Library.rebuild_index

        def _boom(self):
            raise RuntimeError("injected index failure")

        monkeypatch.setattr(web_server.Library, "rebuild_index", _boom)
        crb, brb = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/cand_a/accept",
            method="POST",
            body={"expected_sha256": sha_a},
        )
        assert crb == 500 and brb["error_code"] == "PROMOTION_ROLLBACK" and brb["rolled_back"] is True
        assert not (data_dir / "harness_library" / "aiops" / "harnesses" / "cand_a").exists()

        monkeypatch.setattr(web_server.Library, "rebuild_index", orig_rebuild)
        c_ok, _ = _req(
            f"http://127.0.0.1:{port}/api/harness/candidates/cand_a/accept",
            method="POST",
            body={"expected_sha256": sha_a},
        )
        assert c_ok == 200
        # Cross-action & retry on accepted
        c_dup, b_dup = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_a/accept", method="POST", body={"expected_sha256": sha_a})
        assert c_dup == 409 and b_dup["error_code"] == "ALREADY_ACCEPTED"
        c_cross, b_cross = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_a/reject", method="POST", body={"expected_sha256": sha_a})
        assert c_cross == 409 and b_cross["error_code"] == "REVIEW_CONFLICT"

        # Reject -> retry & cross-action
        assert _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_r/reject", method="POST", body={"expected_sha256": sha_r})[0] == 200
        assert _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_r/reject", method="POST", body={"expected_sha256": sha_r})[1]["error_code"] == "ALREADY_REJECTED"
        assert _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_r/accept", method="POST", body={"expected_sha256": sha_r})[1]["error_code"] == "REVIEW_CONFLICT"

        # Concurrent accept vs reject on cand_race -> exactly one 200 and one 409
        results: list[int] = []
        def _worker(act: str):
            code, _ = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_race/{act}", method="POST", body={"expected_sha256": sha_race})
            results.append(code)
        t1 = threading.Thread(target=_worker, args=("accept",))
        t2 = threading.Thread(target=_worker, args=("reject",))
        t1.start(); t2.start(); t1.join(); t2.join()
        assert sorted(results) == [200, 409]

        # Corrupt candidate_reviews.json -> 500 CORRUPT_REVIEW_METADATA (never treated as empty!)
        rev_p = data_dir / "harness_library_candidates" / "aiops" / "candidate_reviews.json"
        rev_p.write_text("{corrupt", encoding="utf-8")
        c_cor, b_cor = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_r/reject", method="POST", body={"expected_sha256": sha_r})
        assert c_cor == 500 and b_cor["error_code"] == "CORRUPT_REVIEW_METADATA"
    finally:
        server.shutdown()
        server.server_close()


# ---------------------------------------------------------------------------
# K4-05: Real telemetry slot parser (0/1/2/3 active, queue, unavailable)
# ---------------------------------------------------------------------------

def test_k4_05_real_strata_slot_parser(monkeypatch: pytest.MonkeyPatch) -> None:
    for run_n, q_n, exp_avail in ((0, 0, 3), (1, 0, 2), (2, 0, 1), (3, 0, 0), (2, 1, 1)):
        monkeypatch.setattr(
            web_server,
            "collect_telemetry",
            lambda r=run_n, q=q_n: {
                "metrics_available": True,
                "parallel": 3,
                "strata_metrics": {"live": {"parallel": 3, "running": r, "queued": q}},
            },
        )
        st = web_server._query_strata_slot_status()
        assert st["status"] == "measured"
        assert st["parallel"] == 3 and st["running"] == run_n and st["queued"] == q_n and st["available"] == exp_avail

    monkeypatch.setattr(web_server, "collect_telemetry", lambda: {"metrics_available": False, "live": None})
    assert web_server._query_strata_slot_status()["status"] == "unknown"
    def _raise():
        raise RuntimeError("strata down")
    monkeypatch.setattr(web_server, "collect_telemetry", _raise)
    st_err = web_server._query_strata_slot_status()
    assert st_err["status"] == "unknown" and st_err["available"] is None


# ---------------------------------------------------------------------------
# K4-06 & K4-07: Artifact validation, task_id/domain validation, symlink escape
# ---------------------------------------------------------------------------

def test_k4_06_07_validation_missing_artifact_and_symlink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_val"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        monkeypatch.setattr(
            web_server,
            "collect_telemetry",
            lambda: {"metrics_available": True, "parallel": 3, "live": {"parallel": 3, "running": 0, "queued": 0}},
        )
        import urllib.parse as _up
        for bad_tid in (".", "..", "../evil", "a..b"):
            c, b = _req(f"http://127.0.0.1:{port}/api/harness/improve", method="POST", body={"task_id": bad_tid, "prompt": "check"})
            assert c == 400 and b["error_code"] == "INVALID_TASK_ID"
            ca, ba = _req(f"http://127.0.0.1:{port}/api/harness/candidates/{_up.quote(bad_tid, safe='').replace('.', '%2e')}/accept", method="POST", body={"expected_sha256": "a" * 64})
            assert ca == 400 and ba["error_code"] == "INVALID_TASK_ID"

        cd, bd = _req(
            f"http://127.0.0.1:{port}/api/harness/improve",
            method="POST",
            body={"task_id": "valid_t1", "domain": "../evil", "prompt": "check"},
        )
        assert cd == 400 and bd["error_code"] == "INVALID_DOMAIN"

        # Symlink outside root must be rejected (404)
        cand_root = data_dir / "harness_library_candidates" / "aiops" / "harnesses" / "sym_t"
        cand_root.mkdir(parents=True, exist_ok=True)
        outside = tmp_path / "secret.md"
        outside.write_text("TOP_SECRET", encoding="utf-8")
        try:
            os.symlink(outside, cand_root / "EXPERIENCE.md")
            cs, _ = _req(f"http://127.0.0.1:{port}/api/harness/file?rel_path=candidate_experiences/sym_t/EXPERIENCE.md")
            assert cs in (403, 404)
        except OSError:
            pass
    finally:
        server.shutdown()
        server.server_close()

    # K4-06: schedule.run_task returns ok without creating EXPERIENCE.md -> INCOMPLETE
    monkeypatch.setattr(harness_adapter, "get_active_model", lambda *a, **kw: "qwen4-35b-a3b-compact")
    monkeypatch.setattr(harness_adapter.OpencodeSubstrate, "preflight", lambda self: None)
    monkeypatch.setattr(
        harness_adapter.schedule,
        "run_task",
        lambda *a, **kw: SimpleNamespace(status="ok", errors=[], to_dict=lambda: {"status": "ok"}),
    )
    res_inc = harness_adapter.run_propose_probe_compose(
        "k4_no_art_1",
        "check",
        data_dir=data_dir,
        candidate_only=True,
        k=1,
    )
    assert res_inc["ok"] is False
    assert res_inc["status"] == "INCOMPLETE"
    assert res_inc["error_code"] == "MISSING_CANDIDATE_ARTIFACT"


def test_k4_04_concurrent_different_ids_and_granular_rollback_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify concurrent different-ID reviews, failure at EXPERIENCE/INDEX/metadata, retry, and Library readability."""
    data_dir = tmp_path / "k4_gran"
    (data_dir / "workspace" / "portal_live").mkdir(parents=True, exist_ok=True)
    live_root = data_dir / "harness_library" / "aiops"
    (live_root / "harnesses" / "ses_base_1").mkdir(parents=True, exist_ok=True)
    (live_root / "harnesses" / "ses_base_1" / "EXPERIENCE.md").write_text("# ses_base_1\n- **cue**: c\n- **lesson**: l\n", encoding="utf-8")
    from harness2.core.library import Library
    from runtime.strata_substrate import STRATA_SURFACE
    lib = Library(data_dir / "harness_library", "aiops", STRATA_SURFACE)
    lib.rebuild_index()
    idx_sha_before = hashlib.sha256((live_root / "INDEX.md").read_bytes()).hexdigest()

    sha_d1 = _write_cand(data_dir, "cand_diff_1", "# cand_diff_1\n- **cue**: c1\n- **lesson**: l1\n")
    sha_d2 = _write_cand(data_dir, "cand_diff_2", "# cand_diff_2\n- **cue**: c2\n- **lesson**: l2\n")
    sha_f1 = _write_cand(data_dir, "cand_fail_exp", "# cand_fail_exp\n- **cue**: f1\n- **lesson**: l1\n")
    sha_f2 = _write_cand(data_dir, "cand_fail_meta", "# cand_fail_meta\n- **cue**: f2\n- **lesson**: l2\n")

    server, port, _ = _start_server(data_dir, monkeypatch)
    try:
        # 1) Concurrent review of DIFFERENT candidate IDs -> both succeed, zero lost update
        res_diff: list[tuple[int, dict]] = []
        def _acc(tid: str, sha: str):
            res_diff.append(_req(f"http://127.0.0.1:{port}/api/harness/candidates/{tid}/accept", method="POST", body={"expected_sha256": sha}))
        t1 = threading.Thread(target=_acc, args=("cand_diff_1", sha_d1))
        t2 = threading.Thread(target=_acc, args=("cand_diff_2", sha_d2))
        t1.start(); t2.start(); t1.join(); t2.join()
        assert [c for c, _ in res_diff] == [200, 200]
        rev_data = json.loads((data_dir / "harness_library_candidates" / "aiops" / "candidate_reviews.json").read_text(encoding="utf-8"))
        assert rev_data["cand_diff_1"]["status"] == "accepted"
        assert rev_data["cand_diff_2"]["status"] == "accepted"
        idx_sha_mid = hashlib.sha256((live_root / "INDEX.md").read_bytes()).hexdigest()
        assert idx_sha_mid != idx_sha_before

        # 2) Failure when writing EXPERIENCE.md (Path.replace on .EXPERIENCE.md.tmp) -> rollback & retry
        orig_replace = Path.replace
        def _fail_exp_replace(self: Path, target: Path):
            if ".EXPERIENCE.md.tmp." in self.name:
                raise OSError("disk full writing EXPERIENCE.md")
            return orig_replace(self, target)
        monkeypatch.setattr(Path, "replace", _fail_exp_replace)
        cf1, bf1 = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_fail_exp/accept", method="POST", body={"expected_sha256": sha_f1})
        assert cf1 == 500 and bf1["error_code"] == "PROMOTION_ROLLBACK"
        assert hashlib.sha256((live_root / "INDEX.md").read_bytes()).hexdigest() == idx_sha_mid
        assert not (live_root / "harnesses" / "cand_fail_exp").exists()
        monkeypatch.setattr(Path, "replace", orig_replace)
        assert _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_fail_exp/accept", method="POST", body={"expected_sha256": sha_f1})[0] == 200
        idx_sha_after_f1 = hashlib.sha256((live_root / "INDEX.md").read_bytes()).hexdigest()

        # 3) Failure when writing review metadata (_save_candidate_reviews) -> rollback EXPERIENCE + INDEX, then retry
        orig_save = web_server._save_candidate_reviews
        def _fail_save(*a, **kw):
            raise OSError("io error writing candidate_reviews.json")
        monkeypatch.setattr(web_server, "_save_candidate_reviews", _fail_save)
        cf2, bf2 = _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_fail_meta/accept", method="POST", body={"expected_sha256": sha_f2})
        assert cf2 == 500 and bf2["error_code"] == "PROMOTION_ROLLBACK"
        assert hashlib.sha256((live_root / "INDEX.md").read_bytes()).hexdigest() == idx_sha_after_f1
        assert not (live_root / "harnesses" / "cand_fail_meta").exists()
        monkeypatch.setattr(web_server, "_save_candidate_reviews", orig_save)
        assert _req(f"http://127.0.0.1:{port}/api/harness/candidates/cand_fail_meta/accept", method="POST", body={"expected_sha256": sha_f2})[0] == 200

        # 4) Native Library reads all entries cleanly after recovery
        entries = lib.entries()
        assert entries == ["cand_diff_1", "cand_diff_2", "cand_fail_exp", "cand_fail_meta", "ses_base_1"]
        assert "cand_fail_meta" in lib.index.read_text(encoding="utf-8")
    finally:
        server.shutdown()
        server.server_close()


def test_k4_06_ppc_incomplete_when_lesson_empty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "k4_empty_lesson"
    monkeypatch.setattr(harness_adapter, "get_active_model", lambda *a, **kw: "qwen4-35b-a3b-compact")
    monkeypatch.setattr(harness_adapter.OpencodeSubstrate, "preflight", lambda self: None)

    def _fake_run_task(tid, k, **kw):
        lib = kw["library"]
        d = lib.entry_dir(tid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "EXPERIENCE.md").write_text(f"# {tid}\n- adopted: `c1`\n- **cue**: c\n- **lesson**: \n", encoding="utf-8")
        return SimpleNamespace(status="ok", errors=[], to_dict=lambda: {"status": "ok"})

    monkeypatch.setattr(harness_adapter.schedule, "run_task", _fake_run_task)
    res = harness_adapter.run_propose_probe_compose("k4_empty_l", "check", data_dir=data_dir, candidate_only=True, k=1)
    assert res["ok"] is False and res["status"] == "INCOMPLETE" and res["error_code"] == "MISSING_CANDIDATE_ARTIFACT"
