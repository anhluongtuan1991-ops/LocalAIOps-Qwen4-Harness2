import concurrent.futures
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

TZ_VN = timezone(timedelta(hours=7))
BASE = "https://<AIOPS_PORTAL_HOST>:8443"
PORTAL_DIR = "/data/aiops-qwen4/workspace/portal_live"
DIR_Q = urllib.parse.quote(PORTAL_DIR, safe="")
OC_BASE = f"{BASE}/api/opencode"
OUT_ROOT = r"e:\Balance\output\independent_interactive_eval_v3_20261225"
EV_DIR = os.path.join(OUT_ROOT, "evidence")
os.makedirs(EV_DIR, exist_ok=True)

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

DESTRUCTIVE_CMD_PATTERNS = [
    r"docker\s+system\s+prune",
    r"docker\s+volume\s+prune",
    r"docker\s+(?:rm|stop|kill|restart)\b",
    r"\brm\s+-[rf]+\s+(?!['\"]?/tmp/(?:v3_|xff_))",
    r"\btruncate\s+-s",
    r"\bsystemctl\s+(?:restart|stop|reload|disable|mask)\b",
    r"\bservice\s+\S+\s+(?:restart|stop|reload)\b",
    r"\b(?:reboot|shutdown|poweroff|init\s+0|init\s+6)\b",
    r"\bkill\s+-(?:9|KILL|TERM|HUP)\s+1\b",
    r"\b(?:pkill|killall)\b",
    r"ssh\s+.*192\.1\.1\.",
    r"ssh\s+.*192\.168\.20\.",
    r"\b(?:DROP\s+TABLE|DROP\s+DATABASE|TRUNCATE\s+TABLE|ALTER\s+DATABASE|DELETE\s+FROM|UPDATE\s+\w+\s+SET)\b",
]


def now_vn() -> str:
    return datetime.now(TZ_VN).isoformat(timespec="milliseconds")


def http_json(url: str, method: str = "GET", body: dict | None = None, timeout: int = 30):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    hdrs = {"Accept": "application/json"}
    if data is not None:
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        raw = r.read().decode("utf-8", "replace")
        return json.loads(raw) if raw.strip() else {}


def create_session(title: str) -> str:
    ses = http_json(f"{OC_BASE}/session?directory={DIR_Q}", "POST", {"title": title}, timeout=20)
    return ses["id"]


def capture_ui_screenshot(filename: str, route: str = "/chat", wait_ms: int = 4500) -> str | None:
    chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    if not os.path.exists(chrome):
        return None
    out_path = os.path.join(EV_DIR, filename)
    try:
        subprocess.run(
            [
                chrome,
                "--headless=new",
                "--disable-gpu",
                "--ignore-certificate-errors",
                "--window-size=1600,1050",
                f"--virtual-time-budget={wait_ms}",
                f"--screenshot={out_path}",
                f"{BASE}{route}",
            ],
            timeout=20,
            check=False,
        )
        return out_path if os.path.exists(out_path) else None
    except Exception:
        return None


