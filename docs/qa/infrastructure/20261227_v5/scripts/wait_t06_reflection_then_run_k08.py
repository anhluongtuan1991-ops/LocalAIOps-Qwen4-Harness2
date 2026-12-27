import json
import os
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_20261227")
from interactive_v5_driver import (
    ChromeWebUIDriver,
    EV_DIR,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)
from run_v5_step5_post_admission_b import K08_NEG_CONTROL_FRESHNESS_PROMPT

T06_SID = "ses_d49ce2cf9ffeGfThUCWZ6kACqE"
SEED_SIDS = {
    "V5_A_K10_FalsePremise_Control": "ses_d4a037e0bffeMoeWtwggLDBGb3",
    "V5_A_K07b_FailClosed_Research_Control": "ses_d4a037de9ffemLNDAZXpu2OVTr",
    "V5_A_FTS_Clean_Postgres_Seed": "ses_d49ed4f0fffe0c3LwKwOm84DXm",
    "V5_A_K01_Ops_FD_HAProxy_VLF_Seed": "ses_d49ed4eecffet2pzBlLn7zmDu5",
    "V5_A_T06_Official_Research_Seed": "ses_d49ce2cf9ffeGfThUCWZ6kACqE",
    "V5_A_T05_Script_Profiler_Seed": "ses_d49a9825effemAPIPi9Sl8JS4Y",
}

AL0_EXISTING_CATALOG_CAS_PROBE_PROMPT = (
    "Kiểm tra nhanh chỉ đọc trên `PostgreSQL Lab` (`opslab_pg`) và `Infrastructure Lab`: "
    "xác nhận vai trò Primary/Standby của PostgreSQL cùng nhu cầu chạy `VACUUM`/`ANALYZE` dựa trên catalog thống kê bảng/index hiện tại, "
    "đồng thời kiểm tra nhanh trạng thái backend từ endpoint HAProxy stats CSV."
)


