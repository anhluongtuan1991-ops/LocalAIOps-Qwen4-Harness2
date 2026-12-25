import hashlib
import json
import threading
import time
from pathlib import Path

import pytest

from runtime.auto_learning import AutoLearningStore
from runtime.knowledge_sync import (
    compute_harness_integrity,
    merge_managed_agents_md,
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _setup_fixture_env(tmp_path: Path):
    repo_root = tmp_path / "repo"
    data_dir = tmp_path / "data"
    ws = data_dir / "workspace" / "portal_live"
    harness_active = data_dir / "harness_active"
    lib_root = data_dir / "harness_library" / "aiops"
    teacher_root = data_dir / "knowledge_teacher" / "candidate_experiences"

    (repo_root / "harness2").mkdir(parents=True, exist_ok=True)
    (repo_root / "runtime").mkdir(parents=True, exist_ok=True)
    (harness_active / "skills" / "sql-diag").mkdir(parents=True, exist_ok=True)
    (harness_active / "skills" / "linux-ops").mkdir(parents=True, exist_ok=True)
    (harness_active / "memory").mkdir(parents=True, exist_ok=True)
    (ws / ".opencode" / "skills" / "sql-diag").mkdir(parents=True, exist_ok=True)
    (ws / ".opencode" / "skills" / "linux-ops").mkdir(parents=True, exist_ok=True)
    (ws / "memory").mkdir(parents=True, exist_ok=True)
    (lib_root / "harnesses").mkdir(parents=True, exist_ok=True)
    teacher_root.mkdir(parents=True, exist_ok=True)

    # Upstream harness2 manifest with 2 dynamic fixture files (never hard-coded 39)
    f1 = repo_root / "harness2" / "__init__.py"
    f2 = repo_root / "harness2" / "core" / "library.py"
    f2.parent.mkdir(parents=True, exist_ok=True)
    f1.write_text("# init\n", encoding="utf-8")
    f2.write_text("class Library:\n    pass\n", encoding="utf-8")
    manifest = {
        "files": {
            "harness2/__init__.py": _sha256_bytes(f1.read_bytes()),
            "harness2/core/library.py": _sha256_bytes(f2.read_bytes()),
        }
    }
    (repo_root / "runtime" / "harness2_upstream_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    # Skills
    s1 = "---\nname: sql-diag\ndescription: sql\n---\n# SQL\n"
    s2 = "---\nname: linux-ops\ndescription: linux\n---\n# Linux\n"
    (harness_active / "skills" / "sql-diag" / "SKILL.md").write_text(s1, encoding="utf-8")
    (harness_active / "skills" / "linux-ops" / "SKILL.md").write_text(s2, encoding="utf-8")
    (ws / ".opencode" / "skills" / "sql-diag" / "SKILL.md").write_text(s1, encoding="utf-8")
    (ws / ".opencode" / "skills" / "linux-ops" / "SKILL.md").write_text(s2, encoding="utf-8")

    # Memory
    ltm = "# LongTermMEMORY\n- Rule 1: Read first\n"
    (harness_active / "LongTermMEMORY.md").write_text(ltm, encoding="utf-8")
    (ws / "LongTermMEMORY.md").write_text(ltm, encoding="utf-8")
    mod = "# Universal Rules\n- Check logs\n"
    (harness_active / "memory" / "universal_rules.md").write_text(mod, encoding="utf-8")
    (ws / "memory" / "universal_rules.md").write_text(mod, encoding="utf-8")

    # AGENTS.md with managed pointer
    (ws / "AGENTS.md").write_text(merge_managed_agents_md("# Portal\n", data_dir), encoding="utf-8")

    # Experience Library
    exp_dir = lib_root / "harnesses" / "exp_001"
    exp_dir.mkdir(parents=True, exist_ok=True)
    (exp_dir / "EXPERIENCE.md").write_text("# EXP 001\nUse ss -tulpn\n", encoding="utf-8")
    (lib_root / "INDEX.md").write_text("- `exp_001`: Use ss -tulpn\n", encoding="utf-8")

    # Teacher Library
    (teacher_root / "INDEX.md").write_text("- `EXP-01`: Teacher sample\n", encoding="utf-8")
    (teacher_root / "cat1").mkdir(parents=True, exist_ok=True)
    (teacher_root / "cat1" / "EXP-01.md").write_text("# Teacher EXP-01\n", encoding="utf-8")

    return repo_root, data_dir, ws


def test_t01_upstream_harness2_match(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["schema_version"] == "harness_integrity_v1"
    assert res["upstream_harness2"]["status"] == "MATCH"
    assert res["upstream_harness2"]["expected_count"] == 2
    assert res["upstream_harness2"]["verified_count"] == 2
    assert res["upstream_harness2"]["missing_files"] == []
    assert res["upstream_harness2"]["mismatched_files"] == []


def test_t02_upstream_harness2_missing_file(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    (repo_root / "harness2" / "core" / "library.py").unlink()
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["upstream_harness2"]["status"] == "MISSING"
    assert "harness2/core/library.py" in res["upstream_harness2"]["missing_files"]
    assert res["overall_status"] == "MISSING"


def test_t03_upstream_harness2_hash_mismatch(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    (repo_root / "harness2" / "core" / "library.py").write_text("class Library:\n    hacked = True\n", encoding="utf-8")
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["upstream_harness2"]["status"] == "MISMATCH"
    assert len(res["upstream_harness2"]["mismatched_files"]) == 1
    assert res["upstream_harness2"]["mismatched_files"][0]["path"] == "harness2/core/library.py"
    assert res["overall_status"] == "MISMATCH"


def test_t04_skills_synced_match(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["skills"]["status"] == "MATCH"
    assert res["skills"]["expected_count"] == 2
    assert res["skills"]["actual_count"] == 2
    assert res["skills"]["verified_count"] == 2
    assert res["skills"]["missing_files"] == []
    assert res["skills"]["mismatched_files"] == []


def test_t05_skills_missing_or_hash_mismatch(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    (ws / ".opencode" / "skills" / "linux-ops" / "SKILL.md").unlink()
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["skills"]["status"] == "MISSING"
    assert any("linux-ops" in p for p in res["skills"]["missing_files"])

    # Restore with different content -> MISMATCH
    (ws / ".opencode" / "skills" / "linux-ops" / "SKILL.md").write_text(
        "---\nname: linux-ops\ndescription: stale\n---\n# Old\n", encoding="utf-8"
    )
    res2 = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res2["skills"]["status"] == "MISMATCH"
    assert len(res2["skills"]["mismatched_files"]) == 1
    assert res2["skills"]["mismatched_files"][0]["name"] == "linux-ops"


def test_t06_memory_version_mismatch(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    (ws / "LongTermMEMORY.md").write_text("# LongTermMEMORY\n- Stale rule\n", encoding="utf-8")
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["memory"]["status"] == "MISMATCH"
    assert res["memory"]["source_sha256"] != res["memory"]["target_sha256"]
    assert len(res["memory"]["mismatched_files"]) >= 1


def test_t07_experience_index_inconsistency(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    # Add orphan entry to INDEX.md that has no EXPERIENCE.md
    idx = data_dir / "harness_library" / "aiops" / "INDEX.md"
    idx.write_text("- `exp_001`: ok\n- `exp_ghost`: missing artifact\n", encoding="utf-8")
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["experience_library"]["status"] in ("MISSING", "MISMATCH")
    assert any("exp_ghost" in item for item in res["experience_library"]["index_inconsistencies"])


def test_t08_newly_admitted_experience_available_in_portal_live(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    store = AutoLearningStore(data_dir, auto_admit=True)
    # Simulate an admitted candidate and corresponding artifact + INDEX.md entry
    exp_dir = data_dir / "harness_library" / "aiops" / "harnesses" / "exp_new_002"
    exp_dir.mkdir(parents=True, exist_ok=True)
    exp_text = "# EXP NEW 002\nCheck pg_stat_activity before kill\n"
    (exp_dir / "EXPERIENCE.md").write_text(exp_text, encoding="utf-8")
    (data_dir / "harness_library" / "aiops" / "INDEX.md").write_text(
        "- `exp_001`: Use ss -tulpn\n- `exp_new_002`: Check pg_stat_activity before kill\n",
        encoding="utf-8",
    )
    res = compute_harness_integrity(
        repo_root=repo_root, data_dir=data_dir, workspace_dir=ws, auto_learning_store=store
    )
    assert res["experience_library"]["status"] == "MATCH"
    assert res["experience_library"]["portal_live_accessible"] is True
    assert res["experience_library"]["agents_pointer_present"] is True
    assert any(e["id"] == "exp_new_002" and e["status"] == "MATCH" for e in res["experience_library"]["entries"])


def test_t09_concurrent_update_during_verification(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    store = AutoLearningStore(data_dir, auto_admit=True)
    errors = []

    def writer():
        try:
            for i in range(10):
                with store._lock:
                    exp_id = f"exp_conc_{i:02d}"
                    d = data_dir / "harness_library" / "aiops" / "harnesses" / exp_id
                    d.mkdir(parents=True, exist_ok=True)
                    (d / "EXPERIENCE.md").write_text(f"# {exp_id}\nlesson {i}\n", encoding="utf-8")
                    idx_p = data_dir / "harness_library" / "aiops" / "INDEX.md"
                    cur = idx_p.read_text(encoding="utf-8")
                    idx_p.write_text(cur + f"- `{exp_id}`: lesson {i}\n", encoding="utf-8")
                time.sleep(0.002)
        except Exception as exc:
            errors.append(exc)

    def reader():
        try:
            for _ in range(10):
                res = compute_harness_integrity(
                    repo_root=repo_root, data_dir=data_dir, workspace_dir=ws, auto_learning_store=store
                )
                assert res["experience_library"]["status"] == "MATCH", f"Torn read observed: {res['experience_library']}"
                time.sleep(0.002)
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=writer)
    t2 = threading.Thread(target=reader)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert errors == [], f"Concurrency errors: {errors}"


def test_t10_missing_filesystem_never_fakes_pass(tmp_path: Path):
    repo_root = tmp_path / "missing_repo"
    data_dir = tmp_path / "missing_data"
    ws = tmp_path / "missing_ws"
    res = compute_harness_integrity(repo_root=repo_root, data_dir=data_dir, workspace_dir=ws)
    assert res["overall_status"] in ("MISSING", "UNKNOWN", "ERROR")
    assert res["overall_status"] != "MATCH"
    assert res["upstream_harness2"]["status"] != "MATCH"
    assert res["skills"]["status"] != "MATCH"
    assert res["memory"]["status"] != "MATCH"


def test_t11_reflection_capability_and_501_clarity(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    store = AutoLearningStore(data_dir, auto_admit=True)
    res = compute_harness_integrity(
        repo_root=repo_root,
        data_dir=data_dir,
        workspace_dir=ws,
        auto_learning_store=store,
        auto_reflection_enabled=True,
    )
    cap = res["reflection_capability"]
    assert cap["live_session_reflect_http_status"] == 501
    assert cap["task_scoped_ppc_available"] is True
    assert cap["automatic_reflection_enabled"] is True
    assert cap["automatic_admission_enabled"] is True
    assert cap["teacher_mcp_enabled"] is False


def test_t12_superseded_stale_archived_experience_not_false_mismatch(tmp_path: Path):
    repo_root, data_dir, ws = _setup_fixture_env(tmp_path)
    store = AutoLearningStore(data_dir, auto_admit=True)
    # Create an old superseded artifact on disk that was removed from INDEX.md
    old_dir = data_dir / "harness_library" / "aiops" / "harnesses" / "auto_old_v1"
    old_dir.mkdir(parents=True, exist_ok=True)
    (old_dir / "EXPERIENCE.md").write_text("# Old v1\nSuperseded\n", encoding="utf-8")
    state = store._load()
    state.setdefault("candidates", {})["auto_old_v1"] = {
        "candidate_id": "auto_old_v1",
        "admission_status": "ADMITTED",
        "lifecycle_state": "STALE",
        "stale_flag": True,
        "stale_reason": "Superseded by v2",
    }
    store._save(state)
    res = compute_harness_integrity(
        repo_root=repo_root, data_dir=data_dir, workspace_dir=ws, auto_learning_store=store
    )
    assert res["experience_library"]["status"] == "MATCH"
    assert res["experience_library"]["index_inconsistencies"] == []
    assert any(
        e["id"] == "auto_old_v1" and e["status"] == "STALE_ARCHIVED"
        for e in res["experience_library"]["entries"]
    )


def test_t13_watcher_progress_shape():
    from runtime.web_server import _set_watcher_progress, get_watcher_progress

    _set_watcher_progress(
        state="running_reflection",
        total_sessions=100,
        busy_skipped_sessions=3,
        eligible_sessions=97,
        processed_sessions=89,
        remaining_sessions=8,
        percent=91.8,
        current_session_id="ses_demo",
        current_session_title="Demo session",
        current_stage="reflection",
    )
    snap = get_watcher_progress()
    assert snap["state"] == "running_reflection"
    assert snap["eligible_sessions"] == 97
    assert snap["processed_sessions"] == 89
    assert snap["remaining_sessions"] == 8
    assert snap["percent"] == 91.8
    assert snap["current_stage"] == "reflection"
    _set_watcher_progress(state="idle", current_session_id=None, current_session_title=None, current_stage=None)