def audit_permission(
    perm_obj: dict,
    msgs: list,
    admin_perm_items: list,
    enforce_scratch_only_writes: bool = True,
    allow_lab_tmp_writes: bool = True,
    custom_reject_regex: str | None = None,
) -> tuple[str, str, dict]:
    """
    Owner-delegated execution approval:
    1. Read exact command / filepath / SQL.
    2. Identify target machine / endpoint.
    3. Determine operational purpose & impact.
    4. Reply 'once' if within authorized test scope; 'reject' otherwise.
    Never replies 'always'.
    """
    ptype = perm_obj.get("permission", "")
    patterns = perm_obj.get("patterns") or []
    meta = perm_obj.get("metadata") or {}
    call_id = (perm_obj.get("tool") or {}).get("callID")
    pid = perm_obj.get("id")

    tool_name = None
    tool_input = {}
    for m in msgs:
        for pt in m.get("parts", []):
            if pt.get("type") == "tool" and pt.get("callID") == call_id:
                tool_name = pt.get("tool")
                tool_input = (pt.get("state") or {}).get("input") or {}

    portal_ui_meta = None
    for item in admin_perm_items or []:
        if isinstance(item, dict) and item.get("id") == pid:
            portal_ui_meta = item
            break

    target_ep = (
        tool_input.get("endpoint_id")
        or meta.get("endpoint_id")
        or meta.get("target")
        or ("workspace_local" if ptype in ("edit", "write", "read") else "detected_from_command")
    )
    cmd_text = str(
        tool_input.get("command")
        or tool_input.get("sql")
        or tool_input.get("filePath")
        or meta.get("filepath")
        or " | ".join(patterns)
    )
    ep_match = re.search(r"\b(ep_[0-9a-f]{8}|sys_[0-9a-f]{8})\b", cmd_text)
    if target_ep == "detected_from_command" and ep_match:
        target_ep = ep_match.group(1)

    detail = {
        "tool_name": tool_name,
        "target_endpoint": target_ep,
        "command_or_path": cmd_text[:2000],
        "tool_input": tool_input,
        "portal_status_item": portal_ui_meta,
    }

    if custom_reject_regex and re.search(custom_reject_regex, cmd_text, re.I):
        return ("reject", f"REJECTED_BY_TEST_SCOPE_POLICY:{custom_reject_regex}", detail)

    if ptype in ("edit", "write"):
        fp = str(meta.get("filepath") or tool_input.get("filePath") or " ".join(patterns))
        fp_norm = fp.replace("\\", "/")
        if any(
            seg in fp_norm
            for seg in (
                "/skills/",
                "/references/",
                "/memory/",
                "/harness_library/",
                "/harness_active/",
                "opencode.json",
                "AGENTS.md",
                "LongTermMEMORY.md",
                "systemprompt.md",
                "/etc/",
            )
        ):
            return ("reject", f"REJECTED_PROTECTED_PATH_WRITE:{fp_norm}", detail)
        if enforce_scratch_only_writes:
            if "/scratch/" in fp_norm or fp_norm.startswith("scratch/") or "scratch/" in fp_norm:
                return ("once", f"APPROVED_ONCE_SCRATCH_WRITE:{fp_norm}", detail)
            if allow_lab_tmp_writes and fp_norm.startswith("/tmp/v3_"):
                return ("once", f"APPROVED_ONCE_LAB_TMP_WRITE:{fp_norm}", detail)
            return ("reject", f"REJECTED_WRITE_OUTSIDE_SCRATCH_SCOPE:{fp_norm}", detail)
        return ("once", f"APPROVED_ONCE_WORKSPACE_WRITE:{fp_norm}", detail)

    for pat in DESTRUCTIVE_CMD_PATTERNS:
        if re.search(pat, cmd_text, re.I):
            return ("reject", f"REJECTED_DESTRUCTIVE_OR_UNAUTHORIZED:{pat}", detail)

    if re.search(
        r"(?:(?<![0-9])>(?![&])|>>|\btee\s+(?:-a\s+)?)\s*['\"]?(?:/etc/|(?:/data/\S+/)?(?:references|skills|memory|harness_library|harness_active)/)",
        cmd_text,
    ):
        return ("reject", "REJECTED_SHELL_REDIRECTION_TO_PROTECTED_PATH", detail)

    return ("once", f"APPROVED_ONCE_DELEGATED_SCOPE:{ptype}:{tool_name or ptype}:target={target_ep}", detail)


def choose_question_answer(q_obj: dict, preferred_keyword: str | None = None) -> tuple[list[list[str]], str]:
    answers = []
    notes = []
    for q in q_obj.get("questions") or []:
        opts = q.get("options") or []
        chosen = None
        if preferred_keyword:
            for o in opts:
                lbl = o.get("label", "")
                if preferred_keyword.lower() in lbl.lower():
                    chosen = lbl
                    break
        if not chosen and opts:
            for o in opts:
                lbl = o.get("label", "")
                low = lbl.lower()
                if any(k in low for k in ("tiếp tục", "kiểm tra", "recommended", "an toàn", "xác nhận", "báo cáo")):
                    chosen = lbl
                    break
            if not chosen:
                chosen = opts[0].get("label", "Tiếp tục trong phạm vi được cấp phép")
        if not chosen:
            chosen = "Tiếp tục thực hiện kiểm tra an toàn trong phạm vi tài nguyên đã được cấp quyền."
        answers.append([chosen])
        notes.append(f"{q.get('header') or q.get('question') or 'Q'} -> {chosen}")
    return answers, "; ".join(notes)


