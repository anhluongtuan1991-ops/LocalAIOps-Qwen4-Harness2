"""Fixed-endpoint Vietnamese Web UI & SSE API server for LocalAIOps-Qwen4-Harness2."""
from __future__ import annotations

import contextlib
import copy
import hashlib
import inspect
import json
import math
import mimetypes
import os
import queue
import re
import shlex
import shutil
import sqlite3
import subprocess
import threading
import time
import urllib.parse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from harness2.core.library import Library

from .agent_loop import DEFAULT_DATA_DIR, DEFAULT_ENV_CONFIG, SessionStore, ensure_default_harness
from .file_library import (
    CONTRACT_VERSION as FILE_CONTRACT_VERSION,
    MAX_SESSION_BYTES,
    FileLibraryStore,
    parse_multipart_form_data,
)
from .harness_adapter import (
    ALLOWED_DOMAINS,
    extract_opencode_errors,
    extract_opencode_text,
    is_valid_task_id,
    run_opencode_native,
    run_propose_probe_compose,
    validate_candidate_experience,
)
from .inventory import InventoryStore
from .knowledge_sync import (
    compute_harness_integrity,
    ensure_portal_opencode_config,
    list_skills_in_dir,
    refresh_portal_agents_pointers,
)
from .strata_client import DEFAULT_STRATA_URL, get_active_model, stream_chat
from .strata_substrate import STRATA_SURFACE

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
PORT = int(os.environ.get("AIOPS_WEB_PORT", "18000"))
DEFAULT_OPENCODE_TIMEOUT = int(os.environ.get("AIOPS_OPENCODE_TIMEOUT", "3600"))
DB_PATH = DEFAULT_DATA_DIR / "data" / "sessions.db"
CHAT_LIVE_FLAG = DEFAULT_DATA_DIR / "data" / "chat_live_exclusive.flag"
STORE = SessionStore(DB_PATH)
INVENTORY = InventoryStore(DB_PATH)
FILE_LIBRARY = FileLibraryStore(DEFAULT_DATA_DIR)
PPC_STATE: dict[str, Any] = {"running": False, "active_task_id": None, "last_result": None}
from runtime.auto_learning import AutoLearningStore, collect_opencode_retrieval_evidence

PPC_LOCK = threading.Lock()
REVIEW_LOCK = threading.Lock()
AUTO_LEARNING_STORE = AutoLearningStore(DEFAULT_DATA_DIR)


class CorruptReviewMetadataError(RuntimeError):
    """Raised when candidate_reviews.json exists but cannot be parsed as a JSON dict."""


def _resolve_artifact_export(rel_p: str, req_rev: str = "") -> tuple[Path | None, int, dict[str, str], dict[str, Any] | None]:
    """D04/D05: Resolve artifact export path (current disk or immutable CAS even if deleted/moved) without loading into RAM."""
    from runtime.artifact_provenance import _sha256_file_stream, verify_cas_blob

    allowed_roots = [
        (DEFAULT_DATA_DIR / "harness_library" / "aiops").resolve(),
        (DEFAULT_DATA_DIR / "workspace" / "portal_live").resolve(),
        (DEFAULT_DATA_DIR / "auto_learning" / "traces").resolve(),
    ]
    resolved_target: Path | None = None
    if rel_p:
        cand_p = Path(rel_p)
        for root in allowed_roots:
            resolved = (cand_p if cand_p.is_absolute() else (root / cand_p)).resolve()
            try:
                resolved.relative_to(root)
                resolved_target = resolved
                break
            except ValueError:
                continue
    if resolved_target is None:
        return None, 404, {}, {"ok": False, "error": "artifact_not_found_or_outside_whitelist"}

    disk_sha: str | None = None
    if resolved_target.is_file():
        disk_sha = _sha256_file_stream(resolved_target)
        if not req_rev or req_rev == disk_sha:
            hdrs = {
                "Content-Type": "application/octet-stream",
                "Content-Disposition": f'attachment; filename="{resolved_target.name}"',
                "Content-Length": str(resolved_target.stat().st_size),
                "X-Artifact-SHA256": disk_sha,
                "X-Artifact-Revision-Source": "current_disk",
            }
            return resolved_target, 200, hdrs, None

    if req_rev:
        snap_dir = Path(os.environ.get("AIOPS_READ_SNAPSHOT_DIR", str(DEFAULT_DATA_DIR / "auto_learning" / "read_snapshots")))
        cas_dir = Path(os.environ.get("AIOPS_CAS_DIR", str(DEFAULT_DATA_DIR / "auto_learning" / "cas_blobs")))
        bound = False
        if snap_dir.is_dir():
            for sp in snap_dir.glob("*.json"):
                try:
                    s_obj = json.loads(sp.read_text(encoding="utf-8"))
                    if (
                        isinstance(s_obj, dict)
                        and s_obj.get("revision_verified") is True
                        and s_obj.get("read_time_artifact_sha256") == req_rev
                        and str(Path(str(s_obj.get("filePath") or "")).resolve()) == str(resolved_target)
                    ):
                        bound = True
                        break
                except Exception:
                    continue
        cas_path = verify_cas_blob(cas_dir, req_rev) if bound else None
        if cas_path is not None:
            hdrs = {
                "Content-Type": "application/octet-stream",
                "Content-Disposition": f'attachment; filename="{resolved_target.name}"',
                "Content-Length": str(cas_path.stat().st_size),
                "X-Artifact-SHA256": req_rev,
                "X-Artifact-Revision-Source": "cas_immutable",
            }
            return cas_path, 200, hdrs, None
        return None, 409, {}, {
            "ok": False,
            "error": "revision_unavailable",
            "requested_revision": req_rev,
            "current_disk_sha256": disk_sha or "MISSING",
        }

    return None, 404, {}, {"ok": False, "error": "artifact_not_found"}


def _resolve_artifact_export_response(rel_p: str, req_rev: str = "") -> tuple[bytes, int, dict[str, str]]:
    """Helper for unit tests exercising export resolution."""
    export_p, status, hdrs, err = _resolve_artifact_export(rel_p, req_rev)
    if export_p is not None and status == 200:
        return export_p.read_bytes(), 200, hdrs
    return json.dumps(err or {}).encode("utf-8"), status, hdrs


def _query_strata_slot_status() -> dict[str, Any]:
    """Return real Strata slot counts from native telemetry; never infer generating=1 or exception=idle."""
    try:
        tel = collect_telemetry()
    except Exception:
        return {"status": "unknown", "parallel": None, "running": None, "queued": None, "available": None}
    if not isinstance(tel, dict) or not tel.get("metrics_available"):
        return {"status": "unknown", "parallel": None, "running": None, "queued": None, "available": None}
    sm = tel.get("strata_metrics") if isinstance(tel.get("strata_metrics"), dict) else {}
    live = sm.get("live") if isinstance(sm.get("live"), dict) else tel.get("live")
    if not isinstance(live, dict):
        return {"status": "unknown", "parallel": None, "running": None, "queued": None, "available": None}
    par = live.get("parallel") if live.get("parallel") is not None else tel.get("parallel")
    run_n = live.get("running")
    q_n = live.get("queued")
    if par is None or run_n is None:
        return {
            "status": "unknown",
            "parallel": int(par) if par is not None else None,
            "running": int(run_n) if run_n is not None else None,
            "queued": int(q_n) if q_n is not None else None,
            "available": None,
        }
    par_i = int(par)
    run_i = int(run_n)
    q_i = int(q_n) if q_n is not None else 0
    return {
        "status": "measured",
        "parallel": par_i,
        "running": run_i,
        "queued": q_i,
        "available": max(0, par_i - run_i),
    }


