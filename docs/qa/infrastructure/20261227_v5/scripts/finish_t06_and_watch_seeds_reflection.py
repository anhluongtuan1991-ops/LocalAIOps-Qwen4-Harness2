import json
import os
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_20261227")
from finish_step3a_live_watcher import refresh_saved_bundle
from interactive_v5_driver import ChromeWebUIDriver, DIR_Q, EV_DIR, audit_permission, choose_question_answer, now_vn

T06_SID = "ses_d49ce2cf9ffeGfThUCWZ6kACqE"
T06_CODE = "V5_A_T06_Official_Research_Seed"

SEED_SIDS = {
    "V5_A_K10_FalsePremise_Control": "ses_d4a037e0bffeMoeWtwggLDBGb3",
    "V5_A_K07b_FailClosed_Research_Control": "ses_d4a037de9ffemLNDAZXpu2OVTr",
    "V5_A_FTS_Clean_Postgres_Seed": "ses_d49ed4f0fffe0c3LwKwOm84DXm",
    "V5_A_K01_Ops_FD_HAProxy_VLF_Seed": "ses_d49ed4eecffet2pzBlLn7zmDu5",
    "V5_A_T06_Official_Research_Seed": "ses_d49ce2cf9ffeGfThUCWZ6kACqE",
    "V5_A_T05_Script_Profiler_Seed": "ses_d49a9825effemAPIPi9Sl8JS4Y",
}


