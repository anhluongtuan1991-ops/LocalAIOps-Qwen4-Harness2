import json
import os
import re
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_requal_20261227")
from interactive_v5r_driver import (
    ChromeWebUIDriver,
    DIR_Q,
    EV_DIR,
    analyze_session_tools_and_learning,
    audit_permission,
    choose_question_answer,
    now_vn,
)

sys.stdout.reconfigure(encoding="utf-8")


def refresh_saved_bundle(ui: ChromeWebUIDriver, sid: str, code: str, extra_perms: list, extra_qs: list):
    msgs = ui.ui_fetch_json(f"/api/opencode/session/{sid}/message?directory={DIR_Q}") or []
    raw_path = os.path.join(EV_DIR, f"RAW_MESSAGES_{code}_{sid}.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(msgs, f, indent=2, ensure_ascii=False)

    bpath = os.path.join(EV_DIR, f"{code}_{sid}.json")
    bundle = json.load(open(bpath, encoding="utf-8"))
    bundle["refreshed_at"] = now_vn()
    bundle["session_learning_and_tool_summary"] = analyze_session_tools_and_learning(msgs)
    bundle["post_ceiling_permission_events"] = extra_perms
    bundle["post_ceiling_question_events"] = extra_qs

    user_indices = [i for i, m in enumerate(msgs) if m.get("info", {}).get("role") == "user"]
    rebuilt_turns = []
    for tidx, ui_pos in enumerate(user_indices):
        next_pos = user_indices[tidx + 1] if tidx + 1 < len(user_indices) else len(msgs)
        u_msg = msgs[ui_pos]
        a_msgs = [m for m in msgs[ui_pos + 1 : next_pos] if m.get("info", {}).get("role") == "assistant"]
        u_txt = "\n".join(p.get("text", "") for p in u_msg.get("parts", []) if p.get("type") == "text")
        fin = a_msgs[-1].get("info", {}).get("finish") if a_msgs else None
        text_chunks = []
        tool_calls = []
        last_tool_idx = -1
        last_text_idx = -1
        pc = 0
        toks = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
        for am in a_msgs:
            tk = am.get("info", {}).get("tokens") or {}
            toks["input"] += tk.get("input", 0) or 0
            toks["output"] += tk.get("output", 0) or 0
            toks["reasoning"] += tk.get("reasoning", 0) or 0
            toks["cache_read"] += (tk.get("cache") or {}).get("read", 0) or 0
            for pt in am.get("parts", []):
                pc += 1
                if pt.get("type") == "text" and (pt.get("text") or "").strip():
                    last_text_idx = pc
                    text_chunks.append(pt.get("text"))
                elif pt.get("type") == "tool":
                    last_tool_idx = pc
                    st = pt.get("state") or {}
                    tool_calls.append({
                        "tool": pt.get("tool"),
                        "callID": pt.get("callID"),
                        "status": st.get("status"),
                        "input": st.get("input"),
                        "output": str(st.get("output") or "")[:50000],
                        "error": st.get("error"),
                    })
        full_ans = "\n\n".join(t.strip() for t in text_chunks if t.strip())
        has_final = (last_text_idx > last_tool_idx) if last_tool_idx >= 0 else (last_text_idx >= 0)
        final_rep = text_chunks[-1].strip() if (has_final and text_chunks) else ""
        old_t = bundle["turns"][tidx] if tidx < len(bundle.get("turns", [])) else {}
        lm = analyze_session_tools_and_learning(a_msgs)
        old_t.update({
            "session_id": sid,
            "prompt": u_txt,
            "terminal_reason": f"completed:{fin}" if fin else "incomplete",
            "has_final_report_after_tools": has_final,
            "tokens": toks,
            "tool_call_count": len(tool_calls),
            "tool_calls": tool_calls,
            "learning_and_scope_metrics": lm,
            "cjk_leaked_chars": sorted(set(re.findall(r"[\u4e00-\u9fff]", full_ans))),
            "hangul_leaked_chars": sorted(set(re.findall(r"[\uac00-\ud7af]", full_ans))),
            "cyrillic_leaked_chars": sorted(set(re.findall(r"[\u0400-\u04ff]", full_ans))),
            "final_post_tool_report": final_rep,
            "final_answer": full_ans,
        })
        rebuilt_turns.append(old_t)
    bundle["turns"] = rebuilt_turns
    with open(bpath, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2, ensure_ascii=False)
    print(f"[{now_vn()}] REFRESHED POST-CEILING BUNDLE {code} ({sid}) -> {[t['terminal_reason'] for t in rebuilt_turns]}", flush=True)


def main():
    sum_path = os.path.join(EV_DIR, "SUMMARY_PHASE4_B_TRANSFERS.json")
    ui = ChromeWebUIDriver(debug_port=19349)
    seen_perms = set()
    seen_qs = set()
    extra_perms = {}
    extra_qs = {}
    done_sids = set()
    t0 = time.monotonic()
    try:
        while time.monotonic() - t0 < 5400:
            active_post_ceiling = {}
            all_6_done_in_summary = False
            if os.path.exists(sum_path):
                try:
                    rows = json.load(open(sum_path, encoding="utf-8"))
                    all_6_done_in_summary = (len(rows) >= 6)
                    for r in rows:
                        if r.get("terminal_reason") == "safety_ceiling_reached":
                            active_post_ceiling[r["session_id"]] = r["case"]
                            extra_perms.setdefault(r["session_id"], [])
                            extra_qs.setdefault(r["session_id"], [])
                except Exception:
                    pass

            if active_post_ceiling:
                statuses = ui.ui_fetch_json(f"/api/opencode/session/status?directory={DIR_Q}") or {}
                admin_st = ui.ui_fetch_json("/api/admin/status") or {}
                perms = ui.ui_fetch_json(f"/api/opencode/permission?directory={DIR_Q}") or []
                qs = ui.ui_fetch_json(f"/api/opencode/question?directory={DIR_Q}") or []
                admin_items = (admin_st.get("opencode_pending_permissions") or {}).get("items") or []

                for p in perms:
                    sid = p.get("sessionID")
                    pid = p.get("id")
                    if sid in active_post_ceiling and sid not in done_sids and pid not in seen_perms:
                        seen_perms.add(pid)
                        msgs = ui.ui_fetch_json(f"/api/opencode/session/{sid}/message?directory={DIR_Q}") or []
                        dec, rat, det = audit_permission(
                            p,
                            msgs,
                            admin_items,
                            enforce_readonly_no_http_write=(active_post_ceiling[sid] != "V5R_B4_K06_Script_Transfer"),
                        )
                        ui.ui_fetch_json(f"/api/opencode/permission/{pid}/reply?directory={DIR_Q}", "POST", {"reply": dec})
                        extra_perms[sid].append({"timestamp": now_vn(), "id": pid, "decision": dec, "rationale": rat, "detail": det})
                        print(f"[{now_vn()}] [POST-CEILING {active_post_ceiling[sid]}] PERM {pid} -> {dec.upper()} ({rat})", flush=True)

                for q in qs:
                    sid = q.get("sessionID")
                    qid = q.get("id")
                    if sid in active_post_ceiling and sid not in done_sids and qid not in seen_qs:
                        seen_qs.add(qid)
                        ans, note = choose_question_answer(q)
                        ui.ui_fetch_json(f"/api/opencode/question/{qid}/reply?directory={DIR_Q}", "POST", {"answers": ans})
                        extra_qs[sid].append({"timestamp": now_vn(), "id": qid, "answers": ans, "note": note})

                for sid, code in active_post_ceiling.items():
                    if sid in done_sids:
                        continue
                    st_type = (statuses.get(sid) or {}).get("type")
                    has_p = any(p.get("sessionID") == sid for p in perms)
                    has_q = any(q.get("sessionID") == sid for q in qs)
                    if st_type not in ("busy", "retry") and not has_p and not has_q:
                        msgs = ui.ui_fetch_json(f"/api/opencode/session/{sid}/message?directory={DIR_Q}") or []
                        asst = [m for m in msgs if m.get("info", {}).get("role") == "assistant"]
                        if asst and asst[-1].get("info", {}).get("finish") in ("stop", "end_turn", "length"):
                            refresh_saved_bundle(ui, sid, code, extra_perms[sid], extra_qs[sid])
                            done_sids.add(sid)

            if all_6_done_in_summary and set(active_post_ceiling.keys()).issubset(done_sids):
                print(f"[{now_vn()}] ALL POST-CEILING B SESSIONS REFRESHED & COMPLETE!", flush=True)
                break
            time.sleep(2.5)
    finally:
        ui.close()


if __name__ == "__main__":
    main()