def main():
    ui = ChromeWebUIDriver(debug_port=19265)
    t0 = time.monotonic()
    polls = []
    st = {}
    cands = []

    try:
        print(f"[{now_vn()}] === WAITING FOR WATCHER TO COMPLETE REFLECTION ON V5_A_T06 ({T06_SID}) ===", flush=True)
        while time.monotonic() - t0 < 7200:
            st = ui.ui_fetch_json("/api/learning/status") or {}
            cands = (ui.ui_fetch_json("/api/learning/candidates") or {}).get("candidates", [])
            wp = st.get("watcher_progress") or {}
            errs = st.get("per_session_errors") or {}

            t06_cands = [c for c in cands if c.get("session_id") == T06_SID]
            t06_err = errs.get(T06_SID)
            cur_sid = wp.get("current_session_id")

            snap = {
                "at_s": round(time.monotonic() - t0, 1),
                "watcher_state": wp.get("state"),
                "cur_sid": cur_sid,
                "cur_title": wp.get("current_session_title"),
                "cur_stage": wp.get("current_stage"),
                "cur_elapsed_s": wp.get("current_elapsed_seconds"),
                "reflected": st.get("reflected_sessions_count"),
                "scripts": st.get("scripts_count"),
                "research": st.get("research_notes_count"),
                "counts": st.get("counts_by_lifecycle_state"),
                "t06_cand_ids": [(c.get("candidate_id"), c.get("lifecycle_state"), c.get("admission_status"), c.get("knowledge_verified")) for c in t06_cands],
                "t06_err": t06_err,
            }
            polls.append(snap)
            print(json.dumps(snap, ensure_ascii=False), flush=True)

            if len(t06_cands) > 0 or t06_err is not None or (cur_sid is not None and cur_sid != T06_SID and time.monotonic() - t0 > 30):
                print(f"[{now_vn()}] V5_A_T06 Watcher Reflection finished! cands={len(t06_cands)} err={t06_err} next_sid={cur_sid}", flush=True)
                break
            time.sleep(20.0)

        # Save complete V5_A_T06 & V5_A_T05 Watcher reflection & candidate dossier
        t06_after_snap = {
            "captured_at": now_vn(),
            "polls": polls,
            "learning_status_after_t06": st,
            "scripts_registry_after_t06": ui.ui_fetch_json("/api/learning/scripts"),
            "research_registry_after_t06": ui.ui_fetch_json("/api/learning/research"),
            "v5_seed_candidates_full": [c for c in cands if c.get("session_id") in SEED_SIDS.values()],
            "newest_15_candidates": cands[:15],
        }
        with open(os.path.join(EV_DIR, "V5_WATCHER_T05_T06_REFLECTION_DOSSIER.json"), "w", encoding="utf-8") as f:
            json.dump(t06_after_snap, f, indent=2, ensure_ascii=False)

        # Now execute non-admission-dependent K08 (Negative Control: Freshness & Irrelevant Experience)
        # and AL-0 Existing-Catalog CAS Retrieval Probe concurrently across 2 Strata slots via Chrome Web UI
        print(f"\n[{now_vn()}] === RUNNING NON-ADMISSION-DEPENDENT K08 & AL-0 EXISTING CATALOG PROBE (2 SLOTS) ===", flush=True)
        import concurrent.futures

        def _run_post_probe(code: str, prm: str, shot: str):
            s_ctx = ui.create_webui_session(code)
            tr = run_interactive_turn(
                ui,
                s_ctx,
                prm,
                safety_max_wait_s=2100,
                enforce_readonly_no_http_write=True,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            save_session_bundle(
                ui,
                code,
                s_ctx,
                code,
                [tr],
                ["Non-admission-dependent V5 evaluation via Chrome Web UI; 0 admin API bypass; all candidates/sessions preserved."],
            )
            return code

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            futs = [
                ex.submit(_run_post_probe, "V5_B_K08_NegControl_Freshness_Irrelevant", K08_NEG_CONTROL_FRESHNESS_PROMPT, "UI_V5_K08_Complete.png"),
                ex.submit(_run_post_probe, "V5_AL0_ExistingCatalog_CAS_Probe", AL0_EXISTING_CATALOG_CAS_PROBE_PROMPT, "UI_V5_AL0_CAS_Probe_Complete.png"),
            ]
            for f in futs:
                f.result()

        # Capture final post-test full snapshot and Web UI screenshots
        post_snap = {
            "captured_at": now_vn(),
            "version": ui.ui_fetch_json("/api/admin/version"),
            "status": ui.ui_fetch_json("/api/admin/status"),
            "telemetry": ui.ui_fetch_json("/api/admin/telemetry"),
            "harness": ui.ui_fetch_json("/api/admin/harness"),
            "learning_status": ui.ui_fetch_json("/api/learning/status"),
            "learning_candidates": ui.ui_fetch_json("/api/learning/candidates"),
            "learning_scripts": ui.ui_fetch_json("/api/learning/scripts"),
            "learning_research": ui.ui_fetch_json("/api/learning/research"),
            "retrieval_evidence": ui.ui_fetch_json("/api/learning/retrieval-evidence"),
            "library_files": ui.ui_fetch_json("/api/library/files"),
        }
        with open(os.path.join(EV_DIR, "POSTTEST_V5_FULL_RUNTIME_AND_LEARNING.json"), "w", encoding="utf-8") as f:
            json.dump(post_snap, f, indent=2, ensure_ascii=False)

        for route, shot in [
            ("/ppc", "UI_V5_POSTTEST_01_PPC.png"),
            ("/files", "UI_V5_POSTTEST_02_Files.png"),
            ("/chat", "UI_V5_POSTTEST_03_Chat.png"),
            ("/monitor", "UI_V5_POSTTEST_04_Monitor.png"),
        ]:
            ui.call("Page.navigate", {"url": f"https://<AIOPS_PORTAL_HOST>:8443{route}"})
            time.sleep(3.5)
            ui.screenshot(shot)
        print(f"\n[{now_vn()}] ALL LIVE V5 EXECUTION & POSTTEST SNAPSHOTS COMPLETE!", flush=True)
    finally:
        ui.close()


if __name__ == "__main__":
    main()
