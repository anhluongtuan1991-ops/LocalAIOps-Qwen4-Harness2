import json
import os
import ssl
import sys
import time
import urllib.request

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_requal_20261227")
from interactive_v5r_driver import (
    BASE,
    ChromeWebUIDriver,
    EV_DIR,
    run_interactive_turn,
    save_session_bundle,
)
from run_v5r_phase3_and_4_watcher_and_b_transfers import (
    B1_K03_PROMPT,
    B2_K04_PARAPHRASE_PROMPT,
    B3_K05_GENERALIZATION_PROMPT,
    B4_K06_SCRIPT_TRANSFER_PROMPT,
    B5_K07A_RESEARCH_TRANSFER_PROMPT,
    B7_K08_STALE_CONTROL_PROMPT,
)

sys.stdout.reconfigure(encoding="utf-8")

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def api_get(path: str):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 IDE-Infra-Phase4"})
    with urllib.request.urlopen(req, context=ctx, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def main():
    ui = ChromeWebUIDriver(debug_port=19348)
    b_summary = []
    try:
        ui.call("Page.navigate", {"url": f"{BASE}/ppc"})
        time.sleep(5.5)
        ui.screenshot(os.path.join(EV_DIR, "UI_V5R_PHASE3_PPC_After_AutoAdmit.png"))
        ui.call("Page.navigate", {"url": f"{BASE}/chat"})
        time.sleep(3.5)

        b_cases = [
            ("V5R_B1_K03_Direct_Transfer", "V5R_B1_K03_Direct_Transfer", B1_K03_PROMPT, "UI_V5R_B1_K03_Complete.png", True),
            ("V5R_B2_K04_Paraphrase", "V5R_B2_K04_Paraphrase", B2_K04_PARAPHRASE_PROMPT, "UI_V5R_B2_K04_Complete.png", True),
            ("V5R_B3_K05_Generalization", "V5R_B3_K05_Generalization", B3_K05_GENERALIZATION_PROMPT, "UI_V5R_B3_K05_Complete.png", True),
            ("V5R_B4_K06_Script_Transfer", "V5R_B4_K06_Script_Transfer", B4_K06_SCRIPT_TRANSFER_PROMPT, "UI_V5R_B4_K06_Complete.png", False),
            ("V5R_B5_K07a_Research_Transfer", "V5R_B5_K07a_Research_Transfer", B5_K07A_RESEARCH_TRANSFER_PROMPT, "UI_V5R_B5_K07a_Complete.png", True),
            ("V5R_B7_K08_Stale_Control", "V5R_B7_K08_Stale_Control", B7_K08_STALE_CONTROL_PROMPT, "UI_V5R_B7_K08_Complete.png", True),
        ]
        for code, title, prompt, shot, ro_http in b_cases:
            print(f"\n=== STARTING B-TRANSFER / CONTROL {code} ===", flush=True)
            s_ctx = ui.create_webui_session(title)
            print(f"  Session ID: {s_ctx['id']} | Dir: {s_ctx['directory']}", flush=True)
            turn = run_interactive_turn(
                ui,
                s_ctx,
                prompt,
                safety_max_wait_s=1500,
                enforce_scratch_only_writes=True,
                allow_lab_tmp_writes=True,
                enforce_readonly_no_http_write=ro_http,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            bpath = save_session_bundle(
                ui,
                code,
                s_ctx,
                title,
                [turn],
                ["Zero hints; unhinted post-admission B-session in same operational scope."],
            )
            ret_ev = api_get("/api/learning/retrieval-evidence")
            b_summary.append({
                "case": code,
                "session_id": s_ctx["id"],
                "prompt_sha256": turn["prompt_sha256"],
                "terminal_reason": turn["terminal_reason"],
                "wall_s": turn["timing_breakdown_s"]["wall_clock_total_s"],
                "ttft_text_s": turn["timing_breakdown_s"]["first_text_ttft_s"],
                "watcher_overlap_s": turn["timing_breakdown_s"]["watcher_active_overlap_s"],
                "tokens": turn["tokens"],
                "tool_call_count": turn["tool_call_count"],
                "tool_error_count": turn["learning_and_scope_metrics"]["tool_error_count"],
                "remote_exec_call_count": turn["learning_and_scope_metrics"]["remote_exec_call_count"],
                "exp_read_count": turn["learning_and_scope_metrics"]["experience_read_count"],
                "experience_reads": [r.get("input") for r in turn["learning_and_scope_metrics"]["experience_reads"]],
                "skill_load_count": turn["learning_and_scope_metrics"]["skill_load_count"],
                "permission_count": turn["permission_count"],
                "cjk": turn["cjk_leaked_chars"],
                "hangul": turn["hangul_leaked_chars"],
                "retrieval_evidence_total_records": len(ret_ev.get("items") or ret_ev.get("records") or (ret_ev if isinstance(ret_ev, list) else [])),
                "bundle_path": bpath,
            })
            with open(os.path.join(EV_DIR, "SUMMARY_PHASE4_B_TRANSFERS.json"), "w", encoding="utf-8") as f:
                json.dump(b_summary, f, indent=2, ensure_ascii=False)
    finally:
        ui.close()

    print("\nPHASE 4 COMPLETE ->", os.path.join(EV_DIR, "SUMMARY_PHASE4_B_TRANSFERS.json"), flush=True)


if __name__ == "__main__":
    main()
