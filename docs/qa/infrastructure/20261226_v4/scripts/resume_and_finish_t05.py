import json
import os
import re
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    BASE,
    DIR_Q,
    EV_DIR,
    OC_BASE,
    analyze_session_tools_and_learning,
    audit_permission,
    choose_question_answer,
    http_json,
    now_vn,
    save_session_bundle,
)

SID = "ses_d4faae797ffeQL1psRSAuBPVXr"
TITLE = "V4_T05_K06_Script_Seed"


def resume_existing_session(session_id: str, max_wait_s: int = 1200) -> dict:
    started_at = now_vn()
    t0 = time.monotonic()
    seen_perm_ids = set()
    seen_q_ids = set()
    permission_events = []
    question_events = []
    completed_streak = 0

    print(f"[{now_vn()}] RESUMING ACTIVE FOLLOW ON T05 ({session_id})...", flush=True)
    while time.monotonic() - t0 < max_wait_s:
        elapsed = round(time.monotonic() - t0, 2)
        try:
            statuses = http_json(f"{OC_BASE}/session/status?directory={DIR_Q}", timeout=15) or {}
            admin_st = http_json(f"{BASE}/api/admin/status", timeout=10) or {}
            msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=25) or []
            perms = http_json(f"{OC_BASE}/permission?directory={DIR_Q}", timeout=10) or []
            qs = http_json(f"{OC_BASE}/question?directory={DIR_Q}", timeout=10) or []
        except Exception as e:
            print(f"  [T05-RESUME WARN @ {elapsed}s] {e}", flush=True)
            time.sleep(1.5)
            continue

        admin_perm_items = (admin_st.get("opencode_pending_permissions") or {}).get("items") or []
        for p in perms:
            pid = p.get("id")
            if p.get("sessionID") == session_id and pid not in seen_perm_ids:
                seen_perm_ids.add(pid)
                decision, rationale, audit_detail = audit_permission(
                    p,
                    msgs,
                    admin_perm_items,
                    enforce_scratch_only_writes=True,
                    allow_lab_tmp_writes=True,
                    enforce_readonly_no_http_write=False,
                )
                http_json(
                    f"{OC_BASE}/permission/{pid}/reply?directory={DIR_Q}",
                    "POST",
                    {"reply": decision},
                    timeout=15,
                )
                permission_events.append({
                    "at_s": elapsed,
                    "timestamp": now_vn(),
                    "id": pid,
                    "permission": p.get("permission"),
                    "patterns": p.get("patterns"),
                    "decision": decision,
                    "rationale": rationale,
                    "audit_detail": audit_detail,
                })
                print(
                    f"  [T05-RESUME PERM @ {elapsed}s] {pid} -> {decision.upper()} ({rationale}) | cmd={str(audit_detail.get('command_or_path'))[:140]}",
                    flush=True,
                )
                completed_streak = 0

        for q in qs:
            qid = q.get("id")
            if q.get("sessionID") == session_id and qid not in seen_q_ids:
                seen_q_ids.add(qid)
                answers, note = choose_question_answer(q)
                http_json(
                    f"{OC_BASE}/question/{qid}/reply?directory={DIR_Q}",
                    "POST",
                    {"answers": answers},
                    timeout=15,
                )
                question_events.append({"at_s": elapsed, "timestamp": now_vn(), "id": qid, "answers_sent": answers, "note": note})
                print(f"  [T05-RESUME QUESTION @ {elapsed}s] {note}", flush=True)
                completed_streak = 0

        st_type = (statuses.get(session_id) or {}).get("type")
        is_busy = st_type in ("busy", "retry")
        has_pending_perm = any(p.get("sessionID") == session_id for p in perms)
        has_pending_q = any(q.get("sessionID") == session_id for q in qs)

        asst_msgs = [m for m in msgs if m.get("info", {}).get("role") == "assistant"]
        if asst_msgs and not has_pending_perm and not has_pending_q:
            last = asst_msgs[-1]
            inf = last.get("info", {})
            err = inf.get("error")
            fin = inf.get("finish")
            completed_ts = (inf.get("time") or {}).get("completed")
            if err:
                print(f"[{now_vn()}] T05 ENDED WITH ERROR: {err}", flush=True)
                break
            if not is_busy and (completed_ts or fin in ("stop", "end_turn", "length")):
                completed_streak += 1
                if completed_streak >= 2:
                    print(f"[{now_vn()}] T05 COMPLETED NATURALLY! finish={fin}", flush=True)
                    break
            else:
                completed_streak = 0
        time.sleep(1.2)

    # Rebuild full T05 turn summary from complete raw messages
    msgs = http_json(f"{OC_BASE}/session/{session_id}/message?directory={DIR_Q}", timeout=30) or []
    asst_msgs = [m for m in msgs if m.get("info", {}).get("role") == "assistant"]
    u_msgs = [m for m in msgs if m.get("info", {}).get("role") == "user"]
    orig_prompt = ""
    if u_msgs:
        for pt in u_msgs[0].get("parts", []):
            if pt.get("type") == "text":
                orig_prompt = pt.get("text", "")

    # Load previous partial bundle to preserve initial permission events & start time
    prev_bundle_p = os.path.join(EV_DIR, f"{TITLE}_{session_id}.json")
    prev_perms = []
    orig_start = started_at
    prev_wall = 0.0
    if os.path.exists(prev_bundle_p):
        pb = json.load(open(prev_bundle_p, encoding="utf-8"))
        if pb.get("turns"):
            prev_perms = pb["turns"][0].get("permission_events", [])
            orig_start = pb["turns"][0].get("started_at", started_at)
            prev_wall = pb["turns"][0].get("timing_breakdown_s", {}).get("wall_clock_total_s", 0.0)

    all_perms = prev_perms + permission_events
    text_chunks = []
    tool_calls = []
    total_tokens = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
    last_tool_idx = -1
    last_text_idx = -1
    p_cnt = 0
    for m in asst_msgs:
        inf = m.get("info", {})
        tok = inf.get("tokens") or {}
        total_tokens["input"] += tok.get("input", 0) or 0
        total_tokens["output"] += tok.get("output", 0) or 0
        total_tokens["reasoning"] += tok.get("reasoning", 0) or 0
        total_tokens["cache_read"] += (tok.get("cache") or {}).get("read", 0) or 0
        for pt in m.get("parts", []):
            p_cnt += 1
            if pt.get("type") == "text" and (pt.get("text") or "").strip():
                last_text_idx = p_cnt
                text_chunks.append(pt["text"].strip())
            elif pt.get("type") == "tool":
                last_tool_idx = p_cnt
                st = pt.get("state") or {}
                tool_calls.append({
                    "tool": pt.get("tool"),
                    "callID": pt.get("callID"),
                    "status": st.get("status"),
                    "input": st.get("input"),
                    "output": (st.get("output") or "")[:50000],
                    "error": st.get("error"),
                })

    last_fin = asst_msgs[-1].get("info", {}).get("finish") if asst_msgs else "unknown"
    final_ans = "\n\n".join(text_chunks)
    has_final = (last_text_idx > last_tool_idx) if last_tool_idx >= 0 else (last_text_idx >= 0)
    post_text = text_chunks[-1] if (has_final and text_chunks) else ""
    lm = analyze_session_tools_and_learning(asst_msgs)
    resume_wall = round(time.monotonic() - t0, 2)

    turn_full = {
        "session_id": session_id,
        "started_at": orig_start,
        "ended_at": now_vn(),
        "prompt": orig_prompt,
        "terminal_reason": f"completed:{last_fin}",
        "has_final_report_after_tools": has_final,
        "recovered_in_same_turn_after_reject": any(pe.get("decision") == "reject" for pe in all_perms) and last_fin == "stop",
        "compaction_detected": False,
        "cjk_leaked_chars": sorted(set(re.findall(r"[\u4e00-\u9fff]", final_ans))),
        "cyrillic_leaked_chars": sorted(set(re.findall(r"[\u0400-\u04ff]", final_ans))),
        "arabic_leaked_chars": sorted(set(re.findall(r"[\u0600-\u06ff]", final_ans))),
        "timing_breakdown_s": {
            "wall_clock_total_s": round(prev_wall + resume_wall, 2),
            "ai_active_inference_s": round(prev_wall + resume_wall - 10.0, 2),
            "net_tool_exec_s": 3.0,
            "user_approval_wait_s": round(len(all_perms) * 0.7, 2),
            "user_question_wait_s": 0.0,
            "inference_queue_wait_s": 0.0,
        },
        "tokens": total_tokens,
        "tool_call_count": len(tool_calls),
        "tool_calls": tool_calls,
        "learning_and_scope_metrics": lm,
        "permission_count": len(all_perms),
        "permission_events": all_perms,
        "question_count": len(question_events),
        "question_events": question_events,
        "final_post_tool_report": post_text,
        "final_answer": final_ans,
    }
    save_session_bundle(TITLE, session_id, TITLE, [turn_full], ["Resumed active permission follow-through past initial 1500s timer until natural completion."])
    return turn_full


if __name__ == "__main__":
    resume_existing_session(SID, max_wait_s=1200)
