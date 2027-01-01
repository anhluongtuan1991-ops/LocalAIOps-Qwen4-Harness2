import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from runtime import web_server as ws


def _make_pending_item(sid: str, scope_key: str = "operational:", start_stage: str = "reflection", text: str = "ok") -> tuple:
    msgs = [
        {"info": {"id": f"u_{sid}", "role": "user"}, "parts": [{"type": "text", "text": text}]},
        {"info": {"id": f"a_{sid}", "role": "assistant", "finish": "stop"}, "parts": [{"type": "text", "text": "done"}]},
    ]
    return (sid, f"Title {sid}", msgs, f"sha_{sid}", start_stage, "/tmp/ws", scope_key)


def _setup_isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data_dir = tmp_path / "data"
    (data_dir / "auto_learning").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(ws, "DEFAULT_DATA_DIR", data_dir)
    monkeypatch.setattr(ws, "LEARNING_PER_SESSION_ERRORS", {})
    monkeypatch.setattr(ws, "LEARNING_FAILED_SESSION_REVS", {})
    return data_dir


def test_priority_validation_auth_scope_and_idempotency(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    # Configure admin token
    monkeypatch.setenv("AIOPS_ADMIN_TOKEN", "secret_admin_tok")
    ok_adm, _, _ = ws._is_admin_mutation_allowed({"X-Admin-Token": "secret_admin_tok"})
    assert ok_adm is True
    bad_adm, code_bad, _ = ws._is_admin_mutation_allowed({"X-Admin-Token": "wrong_tok"})
    assert bad_adm is False and code_bad == 403
    qa_only, code_qa, _ = ws._is_admin_mutation_allowed({"X-QA-Eval-Token": "qa_tok"})
    assert qa_only is False and code_qa == 403

    # Unknown scope must be rejected
    res_unk, code_unk = ws.manage_watcher_priority({"session_id": "ses_unknown"})
    assert code_unk == 400 and res_unk["error_code"] == "UNKNOWN_OR_UNVERIFIED_SCOPE"

    # Register authoritative scopes
    scopes_file = data_dir / "auto_learning" / "session_scopes.json"
    scopes_file.write_text(
        json.dumps(
            {
                "ses_eval_a": {"provenance_scope": "evaluation", "evaluation_scope": "scope-a"},
                "ses_done": {"provenance_scope": "operational", "evaluation_scope": None},
                "ses_await": {"provenance_scope": "operational", "evaluation_scope": None},
            }
        ),
        encoding="utf-8",
    )
    ws._save_durable_watcher_state(
        {
            "sessions": {
                "ses_done": {"status": "completed", "trace_sha": "s1"},
                "ses_await": {"status": "awaiting_trace_change", "trace_sha": "s2"},
            }
        }
    )

    # Terminal / awaiting / mismatch / bounds rejected
    assert ws.manage_watcher_priority({"session_id": "ses_done"})[1] == 409
    assert ws.manage_watcher_priority({"session_id": "ses_await"})[1] == 409
    assert ws.manage_watcher_priority({"session_id": "ses_eval_a", "expected_evaluation_scope": "wrong"})[1] == 409
    assert ws.manage_watcher_priority({"session_id": "ses_eval_a", "max_dispatches": 99})[1] == 400
    assert ws.manage_watcher_priority({"session_id": "ses_eval_a", "ttl_seconds": 10})[1] == 400

    # Valid grant + idempotent repeat + cancel
    r1, c1 = ws.manage_watcher_priority({"session_id": "ses_eval_a", "max_dispatches": 2, "ttl_seconds": 600, "reason": "qa_ab"})
    assert c1 == 200 and r1["ok"] is True and r1["idempotent"] is False
    r2, c2 = ws.manage_watcher_priority({"session_id": "ses_eval_a", "max_dispatches": 2, "ttl_seconds": 600})
    assert c2 == 200 and r2["ok"] is True and r2["idempotent"] is True

    # Reload from disk simulates restart recovery
    reloaded = ws._load_durable_watcher_state()
    assert reloaded["priority_requests"]["ses_eval_a"]["status"] == "active"

    rc, cc = ws.manage_watcher_priority({"session_id": "ses_eval_a", "action": "cancel"})
    assert cc == 200 and rc["priority"]["status"] == "cancelled"
    rc2, cc2 = ws.manage_watcher_priority({"session_id": "ses_eval_a", "action": "cancel"})
    assert cc2 == 200 and rc2["idempotent"] is True


def test_scheduler_50_sessions_finite_priority_no_starvation_and_expiry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    scopes = {f"ses_norm_{i:02d}": {"provenance_scope": "operational", "evaluation_scope": None} for i in range(50)}
    scopes["ses_target_1"] = {"provenance_scope": "evaluation", "evaluation_scope": "eval-x"}
    scopes["ses_target_2"] = {"provenance_scope": "evaluation", "evaluation_scope": "eval-x"}
    (data_dir / "auto_learning" / "session_scopes.json").write_text(json.dumps(scopes), encoding="utf-8")

    now_ts = time.time()
    sess_meta = {
        f"ses_norm_{i:02d}": {"first_queued_at": now_ts - 3600 + i, "dispatch_attempts": 0}
        for i in range(50)
    }
    sess_meta["ses_target_1"] = {"first_queued_at": now_ts - 10, "dispatch_attempts": 0, "trace_sha": "sha_ses_target_1"}
    sess_meta["ses_target_2"] = {"first_queued_at": now_ts - 5, "dispatch_attempts": 0, "trace_sha": "sha_ses_target_2"}
    ws._save_durable_watcher_state({"sessions": sess_meta})

    assert ws.manage_watcher_priority({"session_id": "ses_target_1", "max_dispatches": 1, "ttl_seconds": 300})[1] == 200
    assert ws.manage_watcher_priority({"session_id": "ses_target_2", "max_dispatches": 2, "ttl_seconds": 300})[1] == 200

    durable = ws._load_durable_watcher_state()
    pending = [_make_pending_item(f"ses_norm_{i:02d}") for i in range(50)]
    pending.append(_make_pending_item("ses_target_1", scope_key="evaluation:eval-x"))
    pending.append(_make_pending_item("ses_target_2", scope_key="evaluation:eval-x"))

    # Cycle 1: consecutive_priority_dispatches == 0 -> priority leads at index 0, followed by normal item at index 1 (interleaved)
    ordered1, fresh1, aged1 = ws._build_fair_watcher_schedule(pending, durable["sessions"], now_ts, durable=durable, scopes_map=scopes)
    assert len(ordered1) == 52
    assert ordered1[0][0] in ("ses_target_1", "ses_target_2")
    assert ordered1[1][0].startswith("ses_norm_")

    # Cycle 2: consecutive_priority_dispatches >= 1 -> normal item MUST lead at index 0 (zero starvation!)
    durable["consecutive_priority_dispatches"] = 1
    ordered2, _, _ = ws._build_fair_watcher_schedule(pending, durable["sessions"], now_ts, durable=durable, scopes_map=scopes)
    assert ordered2[0][0].startswith("ses_norm_")
    assert ordered2[1][0] in ("ses_target_1", "ses_target_2")

    # Trace revision change expires priority automatically
    pending_changed = [x for x in pending if x[0] != "ses_target_1"] + [
        ("ses_target_1", "Title", [], "sha_NEW_REV", "reflection", "/tmp/ws", "evaluation:eval-x")
    ]
    durable["consecutive_priority_dispatches"] = 0
    ordered3, _, _ = ws._build_fair_watcher_schedule(pending_changed, durable["sessions"], now_ts, durable=durable, scopes_map=scopes)
    assert durable["priority_requests"]["ses_target_1"]["status"] == "expired_trace_changed"
    assert ordered3[0][0] == "ses_target_2"


def test_concurrent_save_preserves_priority_and_requeued_and_incomplete_finish_telemetry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    scopes = {
        "ses_inc": {"provenance_scope": "operational", "evaluation_scope": None},
        "ses_nolearn": {"provenance_scope": "operational", "evaluation_scope": None},
        "ses_def": {"provenance_scope": "operational", "evaluation_scope": None},
    }
    (data_dir / "auto_learning" / "session_scopes.json").write_text(json.dumps(scopes), encoding="utf-8")

    # Test lost-update protection: stale in-memory durable must not overwrite disk requeued_at or newer priority_requests
    ws._save_durable_watcher_state({
        "sessions": {"ses_def": {"status": "deferred_error", "trace_sha": "s_def"}},
        "priority_requests": {},
    })
    stale_mem = ws._load_durable_watcher_state()
    assert ws.requeue_deferred_sessions("ses_def")["requeued_count"] == 1
    assert ws.manage_watcher_priority({"session_id": "ses_def", "max_dispatches": 2})[1] == 200
    # Now watcher thread saves stale_mem
    ws._save_durable_watcher_state(stale_mem)
    after = ws._load_durable_watcher_state()
    assert after["sessions"]["ses_def"]["status"] == "requeued"
    assert after["priority_requests"]["ses_def"]["status"] == "active"

    # Test _run_watcher_cycle separates awaiting_trace_change from no_learning_count
    class FakeStore:
        def needs_reflection(self, sid, msgs):
            return True
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False
        def record_from_session(self, sid, msgs, **kwargs):
            if sid == "ses_inc":
                return {"ok": False, "outcome": "retry_pending", "reason": "incomplete_finish:length"}
            return {"ok": True, "outcome": "no_learning", "eligible": False}

    class FakeResp:
        def __init__(self, payload):
            self._b = json.dumps(payload).encode("utf-8")
        def read(self):
            return self._b
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    import urllib.request as _ur
    def fake_urlopen(url, timeout=6):
        u = str(url)
        if "/session/status" in u:
            return FakeResp({})
        if "/session?" in u:
            return FakeResp([
                {"id": "ses_inc", "title": "Inc", "time": {"updated": 100}},
                {"id": "ses_nolearn", "title": "NoLearn", "time": {"updated": 90}},
            ])
        if "/ses_inc/message" in u:
            return FakeResp([{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "x"}]}])
        return FakeResp([{"info": {"id": "m2", "role": "user"}, "parts": [{"type": "text", "text": "y"}]}])

    monkeypatch.setattr(_ur, "urlopen", fake_urlopen)
    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", FakeStore())
    # Simulate stale in-memory durable from watcher loop startup while HTTP API wrote priority_requests to disk
    assert ws.manage_watcher_priority({"session_id": "ses_nolearn", "max_dispatches": 1, "ttl_seconds": 300})[1] == 200
    durable = {"sessions": {}, "priority_requests": {}}
    st_cycle = ws._run_watcher_cycle(
        "http://127.0.0.1:4096",
        "/tmp/ws",
        durable,
        [],
        slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0},
        max_items_per_cycle=5,
        cycle_time_budget_s=60.0,
    )
    assert st_cycle == "idle"
    prog = ws.get_watcher_progress()
    assert prog["awaiting_trace_change_count"] == 1
    assert prog["no_learning_count"] == 1
    assert prog["processed_sessions"] == 1
    assert prog["last_dispatch_kind"] in ("normal", "priority")
    assert durable["priority_requests"]["ses_nolearn"]["status"] in ("completed", "exhausted")
    assert durable["sessions"]["ses_inc"]["status"] == "awaiting_trace_change"


