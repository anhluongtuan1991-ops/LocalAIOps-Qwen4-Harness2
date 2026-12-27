import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import ssl

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_20261227")
from interactive_v5_driver import ChromeWebUIDriver, BASE, PORTAL_DIR, DIR_Q, now_vn

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = r"e:\Balance\output\independent_eval_v5_requal_20261227"
EV_DIR = os.path.join(OUT_DIR, "evidence")
os.makedirs(EV_DIR, exist_ok=True)

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE


def api_get(path: str):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 IDE-Infra-Requal"})
    with urllib.request.urlopen(req, context=ctx, timeout=20) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace"))


def main():
    # 1. Check skills with portal_live directory query & harness full object
    st_sk, sk_portal = api_get(f"/api/opencode/skill?directory={DIR_Q}")
    st_hr, hr_data = api_get("/api/admin/harness")
    st_st, adm_status = api_get("/api/admin/status")
    st_unknown_scope, unk_scope_data = api_get("/api/learning/session-scopes/ses_nonexistent_infra_preflight")

    # Test unauthorized evaluation header without admin token (expected 403)
    unauth_eval_status = None
    unauth_eval_body = None
    try:
        req = urllib.request.Request(
            f"{BASE}/api/opencode/session?directory={DIR_Q}",
            data=json.dumps({"title": "UNAUTH_EVAL_PROBE"}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-AIOPS-Provenance-Scope": "evaluation",
                "X-AIOPS-Evaluation-Scope": "eval_infra_v5_probe",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, context=ctx, timeout=15) as r:
            unauth_eval_status = r.status
            unauth_eval_body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        unauth_eval_status = e.code
        unauth_eval_body = e.read().decode("utf-8", "replace")

    drv = ChromeWebUIDriver(debug_port=19340)
    drv.user_dir = os.path.join(OUT_DIR, "_chrome_requal_preflight_19340")
    console_errors = []
    page_errors = []

    def nav(url: str, wait_s: float = 4.5):
        drv.call("Page.navigate", {"url": url})
        time.sleep(wait_s)

    try:
        # Inject error listener across navigation
        drv.call("Page.addScriptToEvaluateOnNewDocument", {
            "source": """
                window.__qa_console_errors = [];
                window.__qa_page_errors = [];
                window.addEventListener('error', (e) => {
                    window.__qa_page_errors.push(String(e.message || e));
                });
                window.addEventListener('unhandledrejection', (e) => {
                    window.__qa_page_errors.push('UnhandledRejection: ' + String(e.reason || e));
                });
                const origErr = console.error;
                console.error = function(...args) {
                    window.__qa_console_errors.push(args.map(a => String(a)).join(' '));
                    return origErr.apply(console, args);
                };
            """
        })

        # A. Check /chat DOM for any scope selector / controls & F5 reload
        nav(f"{BASE}/chat", wait_s=4.5)
        drv.screenshot(os.path.join(EV_DIR, "UI_V5R_PRETEST_01_Chat.png"))
        chat_dom = drv.eval_js("""
            (() => ({
                url: location.href,
                title: document.title,
                scripts: Array.from(document.scripts).map(s => s.src).filter(Boolean),
                buttons: Array.from(document.querySelectorAll('button')).map(b => (b.innerText || b.getAttribute('aria-label') || '').trim()).filter(Boolean),
                selects: Array.from(document.querySelectorAll('select')).map(s => ({name: s.name || s.id, options: Array.from(s.options).map(o => o.text)})),
                inputs: Array.from(document.querySelectorAll('input,textarea')).map(i => ({tag: i.tagName, placeholder: i.placeholder, name: i.name, id: i.id})),
                headerBadges: document.body.innerText.slice(0, 1200),
                consoleErrors: window.__qa_console_errors || [],
                pageErrors: window.__qa_page_errors || []
            }))()
        """)

        # B. Navigate to /ppc, check policy badges, Watcher progress, and click Chi tiết on multiple object-citation candidates!
        nav(f"{BASE}/ppc", wait_s=6.0)
        drv.screenshot(os.path.join(EV_DIR, "UI_V5R_PRETEST_02_PPC_Overview.png"))

        ppc_before = drv.eval_js("""
            (() => {
                const txt = document.body.innerText;
                const btns = Array.from(document.querySelectorAll('button'));
                const detailBtns = btns.filter(b => (b.innerText || '').trim() === 'Chi tiết');
                return {
                    hasReact500: txt.includes('Oops! Something went wrong') || txt.includes('500\\n'),
                    detailButtonCount: detailBtns.length,
                    bodyExcerpt: txt.slice(0, 4500),
                    consoleErrors: window.__qa_console_errors || [],
                    pageErrors: window.__qa_page_errors || []
                };
            })()
        """)

        # Click Chi tiết on up to 3 candidates (including object-citation ones!) and inspect rendered modal/panel!
        modal_checks = []
        for idx in range(min(3, ppc_before.get("detailButtonCount", 0))):
            click_res = drv.eval_js(f"""
                (() => {{
                    const btns = Array.from(document.querySelectorAll('button')).filter(b => (b.innerText || '').trim() === 'Chi tiết');
                    if (!btns[{idx}]) return {{clicked: false}};
                    btns[{idx}].scrollIntoView({{block: 'center'}});
                    btns[{idx}].click();
                    return {{clicked: true, index: {idx}}};
                }})()
            """)
            time.sleep(2.2)
            shot_name = f"UI_V5R_PRETEST_03_PPC_ChiTiet_Modal_{idx+1}.png"
            drv.screenshot(os.path.join(EV_DIR, shot_name))
            modal_state = drv.eval_js("""
                (() => {
                    const txt = document.body.innerText;
                    const has500 = txt.includes('Oops! Something went wrong');
                    const hasObjectObject = txt.includes('[object Object]');
                    // Find modal/dialog or expanded detail text
                    const dialogs = Array.from(document.querySelectorAll('[role="dialog"], .modal, .fixed.inset-0, [data-state="open"]'));
                    const dialogText = dialogs.length ? dialogs.map(d => d.innerText).join('\\n---\\n') : txt.slice(-3500);
                    return {
                        hasReact500: has500,
                        hasObjectObjectLiteral: hasObjectObject,
                        dialogCount: dialogs.length,
                        dialogTextExcerpt: dialogText.slice(0, 2800),
                        consoleErrors: window.__qa_console_errors || [],
                        pageErrors: window.__qa_page_errors || []
                    };
                })()
            """)
            modal_state["screenshot"] = shot_name
            modal_state["click"] = click_res
            modal_checks.append(modal_state)

            # Close modal if a close button ("Đóng" / "✕" / Escape) exists
            drv.eval_js("""
                (() => {
                    const closeBtn = Array.from(document.querySelectorAll('button')).find(b => {
                        const t = (b.innerText || b.getAttribute('aria-label') || '').trim().toLowerCase();
                        return t === 'đóng' || t === 'close' || t === '×' || t === '✕';
                    });
                    if (closeBtn) closeBtn.click();
                })()
            """)
            time.sleep(0.8)

        # C. Test F5 reload on /ppc!
        drv.call("Page.reload", {"ignoreCache": False})
        time.sleep(5.0)
        drv.screenshot(os.path.join(EV_DIR, "UI_V5R_PRETEST_04_PPC_After_F5.png"))
        ppc_after_f5 = drv.eval_js("""
            (() => {
                const txt = document.body.innerText;
                return {
                    hasReact500: txt.includes('Oops! Something went wrong'),
                    hasAutoLearningOn: txt.includes('Admission: Bật') || txt.includes('Automatic Admission'),
                    detailButtonCount: Array.from(document.querySelectorAll('button')).filter(b => (b.innerText || '').trim() === 'Chi tiết').length,
                    consoleErrors: window.__qa_console_errors || [],
                    pageErrors: window.__qa_page_errors || []
                };
            })()
        """)

        # D. Also check /monitor and /files
        nav(f"{BASE}/monitor", wait_s=3.5)
        drv.screenshot(os.path.join(EV_DIR, "UI_V5R_PRETEST_05_Monitor.png"))
        nav(f"{BASE}/files", wait_s=3.5)
        drv.screenshot(os.path.join(EV_DIR, "UI_V5R_PRETEST_06_Files.png"))

        report = {
            "timestamp_vn": now_vn(),
            "skills_portal_live_count": len(sk_portal) if isinstance(sk_portal, list) else sk_portal,
            "skills_portal_live_names": [s.get("name") for s in sk_portal] if isinstance(sk_portal, list) else [],
            "harness_summary": {k: hr_data.get(k) for k in hr_data if k != "library_index"},
            "admin_status": adm_status,
            "unknown_session_scope_check": {"status": st_unknown_scope, "body": unk_scope_data},
            "unauthorized_eval_create_check": {"status": unauth_eval_status, "body": unauth_eval_body},
            "chat_dom": chat_dom,
            "ppc_before": ppc_before,
            "ppc_modal_checks": modal_checks,
            "ppc_after_f5": ppc_after_f5,
        }
        out_p = os.path.join(EV_DIR, "UI_V5R_PREFLIGHT_BROWSER_AND_MODAL_AUDIT.json")
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("Saved browser preflight audit:", out_p)
        print("Skills in portal_live:", report["skills_portal_live_count"])
        print("Unknown session scope:", unk_scope_data)
        print("Unauth eval create HTTP status:", unauth_eval_status)
        print("PPC detailButtonCount:", ppc_before["detailButtonCount"], "| Modal checks count:", len(modal_checks))
        for i, m in enumerate(modal_checks):
            print(f"  Modal #{i+1}: hasReact500={m['hasReact500']}, hasObjectObject={m['hasObjectObjectLiteral']}, consoleErr={len(m['consoleErrors'])}, pageErr={len(m['pageErrors'])}, excerpt={m['dialogTextExcerpt'][:220]!r}")
        print("PPC after F5:", ppc_after_f5)
        print("Chat DOM buttons:", chat_dom["buttons"])
        print("Chat DOM inputs:", chat_dom["inputs"])
    finally:
        drv.close()


if __name__ == "__main__":
    main()
