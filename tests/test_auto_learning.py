import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.auto_learning import AutoLearningStore, analyze_completed_session


def _make_msg(role: str, text: str = "", *, finish: str = "", tools: list[dict] | None = None) -> dict:
    parts = []
    if text:
        parts.append({"type": "text", "text": text})
    for t in (tools or []):
        parts.append({"type": "tool", "tool": t["tool"], "state": t["state"]})
    return {"info": {"role": role, "finish": finish}, "parts": parts}


def test_auto_learning_categories_dedup_version_staleness_and_admission(tmp_path: Path) -> None:
    data = tmp_path / "data"
    lib_root = tmp_path / "isolated_lib" / "aiops"
    store = AutoLearningStore(data, library_root=lib_root)

    # 1. Advisory 0-tool session must NOT be extracted
    adv = store.record_from_session(
        "ses_adv_01",
        [_make_msg("user", "2+2=?"), _make_msg("assistant", "4", finish="stop")],
        session_title="Math check",
    )
    assert adv["ok"] is False and adv["eligible"] is False

    # 2. Error -> self-correct session extracted as CANDIDATE_PENDING_REVIEW (never auto-admitted)
    msgs_err = [
        _make_msg("user", "Kiểm tra HAProxy stats CSV trên ep_42d07b7a"),
        _make_msg(
            "assistant",
            "",
            finish="tool-calls",
            tools=[{"tool": "ssh_read", "state": {"status": "error", "input": {"endpoint_id": "ep_42d07b7a", "command": "curl -s http://127.0.0.1:18404/stats;csv"}, "error": "SSH_READONLY_VIOLATION"}}],
        ),
        _make_msg(
            "assistant",
            "Đã sửa lệnh bằng cách bọc URL trong dấu nháy đơn và đọc thành công HAProxy stats CSV.\npid=12345 elapsed_s=0.4",
            finish="stop",
            tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"endpoint_id": "ep_42d07b7a", "command": "curl -s 'http://127.0.0.1:18404/stats;csv;norefresh'"}, "output": "# pxname,svname,status"}}],
        ),
    ]
    r1 = store.record_from_session("ses_err_01", msgs_err, session_title="HAProxy stats CSV check")
    assert r1["ok"] is True
    c1 = r1["candidate"]
    assert c1["category"] == "error_self_corrected"
    assert c1["admission_status"] == "CANDIDATE_PENDING_REVIEW"
    assert c1["validation_status"] == "VALID"
    assert c1["version"] == 1
    assert c1["provenance"]["auto_promoted"] is False
    assert not (lib_root / "INDEX.md").exists()  # NOT auto-promoted!

    # 3. Dedup + versioning + staleness of superseded version
    r2 = store.record_from_session("ses_err_02", msgs_err, session_title="HAProxy stats CSV check")
    assert r2["ok"] is True
    c2 = r2["candidate"]
    assert c2["version"] == 2
    assert c2["supersedes"] == c1["candidate_id"]
    c1_reloaded = store.get_candidate(c1["candidate_id"])
    assert c1_reloaded["stale_flag"] is True

    # 4. SHA-256 mismatch blocks admission; matching SHA-256 admits to isolated library
    bad_rev = store.review_candidate(c2["candidate_id"], action="admit", expected_sha256="deadbeef")
    assert bad_rev["ok"] is False and bad_rev["error_code"] == "SHA256_MISMATCH"

    ok_rev = store.review_candidate(c2["candidate_id"], action="admit", expected_sha256=c2["sha256"])
    assert ok_rev["ok"] is True
    assert ok_rev["candidate"]["admission_status"] == "ADMITTED"
    assert (lib_root / "harnesses" / c2["candidate_id"] / "EXPERIENCE.md").is_file()
    assert c2["candidate_id"] in (lib_root / "INDEX.md").read_text(encoding="utf-8")


def test_auto_learning_all_7_categories_detected() -> None:
    cases = [
        ("first_try_success", "Check uptime", [_make_msg("assistant", "Uptime checked cleanly across lab-infra host.", finish="stop", tools=[{"tool": "ssh_read", "state": {"status": "completed", "input": {"endpoint_id": "ep_42d07b7a"}, "output": "up 3 days"}}])]),
        ("script_debug_success", "Fix script.py", [_make_msg("assistant", "", finish="tool-calls", tools=[{"tool": "write", "state": {"status": "completed", "input": {"filePath": "scratch/a.py"}, "output": "ok"}}, {"tool": "bash", "state": {"status": "error", "input": {"command": "python3 scratch/a.py"}, "error": "SyntaxError"}}]), _make_msg("assistant", "Fixed syntax error and re-ran script.py cleanly.", finish="stop", tools=[{"tool": "bash", "state": {"status": "completed", "input": {"command": "python3 scratch/a.py"}, "output": "OK"}}])]),
        ("verified_research", "Research OpenCode config", [_make_msg("assistant", "Verified official docs on opencode.json schema and provider limits.", finish="stop", tools=[{"tool": "webfetch", "state": {"status": "completed", "input": {"url": "https://opencode.ai/docs"}, "output": "schema"}}])]),
        ("sql_optimization", "Tối ưu Stored Procedure", [_make_msg("assistant", "Phân tích execution plan và statistics io cho thấy thiếu index.", finish="stop", tools=[{"tool": "db_read", "state": {"status": "completed", "input": {"endpoint_id": "ep_0e752282"}, "output": "rows"}}])]),
    ]
    for expected_cat, title, asst_msgs in cases:
        res = analyze_completed_session(f"ses_{expected_cat}", [_make_msg("user", title), *asst_msgs], session_title=title)
        assert res["eligible"] is True and res["category"] == expected_cat, (expected_cat, res)