def _load_candidate_reviews(cand_base: Path) -> dict[str, dict[str, Any]]:
    rev_file = cand_base / "candidate_reviews.json"
    if not rev_file.is_file():
        return {}
    try:
        data = json.loads(rev_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CorruptReviewMetadataError(f"Corrupt candidate_reviews.json: {exc}") from exc
    if not isinstance(data, dict):
        raise CorruptReviewMetadataError("Corrupt candidate_reviews.json: root must be a JSON object")
    return data


def _save_candidate_reviews(cand_base: Path, reviews: dict[str, dict[str, Any]]) -> None:
    cand_base.mkdir(parents=True, exist_ok=True)
    tmp = cand_base / f".candidate_reviews.json.tmp.{os.getpid()}.{threading.get_ident()}"
    tmp.write_text(json.dumps(reviews, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(cand_base / "candidate_reviews.json")


def _parse_candidate_experience_meta(exp_path: Path) -> dict[str, Any]:
    """Extract real metadata fields from candidate EXPERIENCE.md (null if absent)."""
    meta: dict[str, Any] = {
        "run_id": None,
        "cue": None,
        "lesson": None,
        "evidence": None,
        "confidence": None,
        "conditions": None,
        "applicable_conditions": None,
        "sha256": None,
        "version": None,
        "bytes": 0,
    }
    if not exp_path.is_file():
        return meta
    raw = exp_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    meta["bytes"] = len(raw)
    meta["sha256"] = sha
    meta["version"] = sha
    txt = raw.decode("utf-8", errors="replace")
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("- adopted:") and "(run `" in s:
            meta["run_id"] = s.split("(run `", 1)[1].split("`", 1)[0]
        for field in ("cue", "lesson", "evidence", "confidence", "conditions", "applicable_conditions"):
            prefix = f"- **{field}**:"
            if s.startswith(prefix):
                val = s[len(prefix):].strip()
                meta[field] = val if val else None
    if meta["conditions"] is None and meta["applicable_conditions"] is not None:
        meta["conditions"] = meta["applicable_conditions"]
    elif meta["applicable_conditions"] is None and meta["conditions"] is not None:
        meta["applicable_conditions"] = meta["conditions"]
    return meta


def is_chat_live_exclusive() -> bool:
    return os.environ.get("AIOPS_CHAT_LIVE_EXCLUSIVE", "0") == "1" or (DEFAULT_DATA_DIR / "data" / "chat_live_exclusive.flag").is_file()


def _safe_contained_file(root_dir: Path, rel_path: str) -> Path | None:
    """Resolve rel_path under root_dir using path-component containment (blocks sibling prefix & symlinks)."""
    try:
        root_resolved = root_dir.resolve(strict=True)
        rel_clean = urllib.parse.unquote(rel_path).lstrip("/")
        if not rel_clean:
            return None
        candidate = (root_resolved / rel_clean).resolve(strict=True)
    except (OSError, ValueError):
        return None
    if not candidate.is_relative_to(root_resolved) or not candidate.is_file():
        return None
    return candidate


def _is_admin_mutation_allowed(headers: Any) -> tuple[bool, int, dict[str, Any]]:
    """Fail-closed admin mutation boundary: always requires configured Owner admin token."""
    expected_tok = os.environ.get("AIOPS_ADMIN_TOKEN", "").strip()
    if not expected_tok:
        tok_file = DEFAULT_DATA_DIR / "secrets" / "admin.token"
        if tok_file.is_file():
            try:
                expected_tok = tok_file.read_text(encoding="utf-8").strip()
            except OSError:
                expected_tok = ""
    if not expected_tok:
        return False, 403, {
            "ok": False,
            "error": "admin_token_not_configured",
            "message": "Admin token chưa được cấu hình trên máy chủ (fail-closed).",
        }
    origin = str(headers.get("Origin") or "").strip()
    host = str(headers.get("Host") or "").strip()
    if origin and host:
        orig_host = urllib.parse.urlparse(origin).netloc
        if orig_host and orig_host != host:
            return False, 403, {
                "ok": False,
                "error": "cross_origin_forbidden",
                "message": "Yêu cầu cross-origin không được phép.",
            }
    supplied = str(headers.get("X-Admin-Token") or "").strip()
    if not supplied:
        auth = str(headers.get("Authorization") or "")
        if auth.lower().startswith("bearer "):
            supplied = auth[7:].strip()
    if not supplied or supplied != expected_tok:
        return False, 403, {
            "ok": False,
            "error": "admin_auth_required",
            "message": "Thiếu hoặc sai X-Admin-Token quản trị.",
        }
    return True, 200, {}


def _parse_inventory_sql_command(command: str) -> tuple[str, str] | None:
    """Extract (endpoint_id, sql) from a single unambiguous runtime.inventory exec/exec-ro/exec-rw command."""
    cmd = (command or "").strip()
    if not cmd or "\n" in cmd or "\r" in cmd:
        return None
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        tokens = list(lex)
    except ValueError:
        return None
    shell_ops = {";", "&", "&&", "|", "||", ">", ">>", "<", "<<", "(", ")"}
    if any(t in shell_ops for t in tokens):
        return None
    # Expect exact structure: <python> -m runtime.inventory [--db <path>] (exec|exec-ro|exec-rw) <eid> <sql>
    if len(tokens) < 6:
        return None
    if Path(tokens[0]).name not in ("python", "python3") and not Path(tokens[0]).name.startswith("python3."):
        return None
    if tokens[1] != "-m" or tokens[2] != "runtime.inventory":
        return None
    idx = 3
    if idx + 1 < len(tokens) and tokens[idx] == "--db":
        idx += 2
    if len(tokens) != idx + 3:
        return None
    subcmd, eid, sql = tokens[idx], tokens[idx + 1], tokens[idx + 2]
    if subcmd not in ("exec", "exec-ro", "exec-rw") or not eid or not sql:
        return None
    return eid, sql


def enrich_session_details(sid: str) -> dict[str, Any]:
    """Read-only enrichment of session messages with OpenCode tokens, parts, and tool_calls."""
    messages = STORE.get_messages(sid)
    oc_sid = STORE.get_oc_session_id(sid) or sid
    tokens = {"input": 0, "cache_read": 0, "output": 0, "reasoning": 0}
    parts_out: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    telemetry_synced = False

    oc_db = DEFAULT_DATA_DIR / "workspace" / "portal_live" / ".ocdata" / "opencode" / "opencode-local.db"
    if oc_db.is_file():
        try:
            with contextlib.closing(sqlite3.connect(f"file:{oc_db}?mode=ro", uri=True)) as conn:
                msg_rows = conn.execute(
                    "SELECT id, data FROM message WHERE session_id = ? ORDER BY time_created ASC",
                    (oc_sid,),
                ).fetchall()
                part_rows = conn.execute(
                    "SELECT id, message_id, data FROM part WHERE session_id = ? ORDER BY time_created ASC",
                    (oc_sid,),
                ).fetchall()
            if msg_rows or part_rows:
                telemetry_synced = True
            for _, raw_m in msg_rows:
                dm = json.loads(raw_m or "{}")
                if dm.get("role") == "assistant":
                    tk = dm.get("tokens") or {}
                    tokens["input"] += int(tk.get("input") or 0)
                    tokens["cache_read"] += int((tk.get("cache") or {}).get("read") or 0)
                    tokens["output"] += int(tk.get("output") or 0)
                    tokens["reasoning"] += int(tk.get("reasoning") or 0)
            for pid, mid, raw_p in part_rows:
                dp = json.loads(raw_p or "{}")
                ptype = str(dp.get("type") or "")
                if ptype == "tool":
                    st = dp.get("state") or {}
                    tc = {
                        "id": pid,
                        "message_id": mid,
                        "tool": dp.get("tool"),
                        "status": st.get("status"),
                        "input": st.get("input"),
                        "output_preview": str(st.get("output") or "")[:4000],
                        "error": st.get("error"),
                    }
                    tool_calls.append(tc)
                    parts_out.append({"id": pid, "message_id": mid, "type": "tool", **tc})
                elif ptype in ("text", "reasoning"):
                    parts_out.append({
                        "id": pid,
                        "message_id": mid,
                        "type": ptype,
                        "text": str(dp.get("text") or ""),
                    })
        except Exception:
            pass

    if not telemetry_synced and messages:
        for m in messages:
            st = m.get("stats") or {}
            if any(k in st for k in ("tokens_in", "tokens_out", "input", "output", "cache_read", "reasoning")):
                telemetry_synced = True
                tokens["input"] += int(st.get("input") or st.get("tokens_in") or 0)
                tokens["cache_read"] += int(st.get("cache_read") or 0)
                tokens["output"] += int(st.get("output") or st.get("tokens_out") or 0)
                tokens["reasoning"] += int(st.get("reasoning") or 0)
            for tr in (m.get("tool_traces") or []):
                tool_calls.append(tr)

    has_native_parts = len(parts_out) > 0 or any(
        isinstance(m.get("tool_traces"), list) and len(m.get("tool_traces") or []) > 0
        for m in (messages or [])
    )
    retrieval_status = "measured" if (telemetry_synced and has_native_parts) else "unknown"

    skill_calls_out: list[dict[str, Any]] = []
    exp_reads_out: list[dict[str, Any]] = []
    mem_reads_out: list[dict[str, Any]] = []
    for tc in tool_calls:
        tname = str(tc.get("tool") or tc.get("name") or "").lower()
        tinp = tc.get("input") or tc.get("args") or {}
        if not isinstance(tinp, dict):
            continue
        raw_st = str(tc.get("status") or "").strip().lower()
        st = raw_st if raw_st in ("completed", "error", "running") else "unknown"
        tc_id = str(tc.get("id") or tc.get("callID") or "")
        err = tc.get("error")
        if tname == "skill":
            skill_calls_out.append({
                "name": str(tinp.get("name") or ""),
                "status": st,
                "tool_call_id": tc_id,
                "error": err,
            })
        elif tname == "read":
            fp = str(tinp.get("filePath") or tinp.get("path") or "")
            if "candidate_experiences" in fp or "EXPERIENCE.md" in fp or "harness_library" in fp:
                exp_reads_out.append({
                    "path": fp,
                    "status": st,
                    "tool_call_id": tc_id,
                    "error": err,
                })
            elif "LongTermMEMORY.md" in fp or "/memory/" in fp.replace("\\", "/"):
                mem_reads_out.append({
                    "path": fp,
                    "status": st,
                    "tool_call_id": tc_id,
                    "error": err,
                })

    knowledge_usage: dict[str, Any] = {
        "measured": retrieval_status == "measured",
        "retrieval_status": retrieval_status,
        "application_status": "not_evaluated_by_telemetry",
        "skill_calls": skill_calls_out,
        "experience_reads": exp_reads_out,
        "memory_reads": mem_reads_out,
        "completed_skill_calls": [x["name"] for x in skill_calls_out if x["status"] == "completed"],
        "completed_experience_reads": [x["path"] for x in exp_reads_out if x["status"] == "completed"],
        "completed_memory_reads": [x["path"] for x in mem_reads_out if x["status"] == "completed"],
        "failed_or_pending_calls": sum(
            1 for x in (skill_calls_out + exp_reads_out + mem_reads_out) if x["status"] != "completed"
        ),
    }

    return {
        "session_id": sid,
        "oc_session_id": oc_sid,
        "telemetry_synced": telemetry_synced,
        "tokens": tokens,
        "tool_calls": tool_calls,
        "parts": parts_out,
        "knowledge_usage": knowledge_usage,
        "messages": messages,
    }


def collect_admin_status(headers: Any = None) -> dict[str, Any]:
    import urllib.request
    exclusive = is_chat_live_exclusive()
    oc_up = False
    try:
        with urllib.request.urlopen("http://127.0.0.1:4096/global/health", timeout=2) as r:
            oc_up = r.status == 200
    except Exception:
        pass
    strata_up = False
    try:
        get_active_model(DEFAULT_STRATA_URL, timeout=2)
        strata_up = True
    except Exception:
        pass
    owner_verified = bool(headers is not None and _is_admin_mutation_allowed(headers)[0])
    rt_cfg = _detect_strata_runtime_config()
    portal_ws = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
    q_ws = urllib.parse.quote(portal_ws, safe="")
    pending_perms: list[dict[str, Any]] = []
    perms_status = "unknown"
    busy_sessions: list[str] = []
    session_statuses: dict[str, str] = {}
    sess_status_state = "unknown"
    if oc_up:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:4096/permission?directory={q_ws}", timeout=2) as r:
                raw_p = json.loads(r.read().decode("utf-8"))
                if isinstance(raw_p, list):
                    perms_status = "measured"
                    for p in raw_p:
                        if isinstance(p, dict):
                            pending_perms.append({
                                "id": p.get("id"),
                                "session_id": p.get("sessionID"),
                                "permission": p.get("permission"),
                                "patterns": p.get("patterns") or [],
                                "always": p.get("always") or [],
                                "metadata": p.get("metadata") if isinstance(p.get("metadata"), dict) else {},
                                "tool": p.get("tool"),
                            })
        except Exception:
            perms_status = "unknown"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:4096/session/status?directory={q_ws}", timeout=2) as r:
                raw_s = json.loads(r.read().decode("utf-8"))
                if isinstance(raw_s, dict):
                    sess_status_state = "measured"
                    for sid_k, st_v in sorted(raw_s.items()):
                        st_type = str((st_v or {}).get("type") or "unknown") if isinstance(st_v, dict) else "unknown"
                        session_statuses[sid_k] = st_type
                        if st_type in ("busy", "retry"):
                            busy_sessions.append(sid_k)
        except Exception:
            sess_status_state = "unknown"
    chat_busy_count: int | None = len(busy_sessions) if sess_status_state == "measured" else None
    pending_perm_count: int | None = len(pending_perms) if perms_status == "measured" else None
    has_unknown_session_status = any(v not in ("idle", "busy", "retry") for v in session_statuses.values())
    if busy_sessions:
        ai_chat_status = "busy"
    elif pending_perms:
        ai_chat_status = "pending_interaction"
    elif sess_status_state != "measured" or perms_status != "measured" or has_unknown_session_status:
        ai_chat_status = "unknown"
    else:
        ai_chat_status = "idle"
    lock_status = "busy" if PPC_STATE["running"] else ("idle" if (strata_up and oc_up) else "degraded")
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "mode": "chat_live_exclusive" if exclusive else "normal",
        "chat_live_exclusive": exclusive,
        "parallel": rt_cfg.get("parallel"),
        "checked_at": checked_at,
        "opencode_serve_port": 4096,
        "opencode_serve_up": oc_up,
        "opencode_scope": "portal_live",
        "opencode_pending_permissions": {
            "status": perms_status,
            "count": pending_perm_count,
            "items": pending_perms,
        },
        "opencode_busy_sessions": busy_sessions,
        "chat_busy_count": chat_busy_count,
        "ai_chat_status": ai_chat_status,
        "opencode_session_statuses": {
            "status": sess_status_state,
            "count": len(session_statuses) if sess_status_state == "measured" else None,
            "sessions": session_statuses,
        },
        "strata_up": strata_up,
        "ppc_running": PPC_STATE["running"],
        "lock_status": lock_status,
        "owner_ingress_verified": owner_verified,
        "status": lock_status,
    }


def collect_version_manifest() -> dict[str, Any]:
    app_root = Path(__file__).resolve().parent.parent
    git_sha = "unknown"
    try:
        git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=str(app_root), text=True, timeout=3).strip()
    except Exception:
        pass
    files_sha: dict[str, str] = {}
    for sub in ("runtime", "web", "harness2/core"):
        d = app_root / sub
        if d.is_dir():
            for p in sorted(d.glob("*")):
                if p.is_file() and p.suffix in (".py", ".js", ".html", ".css"):
                    rel = str(p.relative_to(app_root)).replace("\\", "/")
                    files_sha[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return {"git_sha": git_sha, "app_root": str(app_root), "files_sha256": files_sha}


_STRATA_ENGINE_FIELDS = (
    "model", "max_context", "images", "gen", "version", "context", "kv",
    "expert_slots", "experts", "expert_cache_mib", "spec", "mtp_max", "lookup",
    "vram_free_mib", "arena_mib", "pool_workers", "pcie_frac",
    "conversation_cache_mib", "conversation_cache_slots", "conversation_cache_min_tokens",
    "prefill_cap", "drafting",
)
_STRATA_LIVE_FIELDS = (
    "state", "queued", "phase", "parallel", "running", "prompt_tokens", "prompt_read", "prompt_total",
    "generated", "max_tokens", "elapsed_s", "tok_s", "tok_s_mean",
    "prefill_tok_s_mean", "reused", "tok_s_window_s",
)
_STRATA_CACHE_FIELDS = (
    "enabled", "budget_mib", "slots", "parked", "bytes", "evictions", "parks",
    "restores", "last_event", "last_tokens", "last_at", "refused_total",
    "requests", "requests_reused", "reused_tokens", "prompt_tokens",
    "last_reused", "last_prompt",
)
_STRATA_TOTALS_FIELDS = (
    "since", "requests", "prompt_tokens", "reused", "output_tokens",
    "prompt_ms", "decode_ms", "drafts_offered", "drafts_accepted",
)
_STRATA_HW_FIELDS = (
    "gpu_util", "gpu_mem_used", "gpu_mem_total", "gpu_temp", "gpu_power",
    "gpu_power_limit", "gpu_pcie_gen", "gpu_pcie_gen_max", "gpu_pcie_width",
    "gpu_pcie_width_max", "gpu_pcie_rx_mb", "gpu_pcie_tx_mb",
    "cpu", "ram_used", "ram_total", "disk_read_mb", "disk_write_mb",
    "tok_s", "tok_s_mean", "prefill_tok_s_mean",
)
_STRATA_REQ_FIELDS = (
    "id", "time", "duration_s", "finish", "gen", "prompt_tokens", "reused",
    "output_tokens", "first_engine_token_s", "prompt_total", "prompt_read",
    "engine_generated", "prompt_ms", "decode_ms", "decode_tok_s", "hit_rate",
    "drafts_offered", "drafts_accepted",
)


_STRATA_HW_STATIC_FIELDS = (
    "gpu_name", "gpu_vram_total_mib", "gpu_count", "gpu_note",
    "cpu_name", "cores", "threads", "sockets", "numa_nodes", "psutil",
)
_STRATA_HISTORY_KEYS = (
    "gpu_util", "gpu_mem_used", "gpu_temp", "gpu_power", "gpu_pcie_rx_mb",
    "cpu", "ram_used", "disk_read_mb", "tok_s", "prefill_tok_s_mean",
)


def _is_scalar(val: Any) -> bool:
    return val is None or isinstance(val, (bool, int, float, str))


def _project_dict(obj: Any, fields: tuple[str, ...]) -> dict[str, Any] | None:
    if not isinstance(obj, dict):
        return None
    return {k: obj.get(k) for k in fields if k in obj and _is_scalar(obj.get(k))}


def _detect_strata_runtime_config() -> dict[str, Any]:
    """Detect active Strata launch config path and parallel slots from live process or state files."""
    detected_parallel: int | None = None
    detected_cfg_path: Path | None = None
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                raw_cmd = (entry / "cmdline").read_bytes()
            except OSError:
                continue
            if not raw_cmd:
                continue
            args = [a for a in raw_cmd.decode("utf-8", errors="replace").split("\x00") if a]
            joined = " ".join(args)
            if "serve.server" in joined or "--expert-cache-device1" in joined or "strata" in Path(args[0]).name:
                for i, tok in enumerate(args):
                    if tok in ("--parallel", "--batch") and i + 1 < len(args) and args[i + 1].isdigit():
                        detected_parallel = int(args[i + 1])
                    elif tok == "--config" and i + 1 < len(args):
                        p = Path(args[i + 1])
                        if p.is_file():
                            detected_cfg_path = p

    candidates = [
        detected_cfg_path,
        Path(os.environ["STRATA_LAUNCH_CONFIG"]) if os.environ.get("STRATA_LAUNCH_CONFIG") else None,
        Path("/home/anhlt/.local/state/strata/launch/compact-256k-p3.json"),
        Path("/home/anhlt/.local/state/strata/launch/compact-64k.json"),
    ]
    cfg_data: dict[str, Any] = {}
    for cand in candidates:
        if cand is not None and cand.is_file():
            try:
                cfg_data = json.loads(cand.read_text(encoding="utf-8"))
                detected_cfg_path = cand
                break
            except Exception:
                pass

    roles = cfg_data.get("gpu_roles") if isinstance(cfg_data.get("gpu_roles"), dict) else None
    cards = cfg_data.get("gpu_cards") if isinstance(cfg_data.get("gpu_cards"), dict) else None
    return {
        "parallel": detected_parallel or 1,
        "config_path": str(detected_cfg_path) if detected_cfg_path else None,
        "gpu": cfg_data.get("gpu") if _is_scalar(cfg_data.get("gpu")) else None,
        "gpu_roles": {str(k): str(v) for k, v in roles.items() if _is_scalar(v)} if roles else None,
        "gpu_cards": {str(k): str(v) for k, v in cards.items() if _is_scalar(v)} if cards else None,
        "temp_thresholds": {"0": 90, "1": 92},
    }


def _read_strata_gpu_roles() -> dict[str, Any] | None:
    rt = _detect_strata_runtime_config()
    if rt.get("gpu_roles"):
        return {
            "gpu": rt.get("gpu"),
            "gpu_roles": rt.get("gpu_roles"),
            "gpu_cards": rt.get("gpu_cards"),
            "temp_thresholds": rt.get("temp_thresholds"),
        }
    return None


def collect_strata_native_metrics(strata_url: str = DEFAULT_STRATA_URL, timeout: int = 3) -> dict[str, Any] | None:
    """Fetch read-only telemetry from local Strata GET /metrics with strict scalar/shape projection."""
    import urllib.request

    base = strata_url.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    try:
        with urllib.request.urlopen(f"{base}/metrics", timeout=timeout) as r:
            raw = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception:
        return None
    if not isinstance(raw, dict):
        return None
    reqs = [
        _project_dict(item, _STRATA_REQ_FIELDS)
        for item in sorted(
            [x for x in (raw.get("requests") or []) if isinstance(x, dict)],
            key=lambda x: float(x.get("time") or 0),
        )[-10:]
    ]
    hist_raw = raw.get("history")
    hist: dict[str, list[int | float | None]] | None = None
    if isinstance(hist_raw, dict):
        hist = {}
        for k in _STRATA_HISTORY_KEYS:
            arr = hist_raw.get(k)
            if isinstance(arr, list):
                hist[k] = [v for v in arr[-120:] if v is None or (isinstance(v, (int, float)) and not isinstance(v, bool))]
    elif isinstance(hist_raw, list):
        # Fallback if an older/custom fixture provides list of scalar dicts
        hist_list = []
        for h in hist_raw[-30:]:
            if isinstance(h, dict):
                proj = _project_dict(h, ("time", "tok_s", "gpu_temp", "gpu_util", "cpu", "ram_used", "queued"))
                if proj:
                    hist_list.append(proj)
        hist = hist_list  # type: ignore[assignment]

    rt_cfg = _detect_strata_runtime_config()
    gpu_cfg = _read_strata_gpu_roles()
    eng_proj = _project_dict(raw.get("engine"), _STRATA_ENGINE_FIELDS) or {}
    if rt_cfg.get("parallel") and "parallel" not in eng_proj:
        eng_proj["parallel"] = rt_cfg["parallel"]
    hw_proj = _project_dict(raw.get("hardware"), _STRATA_HW_FIELDS)
    if isinstance(hw_proj, dict):
        for dk in ("disk_read_mb", "disk_write_mb"):
            if isinstance(hw_proj.get(dk), (int, float)):
                hw_proj[dk] = round(float(hw_proj[dk]), 2)
    return {
        "source": "strata_native_metrics",
        "time": raw.get("time") if isinstance(raw.get("time"), (int, float)) and not isinstance(raw.get("time"), bool) else None,
        "engine": eng_proj,
        "live": _project_dict(raw.get("live"), _STRATA_LIVE_FIELDS),
        "conversation_cache": _project_dict(raw.get("conversation_cache"), _STRATA_CACHE_FIELDS),
        "totals": _project_dict(raw.get("totals"), _STRATA_TOTALS_FIELDS),
        "hardware": hw_proj,
        "hardware_static": _project_dict(raw.get("hardware_static"), _STRATA_HW_STATIC_FIELDS),
        "gpu_config": gpu_cfg,
        "requests": [r for r in reqs if r is not None],
        "history": hist,
    }


def _parse_opt_float(val: str) -> float | None:
    try:
        return round(float(val), 1)
    except (TypeError, ValueError):
        return None


def _parse_opt_int(val: str) -> int | None:
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


_TELEMETRY_CACHE_LOCK = threading.Lock()
_TELEMETRY_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def collect_telemetry(*, use_cache: bool = False, cache_ttl_s: float = 1.5, stale_after_s: float = 15.0) -> dict[str, Any]:
    now_mono = time.monotonic()
    if use_cache:
        with _TELEMETRY_CACHE_LOCK:
            cached = _TELEMETRY_CACHE.get("data")
            if isinstance(cached, dict) and (now_mono - float(_TELEMETRY_CACHE.get("ts") or 0.0)) <= cache_ttl_s:
                return dict(cached)

    rt_cfg = _detect_strata_runtime_config()
    gpu_roles = rt_cfg.get("gpu_roles") or {}
    temp_thresholds = rt_cfg.get("temp_thresholds") or {"0": 90, "1": 92}
    gpus: list[dict[str, Any]] = []
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=index,name,memory.used,memory.total,temperature.gpu,utilization.gpu,power.draw,pcie.link.gen.current,pcie.link.width.current",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=5,
        ).strip()
        for line in out.splitlines():
            p = [x.strip() for x in line.split(",")]
            idx = int(p[0])
            idx_s = str(idx)
            gpus.append({
                "index": idx,
                "name": p[1],
                "role": gpu_roles.get(idx_s),
                "vram_used_mib": int(p[2]),
                "vram_total_mib": int(p[3]),
                "temp_c": int(p[4]),
                "temp_warn_c": temp_thresholds.get(idx_s, 90),
                "util_pct": int(p[5]),
                "power_w": _parse_opt_float(p[6]) if len(p) > 6 else None,
                "pcie_gen": _parse_opt_int(p[7]) if len(p) > 7 else None,
                "pcie_width": _parse_opt_int(p[8]) if len(p) > 8 else None,
            })
    except Exception as exc:
        gpus.append({"error": str(exc)})

    ram = {}
    try:
        mi = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            k, v = line.split(":", 1)
            mi[k.strip()] = int(v.strip().split()[0])
        ram = {
            "total_gib": round(mi["MemTotal"] / (1024 * 1024), 2),
            "used_gib": round((mi["MemTotal"] - mi["MemAvailable"]) / (1024 * 1024), 2),
        }
    except Exception:
        pass

    strata_model = None
    strata_ok = False
    try:
        strata_model = get_active_model(DEFAULT_STRATA_URL, timeout=3)
        strata_ok = True
    except Exception:
        pass

    strata_metrics = collect_strata_native_metrics(DEFAULT_STRATA_URL, timeout=3)
    metrics_available = strata_metrics is not None
    source_time = strata_metrics.get("time") if isinstance(strata_metrics, dict) else None
    metrics_age_s: float | None = None
    metrics_stale: bool | None = None
    if isinstance(source_time, (int, float)) and not isinstance(source_time, bool):
        metrics_age_s = round(max(0.0, time.time() - float(source_time)), 2)
        metrics_stale = metrics_age_s > stale_after_s
    metrics_status = (
        ("stale" if metrics_stale is True else ("ok" if metrics_stale is False else "freshness_unknown"))
        if metrics_available
        else ("metrics_unavailable" if strata_ok else "strata_down")
    )
    payload = {
        "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_time": source_time,
        "metrics_age_s": metrics_age_s,
        "metrics_stale": metrics_stale,
        "telemetry_scope": "global_engine",
        "session_correlation_supported": False,
        "strata_ok": strata_ok,
        "metrics_available": metrics_available,
        "metrics_status": metrics_status,
        "model": strata_model,
        "parallel": rt_cfg.get("parallel"),
        "gpu_config": _read_strata_gpu_roles(),
        "gpus": gpus,
        "ram": ram,
        "ppc_running": PPC_STATE["running"],
        "strata_metrics": strata_metrics,
    }
    if use_cache:
        with _TELEMETRY_CACHE_LOCK:
            _TELEMETRY_CACHE["ts"] = time.monotonic()
            _TELEMETRY_CACHE["data"] = payload
    return payload


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n) if n > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if path in ("/api/status", "/api/admin/status"):
            self._send_json(200, collect_admin_status(self.headers))
            return
        if path == "/api/version":
            self._send_json(200, collect_version_manifest())
            return
        if path == "/api/telemetry":
            self._send_json(200, collect_telemetry(use_cache=True))
            return
        if path == "/api/monitor/metrics":
            m = collect_strata_native_metrics(DEFAULT_STRATA_URL, timeout=3)
            if m is None:
                self._send_json(503, {"ok": False, "error": "strata_metrics_unavailable"})
            else:
                self._send_json(200, m)
            return
        if path == "/api/groups":
            self._send_json(200, {"groups": INVENTORY.list_groups()})
            return
        if path == "/api/systems":
            self._send_json(
                200,
                {
                    "groups": INVENTORY.list_groups(),
                    "systems": INVENTORY.list_systems(
                        search=(qs.get("search") or [""])[0],
                        group_id=(qs.get("group_id") or [""])[0],
                        enabled_only=False,
                    ),
                },
            )
            return
        if path == "/api/credentials":
            self._send_json(200, {"credentials": INVENTORY.list_credentials()})
            return
        if path == "/api/sessions":
            self._send_json(200, {"sessions": STORE.list_sessions()})
            return
        if path == "/api/library/files":
            sid_q = (qs.get("session_id") or [""])[0] or None
            if sid_q:
                oc_db = DEFAULT_DATA_DIR / "workspace" / "portal_live" / ".ocdata" / "opencode" / "opencode-local.db"
                if oc_db.is_file():
                    FILE_LIBRARY.sync_session_artifacts(sid_q, oc_db)
            items = FILE_LIBRARY.list_files(
                session_id=sid_q,
                direction=(qs.get("direction") or [""])[0] or None,
                source=(qs.get("source") or [""])[0] or None,
                query=(qs.get("q") or [""])[0] or None,
                limit=int((qs.get("limit") or ["200"])[0] or 200),
                offset=int((qs.get("offset") or ["0"])[0] or 0),
            )
            self._send_json(
                200,
                {
                    "ok": True,
                    "contract_version": FILE_CONTRACT_VERSION,
                    "core_contract_ready": True,
                    "is_mock": False,
                    "items": items,
                },
            )
            return
        if path.startswith("/api/library/files/"):
            rest = path[len("/api/library/files/"):].strip("/")
            parts = [p for p in rest.split("/") if p]
            if len(parts) == 2 and parts[1] == "download":
                info = FILE_LIBRARY.get_blob_info(parts[0])
                if info is None:
                    self._send_json(404, {"ok": False, "error": "file_not_found"})
                    return
                blob_path, rec = info
                data = blob_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", rec["mime_type"] or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                safe_disp = str(rec["filename"]).replace('"', "_")
                self.send_header("Content-Disposition", f'attachment; filename="{safe_disp}"')
                self.send_header("X-Content-SHA256", rec["sha256"])
                self.end_headers()
                self.wfile.write(data)
                return
            if len(parts) == 2 and parts[1] == "preview":
                offset = int((qs.get("offset") or ["0"])[0] or 0)
                limit = int((qs.get("limit") or ["65536"])[0] or 65536)
                prev = FILE_LIBRARY.preview_asset(parts[0], offset=offset, limit=limit)
                if prev is None:
                    self._send_json(404, {"ok": False, "error": "file_not_found"})
                    return
                self._send_json(200, prev)
                return
            if len(parts) == 1:
                rec = FILE_LIBRARY.get_asset(parts[0])
                if rec is None:
                    self._send_json(404, {"ok": False, "error": "file_not_found"})
                    return
                self._send_json(200, {"ok": True, "item": rec})
                return
        if path.startswith("/api/sessions/") and path.endswith("/messages"):
            sid = path.split("/")[3]
            self._send_json(200, enrich_session_details(sid))
            return
        if path == "/api/harness":
            h_active = DEFAULT_DATA_DIR / "harness_active"
            portal_ws = DEFAULT_DATA_DIR / "workspace" / "portal_live"
            tree = ensure_default_harness(h_active, DEFAULT_DATA_DIR / "workspace")
            lib = Library(DEFAULT_DATA_DIR / "harness_library", "aiops", STRATA_SURFACE)
            idx_txt = lib.index.read_text(encoding="utf-8", errors="replace") if lib.exists() else ""
            ws_files = sorted(
                str(p.relative_to(DEFAULT_DATA_DIR / "workspace")).replace("\\", "/")
                for p in (DEFAULT_DATA_DIR / "workspace").rglob("*")
                if p.is_file() and ".tool_outputs" not in p.parts
            )[:100]

            installed_skills = list_skills_in_dir(h_active / "skills")
            staged_skills = list_skills_in_dir(portal_ws / ".opencode" / "skills")
            ltm_active = h_active / "LongTermMEMORY.md"
            ltm_live = portal_ws / "LongTermMEMORY.md"
            active_sha = hashlib.sha256(ltm_active.read_bytes()).hexdigest() if ltm_active.is_file() else None
            live_sha = hashlib.sha256(ltm_live.read_bytes()).hexdigest() if ltm_live.is_file() else None
            mem_modules = sorted(p.name for p in (h_active / "memory").glob("*.md")) if (h_active / "memory").is_dir() else []

            teacher_root = DEFAULT_DATA_DIR / "knowledge_teacher" / "candidate_experiences"
            teacher_entries: list[dict[str, Any]] = []
            if teacher_root.is_dir():
                for p in sorted(teacher_root.rglob("EXP-*.md")):
                    rel = str(p.relative_to(teacher_root)).replace("\\", "/")
                    domain = "infrastructure" if rel.startswith("infrastructure/") else ("sqlserver" if rel.startswith("sqlserver/") else "other")
                    teacher_entries.append({
                        "id": p.stem,
                        "domain": domain,
                        "rel_path": f"teacher_experiences/{rel}",
                        "provenance": "teacher_candidate",
                        "bytes": p.stat().st_size,
                    })

            local_entry_ids: list[str] = []
            local_experience_entries: list[dict[str, Any]] = []
            if lib.exists():
                for ent in lib.entries():
                    sid_ent = str(ent)
                    local_entry_ids.append(sid_ent)
                    exp_p = DEFAULT_DATA_DIR / "harness_library" / "aiops" / "harnesses" / sid_ent / "EXPERIENCE.md"
                    local_experience_entries.append({
                        "session_id": sid_ent,
                        "rel_path": f"harnesses/{sid_ent}/EXPERIENCE.md",
                        "provenance": "local_learned",
                        "bytes": exp_p.stat().st_size if exp_p.is_file() else 0,
                    })

            cand_base = DEFAULT_DATA_DIR / "harness_library_candidates" / "aiops"
            cand_root = cand_base / "harnesses"
            rev_corrupt = False
            try:
                reviews = _load_candidate_reviews(cand_base)
            except CorruptReviewMetadataError:
                reviews = {}
                rev_corrupt = True
            candidate_entries: list[dict[str, Any]] = []
            if cand_root.is_dir():
                for d in sorted(cand_root.iterdir()):
                    if d.is_dir():
                        exp_c = d / "EXPERIENCE.md"
                        meta = _parse_candidate_experience_meta(exp_c)
                        valid_exp, _ = validate_candidate_experience(exp_c)
                        rev = reviews.get(d.name) or {}
                        candidate_entries.append({
                            "task_id": d.name,
                            "rel_path": f"candidate_experiences/{d.name}/EXPERIENCE.md",
                            "provenance": "ppc_candidate",
                            "status": rev.get("status") or ("pending_review" if valid_exp else "incomplete"),
                            "reviewed_at": rev.get("reviewed_at"),
                            "review_note": rev.get("review_note"),
                            "promoted_rel_path": rev.get("promoted_rel_path"),
                            **meta,
                        })

            rt_disc: dict[str, Any] = {
                "status": "unknown",
                "count": None,
                "names": [],
                "reason": "opencode_serve_unreachable",
            }
            try:
                q_ws = urllib.parse.quote(str(portal_ws), safe="")
                with urllib.request.urlopen(f"http://127.0.0.1:4096/skill?directory={q_ws}", timeout=2) as r_sk:
                    if r_sk.status == 200:
                        sk_list = json.loads(r_sk.read().decode("utf-8"))
                        if isinstance(sk_list, list):
                            names = sorted(str(s.get("name")) for s in sk_list if isinstance(s, dict) and s.get("name"))
                            rt_disc = {
                                "status": "measured",
                                "count": len(names),
                                "names": names,
                                "reason": "queried_from_opencode_serve",
                            }
            except Exception:
                pass

            auto_ref_enabled = os.environ.get("AIOPS_AUTO_LEARNING_REFLECTION", "1") != "0"
            try:
                auto_learn_summary = AUTO_LEARNING_STORE.status_summary(
                    auto_reflection_enabled=auto_ref_enabled,
                    last_watcher_error=LAST_LEARNING_WATCHER_ERROR,
                    per_session_errors=LEARNING_PER_SESSION_ERRORS,
                )
            except Exception as exc:
                auto_learn_summary = {
                    "auto_reflection_enabled": auto_ref_enabled,
                    "auto_admit_enabled": bool(getattr(AUTO_LEARNING_STORE, "auto_admit", False)),
                    "teacher_mcp_enabled": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            auto_learn_summary["watcher_progress"] = get_watcher_progress()
            integrity = compute_harness_integrity(
                repo_root=Path(__file__).resolve().parent.parent,
                data_dir=DEFAULT_DATA_DIR,
                workspace_dir=portal_ws,
                auto_learning_store=AUTO_LEARNING_STORE,
                runtime_discovered_skills=rt_disc.get("count"),
                runtime_skills_accessible=(rt_disc.get("status") == "measured"),
                auto_reflection_enabled=auto_ref_enabled,
            )

            self._send_json(
                200,
                {
                    "files": list(tree.keys()),
                    "library_index": idx_txt,
                    "library_entries": local_entry_ids,
                    "local_experience_entries": local_experience_entries,
                    "candidate_experience_entries": candidate_entries,
                    "review_metadata_corrupt": rev_corrupt,
                    "strata_slots": _query_strata_slot_status(),
                    "workspace_files": ws_files,
                    "ppc_state": PPC_STATE,
                    "active_workspace": str(portal_ws),
                    "skills": {
                        "installed_count": len(installed_skills),
                        "workspace_staged_count": len(staged_skills),
                        "installed": installed_skills,
                        "workspace_staged": staged_skills,
                        "runtime_discovery": rt_disc,
                    },
                    "memory": {
                        "primary_source": "harness_active/LongTermMEMORY.md",
                        "rel_path": "LongTermMEMORY.md",
                        "bytes": ltm_active.stat().st_size if ltm_active.is_file() else None,
                        "sha256": active_sha,
                        "in_sync_with_live": (active_sha == live_sha) if (active_sha and live_sha) else None,
                        "on_demand_modules": mem_modules,
                    },
                    "teacher_experiences": {
                        "count": len(teacher_entries),
                        "provenance": "teacher_candidate",
                        "index_path": "teacher_experiences/INDEX.md" if (teacher_root / "INDEX.md").is_file() else None,
                        "entries": teacher_entries,
                    },
                    "reflection_status": {
                        "live_session_reflect": "unavailable",
                        "http_status": 501,
                        "reason": "upstream_task_scoped_only",
                        "supported_mode": "task_scoped_ppc",
                        "task_scoped_ppc_available": True,
                        "candidate_only_default": True,
                        "k": 1,
                        "ppc_endpoint": "/api/harness/improve",
                        "automatic_reflection_enabled": auto_ref_enabled,
                        "automatic_admission_enabled": bool(auto_learn_summary.get("auto_admit_enabled", False)),
                        "teacher_mcp_enabled": False,
                        "note": integrity["reflection_capability"]["note"],
                    },
                    "automatic_learning": auto_learn_summary,
                    "integrity": integrity,
                    "runtime_config": LAST_OPENCODE_CONFIG_STATUS,
                },
            )
            return
        if path in ("/api/harness/file", "/api/harness/library/file"):
            lib_root = DEFAULT_DATA_DIR / "harness_library" / "aiops"
            teacher_root = DEFAULT_DATA_DIR / "knowledge_teacher" / "candidate_experiences"
            h_active = DEFAULT_DATA_DIR / "harness_active"
            mem_root = h_active / "memory"
            skills_root = h_active / "skills"
            portal_skills_root = DEFAULT_DATA_DIR / "workspace" / "portal_live" / ".opencode" / "skills"
            sid_q = (qs.get("session_id") or [""])[0].strip()
            rel_q = (qs.get("rel_path") or qs.get("path") or [""])[0].strip()
            if sid_q:
                if "/" in sid_q or "\\" in sid_q or ".." in sid_q:
                    self._send_json(403, {"ok": False, "error": "forbidden_path"})
                    return
                rel_q = f"harnesses/{sid_q}/EXPERIENCE.md"
            if not rel_q:
                self._send_json(400, {"ok": False, "error": "missing_session_id_or_rel_path"})
                return
            rel_norm = urllib.parse.unquote(rel_q).replace("\\", "/").lstrip("/")
            if ".." in Path(rel_norm).parts or not rel_norm.endswith(".md"):
                self._send_json(403, {"ok": False, "error": "forbidden_path"})
                return
            target: Path | None = None
            provenance = "local_learned"
            if rel_norm.startswith("candidate_experiences/"):
                provenance = "ppc_candidate"
                cand_root = DEFAULT_DATA_DIR / "harness_library_candidates" / "aiops" / "harnesses"
                target = _safe_contained_file(cand_root, rel_norm[len("candidate_experiences/"):])
            elif rel_norm.startswith("teacher_experiences/"):
                provenance = "teacher_candidate"
                target = _safe_contained_file(teacher_root, rel_norm[len("teacher_experiences/"):])
            elif rel_norm.startswith("memory/"):
                provenance = "memory_module"
                target = _safe_contained_file(mem_root, rel_norm[len("memory/"):])
            elif rel_norm.startswith("skills/"):
                provenance = "admitted_skill"
                sub_rel = rel_norm[len("skills/"):]
                target = _safe_contained_file(skills_root, sub_rel)
                if target is None:
                    target = _safe_contained_file(portal_skills_root, sub_rel)
            elif rel_norm in ("LongTermMEMORY.md", "harness_active/LongTermMEMORY.md"):
                provenance = "primary_memory"
                target = _safe_contained_file(h_active, "LongTermMEMORY.md")
            else:
                for prefix in ("harness_library/aiops/", "aiops/"):
                    if rel_norm.startswith(prefix):
                        rel_norm = rel_norm[len(prefix):]
                target = _safe_contained_file(lib_root, rel_norm)
            if target is None:
                self._send_json(404, {"ok": False, "error": "file_not_found"})
                return
            raw_bytes = target.read_bytes()
            self._send_json(
                200,
                {
                    "ok": True,
                    "rel_path": rel_norm,
                    "provenance": provenance,
                    "content": raw_bytes.decode("utf-8", errors="replace"),
                    "bytes": len(raw_bytes),
                    "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                },
            )
            return
        if path == "/api/learning/status":
            enabled = os.environ.get("AIOPS_AUTO_LEARNING_REFLECTION", "1") != "0"
            try:
                from runtime.qwen4_tokenizer import get_runtime_context_capability
                summary = AUTO_LEARNING_STORE.status_summary(
                    auto_reflection_enabled=enabled,
                    last_watcher_error=LAST_LEARNING_WATCHER_ERROR,
                    per_session_errors=LEARNING_PER_SESSION_ERRORS,
                )
                summary["context_capability"] = get_runtime_context_capability()
                summary["watcher_progress"] = get_watcher_progress()
                summary["watcher_priority"] = get_watcher_priority_summary()
                from runtime.knowledge_sync import discover_research_notes, discover_validated_scripts
                summary["scripts_count"] = len(discover_validated_scripts(DEFAULT_DATA_DIR))
                summary["research_notes_count"] = len(discover_validated_scripts(DEFAULT_DATA_DIR)) if False else len(discover_research_notes(DEFAULT_DATA_DIR))
                summary["last_registry_sync_error"] = getattr(AUTO_LEARNING_STORE, "last_registry_sync_error", None)
                summary["contract_version"] = "v2.1"
                self._send_json(200, {"ok": True, **summary})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error_code": "LEARNING_METADATA_CORRUPT", "error": str(exc)})
            return
        if path == "/api/learning/priority":
            self._send_json(200, {"ok": True, **get_watcher_priority_summary()})
            return
        if path == "/api/learning/scripts":
            from runtime.knowledge_sync import discover_validated_scripts
            self._send_json(200, {"ok": True, "scripts": discover_validated_scripts(DEFAULT_DATA_DIR)})
            return
        if path == "/api/learning/research":
            from runtime.knowledge_sync import discover_research_notes
            self._send_json(200, {"ok": True, "research": discover_research_notes(DEFAULT_DATA_DIR)})
            return
        if path == "/api/learning/archive":
            # Read-only Owner/UI archive view (never injected into operational model context)
            from runtime.knowledge_sync import discover_research_notes, discover_validated_scripts
            try:
                all_cands = AUTO_LEARNING_STORE.list_candidates()
                archive_cands = []
                for c in all_cands:
                    ps = str(c.get("provenance_scope") or "").strip().lower() or "unknown"
                    if ps not in ("operational", "operational_verified"):
                        item = dict(c)
                        item["provenance_scope"] = ps
                        item["evaluation_scope"] = item.get("evaluation_scope") if ps in ("evaluation", "evaluation/test", "test") else None
                        archive_cands.append(item)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "candidates": archive_cands,
                        "scripts": discover_validated_scripts(DEFAULT_DATA_DIR, scope="all"),
                        "research": discover_research_notes(DEFAULT_DATA_DIR, scope="all"),
                        "summary": AUTO_LEARNING_STORE.status_summary(),
                    },
                )
            except Exception as exc:
                self._send_json(500, {"ok": False, "error_code": "ARCHIVE_READ_FAILED", "error": str(exc)})
            return
        if path == "/api/learning/candidates":
            qs = urllib.parse.parse_qs(parsed.query)
            st_filter = (qs.get("status") or [None])[0]
            prov_filter = (qs.get("provenance_scope") or [None])[0]
            try:
                cands = AUTO_LEARNING_STORE.list_candidates(status=st_filter)
                out_cands = []
                for c in cands:
                    item = dict(c)
                    eff_p = str(item.get("provenance_scope") or "").strip().lower() or "unknown"
                    item["provenance_scope"] = eff_p
                    if eff_p not in ("evaluation", "evaluation/test", "test"):
                        item["evaluation_scope"] = None
                    if prov_filter:
                        pf = str(prov_filter).strip().lower()
                        if pf == "operational" and eff_p not in ("operational", "operational_verified"):
                            continue
                        if pf == "evaluation" and eff_p not in ("evaluation", "evaluation/test", "test"):
                            continue
                        if pf == "unknown" and eff_p != "unknown":
                            continue
                    out_cands.append(item)
                self._send_json(200, {"ok": True, "candidates": out_cands})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error_code": "LEARNING_METADATA_CORRUPT", "error": str(exc)})
            return
        if path.startswith("/api/learning/session-scopes/"):
            sid = urllib.parse.unquote(path.split("/api/learning/session-scopes/", 1)[1]).strip()
            if not sid or "/" in sid or "\\" in sid or ".." in sid:
                self._send_json(400, {"ok": False, "error_code": "INVALID_SESSION_ID", "error": "Invalid session_id."})
                return
            durable = _load_durable_watcher_state()
            scopes_map = durable.get("session_scopes") or {}
            prov, ev = _resolve_session_scope(scopes_map, sid)
            sc_entry = scopes_map.get(sid) if isinstance(scopes_map.get(sid), dict) else {}
            dir_str: str | None = None
            if prov == "evaluation":
                from runtime.knowledge_sync import validate_evaluation_scope
                ev_valid = validate_evaluation_scope(ev)
                if ev_valid:
                    ev = ev_valid
                    dir_str = sc_entry.get("directory") or str(DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / ev_valid)
                else:
                    prov = "unknown"
                    ev = None
                    dir_str = None
            elif prov == "operational":
                dir_str = sc_entry.get("directory") or str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
            self._send_json(200, {"ok": True, "session_id": sid, "provenance_scope": prov, "evaluation_scope": ev, "directory": dir_str})
            return
        if path == "/api/learning/retrieval-evidence":
            oc_url = os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096")
            qs = urllib.parse.parse_qs(parsed.query)
            req_sid = (qs.get("session_id") or [""])[0].strip()
            req_scope = (qs.get("scope") or qs.get("provenance_scope") or [""])[0].strip().lower()
            req_eval = (qs.get("evaluation_scope") or [""])[0].strip()
            from runtime.knowledge_sync import validate_evaluation_scope
            ws_dir: str | None = None
            if req_sid:
                prov_sc, ev_sc = _resolve_session_scope(_load_session_scopes(), req_sid)
                if prov_sc == "evaluation":
                    ev_valid = validate_evaluation_scope(ev_sc)
                    if not ev_valid:
                        self._send_json(403, {"ok": False, "contract_version": "v2.1", "error_code": "INVALID_EVALUATION_SCOPE", "items": []})
                        return
                    ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / ev_valid)
                elif prov_sc == "operational":
                    ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
                else:
                    self._send_json(403, {"ok": False, "contract_version": "v2.1", "error_code": "UNKNOWN_PROVENANCE_SCOPE", "items": []})
                    return
                items = [
                    it for it in collect_opencode_retrieval_evidence(oc_url, ws_dir, store=AUTO_LEARNING_STORE)
                    if it.get("session_id") == req_sid
                ]
                self._send_json(200, {"ok": True, "contract_version": "v2.1", "provenance_scope": prov_sc, "evaluation_scope": ev_sc, "items": items})
                return
            if req_scope in ("evaluation", "evaluation/test", "test") or req_eval:
                ev_valid = validate_evaluation_scope(req_eval)
                if not ev_valid:
                    self._send_json(403, {"ok": False, "contract_version": "v2.1", "error_code": "INVALID_EVALUATION_SCOPE", "items": []})
                    return
                ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / ev_valid)
                items = collect_opencode_retrieval_evidence(oc_url, ws_dir, store=AUTO_LEARNING_STORE)
                self._send_json(200, {"ok": True, "contract_version": "v2.1", "provenance_scope": "evaluation", "evaluation_scope": ev_valid, "items": items})
                return
            if req_scope and req_scope not in ("operational", "operational_verified"):
                self._send_json(403, {"ok": False, "contract_version": "v2.1", "error_code": "UNKNOWN_PROVENANCE_SCOPE", "items": []})
                return
            ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
            self._send_json(200, {"ok": True, "contract_version": "v2.1", "provenance_scope": "operational", "evaluation_scope": None, "items": collect_opencode_retrieval_evidence(oc_url, ws_dir, store=AUTO_LEARNING_STORE)})
            return
        if path == "/api/learning/artifacts/export":
            qs = urllib.parse.parse_qs(parsed.query)
            rel_p = (qs.get("path") or [""])[0].strip()
            req_rev = (qs.get("revision") or [""])[0].strip()
            export_p, status, hdrs, err = _resolve_artifact_export(rel_p, req_rev)
            if export_p is None:
                self._send_json(status, err or {"ok": False, "error": "export_failed"})
                return
            self.send_response(200)
            for hk, hv in hdrs.items():
                self.send_header(hk, hv)
            self.end_headers()
            with export_p.open("rb") as fh:
                while True:
                    chunk = fh.read(1024 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            return
        if path.startswith("/api/files/"):
            target = _safe_contained_file(DEFAULT_DATA_DIR / "workspace", path[len("/api/files/"):])
            if target is None:
                self._send_json(404, {"error": "file_not_found"})
                return
            data = target.read_bytes()
            ctype, _ = mimetypes.guess_type(str(target))
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        rel_ui = "index.html" if path == "/" else path.lstrip("/")
        ui_target = _safe_contained_file(WEB_DIR, rel_ui)
        if ui_target is None:
            self._send_json(404, {"error": "not_found"})
            return
        data = ui_target.read_bytes()
        ctype, _ = mimetypes.guess_type(str(ui_target))
        self.send_response(200)
        self.send_header("Content-Type", ctype or "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        admin_inventory_routes = (
            "/api/admin/groups",
            "/api/admin/systems",
            "/api/admin/endpoints",
            "/api/admin/credentials",
            "/api/admin/sql/inspect",
        )
        is_admin_ep_check = path.startswith("/api/admin/endpoints/") and path.endswith("/check")
        if path in admin_inventory_routes or is_admin_ep_check:
            path = "/api/" + path[len("/api/admin/"):]
        try:
            if path in ("/api/admin/upload", "/api/library/upload"):
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                n = int(self.headers.get("Content-Length", "0"))
                if n <= 0 or n > MAX_SESSION_BYTES + (2 * 1024 * 1024):
                    self._send_json(413 if n > 0 else 400, {"ok": False, "error": "invalid_content_length", "message": "Kích thước yêu cầu không hợp lệ hoặc vượt quá giới hạn."})
                    return
                raw_body = self.rfile.read(n)
                ctype = self.headers.get("Content-Type", "")
                fields, files = parse_multipart_form_data(ctype, raw_body)
                if not files:
                    self._send_json(400, {"ok": False, "error": "no_files", "message": "Không tìm thấy tệp nào trong multipart payload."})
                    return
                items, errors = FILE_LIBRARY.save_uploaded_files(
                    files,
                    session_id=fields.get("session_id"),
                    session_title=fields.get("session_title"),
                )
                status_code = 200 if (items and not errors) else (207 if items else (413 if any(e.get("error") in ("file_too_large", "session_quota_exceeded") for e in errors) else 400))
                self._send_json(
                    status_code,
                    {
                        "ok": bool(items) and not errors,
                        "contract_version": FILE_CONTRACT_VERSION,
                        "items": items,
                        "errors": errors,
                    },
                )
                return
            if path == "/api/library/reuse":
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                b = self._read_json()
                sid = str(b.get("session_id") or "").strip()
                stitle = str(b.get("session_title") or "").strip() or None
                file_ids = b.get("file_ids")
                if isinstance(file_ids, list):
                    reused = []
                    for aid in file_ids:
                        item = FILE_LIBRARY.reuse_asset(str(aid), session_id=sid, session_title=stitle)
                        if item is not None:
                            reused.append(item)
                    self._send_json(200, {"ok": True, "items": reused})
                    return
                aid = str(b.get("asset_id") or "").strip()
                item = FILE_LIBRARY.reuse_asset(aid, session_id=sid, session_title=stitle)
                if item is None:
                    self._send_json(404, {"ok": False, "error": "file_not_found"})
                    return
                self._send_json(200, {"ok": True, "item": item})
                return
            if path.startswith("/api/library/sessions/") and path.endswith("/sync-artifacts"):
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                sid = path.split("/")[4].strip()
                art_prov, art_ev = _resolve_session_scope(_load_session_scopes(), sid)
                if art_prov == "evaluation":
                    from runtime.knowledge_sync import validate_evaluation_scope
                    ev_valid = validate_evaluation_scope(art_ev)
                    if not ev_valid:
                        self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "Invalid evaluation_scope for session."})
                        return
                    art_ws = DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / ev_valid
                    eval_oc_db = art_ws / ".ocdata" / "opencode" / "opencode-local.db"
                    oc_db = eval_oc_db if eval_oc_db.is_file() else (DEFAULT_DATA_DIR / "workspace" / "portal_live" / ".ocdata" / "opencode" / "opencode-local.db")
                elif art_prov in ("operational", "operational_verified"):
                    art_ws = DEFAULT_DATA_DIR / "workspace" / "portal_live"
                    oc_db = art_ws / ".ocdata" / "opencode" / "opencode-local.db"
                else:
                    self._send_json(403, {"ok": False, "error_code": "UNKNOWN_SESSION_SCOPE", "error": "Cannot sync artifacts for unknown-scope session."})
                    return
                synced = FILE_LIBRARY.sync_session_artifacts(sid, oc_db, target_workspace=art_ws)
                self._send_json(200, {"ok": True, "session_id": sid, "synced_count": len(synced), "items": synced})
                return
            if path == "/api/library/artifacts":
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                b = self._read_json()
                art_sid = str(b.get("session_id") or "").strip() or None
                if not art_sid:
                    self._send_json(400, {"ok": False, "error_code": "SESSION_ID_REQUIRED", "error": "session_id is required to register an artifact."})
                    return
                art_prov, art_ev = _resolve_session_scope(_load_session_scopes(), art_sid)
                if art_prov == "evaluation":
                    from runtime.knowledge_sync import validate_evaluation_scope
                    ev_valid = validate_evaluation_scope(art_ev)
                    if not ev_valid:
                        self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "Invalid evaluation_scope for session."})
                        return
                    art_ws = DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / ev_valid
                elif art_prov in ("operational", "operational_verified"):
                    art_ws = DEFAULT_DATA_DIR / "workspace" / "portal_live"
                else:
                    self._send_json(403, {"ok": False, "error_code": "UNKNOWN_SESSION_SCOPE", "error": "Cannot register artifact for unknown-scope session."})
                    return
                try:
                    item = FILE_LIBRARY.register_artifact(
                        workspace_path=str(b.get("workspace_path") or ""),
                        session_id=art_sid,
                        session_title=str(b.get("session_title") or "").strip() or None,
                        message_id=str(b.get("message_id") or "").strip() or None,
                        filename=str(b.get("filename") or "").strip() or None,
                        target_workspace=art_ws,
                    )
                except ValueError as exc:
                    self._send_json(403, {"ok": False, "error_code": str(exc), "error": str(exc)})
                    return
                except FileNotFoundError as exc:
                    self._send_json(404, {"ok": False, "error_code": "artifact_not_found", "error": str(exc)})
                    return
                self._send_json(200, {"ok": True, "item": item})
                return
            if path in ("/api/groups", "/api/systems", "/api/endpoints", "/api/credentials", "/api/credentials/rotate", "/api/sql/inspect") or (path.startswith("/api/endpoints/") and path.endswith("/check")):
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return

            if path == "/api/sql/inspect":
                b = self._read_json()
                eid = str(b.get("endpoint_id") or "").strip()
                sql = str(b.get("sql") or "").strip()
                if (not eid or not sql) and b.get("command"):
                    parsed_cmd = _parse_inventory_sql_command(str(b.get("command") or ""))
                    if parsed_cmd:
                        eid, sql = parsed_cmd
                if not eid or not sql:
                    self._send_json(400, {"ok": False, "error": "invalid_sql_inspect_request", "message": "Cần endpoint_id + sql hoặc command runtime.inventory hợp lệ."})
                    return
                self._send_json(200, INVENTORY.inspect_sql_target(eid, sql))
                return

            if path == "/api/groups":
                b = self._read_json()
                g = INVENTORY.upsert_group(
                    str(b["name"]),
                    gid=b.get("id"),
                    parent_id=b.get("parent_id") or None,
                    description=str(b.get("description") or ""),
                    environment=str(b.get("environment") or ""),
                )
                self._send_json(200, g)
                return

            if path == "/api/systems":
                b = self._read_json()
                sid = b.get("id") or None
                s = INVENTORY.create_or_update_system(
                    sid=sid,
                    group_id=str(b["group_id"]),
                    display_name=str(b["display_name"]),
                    hostname=str(b["hostname"]),
                    aliases=list(b["aliases"]) if "aliases" in b and b["aliases"] is not None else (None if sid else []),
                    os_type=str(b["os_type"]) if "os_type" in b and b["os_type"] is not None else (None if sid else ""),
                    tags=list(b["tags"]) if "tags" in b and b["tags"] is not None else (None if sid else []),
                    notes=str(b["notes"]) if "notes" in b and b["notes"] is not None else (None if sid else ""),
                    enabled=bool(b["enabled"]) if "enabled" in b and b["enabled"] is not None else (None if sid else False),
                )
                self._send_json(200, s)
                return

            if path == "/api/endpoints":
                b = self._read_json()
                eid = b.get("id") or None
                ep = INVENTORY.create_or_update_endpoint(
                    eid=eid,
                    system_id=str(b["system_id"]),
                    display_name=str(b["display_name"]),
                    protocol=str(b["protocol"]),
                    address=str(b["address"]),
                    port=int(b["port"]),
                    database_name=str(b["database_name"]) if "database_name" in b and b["database_name"] is not None else (None if eid else ""),
                    default_path=str(b["default_path"]) if "default_path" in b and b["default_path"] is not None else (None if eid else ""),
                    credential_id=b["credential_id"] if "credential_id" in b else (None if eid else None),
                    preserve_credential=("credential_id" not in b),
                    enabled=bool(b["enabled"]) if "enabled" in b and b["enabled"] is not None else (None if eid else False),
                )
                self._send_json(200, ep)
                return

            if path.startswith("/api/endpoints/") and path.endswith("/check"):
                self._read_json()
                eid = path.split("/")[3]
                res = INVENTORY.check_endpoint(eid, allow_disabled=True)
                ep_obj = INVENTORY.get_endpoint(eid)
                if ep_obj is not None:
                    self._send_json(200, {**ep_obj, **res})
                else:
                    self._send_json(404, {"ok": False, "error": "endpoint_not_found", "message": f"Endpoint {eid} not found"})
                return

            if path == "/api/credentials":
                b = self._read_json()
                c = INVENTORY.create_or_update_credential(
                    cid=b.get("id"),
                    label=str(b["label"]),
                    username=str(b["username"]),
                    secret_type=str(b.get("secret_type") or "password"),
                    secret_value=b.get("secret_value"),
                    metadata=b.get("metadata"),
                )
                self._send_json(200, c)
                return

            if path == "/api/credentials/rotate":
                self._read_json()
                info = INVENTORY.rotate_encryption_key()
                self._send_json(200, {"ok": True, **info})
                return

            if path == "/api/sessions":
                body = self._read_json()
                raw_prov = body.get("provenance_scope")
                raw_eval = body.get("evaluation_scope")
                # App-owned interactive session creation defaults to 'operational' unless 'evaluation'/'unknown' is requested
                eff_prov = str(raw_prov or "operational").strip().lower()
                if eff_prov not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test", "unknown"):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_PROVENANCE_SCOPE", "error": f"Unsupported provenance_scope: {eff_prov}"})
                    return
                eff_eval: str | None = None
                if eff_prov in ("evaluation", "evaluation/test", "test"):
                    from runtime.knowledge_sync import validate_evaluation_scope
                    eff_eval = validate_evaluation_scope(raw_eval)
                    if not eff_eval:
                        self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "evaluation_scope is required and must be a safe identifier"})
                        return
                    eff_prov = "evaluation"
                ses = STORE.create_session(title=str(body.get("title") or "Phiên mới"), domain=str(body.get("domain") or "aiops"))
                _persist_session_scope(ses["id"], eff_prov, eff_eval)
                ses["provenance_scope"] = eff_prov
                ses["evaluation_scope"] = eff_eval
                self._send_json(201, ses)
                return

            if path == "/api/opencode/session":
                # Native OpenCode session creation ingress used by Web UI (opencode-client.ts) and QA/IDE runners.
                # Normal Web UI ingress defaults to 'operational'. Any explicit scope (header OR body) requires authorization
                # and header/body MUST agree (never silently downgrade or ignore body scope).
                raw_len = int(self.headers.get("Content-Length") or "0")
                raw_body = self.rfile.read(raw_len) if raw_len > 0 else b"{}"
                try:
                    body_obj = json.loads(raw_body.decode("utf-8")) if raw_body.strip() else {}
                except Exception:
                    self._send_json(400, {"ok": False, "error_code": "INVALID_JSON", "error": "Request body must be valid JSON."})
                    return
                if not isinstance(body_obj, dict):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_JSON", "error": "Request body must be a JSON object."})
                    return

                hdr_prov = self.headers.get("X-AIOPS-Provenance-Scope")
                hdr_eval = self.headers.get("X-AIOPS-Evaluation-Scope")
                has_body_prov = "provenance_scope" in body_obj
                has_body_eval = "evaluation_scope" in body_obj
                body_prov = body_obj.get("provenance_scope")
                body_eval = body_obj.get("evaluation_scope")

                if has_body_prov and (not isinstance(body_prov, str) or not body_prov.strip()):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_PROVENANCE_SCOPE", "error": "provenance_scope must be a non-empty string."})
                    return
                if has_body_eval and (not isinstance(body_eval, str) or not body_eval.strip()):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "evaluation_scope must be a non-empty string."})
                    return

                if hdr_prov is not None and body_prov is not None:
                    hp_norm = str(hdr_prov).strip().lower()
                    bp_norm = str(body_prov).strip().lower()
                    if hp_norm != bp_norm:
                        self._send_json(400, {"ok": False, "error_code": "PROVENANCE_SCOPE_MISMATCH", "error": f"Header provenance_scope '{hp_norm}' conflicts with body '{bp_norm}'"})
                        return
                if hdr_eval is not None and body_eval is not None:
                    if str(hdr_eval).strip() != str(body_eval).strip():
                        self._send_json(400, {"ok": False, "error_code": "EVALUATION_SCOPE_MISMATCH", "error": "Header evaluation_scope conflicts with body evaluation_scope"})
                        return

                eff_hdr_prov = hdr_prov if hdr_prov is not None else body_prov
                eff_hdr_eval = hdr_eval if hdr_eval is not None else body_eval

                if eff_hdr_prov is not None or eff_hdr_eval is not None:
                    raw_prov = str(eff_hdr_prov or "unknown").strip().lower()
                    allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                    if not allowed and raw_prov in ("evaluation", "evaluation/test", "test"):
                        qa_tok = os.environ.get("AIOPS_QA_EVAL_TOKEN", "").strip()
                        if not qa_tok:
                            qa_tok_file = DEFAULT_DATA_DIR / "secrets" / "qa_eval.token"
                            if qa_tok_file.is_file():
                                try:
                                    qa_tok = qa_tok_file.read_text(encoding="utf-8").strip()
                                except OSError:
                                    qa_tok = ""
                        supplied_qa = str(self.headers.get("X-QA-Eval-Token") or "").strip()
                        if qa_tok and supplied_qa and supplied_qa == qa_tok:
                            allowed, code, err_body = True, 200, {}
                    if not allowed:
                        self._send_json(code, err_body)
                        return
                else:
                    raw_prov = "operational"

                if raw_prov not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test", "unknown"):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_PROVENANCE_SCOPE", "error": f"Unsupported provenance_scope: {raw_prov}"})
                    return
                eff_eval: str | None = None
                target_dir: str | None = None
                qs_dict = urllib.parse.parse_qs(parsed.query)
                if raw_prov in ("evaluation", "evaluation/test", "test"):
                    from runtime.knowledge_sync import provision_evaluation_workspace, validate_evaluation_scope
                    eff_eval = validate_evaluation_scope(eff_hdr_eval)
                    if not eff_eval:
                        self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "evaluation_scope is required and must be a safe identifier"})
                        return
                    raw_prov = "evaluation"
                    eval_ws = DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / eff_eval
                    try:
                        provision_evaluation_workspace(
                            DEFAULT_DATA_DIR,
                            eff_eval,
                            eval_ws=eval_ws,
                            auto_learning_store=AUTO_LEARNING_STORE,
                        )
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error_code": "EVAL_PROVISION_FAILED", "error": str(exc)})
                        return
                    portal_oc_cfg = DEFAULT_DATA_DIR / "workspace" / "portal_live" / "opencode.json"
                    _sync_eval_workspace_opencode_config(eval_ws, portal_oc_cfg)
                    target_dir = str(eval_ws)
                    supplied_dir = str((qs_dict.get("directory") or [""])[0]).strip()
                    if supplied_dir and Path(supplied_dir).resolve() != Path(target_dir).resolve():
                        self._send_json(
                            400,
                            {
                                "ok": False,
                                "error_code": "EVALUATION_DIRECTORY_MISMATCH",
                                "error": f"Conflicting directory '{supplied_dir}' for evaluation_scope '{eff_eval}'; expected '{target_dir}'.",
                            },
                        )
                        return
                else:
                    raw_prov = "operational" if raw_prov in ("operational", "operational_verified") else "unknown"
                    target_dir = (qs_dict.get("directory") or [str(DEFAULT_DATA_DIR / "workspace" / "portal_live")])[0]

                oc_url = os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096").rstrip("/")
                if body_obj and ("provenance_scope" in body_obj or "evaluation_scope" in body_obj):
                    fwd_obj = {k: v for k, v in body_obj.items() if k not in ("provenance_scope", "evaluation_scope")}
                    raw_body = json.dumps(fwd_obj, ensure_ascii=False).encode("utf-8")
                if raw_prov == "evaluation" and target_dir:
                    qs_dict["directory"] = [target_dir]
                qs_suffix = ("?" + urllib.parse.urlencode(qs_dict, doseq=True)) if qs_dict else ""
                req = urllib.request.Request(
                    f"{oc_url}/session{qs_suffix}",
                    data=raw_body,
                    method="POST",
                    headers={"Content-Type": self.headers.get("Content-Type") or "application/json"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=15) as r:
                        resp_bytes = r.read()
                        resp_obj = json.loads(resp_bytes.decode("utf-8", errors="replace"))
                        oc_id = str((resp_obj or {}).get("id") or "").strip()
                        if oc_id:
                            p_res = _persist_session_scope(oc_id, raw_prov, eff_eval, directory=target_dir)
                            if not p_res.get("ok"):
                                self._send_json(409, p_res)
                                return
                        if isinstance(resp_obj, dict):
                            resp_obj["provenance_scope"] = raw_prov
                            resp_obj["evaluation_scope"] = eff_eval
                            if target_dir:
                                resp_obj["directory"] = target_dir
                            resp_bytes = json.dumps(resp_obj, ensure_ascii=False).encode("utf-8")
                        self.send_response(r.status)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header("Content-Length", str(len(resp_bytes)))
                        self.end_headers()
                        self.wfile.write(resp_bytes)
                except Exception as exc:
                    self._send_json(502, {"ok": False, "error_code": "OPENCODE_UPSTREAM_ERROR", "error": f"{type(exc).__name__}: {exc}"})
                return

            if path == "/api/learning/session-scopes":
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                body = self._read_json()
                sid = str(body.get("session_id") or "").strip()
                raw_prov = str(body.get("provenance_scope") or "").strip().lower()
                raw_eval = body.get("evaluation_scope")
                dir_str = str(body.get("directory") or "").strip() or None
                if not sid:
                    self._send_json(400, {"ok": False, "error_code": "MISSING_SESSION_ID", "error": "session_id is required"})
                    return
                if raw_prov not in ("operational", "operational_verified", "evaluation", "evaluation/test", "test", "unknown"):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_PROVENANCE_SCOPE", "error": f"Unsupported provenance_scope: {raw_prov}"})
                    return
                eff_eval = None
                if raw_prov in ("evaluation", "evaluation/test", "test"):
                    from runtime.knowledge_sync import validate_evaluation_scope
                    eff_eval = validate_evaluation_scope(raw_eval)
                    if not eff_eval:
                        self._send_json(400, {"ok": False, "error_code": "INVALID_EVALUATION_SCOPE", "error": "evaluation_scope is required and must be a safe identifier"})
                        return
                    raw_prov = "evaluation"
                elif raw_prov == "operational_verified":
                    raw_prov = "operational"
                p_res = _persist_session_scope(sid, raw_prov, eff_eval, directory=dir_str)
                if not p_res.get("ok"):
                    self._send_json(409, p_res)
                    return
                self._send_json(200, {"ok": True, "session_id": sid, "provenance_scope": raw_prov, "evaluation_scope": eff_eval, **({"idempotent": True} if p_res.get("idempotent") else {})})
                return

            if path == "/api/harness/improve":
                body = self._read_json()
                tid = str(body.get("task_id") or f"ppc_{int(time.time())}").strip()
                prompt = str(body.get("prompt") or "").strip()
                domain = str(body.get("domain") or "aiops").strip()
                exp_art = str(body.get("expected_artifact") or "").strip()
                if not is_valid_task_id(tid):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_TASK_ID", "error": "Invalid task_id"})
                    return
                if domain not in ALLOWED_DOMAINS:
                    self._send_json(400, {"ok": False, "error_code": "INVALID_DOMAIN", "error": f"Unsupported domain '{domain}'"})
                    return
                if body.get("candidate_only") is False:
                    self._send_json(
                        403,
                        {
                            "ok": False,
                            "status": "FORBIDDEN",
                            "error_code": "CANDIDATE_ONLY_REQUIRED",
                            "error": "PPC always creates a candidate (candidate_only=true); use POST /api/harness/candidates/{task_id}/accept after review.",
                        },
                    )
                    return
                if not prompt:
                    self._send_json(400, {"ok": False, "error_code": "EMPTY_PROMPT", "error": "empty_prompt"})
                    return
                slot_st = _query_strata_slot_status()
                par_slots = slot_st.get("parallel")
                avail_slots = slot_st.get("available")
                queued_slots = slot_st.get("queued") or 0
                if is_chat_live_exclusive() and (par_slots is None or par_slots < 2):
                    self._send_json(
                        409,
                        {
                            "ok": False,
                            "status": "HOLD",
                            "error_code": "CHAT_LIVE_EXCLUSIVE",
                            "strata_slots": slot_st,
                            "error": "PPC (/api/harness/improve) is on HOLD while Chat Live holds exclusive --parallel 1 access or slot count is unknown.",
                        },
                    )
                    return
                if avail_slots is not None and (avail_slots <= 0 or queued_slots > 0):
                    self._send_json(
                        409,
                        {
                            "ok": False,
                            "status": "SLOTS_BUSY",
                            "error_code": "SLOTS_BUSY",
                            "strata_slots": slot_st,
                            "error": f"No free Strata slots (available={avail_slots}, queued={queued_slots}); deferring PPC to avoid interrupting user chat.",
                        },
                    )
                    return
                if not PPC_LOCK.acquire(blocking=False):
                    self._send_json(
                        409,
                        {
                            "ok": False,
                            "status": "BUSY",
                            "error_code": "PPC_ALREADY_RUNNING",
                            "active_task_id": PPC_STATE.get("active_task_id"),
                            "error": "Another task-scoped PPC run is already active.",
                        },
                    )
                    return
                PPC_STATE["running"] = True
                PPC_STATE["active_task_id"] = tid
                try:
                    res = run_propose_probe_compose(
                        tid,
                        prompt,
                        domain=domain,
                        expected_artifact=exp_art,
                        data_dir=DEFAULT_DATA_DIR,
                        inventory=INVENTORY,
                        candidate_only=True,
                        k=1,
                    )
                    PPC_STATE["last_result"] = res
                finally:
                    PPC_STATE["running"] = False
                    PPC_STATE["active_task_id"] = None
                    PPC_LOCK.release()
                code = 200 if res.get("ok") else (
                    400 if res.get("error_code") in ("INVALID_TASK_ID", "INVALID_DOMAIN") else (
                        409 if res.get("error_code") == "DUPLICATE_TASK_ID" else (
                            501 if res.get("error_code") == "NATIVE_INCOMPATIBLE" else 500
                        )
                    )
                )
                self._send_json(code, res)
                return

            if path.startswith("/api/harness/candidates/") and (path.endswith("/accept") or path.endswith("/reject")):
                body = self._read_json()
                parts_c = path.strip("/").split("/")
                if len(parts_c) != 5 or not is_valid_task_id(parts_c[3]):
                    self._send_json(400, {"ok": False, "error_code": "INVALID_TASK_ID", "error": "Invalid candidate task_id"})
                    return
                cand_tid = parts_c[3]
                action_c = parts_c[4]
                expected_sha = str(
                    body.get("expected_sha256") or body.get("sha256") or body.get("version") or ""
                ).strip().lower()
                if not expected_sha:
                    self._send_json(
                        400,
                        {"ok": False, "error_code": "MISSING_CHECKSUM", "error": "expected_sha256 is required for review decisions"},
                    )
                    return
                if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
                    self._send_json(
                        400,
                        {"ok": False, "error_code": "INVALID_CHECKSUM", "error": "expected_sha256 must be 64 lowercase hex characters"},
                    )
                    return

                with REVIEW_LOCK:
                    cand_base = DEFAULT_DATA_DIR / "harness_library_candidates" / "aiops"
                    cand_exp = cand_base / "harnesses" / cand_tid / "EXPERIENCE.md"
                    if not cand_exp.is_file():
                        self._send_json(404, {"ok": False, "error_code": "CANDIDATE_NOT_FOUND", "task_id": cand_tid})
                        return
                    # Single snapshot read to prevent TOCTOU
                    snapshot_bytes = cand_exp.read_bytes()
                    actual_sha = hashlib.sha256(snapshot_bytes).hexdigest()
                    if actual_sha != expected_sha:
                        self._send_json(
                            409,
                            {
                                "ok": False,
                                "error_code": "STALE_CHECKSUM",
                                "task_id": cand_tid,
                                "expected_sha256": expected_sha,
                                "actual_sha256": actual_sha,
                                "error": "Candidate EXPERIENCE.md changed since viewed; refresh before reviewing.",
                            },
                        )
                        return
                    try:
                        reviews = _load_candidate_reviews(cand_base)
                    except CorruptReviewMetadataError as exc:
                        self._send_json(
                            500,
                            {"ok": False, "error_code": "CORRUPT_REVIEW_METADATA", "error": str(exc)},
                        )
                        return

                    existing_rev = reviews.get(cand_tid) or {}
                    cur_status = existing_rev.get("status")
                    if cur_status == "accepted":
                        err_code = "ALREADY_ACCEPTED" if action_c == "accept" else "REVIEW_CONFLICT"
                        self._send_json(409, {"ok": False, "error_code": err_code, "task_id": cand_tid, "status": cur_status})
                        return
                    if cur_status == "rejected":
                        err_code = "ALREADY_REJECTED" if action_c == "reject" else "REVIEW_CONFLICT"
                        self._send_json(409, {"ok": False, "error_code": err_code, "task_id": cand_tid, "status": cur_status})
                        return

                    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    if action_c == "reject":
                        reason = str(body.get("reason") or body.get("review_note") or "Rejected by Owner review").strip()
                        reviews[cand_tid] = {
                            "status": "rejected",
                            "reviewed_at": now_iso,
                            "review_note": reason,
                            "sha256": actual_sha,
                            "version": actual_sha,
                            "promoted_rel_path": None,
                        }
                        _save_candidate_reviews(cand_base, reviews)
                        self._send_json(200, {"ok": True, "task_id": cand_tid, **reviews[cand_tid]})
                        return

                    # accept: validate lesson/provenance, then atomic selective promote + rollback on failure
                    valid_exp, exp_reason = validate_candidate_experience(cand_exp)
                    if not valid_exp:
                        self._send_json(
                            422,
                            {
                                "ok": False,
                                "error_code": "INVALID_CANDIDATE_EXPERIENCE",
                                "task_id": cand_tid,
                                "error": exp_reason,
                            },
                        )
                        return
                    live_lib_root = DEFAULT_DATA_DIR / "harness_library" / "aiops"
                    live_entry_dir = live_lib_root / "harnesses" / cand_tid
                    if (live_entry_dir / "EXPERIENCE.md").is_file():
                        self._send_json(
                            409,
                            {
                                "ok": False,
                                "error_code": "DUPLICATE_LIVE_ENTRY",
                                "task_id": cand_tid,
                                "error": f"Live library already contains '{cand_tid}'; refusing to overwrite.",
                            },
                        )
                        return

                    ts_bak = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
                    bak_dir = DEFAULT_DATA_DIR / "backups" / f"k4_promote_{cand_tid}_{ts_bak}"
                    bak_dir.mkdir(parents=True, exist_ok=True)
                    idx_file = live_lib_root / "INDEX.md"
                    had_idx = idx_file.is_file()
                    if had_idx:
                        shutil.copy2(idx_file, bak_dir / "INDEX.md.bak")
                    created_entry_dir = not live_entry_dir.exists()
                    try:
                        live_entry_dir.mkdir(parents=True, exist_ok=True)
                        tmp_exp = live_entry_dir / f".EXPERIENCE.md.tmp.{os.getpid()}.{threading.get_ident()}"
                        tmp_exp.write_bytes(snapshot_bytes)
                        tmp_exp.replace(live_entry_dir / "EXPERIENCE.md")
                        lib_obj = Library(DEFAULT_DATA_DIR / "harness_library", "aiops", STRATA_SURFACE)
                        lib_obj.rebuild_index()
                        reviews[cand_tid] = {
                            "status": "accepted",
                            "reviewed_at": now_iso,
                            "review_note": str(body.get("review_note") or "Approved by Owner review").strip(),
                            "sha256": actual_sha,
                            "version": actual_sha,
                            "promoted_rel_path": f"harnesses/{cand_tid}/EXPERIENCE.md",
                            "backup_dir": str(bak_dir),
                        }
                        _save_candidate_reviews(cand_base, reviews)
                    except Exception as exc:
                        # Full rollback on partial failure
                        exp_dst = live_entry_dir / "EXPERIENCE.md"
                        if exp_dst.is_file():
                            exp_dst.unlink()
                        if created_entry_dir and live_entry_dir.is_dir():
                            shutil.rmtree(live_entry_dir, ignore_errors=True)
                        if had_idx and (bak_dir / "INDEX.md.bak").is_file():
                            shutil.copy2(bak_dir / "INDEX.md.bak", idx_file)
                        elif not had_idx and idx_file.is_file():
                            idx_file.unlink()
                        self._send_json(
                            500,
                            {
                                "ok": False,
                                "error_code": "PROMOTION_ROLLBACK",
                                "task_id": cand_tid,
                                "rolled_back": True,
                                "error": f"{type(exc).__name__}: {exc}",
                            },
                        )
                        return
                    self._send_json(200, {"ok": True, "task_id": cand_tid, **reviews[cand_tid]})
                    return

            if path.startswith("/api/sessions/") and path.endswith("/reflect"):
                self._read_json()
                sid = path.split("/")[3]
                self._send_json(
                    501,
                    {
                        "ok": False,
                        "status": "BLOCKED",
                        "error_code": "NATIVE_INCOMPATIBLE",
                        "session_id": sid,
                        "supported_mode": "task_scoped_ppc",
                        "ppc_endpoint": "/api/harness/improve",
                        "candidate_only_default": True,
                        "k": 1,
                        "error": "Upstream Harness² only runs reflection inside schedule.run_task via Proposer(claude_cli|opencode); custom reflect_and_record is disabled per UPSTREAM BASELINE FIRST.",
                    },
                )
                return

            if path.startswith("/api/sessions/") and path.endswith("/chat"):
                if is_chat_live_exclusive():
                    self._send_json(
                        409,
                        {
                            "ok": False,
                            "status": "HOLD",
                            "error_code": "CHAT_LIVE_EXCLUSIVE",
                            "error": "Old UI chat (:18000) is temporarily on HOLD while Chat Live (:8443) holds exclusive --parallel 1 access.",
                        },
                    )
                    return
                sid = path.split("/")[3]
                body = self._read_json()
                prompt = str(body.get("message") or "").strip()
                target_hint = str(body.get("target_hint") or "").strip()
                attachment_ids = [str(x).strip() for x in (body.get("attachment_ids") or []) if str(x).strip()]
                if not prompt:
                    self._send_json(400, {"error": "empty_message"})
                    return

                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()

                q: queue.Queue[dict[str, Any] | None] = queue.Queue()

                def _worker() -> None:
                    try:
                        prior = STORE.get_messages(sid)
                        oc_sid = STORE.get_oc_session_id(sid)
                        title_update = prompt.splitlines()[0][:60] if not prior else None
                        STORE.append_message(sid, "user", prompt, update_title=title_update)
                        eff = f"[Target được chọn từ danh mục: {target_hint}]\n{prompt}" if target_hint else prompt
                        if prior and not oc_sid:
                            hist = "\n".join(f"[{m['role']}]: {m['content']}" for m in prior)
                            eff = f"Lịch sử hội thoại đầy đủ:\n{hist}\n\nYêu cầu hiện tại:\n{eff}"

                        ws = DEFAULT_DATA_DIR / "workspace" / "sessions" / sid
                        if attachment_ids:
                            staged_files = FILE_LIBRARY.stage_assets_for_session(attachment_ids, ws)
                            if staged_files:
                                att_lines = [
                                    f"- {sf['filename']} -> path: `{sf['session_workspace_path']}` (mime={sf['mime_type']}, bytes={sf['size_bytes']}, sha256={sf['sha256'][:12]})"
                                    for sf in staged_files
                                ]
                                eff = "[Tệp đính kèm của phiên — đọc trực tiếp từ workspace]\n" + "\n".join(att_lines) + "\n\n" + eff
                        turn_idx = sum(1 for m in prior if m.get("role") == "user") + 1
                        traj_path = DEFAULT_DATA_DIR / "trajectories" / f"{sid}_oc_turn{turn_idx}.jsonl"
                        if traj_path.exists():
                            traj_path = DEFAULT_DATA_DIR / "trajectories" / f"{sid}_oc_turn{turn_idx}_{int(time.time() * 1000)}.jsonl"
                        h_dir = DEFAULT_DATA_DIR / "harness_active"
                        ensure_default_harness(h_dir, DEFAULT_DATA_DIR / "workspace")
                        model_id = get_active_model(DEFAULT_STRATA_URL, timeout=10)

                        native_traces: list[dict[str, Any]] = []
                        steps_cnt = 0
                        tok_in = 0
                        tok_out = 0

                        durable_sc = _load_durable_watcher_state().get("session_scopes") or {}
                        ses_prov, ses_eval = _resolve_session_scope(durable_sc, sid)
                        if oc_sid and ses_prov != "unknown":
                            _persist_session_scope(oc_sid, ses_prov, ses_eval)

                        eff_staging_dir: Path | None = h_dir
                        if ses_prov == "evaluation" and ses_eval:
                            from runtime.harness_adapter import build_opencode_agents_md
                            from runtime.knowledge_sync import provision_evaluation_workspace
                            base_agents = build_opencode_agents_md(h_dir, inventory=INVENTORY) or ""
                            provision_evaluation_workspace(
                                DEFAULT_DATA_DIR,
                                ses_eval,
                                eval_ws=ws,
                                auto_learning_store=AUTO_LEARNING_STORE,
                                fallback_agents_text=base_agents,
                            )
                            portal_oc_cfg = DEFAULT_DATA_DIR / "workspace" / "portal_live" / "opencode.json"
                            _sync_eval_workspace_opencode_config(ws, portal_oc_cfg)
                            eff_staging_dir = None

                        def _on_oc_event(ev: dict[str, Any]) -> None:
                            nonlocal steps_cnt, tok_in, tok_out
                            ev_oc_sid = str(ev.get("sessionID") or "").strip()
                            if ev_oc_sid and ses_prov != "unknown":
                                _persist_session_scope(ev_oc_sid, ses_prov, ses_eval)
                            et = ev.get("type")
                            part = ev.get("part") or {}
                            if et == "text":
                                txt = str(part.get("text") or "")
                                if txt:
                                    q.put({"type": "content_delta", "delta": txt})
                            elif et == "tool_use":
                                st = part.get("state") or {}
                                tr = {
                                    "name": part.get("tool"),
                                    "args": st.get("input"),
                                    "result": {
                                        "ok": st.get("status") == "completed",
                                        "output": st.get("output"),
                                        "metadata": st.get("metadata"),
                                    },
                                }
                                native_traces.append(tr)
                                q.put({"type": "tool", "event": tr})
                            elif et == "step_finish":
                                steps_cnt += 1
                                tk = part.get("tokens") or {}
                                tok_in += int(tk.get("input") or 0)
                                tok_out += int(tk.get("output") or 0)

                        run_res = run_opencode_native(
                            eff,
                            ws,
                            model=model_id,
                            staging_dir=eff_staging_dir,
                            inventory=INVENTORY,
                            title=sid,
                            timeout=DEFAULT_OPENCODE_TIMEOUT,
                            session=oc_sid or None,
                            trajectory_out=traj_path,
                            on_event=_on_oc_event,
                        )
                        if run_res.get("oc_session_id"):
                            STORE.set_oc_session_id(sid, run_res["oc_session_id"])
                            if ses_prov != "unknown":
                                _persist_session_scope(run_res["oc_session_id"], ses_prov, ses_eval)
                        ans = extract_opencode_text(traj_path)
                        oc_errors = extract_opencode_errors(traj_path)
                        has_err = (not run_res["ok"]) or bool(oc_errors)
                        status = "DONE" if (not has_err and ans) else ("ERROR" if has_err else "INCOMPLETE")
                        if has_err:
                            err_note = run_res.get("stderr") or "; ".join(oc_errors) or ", ".join(run_res.get("callback_errors") or [])
                            if not ans:
                                ans = f"[OpenCode rc={run_res['exit_code']}] {err_note}".strip()
                            elif err_note:
                                ans = f"{ans}\n\n[OpenCode rc={run_res['exit_code']}] {err_note}".strip()
                        stats = {
                            "steps": max(1, steps_cnt),
                            "prompt_tokens": tok_in,
                            "completion_tokens": tok_out,
                            "elapsed_s": run_res["elapsed_s"],
                            "exit_code": run_res["exit_code"],
                            "timed_out": run_res.get("timed_out", False),
                            "callback_errors": run_res.get("callback_errors", []),
                            "oc_session_id": run_res.get("oc_session_id", oc_sid),
                            "timeout_s": DEFAULT_OPENCODE_TIMEOUT,
                            "executor": "opencode-native",
                            "model": model_id,
                            "trajectory_path": str(traj_path),
                        }
                        STORE.append_message(sid, "assistant", ans, tool_traces=native_traces, stats=stats)
                        q.put({"type": "done", "status": status, "content": ans, "stats": stats, "tool_traces": native_traces})
                    except Exception as exc:
                        q.put({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
                    finally:
                        q.put(None)

                threading.Thread(target=_worker, daemon=True).start()
                while True:
                    ev = q.get()
                    if ev is None:
                        break
                    line = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(line)
                    self.wfile.flush()
                return

            if path.startswith("/api/learning/sessions/") and path.endswith("/reflect-candidate"):
                self._read_json()
                sid = path.split("/")[4]
                oc_url = os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096").rstrip("/")
                ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
                qdir = urllib.parse.quote(ws_dir, safe="")
                import urllib.request as _ur
                with _ur.urlopen(f"{oc_url}/session/{urllib.parse.quote(sid, safe='')}/message?directory={qdir}", timeout=10) as r:
                    msgs = json.loads(r.read().decode("utf-8", errors="replace"))
                title = ""
                try:
                    with _ur.urlopen(f"{oc_url}/session/{urllib.parse.quote(sid, safe='')}?directory={qdir}", timeout=5) as r2:
                        sinfo = json.loads(r2.read().decode("utf-8", errors="replace"))
                        title = str((sinfo or {}).get("title") or "")
                except Exception:
                    pass
                durable_sc = _load_durable_watcher_state().get("session_scopes") or {}
                prov_scope, eval_scope = _resolve_session_scope(durable_sc, sid)
                res = AUTO_LEARNING_STORE.record_from_session(
                    sid,
                    msgs or [],
                    session_title=title,
                    provenance_scope=prov_scope,
                    evaluation_scope=eval_scope,
                )
                self._send_json(200 if res.get("ok") else 422, res)
                return

            if path.startswith("/api/learning/candidates/") and path.endswith("/review"):
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                body = self._read_json()
                cid = path.split("/")[4]
                action = str(body.get("action") or "").strip().lower()
                expected_sha = str(body.get("expected_sha256") or "").strip()
                note = str(body.get("review_note") or "").strip()
                res = AUTO_LEARNING_STORE.review_candidate(
                    cid,
                    action=action,
                    expected_sha256=expected_sha,
                    review_note=note,
                )
                self._send_json(200 if res.get("ok") else 409, res)
                return

            if path.startswith("/api/learning/sessions/") and path.endswith("/assess-application"):
                self._read_json()
                sid = path.split("/")[4]
                oc_url = os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096").rstrip("/")
                ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
                qdir = urllib.parse.quote(ws_dir, safe="")
                import urllib.request as _ur
                with _ur.urlopen(f"{oc_url}/session/{urllib.parse.quote(sid, safe='')}/message?directory={qdir}", timeout=10) as r:
                    msgs = json.loads(r.read().decode("utf-8", errors="replace"))
                title = ""
                try:
                    with _ur.urlopen(f"{oc_url}/session/{urllib.parse.quote(sid, safe='')}?directory={qdir}", timeout=5) as r2:
                        sinfo = json.loads(r2.read().decode("utf-8", errors="replace"))
                        title = str((sinfo or {}).get("title") or "")
                except Exception:
                    pass
                items = AUTO_LEARNING_STORE.assess_session_retrievals(sid, msgs or [], session_title=title)
                self._send_json(200, {"ok": True, "session_id": sid, "assessments": items})
                return

            if path == "/api/learning/requeue-deferred":
                body = self._read_json() or {}
                sid_filter = str(body.get("session_id") or "").strip() or None
                res = requeue_deferred_sessions(sid_filter)
                self._send_json(200, res)
                return

            if path == "/api/learning/priority":
                allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
                if not allowed:
                    self._send_json(code, err_body)
                    return
                body = self._read_json() or {}
                res, status_code = manage_watcher_priority(body)
                self._send_json(status_code, res)
                return

            if path == "/api/learning/scripts/register":
                body = self._read_json() or {}
                from runtime.knowledge_sync import register_validated_script
                sp = Path(str(body.get("script_path") or ""))
                norm_sp = sp.resolve().as_posix() if sp.exists() else sp.as_posix()
                # Trust boundary: take execution command, exit_code, tool_output_sha256, and executed_artifact_sha256 strictly from server-side exec_snapshot + CAS
                caller_tb = body.get("trace_binding") if isinstance(body.get("trace_binding"), dict) else {}
                snap_ok = False
                exec_sha = None
                srv_cmd = ""
                srv_exit = None
                srv_out_sha = ""
                sid_tb = str(caller_tb.get("session_id") or "").strip()
                cid_tb = str(caller_tb.get("call_id") or "").strip()
                cas_bp = None
                es_path_str = ""
                if sid_tb and cid_tb:
                    es_path = DEFAULT_DATA_DIR / "auto_learning" / "exec_snapshots" / f"{sid_tb}_{cid_tb}.json"
                    if es_path.is_file():
                        es_data = json.loads(es_path.read_text(encoding="utf-8"))
                        if es_data.get("session_id") == sid_tb and es_data.get("call_id") == cid_tb:
                            srv_cmd = str(es_data.get("command") or "")
                            srv_exit = es_data.get("exit_code")
                            srv_out_sha = str(es_data.get("tool_output_sha256") or "")
                            es_path_str = str(es_path)
                            for art in es_data.get("artifacts") or []:
                                if isinstance(art, dict) and art.get("filePath"):
                                    a_p = Path(str(art["filePath"]))
                                    a_norm = a_p.resolve().as_posix() if a_p.exists() else a_p.as_posix()
                                    if a_norm == norm_sp:
                                        exec_sha = art.get("executed_artifact_sha256")
                                        cas_bp = art.get("cas_blob_path")
                                        if exec_sha and isinstance(cas_bp, str) and Path(cas_bp).is_file() and hashlib.sha256(Path(cas_bp).read_bytes()).hexdigest() == exec_sha:
                                            snap_ok = True
                                        break
                tr_res = {"model_verified": False, "assertions_passed": False, "failed_count": 0, "error_count": 0}
                raw_out = str(body.get("raw_stdout") or "")
                raw_err = ""  # Do not trust unbound caller stderr; exec_snapshot binds tool_output_sha256 to raw_out
                out_matches_snap = bool(srv_out_sha) and hashlib.sha256(raw_out.encode("utf-8")).hexdigest() == srv_out_sha
                # Verify msg_id/part_id against exec_snapshot or authoritative session trace (never trust caller msg_id/part_id blindly)
                mid_tb = str(caller_tb.get("msg_id") or "").strip()
                pid_tb = str(caller_tb.get("part_id") or "").strip()
                tb_verified = bool(snap_ok and mid_tb and pid_tb)
                if tb_verified and es_path_str:
                    es_d = json.loads(Path(es_path_str).read_text(encoding="utf-8"))
                    if es_d.get("message_id") and es_d.get("message_id") != mid_tb:
                        tb_verified = False
                    if es_d.get("part_id") and es_d.get("part_id") != pid_tb:
                        tb_verified = False
                if tb_verified and out_matches_snap and sp.is_file() and srv_exit == 0:
                    tr_res = AUTO_LEARNING_STORE.model_verify_script_execution(
                        script_path=sp,
                        script_content=sp.read_text(encoding="utf-8", errors="replace"),
                        command=srv_cmd,
                        exit_code=0,
                        raw_stdout=raw_out,
                        raw_stderr=raw_err,
                        session_goal=str(body.get("cue") or sp.name),
                    )
                res = register_validated_script(
                    DEFAULT_DATA_DIR,
                    sp,
                    cue=str(body.get("cue") or sp.name),
                    version=str(body.get("version") or "1.0.0"),
                    compatibility=list(body.get("compatibility") or ["python>=3.10"]),
                    source_session_id=sid_tb,
                    test_command=srv_cmd or str(body.get("test_command") or ""),
                    test_passed=bool(tr_res.get("model_verified") and tr_res.get("assertions_passed")),
                    test_output_sha256="",
                    exit_code=srv_exit if snap_ok else None,
                    executed_artifact_sha256=exec_sha,
                    raw_stdout=raw_out if out_matches_snap else None,
                    raw_stderr=raw_err if out_matches_snap else None,
                    test_results=tr_res,
                    trace_binding={**caller_tb, "exec_snapshot_path": es_path_str or None, "cas_blob_path": cas_bp},
                )
                if res.get("ok"):
                    refresh_portal_agents_pointers(DEFAULT_DATA_DIR, auto_learning_store=AUTO_LEARNING_STORE)
                self._send_json(200 if res.get("ok") else 400, res)
                return

            if path == "/api/learning/research/register":
                body = self._read_json() or {}
                from runtime.knowledge_sync import register_research_note
                # Trust boundary: caller-supplied verified_by_model=True cannot bypass UNVERIFIED without server-side trace/model verification
                res = register_research_note(
                    DEFAULT_DATA_DIR,
                    topic=str(body.get("topic") or ""),
                    cue=str(body.get("cue") or ""),
                    sources=list(body.get("sources") or []),
                    verified_claims=list(body.get("verified_claims") or []),
                    applicability_conditions=list(body.get("applicability_conditions") or []),
                    uncertainty=list(body.get("uncertainty") or []),
                    freshness_ttl_days=int(body.get("freshness_ttl_days") or 30),
                    version=str(body.get("version") or "1.0.0"),
                    claim_bindings=list(body.get("claim_bindings") or []),
                    verified_by_model=False,
                    trace_binding=body.get("trace_binding") if isinstance(body.get("trace_binding"), dict) else None,
                )
                if res.get("ok"):
                    refresh_portal_agents_pointers(DEFAULT_DATA_DIR, auto_learning_store=AUTO_LEARNING_STORE)
                self._send_json(200 if res.get("ok") else 400, res)
                return

            self._send_json(404, {"error": "not_found", "message": f"Route not found: {path}"})
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": f"{type(exc).__name__}: {exc}", "message": str(exc)})

    def do_DELETE(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        allowed, code, err_body = _is_admin_mutation_allowed(self.headers)
        if not allowed:
            self._send_json(code, err_body)
            return
        if path.startswith("/api/library/files/"):
            aid = path[len("/api/library/files/"):].strip("/")
            ok = FILE_LIBRARY.delete_asset(aid)
            self._send_json(200 if ok else 404, {"ok": ok})
            return
        if path.startswith("/api/groups/"):
            ok, msg = INVENTORY.delete_group(path.split("/")[3])
            self._send_json(200 if ok else 409, {"ok": ok, "message": msg})
            return
        if path.startswith("/api/systems/"):
            ok, msg = INVENTORY.delete_system(path.split("/")[3])
            self._send_json(200 if ok else 409, {"ok": ok, "message": msg})
            return
        if path.startswith("/api/endpoints/"):
            ok, msg = INVENTORY.delete_endpoint(path.split("/")[3])
            self._send_json(200 if ok else 409, {"ok": ok, "message": msg})
            return
        if path.startswith("/api/credentials/"):
            ok, msg = INVENTORY.delete_credential(path.split("/")[3])
            self._send_json(200 if ok else 409, {"ok": ok, "message": msg})
            return
        self._send_json(404, {"error": "not_found"})


LAST_LEARNING_WATCHER_ERROR: str | None = None
LAST_OPENCODE_CONFIG_STATUS: dict[str, Any] | None = None
LEARNING_PER_SESSION_ERRORS: dict[str, str] = {}
LEARNING_FAILED_SESSION_REVS: dict[str, str] = {}
LEARNING_WATCHER_LOCK = threading.Lock()
LEARNING_WATCHER_PROGRESS: dict[str, Any] = {
    "state": "idle",
    "total_sessions": 0,
    "busy_skipped_sessions": 0,
    "eligible_sessions": 0,
    "processed_sessions": 0,
    "remaining_sessions": 0,
    "pending_count": 0,
    "retry_count": 0,
    "deferred_count": 0,
    "failed_count": 0,
    "success_count": 0,
    "no_learning_count": 0,
    "percent": 0.0,
    "current_session_id": None,
    "current_session_title": None,
    "current_stage": None,
    "current_started_at": None,
    "last_duration_seconds": None,
    "avg_duration_seconds": None,
    "eta_seconds": None,
    "eta_status": "UNKNOWN",
    "queue_wait_seconds": None,
    "active_inference_seconds": None,
    "wall_elapsed_seconds": None,
    "yield_count": 0,
    "resume_count": 0,
    "fair_queue_fresh_count": 0,
    "fair_queue_aged_count": 0,
    "deferred_historical_count": 0,
    "new_failure_count": 0,
    "awaiting_trace_change_count": 0,
    "unchanged_completed_count": 0,
    "candidate_recorded_count": 0,
    "verification_failed_count": 0,
    "knowledge_verified_count": 0,
    "admitted_count": 0,
    "priority_queue_count": 0,
    "priority_active_requests": 0,
    "last_dispatch_kind": None,
    "eta_reason": None,
    "paused_for_foreground": False,
    "cohort_total": 0,
    "cohort_completed": 0,
    "updated_at": None,
}


def get_watcher_progress() -> dict[str, Any]:
    with LEARNING_WATCHER_LOCK:
        snap = dict(LEARNING_WATCHER_PROGRESS)
    if snap.get("current_started_at") and snap.get("state") in ("running_reflection", "running_assessment", "resuming_admission", "resuming_registry_sync"):
        try:
            st_dt = datetime.fromisoformat(str(snap["current_started_at"]).replace("Z", "+00:00"))
            run_elapsed = round(max(0.0, (datetime.now(timezone.utc) - st_dt).total_seconds()), 1)
            snap["current_elapsed_seconds"] = run_elapsed
            prior_active = float(snap.get("_prior_active_inference_seconds") or 0.0)
            active_now = round(prior_active + run_elapsed, 1)
            snap["active_inference_seconds"] = active_now
            if snap.get("_first_queued_at"):
                wall_now = round(max(active_now, time.time() - float(snap["_first_queued_at"])), 1)
                snap["wall_elapsed_seconds"] = wall_now
                snap["queue_wait_seconds"] = round(max(0.0, wall_now - active_now), 1)
        except Exception:
            snap["current_elapsed_seconds"] = None
    else:
        snap["current_elapsed_seconds"] = None
    snap.pop("_prior_active_inference_seconds", None)
    snap.pop("_first_queued_at", None)
    return snap


def _set_watcher_progress(**kwargs: Any) -> None:
    with LEARNING_WATCHER_LOCK:
        LEARNING_WATCHER_PROGRESS.update(kwargs)
        LEARNING_WATCHER_PROGRESS["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


_WATCHER_STATE_LOCK = threading.RLock()


_PERM_RANK = {"allow": 0, "ask": 1, "deny": 2}


def _more_restrictive_action(a: str | None, b: str | None) -> str:
    """Return the more restrictive OpenCode permission action (deny > ask > allow); unknown fails closed to deny."""
    vals = [str(x).strip().lower() for x in (a, b) if x is not None and str(x).strip()]
    if not vals:
        return "deny"
    return max(vals, key=lambda v: _PERM_RANK.get(v, 2))


def _normalize_perm_rules(val: Any) -> dict[str, str]:
    if isinstance(val, str):
        return {"*": val.strip().lower() or "deny"}
    if isinstance(val, dict):
        return {str(k): str(v).strip().lower() or "deny" for k, v in val.items()}
    return {"*": "deny"}


def _sync_eval_workspace_opencode_config(eval_ws: Path, portal_oc_cfg: Path) -> None:
    """Sync $schema, provider, experimental, and agent.build.{prompt,steps} without ever mutating existing permission or copying agent.build.permission."""
    if portal_oc_cfg.is_dir():
        portal_oc_cfg = portal_oc_cfg / "opencode.json"
    if not portal_oc_cfg.is_file():
        return
    src_cfg = json.loads(portal_oc_cfg.read_text(encoding="utf-8"))
    if not isinstance(src_cfg, dict):
        return
    eval_oc_cfg = eval_ws / "opencode.json"
    has_existing = eval_oc_cfg.is_file()
    if not has_existing:
        dst_cfg: dict[str, Any] = {}
    else:
        try:
            dst_cfg = json.loads(eval_oc_cfg.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"INVALID_EVAL_OPENCODE_CONFIG: {type(exc).__name__}: {exc}") from exc
        if not isinstance(dst_cfg, dict):
            raise ValueError("INVALID_EVAL_OPENCODE_CONFIG: opencode.json root must be a JSON object")
    for k in ("$schema", "provider", "experimental"):
        if k in src_cfg:
            dst_cfg[k] = src_cfg[k]
    if not has_existing and "permission" in src_cfg:
        dst_cfg["permission"] = src_cfg["permission"]
    src_build = (src_cfg.get("agent") or {}).get("build")
    if isinstance(src_build, dict):
        dst_agent = dst_cfg.setdefault("agent", {})
        if not isinstance(dst_agent, dict):
            dst_agent = {}
            dst_cfg["agent"] = dst_agent
        dst_build = dst_agent.setdefault("build", {})
        if not isinstance(dst_build, dict):
            dst_build = {}
            dst_agent["build"] = dst_build
        build_keys = ("prompt", "steps") if has_existing else ("prompt", "steps", "permission")
        for bk in build_keys:
            if bk in src_build:
                dst_build[bk] = src_build[bk]
    tmp = eval_oc_cfg.with_name(f".opencode.json.tmp.{os.getpid()}.{threading.get_ident()}")
    tmp.write_text(json.dumps(dst_cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(eval_oc_cfg)


def _watcher_state_path() -> Path:
    return DEFAULT_DATA_DIR / "auto_learning" / "watcher_state.json"


def _session_scopes_path() -> Path:
    return DEFAULT_DATA_DIR / "auto_learning" / "session_scopes.json"


def _load_session_scopes() -> dict[str, Any]:
    with _WATCHER_STATE_LOCK:
        sp = _session_scopes_path()
        scopes: dict[str, Any] = {}
        if sp.is_file():
            d = json.loads(sp.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise RuntimeError("session_scopes.json must be a JSON object")
            scopes = d
        # Read-only fallback for legacy session_scopes stored inside watcher_state.json
        wp = _watcher_state_path()
        if wp.is_file():
            wd = json.loads(wp.read_text(encoding="utf-8"))
            if isinstance(wd, dict) and isinstance(wd.get("session_scopes"), dict):
                for k, v in wd["session_scopes"].items():
                    if k not in scopes:
                        scopes[k] = v
        return scopes


def _save_session_scopes(scopes: dict[str, Any]) -> None:
    with _WATCHER_STATE_LOCK:
        sp = _session_scopes_path()
        sp.parent.mkdir(parents=True, exist_ok=True)
        tmp = sp.with_name(f".session_scopes.json.tmp.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(scopes, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(sp)


def _load_durable_watcher_state() -> dict[str, Any]:
    with _WATCHER_STATE_LOCK:
        p = _watcher_state_path()
        out: dict[str, Any] = {"sessions": {}}
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(d, dict) and isinstance(d.get("sessions"), dict):
                    out = d
            except Exception:
                pass
        out["session_scopes"] = _load_session_scopes()
        return out


def _save_durable_watcher_state(state: dict[str, Any], *, _priority_tx: bool = False) -> None:
    with _WATCHER_STATE_LOCK:
        p = _watcher_state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        # F2: Losslessly migrate any legacy session_scopes from watcher_state.json (or state)
        # into authoritative session_scopes.json BEFORE stripping session_scopes from watcher_state.json.
        sp = _session_scopes_path()
        auth_scopes: dict[str, Any] = {}
        if sp.is_file():
            d = json.loads(sp.read_text(encoding="utf-8"))
            if not isinstance(d, dict):
                raise RuntimeError("session_scopes.json must be a JSON object")
            auth_scopes = d
        legacy_scopes: dict[str, Any] = {}
        if p.is_file():
            wd = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(wd, dict) and isinstance(wd.get("session_scopes"), dict):
                legacy_scopes.update(wd["session_scopes"])
        if isinstance(state.get("session_scopes"), dict):
            for k, v in state["session_scopes"].items():
                if k not in legacy_scopes:
                    legacy_scopes[k] = v
        migrated_any = False
        for k, v in legacy_scopes.items():
            if k not in auth_scopes:
                auth_scopes[k] = v
                migrated_any = True
        if migrated_any or (legacy_scopes and not sp.is_file()):
            _save_session_scopes(auth_scopes)
        clean_state = {k: v for k, v in state.items() if k != "session_scopes"}
        if p.is_file():
            try:
                disk_wd = json.loads(p.read_text(encoding="utf-8"))
                disk_sess = disk_wd.get("sessions") if isinstance(disk_wd, dict) else None
                mem_sess = clean_state.get("sessions") if isinstance(clean_state.get("sessions"), dict) else None
                if isinstance(disk_sess, dict) and isinstance(mem_sess, dict):
                    for k_sid, d_rec in disk_sess.items():
                        if not isinstance(d_rec, dict) or not d_rec.get("requeued_at"):
                            continue
                        m_rec = mem_sess.get(k_sid)
                        if isinstance(m_rec, dict) and m_rec.get("status") in ("deferred_error", "transient_backoff"):
                            if d_rec.get("status") in ("requeued", "reflection_done") and str(d_rec.get("requeued_at") or "") > str(m_rec.get("requeued_at") or ""):
                                mem_sess[k_sid] = dict(d_rec)
                if not _priority_tx and isinstance(disk_wd, dict):
                    # Consolidated Q1 authority: non-transaction saves NEVER overwrite disk priority_requests or priority_mutation_seq.
                    if isinstance(disk_wd.get("priority_requests"), dict):
                        clean_state["priority_requests"] = copy.deepcopy(disk_wd["priority_requests"])
                    if "priority_mutation_seq" in disk_wd:
                        clean_state["priority_mutation_seq"] = int(disk_wd.get("priority_mutation_seq") or 0)
            except Exception:
                pass
        tmp = p.with_name(f".watcher_state.json.tmp.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(clean_state, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)


def _resolve_session_scope(session_scopes: dict[str, Any], session_id: str) -> tuple[str, str | None]:
    """Resolve trusted provenance_scope & evaluation_scope for a session; missing or invalid scope fails closed to 'unknown'."""
    from runtime.knowledge_sync import validate_evaluation_scope

    meta = (session_scopes or {}).get(session_id)
    if not isinstance(meta, dict):
        return ("unknown", None)
    prov = str(meta.get("provenance_scope") or "").strip().lower()
    if prov in ("operational", "operational_verified"):
        return ("operational", None)
    if prov in ("evaluation", "evaluation/test", "test"):
        ev = validate_evaluation_scope(meta.get("evaluation_scope"))
        if not ev:
            return ("unknown", None)
        return ("evaluation", ev)
    return ("unknown", None)


def _persist_session_scope(
    session_id: str,
    provenance_scope: str,
    evaluation_scope: str | None = None,
    *,
    directory: str | None = None,
) -> dict[str, Any]:
    """Durably persist trusted session scope in session_scopes.json; immutable after trace/watcher/candidate/scope creation."""
    with _WATCHER_STATE_LOCK:
        scopes = _load_session_scopes()
        existing = scopes.get(session_id)
        if isinstance(existing, dict):
            ex_prov = str(existing.get("provenance_scope") or "").strip().lower()
            ex_eval = existing.get("evaluation_scope")
            if ex_prov == provenance_scope and ex_eval == evaluation_scope:
                return {"ok": True, "idempotent": True}
        durable = _load_durable_watcher_state()
        has_watcher = session_id in (durable.get("sessions") or {})
        raw_traces_dir = DEFAULT_DATA_DIR / "auto_learning" / "raw_traces"
        has_trace = raw_traces_dir.is_dir() and any(raw_traces_dir.glob(f"{session_id}_*.json"))
        has_candidate = False
        if AUTO_LEARNING_STORE is not None and hasattr(AUTO_LEARNING_STORE, "list_candidates"):
            try:
                has_candidate = any(c.get("session_id") == session_id for c in AUTO_LEARNING_STORE.list_candidates())
            except Exception:
                has_candidate = False
        if has_watcher or has_trace or has_candidate or isinstance(existing, dict):
            return {
                "ok": False,
                "error_code": "SCOPE_IMMUTABLE_AFTER_TRACE",
                "error": f"Cannot assign or mutate provenance_scope for {session_id} after trace/watcher/scope creation.",
            }
        scopes[session_id] = {
            "provenance_scope": provenance_scope,
            "evaluation_scope": evaluation_scope,
            **({"directory": directory} if directory else {}),
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        _save_session_scopes(scopes)
        return {"ok": True}


def _is_transient_watcher_error(exc: Exception) -> bool:
    import urllib.error as _ue

    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return True
    if isinstance(exc, _ue.URLError) and not isinstance(exc, _ue.HTTPError):
        return True
    msg = str(exc).lower()
    return "timed out" in msg or "connection" in msg


def requeue_deferred_sessions(session_id: str | None = None) -> dict[str, Any]:
    """Explicit recovery path: requeue deferred_error sessions for retry instead of permanent silent skip."""
    durable = _load_durable_watcher_state()
    sess_meta: dict[str, dict[str, Any]] = durable.setdefault("sessions", {})
    requeued: list[str] = []
    for k_sid, rec in list(sess_meta.items()):
        if session_id and k_sid != session_id:
            continue
        if rec.get("status") in ("deferred_error", "transient_backoff"):
            rec["status"] = "reflection_done" if rec.get("last_stage") == "assessment" else "requeued"
            rec["retry_count"] = 0
            rec["next_retry_at"] = 0.0
            rec["requeued_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            LEARNING_PER_SESSION_ERRORS.pop(k_sid, None)
            LEARNING_FAILED_SESSION_REVS.pop(k_sid, None)
            requeued.append(k_sid)
    if requeued:
        _save_durable_watcher_state(durable)
    return {"ok": True, "requeued_count": len(requeued), "requeued_sessions": requeued}


def _next_priority_seq(durable: dict[str, Any]) -> int:
    seq = int(durable.get("priority_mutation_seq") or 0) + 1
    durable["priority_mutation_seq"] = seq
    return seq


def _sync_priority_from_disk(durable: dict[str, Any]) -> None:
    """Sync authoritative priority_requests and priority_mutation_seq from disk into in-memory durable."""
    disk_d = _load_durable_watcher_state()
    durable["priority_mutation_seq"] = max(
        int(durable.get("priority_mutation_seq") or 0),
        int(disk_d.get("priority_mutation_seq") or 0),
    )
    disk_pri = disk_d.get("priority_requests")
    if isinstance(disk_pri, dict):
        cur_pri = durable.setdefault("priority_requests", {})
        for p_sid, d_prec in disk_pri.items():
            if not isinstance(d_prec, dict):
                continue
            m_prec = cur_pri.get(p_sid)
            if not isinstance(m_prec, dict):
                cur_pri[p_sid] = dict(d_prec)
                continue
            d_seq = int(d_prec.get("mutation_seq") or 0)
            m_seq = int(m_prec.get("mutation_seq") or 0)
            if d_seq > m_seq or (d_seq == m_seq and d_prec.get("request_id") == m_prec.get("request_id") and d_prec.get("status") == "cancelled"):
                cur_pri[p_sid] = dict(d_prec)


def _mutate_priority_requests(
    caller_durable: dict[str, Any] | None,
    mutator_fn: Callable[[dict[str, Any]], Any],
) -> Any:
    """Single atomic disk-authoritative transaction for all priority_requests mutations under _WATCHER_STATE_LOCK."""
    with _WATCHER_STATE_LOCK:
        disk_d = _load_durable_watcher_state()
        disk_d.setdefault("priority_requests", {})
        res, changed = mutator_fn(disk_d)
        if changed:
            _save_durable_watcher_state(disk_d, _priority_tx=True)
        if isinstance(caller_durable, dict):
            caller_durable["priority_requests"] = copy.deepcopy(disk_d.get("priority_requests") or {})
            caller_durable["priority_mutation_seq"] = int(disk_d.get("priority_mutation_seq") or 0)
            if "consecutive_priority_dispatches" in disk_d:
                caller_durable["consecutive_priority_dispatches"] = int(disk_d.get("consecutive_priority_dispatches") or 0)
        return res


def _prune_and_sync_priority_requests(
    durable: dict[str, Any],
    scopes_map: dict[str, Any],
    now_ts: float,
) -> dict[str, dict[str, Any]]:
    """Evaluate active priority requests atomically on latest disk state against expiry, cap, terminal status, and scope."""
    import math as _math

    def _mut(disk_d: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], bool]:
        pri_map: dict[str, dict[str, Any]] = disk_d.setdefault("priority_requests", {})
        sess_meta: dict[str, dict[str, Any]] = disk_d.get("sessions") or {}
        active: dict[str, dict[str, Any]] = {}
        changed = False
        for sid, prec in list(pri_map.items()):
            if not isinstance(prec, dict) or prec.get("status") != "active":
                continue
            cur_prov, cur_eval = _resolve_session_scope(scopes_map, sid)
            srec = sess_meta.get(sid) or {}
            if cur_prov == "unknown":
                prec["status"] = "rejected_unknown_scope"
                prec["mutation_seq"] = _next_priority_seq(disk_d)
                prec["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
                continue
            if cur_prov != prec.get("provenance_scope") or cur_eval != prec.get("evaluation_scope"):
                prec["status"] = "expired_scope_changed"
                prec["mutation_seq"] = _next_priority_seq(disk_d)
                prec["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
                continue
            if srec.get("status") in ("completed", "deferred_error", "awaiting_trace_change"):
                prec["status"] = "completed" if srec.get("status") == "completed" else f"expired_{srec.get('status')}"
                prec["mutation_seq"] = _next_priority_seq(disk_d)
                prec["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
                continue
            try:
                exp_ts = float(prec.get("expires_at") or 0)
            except (TypeError, ValueError, OverflowError):
                exp_ts = 0.0
            if not _math.isfinite(exp_ts) or exp_ts <= now_ts:
                prec["status"] = "expired_ttl"
                prec["mutation_seq"] = _next_priority_seq(disk_d)
                prec["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
                continue
            if int(prec.get("remaining_dispatches") or 0) <= 0:
                prec["status"] = "exhausted"
                prec["mutation_seq"] = _next_priority_seq(disk_d)
                prec["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                changed = True
                continue
            active[sid] = dict(prec)
        return active, changed

    return _mutate_priority_requests(durable, _mut)


def _claim_watcher_priority_dispatch(
    durable: dict[str, Any],
    sid: str,
    trace_sha: str,
    now_ts: float,
) -> bool:
    """Atomically re-validate and claim one priority dispatch against latest disk state under _WATCHER_STATE_LOCK."""
    import math as _math

    def _mut(disk_d: dict[str, Any]) -> tuple[bool, bool]:
        pri_entry = (disk_d.get("priority_requests") or {}).get(sid)
        if not isinstance(pri_entry, dict) or pri_entry.get("status") != "active":
            return False, False
        scopes_map = _load_session_scopes()
        cur_prov, cur_eval = _resolve_session_scope(scopes_map, sid)
        srec = (disk_d.get("sessions") or {}).get(sid) or {}
        try:
            exp_ts = float(pri_entry.get("expires_at") or 0)
        except (TypeError, ValueError, OverflowError):
            exp_ts = 0.0
        bsha = pri_entry.get("bound_trace_sha")
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if cur_prov == "unknown" or cur_prov != pri_entry.get("provenance_scope") or cur_eval != pri_entry.get("evaluation_scope"):
            pri_entry["status"] = "rejected_unknown_scope" if cur_prov == "unknown" else "expired_scope_changed"
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = now_iso
            return False, True
        if bsha and bsha != trace_sha:
            pri_entry["status"] = "expired_trace_changed"
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = now_iso
            return False, True
        if srec.get("status") in ("completed", "deferred_error", "awaiting_trace_change"):
            pri_entry["status"] = "completed" if srec.get("status") == "completed" else f"expired_{srec.get('status')}"
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = now_iso
            return False, True
        if not _math.isfinite(exp_ts) or exp_ts <= now_ts:
            pri_entry["status"] = "expired_ttl"
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = now_iso
            return False, True
        rem = int(pri_entry.get("remaining_dispatches") or 0)
        if rem <= 0:
            pri_entry["status"] = "exhausted"
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = now_iso
            return False, True
        if not bsha:
            pri_entry["bound_trace_sha"] = trace_sha
        pri_entry["remaining_dispatches"] = rem - 1
        pri_entry["dispatched_count"] = int(pri_entry.get("dispatched_count") or 0) + 1
        pri_entry["last_dispatched_at"] = now_iso
        pri_entry["updated_at"] = now_iso
        pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
        if pri_entry["remaining_dispatches"] <= 0:
            pri_entry["status"] = "exhausted"
        disk_d["consecutive_priority_dispatches"] = int(disk_d.get("consecutive_priority_dispatches") or 0) + 1
        return True, True

    return _mutate_priority_requests(durable, _mut)


def _finalize_watcher_priority_terminal(durable: dict[str, Any], sid: str, new_status: str) -> None:
    """Safely transition active/exhausted priority entry to terminal status without resurrecting cancelled requests."""
    def _mut(disk_d: dict[str, Any]) -> tuple[None, bool]:
        pri_entry = (disk_d.get("priority_requests") or {}).get(sid)
        if not isinstance(pri_entry, dict):
            return None, False
        cur_st = pri_entry.get("status")
        allowed = ("active", "exhausted") if new_status == "completed" else ("active",)
        if cur_st in allowed:
            pri_entry["status"] = new_status
            pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
            pri_entry["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return None, True
        return None, False

    _mutate_priority_requests(durable, _mut)


def _expire_priority_trace_changed(durable: dict[str, Any], sid: str, expected_request_id: str | None) -> None:
    """Conditionally expire an active priority entry only if request_id still matches on disk."""
    def _mut(disk_d: dict[str, Any]) -> tuple[None, bool]:
        pri_entry = (disk_d.get("priority_requests") or {}).get(sid)
        if not isinstance(pri_entry, dict) or pri_entry.get("status") != "active":
            return None, False
        if expected_request_id and pri_entry.get("request_id") != expected_request_id:
            return None, False
        pri_entry["status"] = "expired_trace_changed"
        pri_entry["mutation_seq"] = _next_priority_seq(disk_d)
        pri_entry["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return None, True

    _mutate_priority_requests(durable, _mut)


def get_watcher_priority_summary() -> dict[str, Any]:
    with _WATCHER_STATE_LOCK:
        durable = _load_durable_watcher_state()
        scopes_map = _load_session_scopes()
        active = _prune_and_sync_priority_requests(durable, scopes_map, time.time())
        pri_map = durable.get("priority_requests") or {}
        return {
            "active_count": len(active),
            "active_session_ids": list(active.keys()),
            "requests": {k: dict(v) for k, v in pri_map.items() if isinstance(v, dict)},
            "consecutive_priority_dispatches": int(durable.get("consecutive_priority_dispatches") or 0),
        }


def manage_watcher_priority(body: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Admin-only finite priority grant/cancel bound to session_id, authoritative scope, TTL, and max_dispatches."""
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        return {"ok": False, "error_code": "INVALID_SESSION_ID", "error": "session_id is required."}, 400
    action = str(body.get("action") or "grant").strip().lower()
    if action not in ("grant", "cancel"):
        return {"ok": False, "error_code": "INVALID_ACTION", "error": "action must be 'grant' or 'cancel'."}, 400

    with _WATCHER_STATE_LOCK:
        durable = _load_durable_watcher_state()
        pri_map: dict[str, dict[str, Any]] = durable.setdefault("priority_requests", {})
        now_ts = time.time()
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        if action == "cancel":
            cur = pri_map.get(sid)
            if not isinstance(cur, dict) or cur.get("status") != "active":
                return {"ok": True, "idempotent": True, "session_id": sid, "status": cur.get("status") if isinstance(cur, dict) else "none"}, 200
            cur["status"] = "cancelled"
            cur["mutation_seq"] = _next_priority_seq(durable)
            cur["updated_at"] = now_iso
            _save_durable_watcher_state(durable, _priority_tx=True)
            return {"ok": True, "idempotent": False, "session_id": sid, "priority": dict(cur)}, 200

        raw_max = body.get("max_dispatches")
        if raw_max is not None:
            if isinstance(raw_max, (bool, float)):
                return {"ok": False, "error_code": "INVALID_MAX_DISPATCHES", "error": "max_dispatches must be an exact integer in 1..10."}, 400
            if isinstance(raw_max, str):
                s_max = raw_max.strip()
                if not s_max.isdigit():
                    return {"ok": False, "error_code": "INVALID_MAX_DISPATCHES", "error": "max_dispatches must be an exact integer in 1..10."}, 400
                max_dispatches = int(s_max)
            elif isinstance(raw_max, int):
                max_dispatches = raw_max
            else:
                return {"ok": False, "error_code": "INVALID_MAX_DISPATCHES", "error": "max_dispatches must be an exact integer in 1..10."}, 400
        else:
            max_dispatches = 3
        if max_dispatches < 1 or max_dispatches > 10:
            return {"ok": False, "error_code": "INVALID_MAX_DISPATCHES", "error": "max_dispatches must be in 1..10."}, 400

        import math as _math
        raw_ttl = body.get("ttl_seconds")
        if raw_ttl is not None and isinstance(raw_ttl, bool):
            return {"ok": False, "error_code": "INVALID_TTL", "error": "ttl_seconds must be a finite number in 60..86400."}, 400
        try:
            ttl_seconds = float(raw_ttl if raw_ttl is not None else 7200)
        except (TypeError, ValueError, OverflowError):
            return {"ok": False, "error_code": "INVALID_TTL", "error": "ttl_seconds must be a finite number in 60..86400."}, 400
        if not _math.isfinite(ttl_seconds) or ttl_seconds < 60 or ttl_seconds > 86400:
            return {"ok": False, "error_code": "INVALID_TTL", "error": "ttl_seconds must be a finite number in 60..86400."}, 400

        scopes_map = _load_session_scopes()
        prov_sc, eval_sc = _resolve_session_scope(scopes_map, sid)
        if prov_sc == "unknown":
            return {
                "ok": False,
                "error_code": "UNKNOWN_OR_UNVERIFIED_SCOPE",
                "error": f"Cannot prioritize session {sid}: provenance_scope is unknown/unverified.",
            }, 400

        exp_prov = body.get("expected_provenance_scope")
        exp_eval = body.get("expected_evaluation_scope")
        if exp_prov is not None and str(exp_prov).strip() != prov_sc:
            return {"ok": False, "error_code": "SCOPE_MISMATCH", "error": f"provenance_scope mismatch: {prov_sc} != {exp_prov}"}, 409
        if exp_eval is not None and (str(exp_eval).strip() or None) != eval_sc:
            return {"ok": False, "error_code": "SCOPE_MISMATCH", "error": f"evaluation_scope mismatch: {eval_sc} != {exp_eval}"}, 409

        srec = (durable.get("sessions") or {}).get(sid) or {}
        s_status = srec.get("status")
        if s_status == "completed":
            return {"ok": False, "error_code": "ALREADY_TERMINAL", "error": f"Session {sid} is already completed."}, 409
        if s_status == "awaiting_trace_change":
            return {"ok": False, "error_code": "AWAITING_TRACE_CHANGE", "error": f"Session {sid} is awaiting_trace_change (incomplete trace)."}, 409

        existing = pri_map.get(sid)
        bound_sha = str(srec.get("trace_sha") or "") or None
        if bound_sha == "__prescan__":
            bound_sha = None
        if (
            isinstance(existing, dict)
            and existing.get("status") == "active"
            and float(existing.get("expires_at") or 0) > now_ts
            and existing.get("provenance_scope") == prov_sc
            and existing.get("evaluation_scope") == eval_sc
            and int(existing.get("max_dispatches") or 0) == max_dispatches
        ):
            return {"ok": True, "idempotent": True, "session_id": sid, "priority": dict(existing)}, 200

        reason = str(body.get("reason") or "owner_admin_priority").strip()[:240]
        mseq = _next_priority_seq(durable)
        rec = {
            "request_id": f"pri_{mseq}",
            "mutation_seq": mseq,
            "session_id": sid,
            "status": "active",
            "provenance_scope": prov_sc,
            "evaluation_scope": eval_sc,
            "bound_trace_sha": bound_sha,
            "max_dispatches": max_dispatches,
            "remaining_dispatches": max_dispatches,
            "dispatched_count": 0,
            "ttl_seconds": ttl_seconds,
            "expires_at": now_ts + ttl_seconds,
            "reason": reason,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        pri_map[sid] = rec
        _save_durable_watcher_state(durable, _priority_tx=True)
        return {"ok": True, "idempotent": False, "session_id": sid, "priority": dict(rec)}, 200


def _record_watcher_failure(
    sess_meta: dict[str, dict[str, Any]],
    durable: dict[str, Any],
    sid: str,
    trace_sha: str,
    stage: str,
    exc: Exception,
    max_transient_retries: int,
) -> str:
    err_str = f"{type(exc).__name__}: {exc}"
    LEARNING_PER_SESSION_ERRORS[sid] = err_str
    prev = sess_meta.get(sid) or {}
    prev_retries = int(prev.get("retry_count") or 0) if prev.get("trace_sha") == trace_sha else 0
    if _is_transient_watcher_error(exc) and prev_retries < max_transient_retries:
        next_retries = prev_retries + 1
        backoff_s = 60 * (3 ** (next_retries - 1))
        sess_meta[sid] = {
            "trace_sha": trace_sha,
            "status": "transient_backoff",
            "retry_count": next_retries,
            "next_retry_at": time.time() + backoff_s,
            "last_stage": stage,
            "last_error": err_str,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        _save_durable_watcher_state(durable)
        return "transient_backoff"
    LEARNING_FAILED_SESSION_REVS[sid] = trace_sha
    sess_meta[sid] = {
        "trace_sha": trace_sha,
        "status": "deferred_error",
        "retry_count": prev_retries,
        "last_stage": stage,
        "last_error": err_str,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _save_durable_watcher_state(durable)
    return "deferred_error"


def _build_fair_watcher_schedule(
    pending_work: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]],
    sess_meta: dict[str, dict[str, Any]],
    now_ts: float,
    *,
    durable: dict[str, Any] | None = None,
    scopes_map: dict[str, Any] | None = None,
) -> tuple[list[tuple[str, str, list[dict[str, Any]], str, str, str, str]], int, int]:
    """Build weighted fair / round-robin schedule across fresh vs aged and across scopes with finite priority & starvation bound."""
    from collections import defaultdict, deque

    active_pri: dict[str, dict[str, Any]] = {}
    if isinstance(durable, dict):
        pri_raw = durable.get("priority_requests")
        if isinstance(pri_raw, dict) and pri_raw:
            sc_map = scopes_map if isinstance(scopes_map, dict) else _load_session_scopes()
            active_pri = _prune_and_sync_priority_requests(durable, sc_map, now_ts)

    priority_items: list[tuple[int, str, int, tuple[str, str, list[dict[str, Any]], str, str, str, str]]] = []
    normal_pending: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]] = []
    for item in pending_work:
        sid, _st, msgs, tsha, _start_st, _qd, _scope_key = item
        prec = active_pri.get(sid)
        if isinstance(prec, dict):
            bsha = prec.get("bound_trace_sha")
            if bsha and bsha != tsha:
                if isinstance(durable, dict):
                    _expire_priority_trace_changed(durable, sid, prec.get("request_id"))
                normal_pending.append(item)
            else:
                if not bsha:
                    prec["bound_trace_sha"] = tsha
                raw_p = sess_meta.get(sid) or {}
                if not raw_p.get("trace_sha") or raw_p.get("trace_sha") == tsha:
                    rec_p = dict(raw_p)
                    rec_p["trace_sha"] = tsha
                    if not rec_p.get("first_queued_at"):
                        rec_p["first_queued_at"] = now_ts
                else:
                    rec_p = {
                        "trace_sha": tsha,
                        "first_queued_at": now_ts,
                        "active_inference_seconds": 0.0,
                        "wall_elapsed_seconds": 0.0,
                        "queue_wait_seconds": 0.0,
                        "yield_count": 0,
                        "resume_count": 0,
                        "dispatch_attempts": 0,
                    }
                sess_meta[sid] = rec_p
                priority_items.append((int(rec_p.get("last_dispatched_seq") or 0), str(prec.get("created_at") or ""), len(json.dumps(msgs, ensure_ascii=False)), item))
        else:
            normal_pending.append(item)

    fresh_by_scope: dict[str, list[tuple[int, int, tuple[str, str, list[dict[str, Any]], str, str, str, str]]]] = defaultdict(list)
    aged_by_scope: dict[str, list[tuple[int, int, int, float, int, tuple[str, str, list[dict[str, Any]], str, str, str, str]]]] = defaultdict(list)
    fresh_cnt = 0
    aged_cnt = 0

    for item in normal_pending:
        sid, _st, msgs, _tsha, start_st, _qd, scope_key = item
        raw_rec = sess_meta.get(sid) or {}
        if not raw_rec.get("trace_sha") or raw_rec.get("trace_sha") == _tsha:
            rec = dict(raw_rec)
            rec["trace_sha"] = _tsha
            if not rec.get("first_queued_at"):
                rec["first_queued_at"] = now_ts
        else:
            rec = {
                "trace_sha": _tsha,
                "first_queued_at": now_ts,
                "active_inference_seconds": 0.0,
                "wall_elapsed_seconds": 0.0,
                "queue_wait_seconds": 0.0,
                "yield_count": 0,
                "resume_count": 0,
                "dispatch_attempts": 0,
            }
        sess_meta[sid] = rec
        disp_attempts = int(rec.get("dispatch_attempts") or 0)
        q_wait = max(0.0, now_ts - float(rec["first_queued_at"]))
        trace_chars = len(json.dumps(msgs, ensure_ascii=False))
        is_aged = (
            q_wait >= 60.0
            or disp_attempts > 0
            or rec.get("status") in ("transient_backoff", "requeued")
            or start_st in ("admission", "registry_sync")
            or int(rec.get("yield_count") or 0) > 0
        )
        if is_aged:
            aged_cnt += 1
            starving = 0 if (disp_attempts >= 6 or q_wait >= 1800.0) else 1
            last_disp = int(rec.get("last_dispatched_seq") or 0)
            # Rotate intra-scope aged items by least-recently-dispatched (last_dispatched_seq), then dispatch_attempts/queue_wait
            aged_by_scope[scope_key].append((starving, last_disp, -disp_attempts, -q_wait, trace_chars, item))
        else:
            fresh_cnt += 1
            fresh_by_scope[scope_key].append((trace_chars, -q_wait, item))

    base_scopes = sorted(set(fresh_by_scope.keys()) | set(aged_by_scope.keys()))
    if base_scopes and isinstance(durable, dict):
        cursor = int(durable.get("scheduler_cursor") or 0) % len(base_scopes)
        scope_keys = base_scopes[cursor:] + base_scopes[:cursor]
        durable["scheduler_cursor"] = (cursor + 1) % len(base_scopes)
    else:
        scope_keys = base_scopes
    fresh_queues = {sk: deque([x[-1] for x in sorted(fresh_by_scope[sk], key=lambda t: (t[0], t[1]))]) for sk in scope_keys}
    aged_queues = {sk: deque([x[-1] for x in sorted(aged_by_scope[sk], key=lambda t: (t[0], t[1], t[2], t[3], t[4]))]) for sk in scope_keys}

    ordered: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]] = []
    # Interleave across scopes: up to 2 fresh then 1 aged per round (or starving aged first)
    while any(fresh_queues.values()) or any(aged_queues.values()):
        for sk in scope_keys:
            for _ in range(2):
                if fresh_queues[sk]:
                    ordered.append(fresh_queues[sk].popleft())
            if aged_queues[sk]:
                ordered.append(aged_queues[sk].popleft())

    if priority_items:
        pri_sorted = deque([x[-1] for x in sorted(priority_items, key=lambda t: (t[0], t[1], t[2]))])
        norm_q = deque(ordered)
        merged: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]] = []
        consec_pri = int(durable.get("consecutive_priority_dispatches") or 0) if isinstance(durable, dict) else 0
        # Anti-starvation: if previous cycle already led with a priority item, lead with 1 normal item first when available.
        if consec_pri >= 1 and norm_q:
            merged.append(norm_q.popleft())
        while pri_sorted or norm_q:
            if pri_sorted:
                merged.append(pri_sorted.popleft())
            if norm_q:
                merged.append(norm_q.popleft())
        ordered = merged
    return ordered, fresh_cnt, aged_cnt


def _run_watcher_cycle(
    oc_url: str,
    qdir: str | list[str],
    durable: dict[str, Any],
    inference_durations: list[float],
    *,
    max_transient_retries: int = 3,
    slot_status_fn: Any | None = None,
    max_items_per_cycle: int | None = None,
    cycle_time_budget_s: float | None = None,
) -> str:
    global LAST_LEARNING_WATCHER_ERROR
    import urllib.request as _ur

    _slot_fn = slot_status_fn or _query_strata_slot_status
    if max_items_per_cycle is None:
        max_items_per_cycle = int(os.environ.get("AIOPS_WATCHER_CYCLE_MAX_ITEMS", "6"))
    if cycle_time_budget_s is None:
        cycle_time_budget_s = float(os.environ.get("AIOPS_WATCHER_CYCLE_TIME_BUDGET_S", "300.0"))

    sess_meta: dict[str, dict[str, Any]] = durable.setdefault("sessions", {})
    # Sync any concurrent HTTP mutations (priority_requests / requeue-deferred) from disk into in-memory durable state.
    disk_sync = _load_durable_watcher_state()
    if isinstance(disk_sync.get("priority_requests"), dict):
        cur_pri = durable.setdefault("priority_requests", {})
        for p_sid, d_prec in disk_sync["priority_requests"].items():
            if isinstance(d_prec, dict):
                m_prec = cur_pri.get(p_sid)
                if not isinstance(m_prec, dict) or str(d_prec.get("updated_at") or "") > str(m_prec.get("updated_at") or ""):
                    cur_pri[p_sid] = dict(d_prec)
    for d_sid, d_rec in (disk_sync.get("sessions") or {}).items():
        if isinstance(d_rec, dict) and d_rec.get("requeued_at"):
            m_rec = sess_meta.get(d_sid)
            if not isinstance(m_rec, dict) or str(d_rec.get("requeued_at") or "") > str(m_rec.get("requeued_at") or ""):
                sess_meta[d_sid] = dict(d_rec)
    slot_st = _slot_fn()
    if slot_st.get("status") != "measured" or (slot_st.get("running") or 0) > 0 or (slot_st.get("queued") or 0) > 0:
        _set_watcher_progress(state="yielding_to_chat", current_stage=None, paused_for_foreground=True)
        return "yielding_to_chat"
    _set_watcher_progress(state="scanning", current_stage=None, current_session_id=None, current_session_title=None, paused_for_foreground=False)

    qdirs = [qdir] if isinstance(qdir, str) else [str(x) for x in qdir if str(x)]
    now_ts = time.time()
    pending_work: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]] = []
    seen_work_sids: set[str] = set()
    total_s = 0
    busy_n = 0
    deferred_cnt = 0
    deferred_hist_cnt = 0
    new_fail_cnt = 0
    backoff_cnt = 0
    failed_cnt = 0
    success_cnt = 0
    no_learning_cnt = 0
    awaiting_trace_cnt = 0
    unchanged_completed_cnt = 0
    candidate_recorded_cnt = 0
    verification_failed_cnt = 0
    knowledge_verified_cnt = 0
    admitted_cnt = 0
    scopes_map = _load_session_scopes()

    for cur_qdir in qdirs:
        with _ur.urlopen(f"{oc_url}/session/status?directory={cur_qdir}", timeout=4) as rs:
            statuses = json.loads(rs.read().decode("utf-8", errors="replace")) or {}
        with _ur.urlopen(f"{oc_url}/session?directory={cur_qdir}", timeout=6) as r:
            sessions = json.loads(r.read().decode("utf-8", errors="replace")) or []
        if isinstance(sessions, list):
            sessions = sorted(sessions, key=lambda s: float(((s.get("time") or {}).get("updated") or 0)), reverse=True)
        else:
            sessions = []

        eligible = [
            s for s in sessions
            if str(s.get("id") or "")
            and not (isinstance(statuses, dict) and (statuses.get(str(s.get("id") or "")) or {}).get("type") == "busy")
        ]
        total_s += len(sessions)
        busy_n += max(0, len(sessions) - len(eligible))

        for s in eligible:
            sid = str(s.get("id") or "")
            if sid in seen_work_sids:
                continue
            stitle = str(s.get("title") or "")[:120]
            trace_sha: str | None = None
            slot_now = _slot_fn()
            if slot_now.get("status") != "measured" or (slot_now.get("running") or 0) > 0 or (slot_now.get("queued") or 0) > 0:
                _set_watcher_progress(state="yielding_to_chat", current_stage=None)
                return "yielding_to_chat"
            try:
                rec = sess_meta.get(sid) or {}
                if rec.get("trace_sha") == "__prescan__":
                    if rec.get("status") == "awaiting_trace_change":
                        awaiting_trace_cnt += 1
                        continue
                    if rec.get("status") == "deferred_error":
                        deferred_cnt += 1
                        deferred_hist_cnt += 1
                        continue
                    if rec.get("status") == "transient_backoff" and float(rec.get("next_retry_at") or 0) > now_ts:
                        backoff_cnt += 1
                        continue
                with _ur.urlopen(f"{oc_url}/session/{urllib.parse.quote(sid, safe='')}/message?directory={cur_qdir}", timeout=6) as rm:
                    msgs = json.loads(rm.read().decode("utf-8", errors="replace")) or []
                trace_sha = hashlib.sha256(json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
                prov_sc, ev_sc = _resolve_session_scope(scopes_map, sid)
                scope_key = f"{prov_sc}:{ev_sc or ''}"
                needs_ref = AUTO_LEARNING_STORE.needs_reflection(sid, msgs)
                pending_post = None if needs_ref else AUTO_LEARNING_STORE.pending_post_reflection_stage(sid, msgs)
                if rec.get("trace_sha") == trace_sha:
                    if rec.get("status") == "awaiting_trace_change":
                        awaiting_trace_cnt += 1
                        continue
                    if rec.get("status") == "deferred_error":
                        deferred_cnt += 1
                        deferred_hist_cnt += 1
                        continue
                    if rec.get("status") == "transient_backoff" and float(rec.get("next_retry_at") or 0) > now_ts:
                        backoff_cnt += 1
                        continue
                elif LEARNING_FAILED_SESSION_REVS.get(sid) == trace_sha:
                    deferred_cnt += 1
                    deferred_hist_cnt += 1
                    continue
                if needs_ref:
                    pending_work.append((sid, stitle, msgs, trace_sha, "reflection", cur_qdir, scope_key))
                    seen_work_sids.add(sid)
                elif pending_post in ("admission", "registry_sync"):
                    pending_work.append((sid, stitle, msgs, trace_sha, pending_post, cur_qdir, scope_key))
                    seen_work_sids.add(sid)
                elif rec.get("status") in ("reflection_done", "requeued") and rec.get("trace_sha") == trace_sha:
                    start_st = "assessment" if (rec.get("status") == "reflection_done" or rec.get("last_stage") == "assessment") else "reflection"
                    pending_work.append((sid, stitle, msgs, trace_sha, start_st, cur_qdir, scope_key))
                    seen_work_sids.add(sid)
                else:
                    try:
                        if AUTO_LEARNING_STORE.needs_assessment(sid, msgs) or (rec.get("status") == "transient_backoff" and rec.get("last_stage") == "assessment"):
                            pending_work.append((sid, stitle, msgs, trace_sha, "assessment", cur_qdir, scope_key))
                            seen_work_sids.add(sid)
                        elif rec.get("status") == "completed" and rec.get("trace_sha") == trace_sha:
                            unchanged_completed_cnt += 1
                    except Exception as ass_exc:
                        st_fail = _record_watcher_failure(sess_meta, durable, sid, trace_sha, "assessment", ass_exc, max_transient_retries)
                        if st_fail == "transient_backoff":
                            backoff_cnt += 1
                        else:
                            deferred_cnt += 1
                            new_fail_cnt += 1
                        failed_cnt += 1
            except Exception as sess_exc:
                sha_key = trace_sha or "__prescan__"
                st_fail = _record_watcher_failure(sess_meta, durable, sid, sha_key, "prescan", sess_exc, max_transient_retries)
                if st_fail == "transient_backoff":
                    backoff_cnt += 1
                else:
                    deferred_cnt += 1
                    new_fail_cnt += 1
                failed_cnt += 1

    fresh_cnt = 0
    aged_cnt = 0
    active_priorities = _prune_and_sync_priority_requests(durable, scopes_map, now_ts)
    if pending_work:
        pending_work, fresh_cnt, aged_cnt = _build_fair_watcher_schedule(pending_work, sess_meta, now_ts, durable=durable, scopes_map=scopes_map)
        _save_durable_watcher_state(durable)
    pri_queue_cnt = sum(1 for item in pending_work if item[0] in active_priorities)

    work_n = len(pending_work)
    completion_samples = durable.setdefault("completion_samples", [])
    if not isinstance(completion_samples, list):
        completion_samples = []
        durable["completion_samples"] = completion_samples
    seen_sample_keys = {str(s.get("key") or "") for s in completion_samples if isinstance(s, dict) and s.get("key")}

    def _estimate_cohort_eta(rem_items: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]]) -> tuple[float | None, str, str | None]:
        if not rem_items:
            if backoff_cnt == 0 and deferred_cnt == 0:
                return 0.0, "DONE", None
            return None, "UNKNOWN", "pending_backoff_or_deferred"
        valid_samples = [
            s for s in completion_samples
            if isinstance(s, dict)
            and math.isfinite(float(s.get("active_seconds") or 0.0))
            and float(s.get("active_seconds") or 0.0) > 0.0
            and int(s.get("trace_chars") or 0) > 0
        ]
        if len(valid_samples) < 2:
            return None, "UNKNOWN", "insufficient_samples"
        sample_chars = [int(s["trace_chars"]) for s in valid_samples]
        sample_secs = [float(s["active_seconds"]) for s in valid_samples]
        rem_chars = [max(1, len(json.dumps(it[2], ensure_ascii=False))) for it in rem_items]
        max_sample_c = max(sample_chars)
        min_sample_c = min(sample_chars)
        max_rem_c = max(rem_chars)
        # If any pending trace is vastly larger than all observed samples, comparability is poor regardless of sample count
        if max_rem_c > max(10000, max_sample_c * 8):
            return None, "UNKNOWN", "poor_comparability"
        if len(valid_samples) < 3 and min_sample_c > 0 and (max_sample_c / min_sample_c) > 20.0 and max(sample_secs) / max(0.1, min(sample_secs)) > 20.0:
            return None, "UNKNOWN", "poor_comparability"
        total_chars = sum(sample_chars)
        total_secs = sum(sample_secs)
        throughput_cps = total_chars / max(0.1, total_secs)
        est_rem = 0.0
        for (p_sid, _, p_msgs, p_sha, _, _, _) in rem_items:
            p_chars = max(1, len(json.dumps(p_msgs, ensure_ascii=False)))
            est_item = p_chars / max(1e-6, throughput_cps)
            p_rec = sess_meta.get(p_sid) or {}
            p_active = float(p_rec.get("active_inference_seconds") or 0.0) if p_rec.get("trace_sha") == p_sha else 0.0
            if p_active >= est_item:
                return None, "UNKNOWN", "estimate_exhausted"
            est_rem += est_item - p_active
        if not math.isfinite(est_rem):
            return None, "UNKNOWN", "non_finite_estimate"
        return round(est_rem, 1), "ESTIMATED", None

    def _compute_cohort_snapshot(
        rem_items: list[tuple[str, str, list[dict[str, Any]], str, str, str, str]],
        *,
        is_cycle_end: bool = False,
        extra: dict[str, Any] | None = None,
    ) -> str:
        completed_ok = unchanged_completed_cnt + success_cnt + no_learning_cnt + verification_failed_cnt
        rem_n = len(rem_items)
        cohort_tot = completed_ok + rem_n + backoff_cnt + deferred_cnt
        pct = round((completed_ok / cohort_tot) * 100.0, 1) if cohort_tot > 0 else 100.0
        if is_cycle_end and rem_n == 0:
            if backoff_cnt > 0 and success_cnt == 0 and no_learning_cnt == 0 and verification_failed_cnt == 0 and deferred_cnt == 0:
                st_out = "all_backoff"
            elif deferred_cnt > 0 and success_cnt == 0 and no_learning_cnt == 0 and verification_failed_cnt == 0 and backoff_cnt == 0:
                st_out = "deferred_pending"
            elif backoff_cnt > 0 or deferred_cnt > 0 or failed_cnt > 0:
                st_out = "partial_pending"
            else:
                st_out = "idle"
            if backoff_cnt == 0 and deferred_cnt == 0:
                eta_v, eta_st, eta_rsn = 0.0, "DONE", None
            else:
                eta_v, eta_st, eta_rsn = None, "UNKNOWN", "pending_backoff_or_deferred"
        else:
            st_out = None
            eta_v, eta_st, eta_rsn = _estimate_cohort_eta(rem_items)

        payload: dict[str, Any] = {
            "total_sessions": total_s,
            "busy_skipped_sessions": busy_n,
            "eligible_sessions": work_n,
            "processed_sessions": completed_ok,
            "remaining_sessions": rem_n,
            "pending_count": rem_n,
            "retry_count": backoff_cnt,
            "deferred_count": deferred_cnt,
            "failed_count": failed_cnt,
            "success_count": success_cnt,
            "no_learning_count": no_learning_cnt,
            "deferred_error_count": deferred_cnt,
            "deferred_historical_count": deferred_hist_cnt,
            "new_failure_count": new_fail_cnt,
            "transient_retry_count": backoff_cnt,
            "fair_queue_fresh_count": fresh_cnt,
            "fair_queue_aged_count": aged_cnt,
            "awaiting_trace_change_count": awaiting_trace_cnt,
            "unchanged_completed_count": unchanged_completed_cnt,
            "candidate_recorded_count": candidate_recorded_cnt,
            "verification_failed_count": verification_failed_cnt,
            "knowledge_verified_count": knowledge_verified_cnt,
            "admitted_count": admitted_cnt,
            "priority_queue_count": pri_queue_cnt,
            "priority_active_requests": len(active_priorities),
            "cohort_total": cohort_tot,
            "cohort_completed": completed_ok,
            "percent": pct,
            "eta_seconds": eta_v,
            "eta_status": eta_st,
            "eta_reason": eta_rsn,
        }
        if st_out is not None:
            payload["state"] = st_out
        if extra:
            payload.update(extra)
        _set_watcher_progress(**payload)
        return st_out or ""

    _compute_cohort_snapshot(pending_work)

    interrupted = False
    yield_reason: str | None = None
    completed_in_cycle = 0
    awaiting_in_cycle = 0
    cycle_t0 = time.monotonic()
    for idx, (sid, stitle, msgs, trace_sha, start_stage, _item_qdir, _scope_key) in enumerate(pending_work):
        if idx >= max_items_per_cycle or (idx > 0 and (time.monotonic() - cycle_t0) >= cycle_time_budget_s):
            yield_reason = "quantum_expired"
            break
        slot_now = _slot_fn()
        if (slot_now.get("running") or 0) > 0 or (slot_now.get("queued") or 0) > 0:
            yield_reason = "foreground_chat"
            _set_watcher_progress(state="yielding_to_chat", current_stage=None)
            interrupted = True
            break
        cur_stage = start_stage
        raw_rec_s = sess_meta.get(sid) or {}
        if raw_rec_s.get("trace_sha") == trace_sha:
            rec_s = dict(raw_rec_s)
        else:
            rec_s = {
                "trace_sha": trace_sha,
                "first_queued_at": now_ts,
                "active_inference_seconds": 0.0,
                "wall_elapsed_seconds": 0.0,
                "queue_wait_seconds": 0.0,
                "yield_count": 0,
                "resume_count": 0,
                "dispatch_attempts": 0,
            }
        disp_seq = int(durable.get("dispatch_seq") or 0) + 1
        durable["dispatch_seq"] = disp_seq
        rec_s["trace_sha"] = trace_sha
        rec_s["last_dispatched_seq"] = disp_seq
        rec_s["dispatch_attempts"] = int(rec_s.get("dispatch_attempts") or 0) + 1
        rec_s["first_queued_at"] = float(rec_s.get("first_queued_at") or now_ts)
        rec_s["active_inference_seconds"] = float(rec_s.get("active_inference_seconds") or 0.0)
        sess_meta[sid] = rec_s
        is_pri_dispatch = _claim_watcher_priority_dispatch(durable, sid, trace_sha, time.time())
        if is_pri_dispatch:
            _set_watcher_progress(last_dispatch_kind="priority")
        else:
            durable["consecutive_priority_dispatches"] = 0
            _set_watcher_progress(last_dispatch_kind="normal")
            _save_durable_watcher_state(durable)
        prior_active_s = rec_s["active_inference_seconds"]
        first_q_ts = rec_s["first_queued_at"]
        wall_now_s = round(max(prior_active_s, time.time() - first_q_ts), 1)
        q_wait_s = round(max(0.0, wall_now_s - prior_active_s), 1)
        yield_cnt_s = int(rec_s.get("yield_count") or 0)
        resume_cnt_s = int(rec_s.get("resume_count") or 0) + (1 if yield_cnt_s > 0 else 0)
        t0 = time.monotonic()

        def _on_stage_change(st_name: str) -> None:
            nonlocal cur_stage
            cur_stage = st_name
            _set_watcher_progress(current_stage=st_name)

        def _watcher_should_yield() -> bool:
            nonlocal yield_reason
            sn = _slot_fn()
            if sn.get("status") != "measured" or (sn.get("running") or 0) > 0 or (sn.get("queued") or 0) > 0:
                yield_reason = "foreground_chat"
                return True
            if (time.monotonic() - cycle_t0) >= cycle_time_budget_s:
                yield_reason = "quantum_expired"
                return True
            return False

        try:
            if start_stage == "reflection":
                _set_watcher_progress(
                    state="running_reflection",
                    current_session_id=sid,
                    current_session_title=stitle,
                    current_stage="reflection",
                    current_started_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    queue_wait_seconds=q_wait_s,
                    active_inference_seconds=prior_active_s,
                    wall_elapsed_seconds=q_wait_s,
                    yield_count=yield_cnt_s,
                    resume_count=resume_cnt_s,
                    _prior_active_inference_seconds=prior_active_s,
                    _first_queued_at=first_q_ts,
                )
                prov_scope, eval_scope = _resolve_session_scope(_load_session_scopes(), sid)
                rec_kwargs: dict[str, Any] = {
                    "session_title": stitle,
                    "provenance_scope": prov_scope,
                    "evaluation_scope": eval_scope,
                }
                if "should_yield" in inspect.signature(AUTO_LEARNING_STORE.record_from_session).parameters:
                    rec_kwargs["should_yield"] = _watcher_should_yield
                if "stage_callback" in inspect.signature(AUTO_LEARNING_STORE.record_from_session).parameters:
                    rec_kwargs["stage_callback"] = _on_stage_change
                rec_res = AUTO_LEARNING_STORE.record_from_session(sid, msgs, **rec_kwargs)
                if rec_res.get("outcome") == "yielded_to_chat":
                    elapsed_y = round(max(0.0, time.monotonic() - t0), 1)
                    rec_s["active_inference_seconds"] = round(prior_active_s + elapsed_y, 1)
                    rec_s["wall_elapsed_seconds"] = round(max(rec_s["active_inference_seconds"], time.time() - first_q_ts), 1)
                    rec_s["queue_wait_seconds"] = round(max(0.0, rec_s["wall_elapsed_seconds"] - rec_s["active_inference_seconds"]), 1)
                    rec_s["yield_count"] = yield_cnt_s + 1
                    rec_s["resume_count"] = resume_cnt_s
                    rec_s["first_queued_at"] = first_q_ts
                    sess_meta[sid] = rec_s
                    _save_durable_watcher_state(durable)
                    rem_y = max(0, work_n - completed_in_cycle - awaiting_in_cycle)
                    _compute_cohort_snapshot(
                        pending_work[work_n - rem_y:] if rem_y > 0 else [],
                        extra={
                            "state": "quantum_yielded" if yield_reason == "quantum_expired" else "yielding_to_chat",
                            "paused_for_foreground": (yield_reason == "foreground_chat"),
                            "current_stage": None,
                            "current_started_at": None,
                            "queue_wait_seconds": rec_s["queue_wait_seconds"],
                            "active_inference_seconds": rec_s["active_inference_seconds"],
                            "wall_elapsed_seconds": rec_s["wall_elapsed_seconds"],
                            "yield_count": rec_s["yield_count"],
                            "resume_count": resume_cnt_s,
                        },
                    )
                    interrupted = True
                    break
                if prov_scope == "evaluation" and eval_scope and (rec_res.get("candidate") or {}).get("admission_status") == "ADMITTED":
                    eval_ws = DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / eval_scope
                    if eval_ws.is_dir():
                        from runtime.knowledge_sync import refresh_portal_agents_pointers
                        refresh_portal_agents_pointers(
                            DEFAULT_DATA_DIR,
                            workspace_dir=eval_ws,
                            auto_learning_store=AUTO_LEARNING_STORE,
                            scope="evaluation",
                            evaluation_scope=eval_scope,
                        )
                outcome = str(rec_res.get("outcome") or ("no_learning" if rec_res.get("eligible") is False else ("admitted" if rec_res.get("ok") else "failed")))
                if rec_res.get("registry_sync_pending") or rec_res.get("registry_sync_error") or outcome == "registry_sync_failed":
                    cur_stage = "registry_sync"
                    raise RuntimeError(f"registry_sync_failed: {rec_res.get('registry_sync_error') or rec_res.get('error')}")
                if rec_res.get("ok") is False or outcome in ("recovery_required", "retry_pending", "failed", "admission_failed"):
                    if outcome == "retry_pending" and "incomplete_finish" in str(rec_res.get("reason") or ""):
                        sess_meta[sid] = {
                            "trace_sha": trace_sha,
                            "status": "awaiting_trace_change",
                            "last_stage": "reflection",
                            "last_error": str(rec_res.get("reason") or "incomplete_finish"),
                            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        }
                        _save_durable_watcher_state(durable)
                        _finalize_watcher_priority_terminal(durable, sid, "expired_awaiting_trace_change")
                        awaiting_trace_cnt += 1
                        awaiting_in_cycle += 1
                        _compute_cohort_snapshot(pending_work[idx + 1:])
                        continue
                    if outcome == "admission_failed":
                        cur_stage = "admission"
                    err_msg = str(rec_res.get("error") or rec_res.get("reason") or outcome)
                    raise RuntimeError(f"reflection_{outcome}: {err_msg}")
                if outcome == "no_learning":
                    no_learning_cnt += 1
                elif outcome == "verification_failed":
                    candidate_recorded_cnt += 1
                    verification_failed_cnt += 1
                elif outcome == "admitted":
                    candidate_recorded_cnt += 1
                    knowledge_verified_cnt += 1
                    admitted_cnt += 1
                    success_cnt += 1
                else:
                    candidate_recorded_cnt += 1
                    if ((rec_res.get("candidate") or {}).get("knowledge_verified")):
                        knowledge_verified_cnt += 1
                        success_cnt += 1
                sess_meta[sid] = {
                    **rec_s,
                    "trace_sha": trace_sha,
                    "status": "reflection_done",
                    "last_stage": cur_stage,
                    "outcome": outcome,
                    "first_queued_at": first_q_ts,
                    "active_inference_seconds": round(prior_active_s + max(0.0, time.monotonic() - t0), 1),
                    "yield_count": yield_cnt_s,
                    "resume_count": resume_cnt_s,
                    "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                _save_durable_watcher_state(durable)
            elif start_stage in ("admission", "registry_sync"):
                _set_watcher_progress(
                    state=f"resuming_{start_stage}",
                    current_session_id=sid,
                    current_session_title=stitle,
                    current_stage=start_stage,
                    current_started_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    queue_wait_seconds=q_wait_s,
                    active_inference_seconds=prior_active_s,
                    wall_elapsed_seconds=wall_now_s,
                    yield_count=yield_cnt_s,
                    resume_count=resume_cnt_s,
                    _prior_active_inference_seconds=prior_active_s,
                    _first_queued_at=first_q_ts,
                )
                res_stage = AUTO_LEARNING_STORE.resume_pending_stage(sid)
                if not res_stage.get("ok"):
                    raise RuntimeError(f"resume_{start_stage}_failed: {res_stage.get('error') or res_stage.get('registry_sync_error') or res_stage.get('outcome')}")
                res_cand = res_stage.get("candidate") or {}
                res_prov = str(res_cand.get("provenance_scope") or "").strip().lower()
                res_eval = str(res_cand.get("evaluation_scope") or "").strip()
                if res_prov == "evaluation" and res_eval and res_cand.get("admission_status") == "ADMITTED":
                    eval_ws = DEFAULT_DATA_DIR / "workspace" / "eval_scopes" / res_eval
                    if eval_ws.is_dir():
                        from runtime.knowledge_sync import refresh_portal_agents_pointers
                        refresh_portal_agents_pointers(
                            DEFAULT_DATA_DIR,
                            workspace_dir=eval_ws,
                            auto_learning_store=AUTO_LEARNING_STORE,
                            scope="evaluation",
                            evaluation_scope=res_eval,
                        )
                success_cnt += 1
                sess_meta[sid] = {
                    **rec_s,
                    "trace_sha": trace_sha,
                    "status": "reflection_done",
                    "last_stage": start_stage,
                    "outcome": res_stage.get("outcome"),
                    "first_queued_at": first_q_ts,
                    "active_inference_seconds": round(prior_active_s + max(0.0, time.monotonic() - t0), 1),
                    "yield_count": yield_cnt_s,
                    "resume_count": resume_cnt_s,
                    "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                _save_durable_watcher_state(durable)
            from runtime.auto_learning import WatcherYieldRequested
            if AUTO_LEARNING_STORE.needs_assessment(sid, msgs):
                if start_stage != "assessment" and _watcher_should_yield():
                    elapsed_y = round(max(0.0, time.monotonic() - t0), 1)
                    rec_s["active_inference_seconds"] = round(prior_active_s + elapsed_y, 1)
                    rec_s["wall_elapsed_seconds"] = round(max(rec_s["active_inference_seconds"], time.time() - first_q_ts), 1)
                    rec_s["queue_wait_seconds"] = round(max(0.0, rec_s["wall_elapsed_seconds"] - rec_s["active_inference_seconds"]), 1)
                    rec_s["yield_count"] = yield_cnt_s + 1
                    rec_s["resume_count"] = resume_cnt_s
                    rec_s["first_queued_at"] = first_q_ts
                    rec_s["trace_sha"] = trace_sha
                    rec_s["status"] = "reflection_done"
                    rec_s["last_stage"] = "reflection"
                    sess_meta[sid] = rec_s
                    _save_durable_watcher_state(durable)
                    rem_y = max(0, work_n - completed_in_cycle - awaiting_in_cycle)
                    _compute_cohort_snapshot(
                        pending_work[work_n - rem_y:] if rem_y > 0 else [],
                        extra={
                            "state": "quantum_yielded" if yield_reason == "quantum_expired" else "yielding_to_chat",
                            "paused_for_foreground": (yield_reason == "foreground_chat"),
                            "current_stage": None,
                            "current_started_at": None,
                            "queue_wait_seconds": rec_s["queue_wait_seconds"],
                            "active_inference_seconds": rec_s["active_inference_seconds"],
                            "wall_elapsed_seconds": rec_s["wall_elapsed_seconds"],
                            "yield_count": rec_s["yield_count"],
                            "resume_count": resume_cnt_s,
                        },
                    )
                    interrupted = True
                    break
                cur_stage = "assessment"
                _set_watcher_progress(
                    state="running_assessment",
                    current_session_id=sid,
                    current_session_title=stitle,
                    current_stage="assessment",
                    current_started_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    queue_wait_seconds=round(max(0.0, max(prior_active_s, time.time() - first_q_ts) - prior_active_s), 1),
                    active_inference_seconds=prior_active_s,
                    wall_elapsed_seconds=round(max(prior_active_s, time.time() - first_q_ts), 1),
                    yield_count=yield_cnt_s,
                    resume_count=resume_cnt_s,
                    _prior_active_inference_seconds=prior_active_s,
                    _first_queued_at=first_q_ts,
                )
                try:
                    ass_kwargs: dict[str, Any] = {"session_title": stitle}
                    if "should_yield" in inspect.signature(AUTO_LEARNING_STORE.assess_session_retrievals).parameters:
                        ass_kwargs["should_yield"] = _watcher_should_yield
                    AUTO_LEARNING_STORE.assess_session_retrievals(sid, msgs, **ass_kwargs)
                except WatcherYieldRequested:
                    elapsed_y = round(max(0.0, time.monotonic() - t0), 1)
                    rec_s["active_inference_seconds"] = round(prior_active_s + elapsed_y, 1)
                    rec_s["wall_elapsed_seconds"] = round(max(rec_s["active_inference_seconds"], time.time() - first_q_ts), 1)
                    rec_s["queue_wait_seconds"] = round(max(0.0, rec_s["wall_elapsed_seconds"] - rec_s["active_inference_seconds"]), 1)
                    rec_s["yield_count"] = yield_cnt_s + 1
                    rec_s["resume_count"] = resume_cnt_s
                    rec_s["first_queued_at"] = first_q_ts
                    rec_s["trace_sha"] = trace_sha
                    rec_s["status"] = "reflection_done"
                    rec_s["last_stage"] = "assessment"
                    sess_meta[sid] = rec_s
                    _save_durable_watcher_state(durable)
                    rem_y = max(0, work_n - completed_in_cycle - awaiting_in_cycle)
                    _compute_cohort_snapshot(
                        pending_work[work_n - rem_y:] if rem_y > 0 else [],
                        extra={
                            "state": "quantum_yielded" if yield_reason == "quantum_expired" else "yielding_to_chat",
                            "paused_for_foreground": (yield_reason == "foreground_chat"),
                            "current_stage": None,
                            "current_started_at": None,
                            "queue_wait_seconds": rec_s["queue_wait_seconds"],
                            "active_inference_seconds": rec_s["active_inference_seconds"],
                            "wall_elapsed_seconds": rec_s["wall_elapsed_seconds"],
                            "yield_count": rec_s["yield_count"],
                            "resume_count": resume_cnt_s,
                        },
                    )
                    interrupted = True
                    break
            if start_stage == "assessment":
                success_cnt += 1
                sess_meta[sid] = {
                    **rec_s,
                    "trace_sha": trace_sha,
                    "status": "reflection_done",
                    "last_stage": "assessment",
                    "outcome": "assessed",
                    "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                _save_durable_watcher_state(durable)
            dur = round(max(0.0, time.monotonic() - t0), 1)
            cum_active_s = round(prior_active_s + dur, 1)
            wall_s = round(max(cum_active_s, time.time() - first_q_ts), 1)
            q_wait_done_s = round(max(0.0, wall_s - cum_active_s), 1)
            sample_key = f"{sid}:{trace_sha}"
            if sample_key not in seen_sample_keys:
                seen_sample_keys.add(sample_key)
                sample_chars = max(1, len(json.dumps(msgs, ensure_ascii=False)))
                completion_samples.append({
                    "key": sample_key,
                    "session_id": sid,
                    "trace_sha": trace_sha,
                    "active_seconds": cum_active_s,
                    "trace_chars": sample_chars,
                    "outcome": sess_meta.get(sid, {}).get("outcome") or cur_stage,
                    "completed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                })
                if len(completion_samples) > 50:
                    del completion_samples[:-50]
                inference_durations.append(cum_active_s)
                if len(inference_durations) > 20:
                    inference_durations.pop(0)
            avg_dur = round(sum(inference_durations) / len(inference_durations), 1) if inference_durations else cum_active_s
            completed_in_cycle += 1
            rem_items_after = pending_work[idx + 1:]
            eta_next, eta_st_next, eta_rsn_next = _estimate_cohort_eta(rem_items_after)
            _set_watcher_progress(
                last_duration_seconds=cum_active_s,
                avg_duration_seconds=avg_dur,
                active_inference_seconds=cum_active_s,
                queue_wait_seconds=q_wait_done_s,
                wall_elapsed_seconds=wall_s,
                eta_seconds=eta_next,
                eta_status=eta_st_next,
                eta_reason=eta_rsn_next,
            )
            LEARNING_PER_SESSION_ERRORS.pop(sid, None)
            LEARNING_FAILED_SESSION_REVS.pop(sid, None)
            sess_meta[sid] = {
                **rec_s,
                "trace_sha": trace_sha,
                "status": "completed",
                "last_stage": cur_stage,
                "duration_s": dur,
                "active_inference_seconds": cum_active_s,
                "queue_wait_seconds": q_wait_done_s,
                "wall_elapsed_seconds": wall_s,
                "first_queued_at": first_q_ts,
                "last_dispatched_seq": disp_seq,
                "yield_count": yield_cnt_s,
                "resume_count": resume_cnt_s,
                "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            _save_durable_watcher_state(durable)
            _finalize_watcher_priority_terminal(durable, sid, "completed")
        except Exception as sess_exc:
            failed_cnt += 1
            completed_in_cycle += 1
            elapsed_f = round(max(0.0, time.monotonic() - t0), 1)
            cum_fail_active = round(prior_active_s + elapsed_f, 1)
            wall_fail = round(max(cum_fail_active, time.time() - first_q_ts), 1)
            q_wait_fail = round(max(0.0, wall_fail - cum_fail_active), 1)
            st_fail = _record_watcher_failure(sess_meta, durable, sid, trace_sha, cur_stage, sess_exc, max_transient_retries)
            if sid in sess_meta:
                sess_meta[sid]["active_inference_seconds"] = cum_fail_active
                sess_meta[sid]["wall_elapsed_seconds"] = wall_fail
                sess_meta[sid]["queue_wait_seconds"] = q_wait_fail
                sess_meta[sid]["first_queued_at"] = first_q_ts
                sess_meta[sid]["last_dispatched_seq"] = disp_seq
                sess_meta[sid]["yield_count"] = yield_cnt_s
                sess_meta[sid]["resume_count"] = resume_cnt_s
                _save_durable_watcher_state(durable)
            if st_fail == "transient_backoff":
                backoff_cnt += 1
            else:
                deferred_cnt += 1
            _set_watcher_progress(
                active_inference_seconds=cum_fail_active,
                queue_wait_seconds=q_wait_fail,
                wall_elapsed_seconds=wall_fail,
            )

        _compute_cohort_snapshot(pending_work[idx + 1:])

    remaining_after = max(0, work_n - completed_in_cycle - awaiting_in_cycle)
    if interrupted:
        if yield_reason == "quantum_expired":
            return "quantum_yielded"
        return "yielding_to_chat"
    if remaining_after > 0:
        rem_tail = pending_work[work_n - remaining_after:]
        _compute_cohort_snapshot(
            rem_tail,
            extra={
                "state": "quantum_yielded",
                "current_session_id": None,
                "current_session_title": None,
                "current_stage": None,
                "current_started_at": None,
            },
        )
        return "quantum_yielded"

    final_state = _compute_cohort_snapshot(
        [],
        is_cycle_end=True,
        extra={
            "current_session_id": None,
            "current_session_title": None,
            "current_stage": None,
            "current_started_at": None,
        },
    )
    LAST_LEARNING_WATCHER_ERROR = None
    return final_state


def _auto_learning_watcher() -> None:
    """Background watcher: durable revision-scoped queue, transient backoff, chat priority, and accurate telemetry."""
    global LAST_LEARNING_WATCHER_ERROR
    oc_url = os.environ.get("OPENCODE_SERVE_URL", "http://127.0.0.1:4096").rstrip("/")
    ws_dir = str(DEFAULT_DATA_DIR / "workspace" / "portal_live")
    qdir = urllib.parse.quote(ws_dir, safe="")
    inference_durations: list[float] = []
    durable = _load_durable_watcher_state()
    sess_meta: dict[str, dict[str, Any]] = durable.setdefault("sessions", {})
    # Hydrate per-session error map for /api/learning/status observability
    for k_sid, rec in sess_meta.items():
        if rec.get("status") in ("deferred_error", "transient_backoff") and rec.get("last_error"):
            LEARNING_PER_SESSION_ERRORS[k_sid] = str(rec["last_error"])

    while True:
        try:
            watch_dirs = [ws_dir]
            for sc_meta in (_load_session_scopes() or {}).values():
                if isinstance(sc_meta, dict) and sc_meta.get("directory"):
                    d_str = str(sc_meta["directory"]).strip()
                    if d_str and d_str not in watch_dirs:
                        watch_dirs.append(d_str)
            qdirs_all = [urllib.parse.quote(wd, safe="") for wd in watch_dirs]
            st = _run_watcher_cycle(oc_url, qdirs_all, durable, inference_durations, max_transient_retries=3)
            if st == "yielding_to_chat":
                time.sleep(10)
                continue
            if st == "quantum_yielded":
                time.sleep(1)
                continue
        except Exception as exc:
            LAST_LEARNING_WATCHER_ERROR = f"{type(exc).__name__}: {exc}"
            _set_watcher_progress(state="error", current_stage=None, current_started_at=None, eta_seconds=None, eta_status="UNKNOWN")
        time.sleep(60)


def main() -> None:
    global LAST_LEARNING_WATCHER_ERROR, LAST_OPENCODE_CONFIG_STATUS
    INVENTORY.seed_default_labs(DEFAULT_ENV_CONFIG)
    ensure_default_harness(DEFAULT_DATA_DIR / "harness_active", DEFAULT_DATA_DIR / "workspace")
    ref_res = refresh_portal_agents_pointers(DEFAULT_DATA_DIR, auto_learning_store=AUTO_LEARNING_STORE)
    if not ref_res.get("ok"):
        LAST_LEARNING_WATCHER_ERROR = f"AGENTS_REFRESH_ERROR: {ref_res.get('error')}"
        print(LAST_LEARNING_WATCHER_ERROR, flush=True)
    oc_cfg_res = ensure_portal_opencode_config(DEFAULT_DATA_DIR / "workspace" / "portal_live")
    LAST_OPENCODE_CONFIG_STATUS = oc_cfg_res
    if not oc_cfg_res.get("ok") or oc_cfg_res.get("live_patch_error"):
        print(f"OPENCODE_CONFIG_REFRESH_ERROR: {oc_cfg_res}", flush=True)
    if os.environ.get("AIOPS_AUTO_LEARNING_REFLECTION", "1") != "0":
        threading.Thread(target=_auto_learning_watcher, daemon=True, name="auto-learning-watcher").start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"LocalAIOps-Qwen4-Harness2 Web UI listening on http://0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
