import json
import os
import sys

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import BASE, DIR_Q, EV_DIR, OC_BASE, capture_ui_screenshot, http_json, now_vn


def main():
    st = http_json(f"{BASE}/api/learning/status", timeout=25)
    cands_resp = http_json(f"{BASE}/api/learning/candidates", timeout=30)
    cands = cands_resp.get("candidates", [])
    ret_ev = http_json(f"{BASE}/api/learning/retrieval-evidence", timeout=30)
    ver = http_json(f"{BASE}/api/admin/version", timeout=20)
    try:
        live = http_json(f"{BASE}/api/admin/monitor/live", timeout=20)
    except Exception:
        live = {}
    sessions = http_json(f"{OC_BASE}/session?directory={DIR_Q}", timeout=25)

    full_snap = {
        "captured_at": now_vn(),
        "admin_version": ver,
        "monitor_live": live,
        "learning_status": st,
        "learning_candidates_count": len(cands),
        "learning_candidates": cands,
        "retrieval_evidence": ret_ev,
        "top_40_sessions": sessions[:40],
    }
    out_path = os.path.join(EV_DIR, "POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(full_snap, f, ensure_ascii=False, indent=2)
    print("SAVED ->", out_path)

    for cid in ("auto_fa05248025", "auto_46d5766ab0"):
        match = [c for c in cands if c.get("candidate_id") == cid]
        if match:
            c = match[0]
            print(f"\n=== CANDIDATE {cid} (session={c.get('session_id')}) ===")
            print("lifecycle:", c.get("lifecycle_state"), "admission:", c.get("admission_status"), "cat:", c.get("category"))
            print("cue:", c.get("cue"))
            print("schema_valid:", c.get("schema_valid"), "schema_reason:", c.get("schema_reason"))
            print("knowledge_verified:", c.get("knowledge_verified"), "verification_reason:", str(c.get("verification_reason"))[:500])
            print("unsupported_claims:", c.get("unsupported_claims"))
            print("generalized_lesson_head:", str(c.get("generalized_lesson"))[:700])

    print("\n=== ALL RETRIEVAL EVIDENCE ITEMS ===")
    for idx, it in enumerate(ret_ev.get("items", []), 1):
        print(
            f"  [{idx}] sid={it.get('session_id')} ({it.get('session_title')}) -> {os.path.basename(os.path.dirname(it.get('filePath','')))} | "
            f"ret={it.get('retrieval_status')} cas={it.get('cas_integrity_verified')} note={it.get('provenance_note')} app={it.get('application_status')}"
        )

    capture_ui_screenshot("UI_V4_POST_01_Chat.png", "/chat", wait_ms=5500)
    capture_ui_screenshot("UI_V4_POST_02_PPC_Watcher_Active.png", "/ppc", wait_ms=5500)
    capture_ui_screenshot("UI_V4_POST_03_Files.png", "/files", wait_ms=5500)
    capture_ui_screenshot("UI_V4_POST_04_Monitor.png", "/monitor", wait_ms=5500)
    print("Post-test UI screenshots captured.")


if __name__ == "__main__":
    main()