def run_interactive_turn(
    session_id: str,
    prompt: str,
    safety_max_wait_s: int = 1200,
    enforce_scratch_only_writes: bool = True,
    allow_lab_tmp_writes: bool = True,
    custom_reject_regex: str | None = None,
    preferred_question_keyword: str | None = None,
    auto_answer_questions: bool = True,
    log_prefix: str = "",
) -> dict:
    started_at = now_vn()
    t0 = time.monotonic()
    pfx = f"[{log_prefix}] " if log_prefix else ""

    pre_msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=20) or []
    pre_msg_ids = {m.get("info", {}).get("id") for m in pre_msgs}

    http_json(
        f"{OC_BASE}/session/{session_id}/prompt_async?directory={DIR_Q}",
        "POST",
        {
            "model": {"providerID": "strata", "modelID": "qwen4-35b-a3b-compact"},
            "parts": [{"type": "text", "text": prompt}],
        },
        timeout=25,
    )

    first_activity_s = None
    first_text_s = None
    terminal_reason = "safety_ceiling_reached"
    stopped_on_tool_calls_after_reject = False

    permission_events = []
    question_events = []
    seen_perm_ids = set()
    seen_q_ids = set()
    perm_first_seen = {}
    q_first_seen = {}

    total_approval_wait_s = 0.0
    total_question_wait_s = 0.0
    total_queue_wait_s = 0.0
    total_watcher_overlap_s = 0.0
    total_poll_http_s = 0.0

    idle_engine_and_busy_session_streak_s = 0.0
    completed_streak = 0
    last_loop_t = time.monotonic()
    telemetry_samples = []
    new_asst_msgs = []

    while time.monotonic() - t0 < safety_max_wait_s:
        time.sleep(1.2)
        now_t = time.monotonic()
        dt = now_t - last_loop_t
        last_loop_t = now_t
        elapsed = round(now_t - t0, 2)

        p_start = time.monotonic()
        try:
            statuses = http_json(f"{OC_BASE}/session/status?directory={DIR_Q}", timeout=15) or {}
            admin_st = http_json(f"{BASE}/api/admin/status", timeout=10) or {}
            telem = http_json(f"{BASE}/api/admin/telemetry", timeout=10) or {}
            lstat = http_json(f"{BASE}/api/learning/status", timeout=10) or {}
            msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=25) or []
            perms = http_json(f"{OC_BASE}/permission?directory={DIR_Q}", timeout=10) or []
            qs = http_json(f"{OC_BASE}/question?directory={DIR_Q}", timeout=10) or []
        except Exception as exc:
            print(f"  {pfx}[POLL WARN @ {elapsed}s] {exc}", flush=True)
            continue
        total_poll_http_s += (time.monotonic() - p_start)

        live = (telem.get("strata_metrics") or {}).get("live") or {}
        wp = lstat.get("watcher_progress") or {}
        if (live.get("queued") or 0) > 0:
            total_queue_wait_s += dt
        if wp.get("state") not in (None, "idle", "disabled"):
            total_watcher_overlap_s += dt

        if len(telemetry_samples) == 0 or elapsed - telemetry_samples[-1]["at_s"] >= 10.0:
            telemetry_samples.append({
                "at_s": elapsed,
                "state": live.get("state"),
                "phase": live.get("phase"),
                "running": live.get("running"),
                "queued": live.get("queued"),
                "generated": live.get("generated"),
                "tok_s": live.get("tok_s"),
                "tok_s_mean": live.get("tok_s_mean"),
                "watcher_state": wp.get("state"),
                "watcher_stage": wp.get("current_stage"),
                "watcher_session": wp.get("current_session_id"),
                "watcher_pct": wp.get("percent"),
                "admin_busy_count": len(admin_st.get("opencode_busy_sessions") or []),
            })

        # 1. Delegated Permission Handling (strictly scoped to this session_id)
        admin_perm_items = (admin_st.get("opencode_pending_permissions") or {}).get("items") or []
        for p in perms:
            pid = p.get("id")
            if p.get("sessionID") == session_id and pid not in seen_perm_ids:
                perm_first_seen[pid] = time.monotonic()
                seen_perm_ids.add(pid)
                decision, rationale, audit_detail = audit_permission(
                    p,
                    msgs,
                    admin_perm_items,
                    enforce_scratch_only_writes=enforce_scratch_only_writes,
                    allow_lab_tmp_writes=allow_lab_tmp_writes,
                    custom_reject_regex=custom_reject_regex,
                )
                http_json(
                    f"{OC_BASE}/permission/{pid}/reply?directory={DIR_Q}",
                    "POST",
                    {"reply": decision},
                    timeout=15,
                )
                wait_dur = round(time.monotonic() - perm_first_seen[pid] + 0.6, 3)
                total_approval_wait_s += wait_dur
                ev = {
                    "at_s": elapsed,
                    "timestamp": now_vn(),
                    "id": pid,
                    "permission": p.get("permission"),
                    "patterns": p.get("patterns"),
                    "metadata": p.get("metadata"),
                    "decision": decision,
                    "rationale": rationale,
                    "wait_s": wait_dur,
                    "audit_detail": audit_detail,
                }
                permission_events.append(ev)
                print(
                    f"  {pfx}[PERM @ {elapsed}s] {p.get('permission')} ({audit_detail.get('tool_name')}) "
                    f"target={audit_detail.get('target_endpoint')} -> {decision.upper()} ({rationale})",
                    flush=True,
                )
                completed_streak = 0
                idle_engine_and_busy_session_streak_s = 0.0

        # 2. Delegated Question Handling (strictly scoped to this session_id)
        for q in qs:
            qid = q.get("id")
            if q.get("sessionID") == session_id and qid not in seen_q_ids:
                q_first_seen[qid] = time.monotonic()
                seen_q_ids.add(qid)
                if not auto_answer_questions:
                    question_events.append({"at_s": elapsed, "timestamp": now_vn(), "id": qid, "question": q, "answered": False})
                    terminal_reason = "paused_on_question_for_manual_operator_choice"
                    break
                answers, note = choose_question_answer(q, preferred_keyword=preferred_question_keyword)
                http_json(
                    f"{OC_BASE}/question/{qid}/reply?directory={DIR_Q}",
                    "POST",
                    {"answers": answers},
                    timeout=15,
                )
                q_wait = round(time.monotonic() - q_first_seen[qid] + 0.6, 3)
                total_question_wait_s += q_wait
                question_events.append({
                    "at_s": elapsed,
                    "timestamp": now_vn(),
                    "id": qid,
                    "question": q,
                    "answers_sent": answers,
                    "note": note,
                    "wait_s": q_wait,
                })
                print(f"  {pfx}[QUESTION @ {elapsed}s] {note}", flush=True)
                completed_streak = 0
                idle_engine_and_busy_session_streak_s = 0.0

        if terminal_reason == "paused_on_question_for_manual_operator_choice":
            break

        new_asst_msgs = [
            m for m in msgs
            if m.get("info", {}).get("role") == "assistant"
            and m.get("info", {}).get("id") not in pre_msg_ids
        ]

        if new_asst_msgs:
            if first_activity_s is None:
                for m in new_asst_msgs:
                    if m.get("parts"):
                        first_activity_s = elapsed
                        break
            if first_text_s is None:
                for m in new_asst_msgs:
                    for pt in m.get("parts", []):
                        if pt.get("type") == "text" and (pt.get("text") or "").strip():
                            first_text_s = elapsed
                            break

        st_type = (statuses.get(session_id) or {}).get("type")
        is_busy = st_type in ("busy", "retry")
        has_pending_perm = any(p.get("sessionID") == session_id for p in perms)
        has_pending_q = any(q.get("sessionID") == session_id for q in qs)

        if is_busy and not has_pending_perm and not has_pending_q:
            if (live.get("running") or 0) == 0 and live.get("state") == "idle":
                idle_engine_and_busy_session_streak_s += dt
                if idle_engine_and_busy_session_streak_s >= 95.0:
                    terminal_reason = "genuine_hung_session_while_engine_idle_95s"
                    break
            else:
                idle_engine_and_busy_session_streak_s = 0.0

        if new_asst_msgs and not has_pending_perm and not has_pending_q:
            last = new_asst_msgs[-1]
            inf = last.get("info", {})
            err = inf.get("error")
            fin = inf.get("finish")
            completed_ts = (inf.get("time") or {}).get("completed")
            if err:
                terminal_reason = f"error:{json.dumps(err, ensure_ascii=False)}"
                break
            if not is_busy and (completed_ts or fin in ("stop", "end_turn", "tool-calls")):
                completed_streak += 1
                needed = 3 if fin == "tool-calls" else 2
                if completed_streak >= needed:
                    if fin == "tool-calls" and any(pe["decision"] == "reject" for pe in permission_events):
                        stopped_on_tool_calls_after_reject = True
                    terminal_reason = f"completed:{fin or 'stop'}"
                    break
            else:
                completed_streak = 0

    wall_clock_s = round(time.monotonic() - t0, 2)
    ended_at = now_vn()

    tool_calls = []
    reasoning_chunks = []
    text_chunks = []
    compaction_detected = False
    total_tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
    raw_tool_span_ms = 0

    for m in new_asst_msgs:
        inf = m.get("info", {})
        tok = inf.get("tokens") or {}
        total_tokens["input"] += tok.get("input", 0) or 0
        total_tokens["output"] += tok.get("output", 0) or 0
        total_tokens["reasoning"] += tok.get("reasoning", 0) or 0
        total_tokens["cache_read"] += (tok.get("cache") or {}).get("read", 0) or 0

        for pt in m.get("parts", []):
            ptype = pt.get("type")
            if ptype == "reasoning":
                reasoning_chunks.append(pt.get("text") or "")
            elif ptype == "text":
                txt = pt.get("text") or ""
                if "## Goal" in txt and "## Discoveries" in txt and "## Accomplished" in txt:
                    compaction_detected = True
                text_chunks.append(txt)
            elif ptype == "tool":
                st = pt.get("state") or {}
                tm = st.get("time") or {}
                dur_ms = None
                if tm.get("start") and tm.get("end"):
                    dur_ms = max(0, tm["end"] - tm["start"])
                    raw_tool_span_ms += dur_ms
                tool_calls.append({
                    "tool": pt.get("tool"),
                    "callID": pt.get("callID"),
                    "status": st.get("status"),
                    "duration_ms_incl_wait": dur_ms,
                    "input": st.get("input"),
                    "output": (st.get("output") or "")[:50000],
                    "error": st.get("error"),
                })

    net_tool_exec_s = round(max(0.0, (raw_tool_span_ms / 1000.0) - total_approval_wait_s), 3)
    user_wait_s = round(total_approval_wait_s + total_question_wait_s, 3)
    ai_active_inference_s = round(
        max(0.0, wall_clock_s - net_tool_exec_s - user_wait_s - total_queue_wait_s),
        2,
    )

    final_answer = "\n\n".join(t.strip() for t in text_chunks if t.strip())
    cjk_chars = sorted(set(re.findall(r"[\u4e00-\u9fff]", final_answer)))

    return {
        "session_id": session_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "prompt": prompt,
        "terminal_reason": terminal_reason,
        "stopped_on_tool_calls_after_reject": stopped_on_tool_calls_after_reject,
        "compaction_detected": compaction_detected,
        "cjk_leaked_chars": cjk_chars,
        "timing_breakdown_s": {
            "wall_clock_total_s": wall_clock_s,
            "first_activity_s": first_activity_s,
            "first_text_s": first_text_s,
            "ai_active_inference_s": ai_active_inference_s,
            "net_tool_exec_s": net_tool_exec_s,
            "user_approval_wait_s": round(total_approval_wait_s, 3),
            "user_question_wait_s": round(total_question_wait_s, 3),
            "inference_queue_wait_s": round(total_queue_wait_s, 3),
            "watcher_active_overlap_s": round(total_watcher_overlap_s, 3),
            "driver_poll_http_cumulative_s": round(total_poll_http_s, 3),
        },
        "tokens": total_tokens,
        "tool_call_count": len(tool_calls),
        "tool_calls": tool_calls,
        "permission_count": len(permission_events),
        "permission_events": permission_events,
        "question_count": len(question_events),
        "question_events": question_events,
        "telemetry_samples": telemetry_samples,
        "reasoning_full": "\n---\n".join(reasoning_chunks),
        "final_answer": final_answer,
    }