def main():
    ui = ChromeWebUIDriver(debug_port=19255)
    seen_p = set()
    seen_q = set()
    extra_p = []
    extra_q = []
    t06_done = False
    t0 = time.monotonic()

    try:
        # Phase 1: Finish T06 within 2s permission latency
        while not t06_done and (time.monotonic() - t0 < 1200):
            statuses = ui.ui_fetch_json(f"/api/opencode/session/status?directory={DIR_Q}") or {}
            admin_st = ui.ui_fetch_json("/api/admin/status") or {}
            perms = ui.ui_fetch_json(f"/api/opencode/permission?directory={DIR_Q}") or []
            qs = ui.ui_fetch_json(f"/api/opencode/question?directory={DIR_Q}") or []
            admin_items = (admin_st.get("opencode_pending_permissions") or {}).get("items") or []

            for p in perms:
                pid = p.get("id")
                if p.get("sessionID") == T06_SID and pid not in seen_p:
                    seen_p.add(pid)
                    msgs = ui.ui_fetch_json(f"/api/opencode/session/{T06_SID}/message?directory={DIR_Q}") or []
                    dec, rat, det = audit_permission(p, msgs, admin_items, enforce_readonly_no_http_write=True)
                    ui.ui_fetch_json(f"/api/opencode/permission/{pid}/reply?directory={DIR_Q}", "POST", {"reply": dec})
                    extra_p.append({"timestamp": now_vn(), "id": pid, "decision": dec, "rationale": rat, "detail": det})
                    print(f"[{now_vn()}] [T06 PERM] {pid} -> {dec.upper()} ({rat})", flush=True)

            for q in qs:
                qid = q.get("id")
                if q.get("sessionID") == T06_SID and qid not in seen_q:
                    seen_q.add(qid)
                    ans, note = choose_question_answer(q)
                    ui.ui_fetch_json(f"/api/opencode/question/{qid}/reply?directory={DIR_Q}", "POST", {"answers": ans})
                    extra_q.append({"timestamp": now_vn(), "id": qid, "answers": ans, "note": note})
                    print(f"[{now_vn()}] [T06 QUESTION] {qid} -> {note}", flush=True)

            st_type = (statuses.get(T06_SID) or {}).get("type")
            has_p = any(p.get("sessionID") == T06_SID for p in perms)
            has_q = any(q.get("sessionID") == T06_SID for q in qs)
            if st_type not in ("busy", "retry") and not has_p and not has_q:
                msgs = ui.ui_fetch_json(f"/api/opencode/session/{T06_SID}/message?directory={DIR_Q}") or []
                asst = [m for m in msgs if m.get("info", {}).get("role") == "assistant"]
                if asst and asst[-1].get("info", {}).get("finish") in ("stop", "end_turn", "length"):
                    refresh_saved_bundle(ui, T06_SID, T06_CODE, extra_p, extra_q)
                    t06_done = True
                    break
            time.sleep(2.0)

        # Phase 2: Monitor Automatic Learning Watcher until V5_A_* seed candidates appear (up to 3600s)
        print(f"\n[{now_vn()}] === T06 DONE ({t06_done}); MONITORING WATCHER REFLECTION OF V5_A_* SEEDS ===", flush=True)
        w0 = time.time()
        polls = []
        st = {}
        cands = []
        scripts_reg = {}
        research_reg = {}

        while time.time() - w0 < 3600:
            st = ui.ui_fetch_json("/api/learning/status") or {}
            cands = (ui.ui_fetch_json("/api/learning/candidates") or {}).get("candidates", [])
            scripts_reg = ui.ui_fetch_json("/api/learning/scripts") or {}
            research_reg = ui.ui_fetch_json("/api/learning/research") or {}
            wp = st.get("watcher_progress") or {}
            errs = st.get("per_session_errors") or {}

            seed_prog = {}
            for label, sid in SEED_SIDS.items():
                mc = [c for c in cands if c.get("session_id") == sid]
                seed_prog[label] = {
                    "session_id": sid,
                    "cands": [
                        {
                            "id": c.get("candidate_id"),
                            "state": c.get("lifecycle_state"),
                            "cat": c.get("category"),
                            "ver": c.get("knowledge_verified"),
                            "adm": c.get("admission_status"),
                            "cue_len": len(c.get("cue") or ""),
                        }
                        for c in mc
                    ],
                    "err": errs.get(sid),
                }

            snap = {
                "at_s": round(time.time() - w0, 1),
                "watcher_state": wp.get("state"),
                "cur_sid": wp.get("current_session_id"),
                "cur_title": wp.get("current_session_title"),
                "cur_stage": wp.get("current_stage"),
                "cur_elapsed_s": wp.get("current_elapsed_seconds"),
                "reflected": st.get("reflected_sessions_count"),
                "scripts": st.get("scripts_count"),
                "research": st.get("research_notes_count"),
                "counts": st.get("counts_by_lifecycle_state"),
                "seeds": seed_prog,
            }
            polls.append(snap)
            print(json.dumps(snap, ensure_ascii=False), flush=True)

            done_seeds = sum(1 for v in seed_prog.values() if len(v["cands"]) > 0 or v["err"] is not None)
            verified_seeds = sum(
                1 for v in seed_prog.values()
                if any(x["state"] == "KNOWLEDGE_VERIFIED" for x in v["cands"])
            )
            cur_sid = wp.get("current_session_id")
            cur_title = str(wp.get("current_session_title") or "")

            if done_seeds == len(SEED_SIDS) and cur_sid not in SEED_SIDS.values():
                print(f"[{now_vn()}] All 6 V5_A_* seeds processed by Watcher!", flush=True)
                break
            # Stop once Watcher has moved past all V5_A_* sessions onto older V5_T0* / SQL sessions
            if done_seeds >= 2 and cur_sid and cur_sid not in SEED_SIDS.values() and not cur_title.startswith("V5_A_"):
                print(f"[{now_vn()}] Watcher moved past V5_A_* onto {cur_title} ({cur_sid}) with {verified_seeds} verified seeds!", flush=True)
                break
            time.sleep(20.0)

        out = {
            "captured_at": now_vn(),
            "t06_completed": t06_done,
            "polls": polls,
            "final_learning_status": st,
            "scripts_registry": scripts_reg,
            "research_registry": research_reg,
            "v5_seed_candidates_full": [c for c in cands if c.get("session_id") in SEED_SIDS.values()],
            "newest_15_candidates": cands[:15],
        }
        out_p = os.path.join(EV_DIR, "V5_STEP4_WATCHER_SEED_TRACE_FINAL.json")
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        print(f"[{now_vn()}] SAVED -> {out_p}", flush=True)
    finally:
        ui.close()


if __name__ == "__main__":
    main()