def test_q1_q2_same_second_cancel_claim_expiry_and_non_finite_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Q1 & Q2: same-second cancel must never resurrect under stale save; claim re-validates; NaN/inf/bool rejected."""
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    scopes = {"ses_q1": {"provenance_scope": "evaluation", "evaluation_scope": "eval-q1"}}
    (data_dir / "auto_learning" / "session_scopes.json").write_text(json.dumps(scopes), encoding="utf-8")

    # Q2: NaN / inf / -inf / bool rejected with 400
    for bad_ttl in ("NaN", "nan", float("nan"), "inf", "-inf", float("inf"), True, False):
        r_bad, c_bad = ws.manage_watcher_priority({"session_id": "ses_q1", "ttl_seconds": bad_ttl})
        assert c_bad == 400 and r_bad["error_code"] == "INVALID_TTL", f"Expected 400 for ttl={bad_ttl!r}"
    for bad_max in (True, False, 0, 11, "abc"):
        r_bm, c_bm = ws.manage_watcher_priority({"session_id": "ses_q1", "max_dispatches": bad_max})
        assert c_bm == 400 and r_bm["error_code"] == "INVALID_MAX_DISPATCHES"

    # Q1.1: Fixed clock same-second grant -> Watcher snapshot -> cancel -> stale _save_durable_watcher_state(snapshot)
    fixed_dt = ws.datetime(2026, 12, 29, 15, 0, 0, tzinfo=ws.timezone.utc)
    class FixedDT(ws.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_dt
    monkeypatch.setattr(ws, "datetime", FixedDT)

    rg, cg = ws.manage_watcher_priority({"session_id": "ses_q1", "max_dispatches": 3, "ttl_seconds": 300})
    assert cg == 200 and rg["priority"]["mutation_seq"] == 1
    watcher_snap = ws._load_durable_watcher_state()

    rc, cc = ws.manage_watcher_priority({"session_id": "ses_q1", "action": "cancel"})
    assert cc == 200 and rc["priority"]["status"] == "cancelled" and rc["priority"]["mutation_seq"] == 2

    # Stale snapshot save must NOT resurrect cancelled priority
    ws._save_durable_watcher_state(watcher_snap)
    after_stale = ws._load_durable_watcher_state()
    assert after_stale["priority_requests"]["ses_q1"]["status"] == "cancelled"
    assert after_stale["priority_requests"]["ses_q1"]["mutation_seq"] == 2

    # Q1.2: Cancel between scan and dispatch claim -> _claim_watcher_priority_dispatch must return False
    assert ws._claim_watcher_priority_dispatch(watcher_snap, "ses_q1", "sha_q1", time.time()) is False
    assert ws._load_durable_watcher_state()["priority_requests"]["ses_q1"]["status"] == "cancelled"

    # Q1.3: Stale terminal finalization after cancel must NOT overwrite cancelled
    ws._finalize_watcher_priority_terminal(watcher_snap, "ses_q1", "completed")
    assert ws._load_durable_watcher_state()["priority_requests"]["ses_q1"]["status"] == "cancelled"

    # Q1.4: New grant after cancel gets higher mutation_seq and beats old snapshot
    rg2, cg2 = ws.manage_watcher_priority({"session_id": "ses_q1", "max_dispatches": 2, "ttl_seconds": 120})
    assert cg2 == 200 and rg2["priority"]["status"] == "active" and rg2["priority"]["mutation_seq"] > 2
    ws._save_durable_watcher_state(watcher_snap)
    assert ws._load_durable_watcher_state()["priority_requests"]["ses_q1"]["status"] == "active"

    # Q1.5: Claim succeeds while valid, persists caps across restart, and fails on TTL expiry before dispatch
    snap2 = ws._load_durable_watcher_state()
    assert ws._claim_watcher_priority_dispatch(snap2, "ses_q1", "sha_q1", time.time()) is True
    restarted = ws._load_durable_watcher_state()
    assert restarted["priority_requests"]["ses_q1"]["remaining_dispatches"] == 1
    assert restarted["priority_requests"]["ses_q1"]["dispatched_count"] == 1

    # Expiry before second dispatch
    assert ws._claim_watcher_priority_dispatch(restarted, "ses_q1", "sha_q1", time.time() + 9999.0) is False
    assert ws._load_durable_watcher_state()["priority_requests"]["ses_q1"]["status"] == "expired_ttl"


def test_p3_two_target_stale_prune_strict_int_max_and_verification_failed_telemetry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """P3: QA 2-target stale prune interleaving must NOT clobber newer grant; float/1.5 max_dispatches rejected; verification_failed != success_count."""
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    scopes = {
        "ses_a": {"provenance_scope": "evaluation", "evaluation_scope": "eval-a"},
        "ses_b": {"provenance_scope": "evaluation", "evaluation_scope": "eval-b"},
    }
    (data_dir / "auto_learning" / "session_scopes.json").write_text(json.dumps(scopes), encoding="utf-8")

    # Strict integer max_dispatches & overflow protection
    for bad_m in (1.5, "1.5", float("inf"), True, False, 0, 11):
        rm, cm = ws.manage_watcher_priority({"session_id": "ses_a", "max_dispatches": bad_m})
        assert cm == 400 and rm["error_code"] == "INVALID_MAX_DISPATCHES", f"Expected 400 for max={bad_m!r}"

    # QA exact interleaving: grant B TTL60 (seq1), grant A TTL60 (seq2), copy stale, cancel A (seq3), grant A TTL300 (pri_4/seq4/active)
    now0 = time.time()
    assert ws.manage_watcher_priority({"session_id": "ses_b", "ttl_seconds": 60})[1] == 200
    assert ws.manage_watcher_priority({"session_id": "ses_a", "ttl_seconds": 60})[1] == 200
    stale_snap = ws._load_durable_watcher_state()
    assert ws.manage_watcher_priority({"session_id": "ses_a", "action": "cancel"})[1] == 200
    r_new, c_new = ws.manage_watcher_priority({"session_id": "ses_a", "ttl_seconds": 300})
    assert c_new == 200 and r_new["priority"]["status"] == "active"
    new_req_id = r_new["priority"]["request_id"]

    # Prune with stale snapshot at now0 + 61 -> B expires, A MUST remain new_req_id / active!
    ws._prune_and_sync_priority_requests(stale_snap, scopes, now0 + 61.0)
    disk_after = ws._load_durable_watcher_state()
    assert disk_after["priority_requests"]["ses_b"]["status"] == "expired_ttl"
    assert disk_after["priority_requests"]["ses_a"]["request_id"] == new_req_id
    assert disk_after["priority_requests"]["ses_a"]["status"] == "active"

    # Telemetry: verification_failed must NOT increment success_count
    class FakeVerFailStore:
        def needs_reflection(self, sid, msgs):
            return True
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False
        def record_from_session(self, sid, msgs, **kwargs):
            return {"ok": True, "outcome": "verification_failed", "eligible": True, "candidate": {"admission_status": "VALIDATION_FAILED", "knowledge_verified": False}}

    class FakeResp:
        def __init__(self, payload):
            self._b = json.dumps(payload).encode("utf-8")
        def read(self):
            return self._b
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    import urllib.request as _ur
    monkeypatch.setattr(_ur, "urlopen", lambda url, timeout=6: FakeResp({}) if "/session/status" in str(url) else (FakeResp([{"id": "ses_a", "title": "A", "time": {"updated": 100}}]) if "/session?" in str(url) else FakeResp([{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "x"}]}])))
    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", FakeVerFailStore())
    durable = {"sessions": {}, "priority_requests": {}}
    ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable, [], slot_status_fn=lambda: {"status": "measured", "running": 0, "queued": 0})
    prog = ws.get_watcher_progress()
    assert prog["candidate_recorded_count"] == 1
    assert prog["verification_failed_count"] == 1
    assert prog["success_count"] == 0
    assert prog["knowledge_verified_count"] == 0


def test_watcher_per_revision_accounting_cohort_stability_and_eta_comparability(tmp_path: Path, monkeypatch):
    """QA 8249684325 Part A: per-(session_id, trace_sha) accounting, stable cohort progress, no double counting, and comparability-aware ETA."""
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    ws_dir = data_dir / "workspace" / "portal_live"
    ws_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "auto_learning" / "session_scopes.json").write_text(
        json.dumps({
            "ses_1": {"provenance_scope": "operational"},
            "ses_2": {"provenance_scope": "operational"},
            "ses_3": {"provenance_scope": "operational"},
        }),
        encoding="utf-8",
    )

    clock_wall = [1000.0]
    clock_mono = [100.0]
    monkeypatch.setattr(ws.time, "time", lambda: clock_wall[0])
    monkeypatch.setattr(ws.time, "monotonic", lambda: clock_mono[0])

    sessions_meta = [
        {"id": "ses_1", "title": "S1", "time": {"updated": 300}},
        {"id": "ses_2", "title": "S2", "time": {"updated": 200}},
        {"id": "ses_3", "title": "S3", "time": {"updated": 100}},
    ]
    traces = {
        "ses_1": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "A" * 200}]}],
        "ses_2": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "B" * 200}]}],
        "ses_3": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "C" * 200}]}],
    }
    completed_sids: set[str] = set()
    yield_first_call = {"ses_1": True}

    class FakeStore:
        def needs_reflection(self, sid, msgs):
            return sid not in completed_sids
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False
        def record_from_session(self, sid, msgs, **kwargs):
            if yield_first_call.get(sid):
                yield_first_call[sid] = False
                clock_mono[0] += 5.0
                clock_wall[0] += 5.0
                return {"ok": False, "outcome": "yielded_to_chat", "session_id": sid}
            clock_mono[0] += 10.0
            clock_wall[0] += 10.0
            completed_sids.add(sid)
            return {"ok": True, "outcome": "no_learning", "eligible": False, "session_id": sid}

    class FakeResp:
        def __init__(self, payload):
            self._b = json.dumps(payload).encode("utf-8")
        def read(self):
            return self._b
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    import urllib.request as _ur
    def fake_urlopen(url, timeout=6):
        u = str(url)
        if "/session/status" in u:
            return FakeResp({})
        if "/session?" in u:
            return FakeResp(sessions_meta)
        for sid in traces:
            if f"/session/{sid}/message" in u:
                return FakeResp(traces[sid])
        return FakeResp([])

    monkeypatch.setattr(_ur, "urlopen", fake_urlopen)
    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", FakeStore())
    durable = {"sessions": {}, "priority_requests": {}}
    durs: list[float] = []
    idle = lambda: {"status": "measured", "running": 0, "queued": 0}

    # Cycle 1: ses_1 yields after 5s active -> ETA UNKNOWN (insufficient samples)
    st1 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable, durs, slot_status_fn=idle)
    assert st1 == "yielding_to_chat"
    p1 = ws.get_watcher_progress()
    assert p1["eta_status"] == "UNKNOWN"
    assert p1["eta_reason"] == "insufficient_samples"
    assert p1["active_inference_seconds"] == 5.0

    # Simulate 20s foreground pause before Cycle 2
    clock_wall[0] += 20.0
    # Cycle 2 (max_items_per_cycle=1): fair queue dispatches fresh ses_2 (+10s active), finishes -> 1st sample, ETA still UNKNOWN
    st2 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable, durs, max_items_per_cycle=1, slot_status_fn=idle)
    assert st2 == "quantum_yielded"
    p2 = ws.get_watcher_progress()
    assert p2["processed_sessions"] == 1 and p2["remaining_sessions"] == 2
    assert round(p2["percent"], 1) == 33.3
    assert durable["sessions"]["ses_2"]["active_inference_seconds"] == 10.0
    assert len(durable["completion_samples"]) == 1
    assert p2["eta_status"] == "UNKNOWN"

    # Cycle 3 (max_items_per_cycle=1): starts with cohort_completed=1 (NOT reset to 0%!), finishes ses_3 (2nd sample) -> ETA ESTIMATED for remaining ses_1!
    st3 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable, durs, max_items_per_cycle=1, slot_status_fn=idle)
    assert st3 == "quantum_yielded"
    p3 = ws.get_watcher_progress()
    assert p3["processed_sessions"] == 2 and p3["remaining_sessions"] == 1
    assert round(p3["percent"], 1) == 66.7
    assert p3["eta_status"] == "ESTIMATED" and p3["eta_seconds"] > 0.0
    assert len(durable["completion_samples"]) == 2

    # Cycle 4: ses_1 resumes (+10s -> 15s active, 55s wall, 40s queue_wait), finishes -> DONE, 100.0%, ETA 0.0
    st4 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable, durs, slot_status_fn=idle)
    assert st4 == "idle"
    p4 = ws.get_watcher_progress()
    assert p4["percent"] == 100.0 and p4["eta_status"] == "DONE" and p4["eta_seconds"] == 0.0
    assert durable["sessions"]["ses_1"]["active_inference_seconds"] == 15.0
    assert durable["sessions"]["ses_1"]["queue_wait_seconds"] == 40.0
    assert durable["sessions"]["ses_1"]["wall_elapsed_seconds"] == 55.0
    assert len(durable["completion_samples"]) == 3

    # Restart recovery + no double counting using ACTUAL durable reload from disk
    ws._save_durable_watcher_state(durable)
    reloaded_durable = ws._load_durable_watcher_state()
    st_res = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", reloaded_durable, [], slot_status_fn=idle)
    assert st_res == "idle" and len(reloaded_durable["completion_samples"]) == 3

    # Same session new trace revision -> resets per-revision active/wall counters, does NOT inherit old ses_1 15s active!
    traces["ses_1"] = [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "A_NEW_" + ("X" * 200)}]}]
    completed_sids.discard("ses_1")
    st_rev2 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", reloaded_durable, [], slot_status_fn=idle)
    assert st_rev2 == "idle"
    assert reloaded_durable["sessions"]["ses_1"]["active_inference_seconds"] == 10.0
    assert reloaded_durable["sessions"]["ses_1"]["queue_wait_seconds"] == 0.0
    assert len(reloaded_durable["completion_samples"]) == 4

    # 4 tiny samples vs large unmatched trace -> ETA_UNKNOWN (poor_comparability, no 4-sample loophole)
    traces["ses_huge"] = [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "H" * 100000}]}]
    sessions_meta.append({"id": "ses_huge", "title": "Huge", "time": {"updated": 50}})
    yield_first_call["ses_huge"] = True
    st_huge = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", reloaded_durable, [], slot_status_fn=idle)
    assert st_huge == "yielding_to_chat"
    p_huge = ws.get_watcher_progress()
    assert p_huge["eta_status"] == "UNKNOWN"
    assert p_huge["eta_reason"] == "poor_comparability"

    # Exhausted estimate: pending trace whose active_inference_seconds exceeds est_item -> ETA_UNKNOWN (no fabricated 1s)
    completed_sids.add("ses_huge")
    traces["ses_exh"] = [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "E" * 200}]}]
    sessions_meta.append({"id": "ses_exh", "title": "Exhausted", "time": {"updated": 40}})
    exh_sha = ws.hashlib.sha256(json.dumps(traces["ses_exh"], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    reloaded_durable["sessions"]["ses_exh"] = {"trace_sha": exh_sha, "first_queued_at": clock_wall[0] - 50.0, "active_inference_seconds": 999.0}
    yield_first_call["ses_exh"] = True
    st_exh = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", reloaded_durable, [], slot_status_fn=idle)
    assert st_exh == "yielding_to_chat"
    p_exh = ws.get_watcher_progress()
    assert p_exh["eta_status"] == "UNKNOWN"
    assert p_exh["eta_reason"] == "estimate_exhausted"


def test_watcher_qa_8269839518_mixed_deferred_verification_failed_and_discovery_queue_wait(tmp_path: Path, monkeypatch):
    """QA 8269839518 exact probes: (1) 2 unchanged completed + 1 deferred = 66.7%, (2) terminal verification_failed cohort_total=1, (3) 2 fresh queued at t=1000, pause 20s, 2nd runs at t=1030 -> 30s wait, 40s wall."""
    data_dir = _setup_isolated_state(tmp_path, monkeypatch)
    (data_dir / "auto_learning" / "session_scopes.json").write_text(
        json.dumps({"s1": {"provenance_scope": "operational"}, "s2": {"provenance_scope": "operational"}, "s3": {"provenance_scope": "operational"}}),
        encoding="utf-8",
    )
    clock_wall = [1000.0]
    clock_mono = [100.0]
    monkeypatch.setattr(ws.time, "time", lambda: clock_wall[0])
    monkeypatch.setattr(ws.time, "monotonic", lambda: clock_mono[0])

    class FakeResp:
        def __init__(self, payload):
            self._b = json.dumps(payload).encode("utf-8")
        def read(self):
            return self._b
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    import urllib.request as _ur
    traces = {
        "s1": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "one"}]}],
        "s2": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "two"}]}],
        "s3": [{"info": {"id": "m1", "role": "user"}, "parts": [{"type": "text", "text": "three"}]}],
    }
    sessions_meta = [
        {"id": "s1", "title": "S1", "time": {"updated": 300}},
        {"id": "s2", "title": "S2", "time": {"updated": 200}},
        {"id": "s3", "title": "S3", "time": {"updated": 100}},
    ]
    monkeypatch.setattr(_ur, "urlopen", lambda url, timeout=6: FakeResp({}) if "/session/status" in str(url) else (FakeResp(sessions_meta) if "/session?" in str(url) else FakeResp(traces[next(k for k in traces if f"/session/{k}/" in str(url))])))
    idle = lambda: {"status": "measured", "running": 0, "queued": 0}

    # Probe 1: 2 unchanged completed + 1 historical deferred -> deferred_pending, processed=2, eligible=0, cohort_completed=2, cohort_total=3, percent=66.7
    class DoneStore:
        def needs_reflection(self, sid, msgs):
            return False
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False

    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", DoneStore())
    shas = {k: ws.hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest() for k, v in traces.items()}
    durable_1 = {
        "sessions": {
            "s1": {"status": "completed", "trace_sha": shas["s1"]},
            "s2": {"status": "completed", "trace_sha": shas["s2"]},
            "s3": {"status": "deferred_error", "trace_sha": shas["s3"], "last_error": "old"},
        },
        "priority_requests": {},
    }
    st_m = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable_1, [], slot_status_fn=idle)
    assert st_m == "deferred_pending"
    pm = ws.get_watcher_progress()
    assert pm["processed_sessions"] == 2
    assert pm["eligible_sessions"] == 0
    assert pm["cohort_completed"] == 2
    assert pm["cohort_total"] == 3
    assert pm["percent"] == 66.7
    assert pm["eta_status"] == "UNKNOWN"

    # Probe 2: 1 terminal verification_failed -> idle, processed=1, cohort_completed=1, cohort_total=1, percent=100.0, ETA DONE
    sessions_meta[:] = [{"id": "s1", "title": "S1", "time": {"updated": 300}}]
    done_v = set()
    class VerFailStore:
        def needs_reflection(self, sid, msgs):
            return sid not in done_v
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False
        def record_from_session(self, sid, msgs, **kwargs):
            done_v.add(sid)
            clock_mono[0] += 5.0
            clock_wall[0] += 5.0
            return {"ok": True, "outcome": "verification_failed", "eligible": True, "candidate": {"admission_status": "VALIDATION_FAILED", "knowledge_verified": False}}

    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", VerFailStore())
    durable_2 = {"sessions": {}, "priority_requests": {}}
    st_vf = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable_2, [], slot_status_fn=idle)
    assert st_vf == "idle"
    pvf = ws.get_watcher_progress()
    assert pvf["processed_sessions"] == 1
    assert pvf["cohort_completed"] == 1
    assert pvf["cohort_total"] == 1
    assert pvf["percent"] == 100.0
    assert pvf["eta_status"] == "DONE"
    assert pvf["eta_seconds"] == 0.0
    assert pvf["success_count"] == 0
    assert pvf["verification_failed_count"] == 1

    # Probe 3: 2 fresh sessions queued at t=1000; first runs 10s, 20s foreground pause; second runs at t=1030 for 10s -> 30s queue_wait, 40s wall!
    clock_wall[0] = 1000.0
    clock_mono[0] = 100.0
    sessions_meta[:] = [
        {"id": "s1", "title": "S1", "time": {"updated": 200}},
        {"id": "s2", "title": "S2", "time": {"updated": 100}},
    ]
    done_2 = set()
    class TwoFreshStore:
        def needs_reflection(self, sid, msgs):
            return sid not in done_2
        def pending_post_reflection_stage(self, sid, msgs):
            return None
        def needs_assessment(self, sid, msgs):
            return False
        def record_from_session(self, sid, msgs, **kwargs):
            done_2.add(sid)
            clock_mono[0] += 10.0
            clock_wall[0] += 10.0
            return {"ok": True, "outcome": "no_learning", "eligible": False, "session_id": sid}

    monkeypatch.setattr(ws, "AUTO_LEARNING_STORE", TwoFreshStore())
    durable_3 = {"sessions": {}, "priority_requests": {}}
    st_c1 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable_3, [], max_items_per_cycle=1, slot_status_fn=idle)
    assert st_c1 == "quantum_yielded"
    # 20s foreground pause before next cycle
    clock_wall[0] += 20.0
    st_c2 = ws._run_watcher_cycle("http://127.0.0.1:4096", "/tmp/ws", durable_3, [], slot_status_fn=idle)
    assert st_c2 == "idle"
    assert durable_3["sessions"]["s2"]["first_queued_at"] == 1000.0
    assert durable_3["sessions"]["s2"]["active_inference_seconds"] == 10.0
    assert durable_3["sessions"]["s2"]["queue_wait_seconds"] == 30.0
    assert durable_3["sessions"]["s2"]["wall_elapsed_seconds"] == 40.0