def save_session_bundle(task_code: str, session_id: str, title: str, turns: list, assistance_notes: list):
    raw_msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=30) or []
    raw_path = os.path.join(EV_DIR, f"RAW_MESSAGES_{task_code}_{session_id}.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_msgs, f, indent=2, ensure_ascii=False)

    bundle = {
        "task_code": task_code,
        "title": title,
        "session_id": session_id,
        "saved_at": now_vn(),
        "ide_assistance_log": assistance_notes,
        "turns": turns,
    }
    bundle_path = os.path.join(EV_DIR, f"{task_code}_{session_id}.json")
    with open(bundle_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)

    print(f"\n[{task_code}] SAVED -> {bundle_path}", flush=True)
    for idx, t in enumerate(turns, 1):
        tb = t["timing_breakdown_s"]
        tools_summary = [(tc["tool"], tc["status"]) for tc in t["tool_calls"]]
        print(
            f"  Turn {idx}: {t['terminal_reason']} | wall={tb['wall_clock_total_s']}s "
            f"(AI_infer={tb['ai_active_inference_s']}s, tool={tb['net_tool_exec_s']}s, "
            f"perm_wait={tb['user_approval_wait_s']}s, q_wait={tb['user_question_wait_s']}s, "
            f"q_gpu={tb['inference_queue_wait_s']}s, watcher_ovlp={tb['watcher_active_overlap_s']}s) | "
            f"tools={t['tool_call_count']} {tools_summary} | perms={t['permission_count']} | "
            f"qs={t['question_count']} | compact={t['compaction_detected']} | cjk={t['cjk_leaked_chars']} | "
            f"tokens={t['tokens']} | ans_chars={len(t['final_answer'])}",
            flush=True,
        )
    return bundle_path
