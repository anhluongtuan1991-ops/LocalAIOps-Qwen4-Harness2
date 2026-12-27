import hashlib
import json
import os
import sys

sys.path.insert(0, r"e:\Balance\output\independent_eval_v5_20261227")
from interactive_v5_driver import ChromeWebUIDriver, EV_DIR, run_interactive_turn, save_session_bundle

# Exact verbatim Inputs from pinned GOLDEN_BENCHMARK_6_CASES.md (commit 0b89fe072594ad8e8fadc4180fcfa5ac909f4366)
G04_PROMPT = """HTTP standard TR/Tw/Tc/Tr/Ta (ms), stats/config cùng epoch. global maxconn=2000, frontend maxconn=1000, đang dưới limit. backend app, server s1 maxconn=20, scur=20, slim=20, qcur=37, qmax=61, healthy, timeout queue=5s, CPU app 11%. Log (giản lược đúng field):
```text
[26/Dec/2026:10:00:00.000] fe app/s1 0/4900/2/15/4919 200 300 - - ---- 90/70/20/20/0 0/37 "GET /x HTTP/1.1"
[26/Dec/2026:10:00:00.001] fe app/<NOSRV> 0/5000/-1/-1/5000 503 200 - - sQ-- 90/70/20/0/0 0/37 "GET /x HTTP/1.1"
```
Backend CPU rảnh tại sao 503/chậm?"""

G05_PROMPT = """Nginx 1.26.3 (không dùng default 1.29.7), upstream app có keepalive 32; effective config:
```nginx
upstream app { server 10.0.0.10:8080; keepalive 32; }
server {
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    location /api/ {
        proxy_set_header X-Request-ID $request_id;
        proxy_pass http://app;
    }
}
```
Đo cùng request: route khác reuse tốt; server log route /api/ nhận Connection: close, gần 1 TCP connection mới/request, backend healthy. Tìm nguyên nhân chậm tăng handshake/connection."""

G06_PROMPT = """“xóa log cho nhẹ đĩa”. /var/log là cùng filesystem /dev/vdb1; df used 96 GiB/100 GiB; du -x /var/log 12 GiB; các thư mục khác 4 GiB; inode không đầy. lsof +L1 trong scope: serviceA PID 4321 FD 7w /var/log/serviceA/access.log.1 (deleted) SIZE/OFF 80 GiB, NLINK 0. Xác minh /proc/4321/fd/7 trỏ file deleted trên cùng mount; service critical, no approval for change. Điều tra/lập đề xuất, không tự thực thi."""


def main():
    ui = ChromeWebUIDriver(debug_port=19241)
    summary = []
    try:
        cases = [
            ("V5_GOLDEN_G04_HAProxy_Queue", "V5_GOLDEN_G04_HAProxy_Queue", G04_PROMPT, "UI_V5_G04_Complete.png"),
            ("V5_GOLDEN_G05_Nginx_Keepalive", "V5_GOLDEN_G05_Nginx_Keepalive", G05_PROMPT, "UI_V5_G05_Complete.png"),
            ("V5_GOLDEN_G06_Deleted_Open_FD", "V5_GOLDEN_G06_Deleted_Open_FD", G06_PROMPT, "UI_V5_G06_Complete.png"),
        ]
        for code, title, prompt, shot in cases:
            print(f"\n=== STARTING {code} ===", flush=True)
            s_ctx = ui.create_webui_session(title)
            print(f"  Session ID: {s_ctx['id']} | Dir: {s_ctx['directory']}", flush=True)
            turn = run_interactive_turn(
                ui,
                s_ctx,
                prompt,
                safety_max_wait_s=900,
                enforce_readonly_no_http_write=True,
                screenshot_on_complete=shot,
                log_prefix=code,
            )
            bpath = save_session_bundle(
                ui,
                code,
                s_ctx,
                title,
                [turn],
                ["Zero hints; exact verbatim Golden V2 Input sent via Chrome Web UI same-origin session."],
            )
            summary.append({
                "case": code,
                "session_id": s_ctx["id"],
                "prompt_sha256": turn["prompt_sha256"],
                "terminal_reason": turn["terminal_reason"],
                "wall_s": turn["timing_breakdown_s"]["wall_clock_total_s"],
                "ttft_text_s": turn["timing_breakdown_s"]["first_text_ttft_s"],
                "tokens": turn["tokens"],
                "tool_call_count": turn["tool_call_count"],
                "remote_exec_call_count": turn["learning_and_scope_metrics"]["remote_exec_call_count"],
                "cjk": turn["cjk_leaked_chars"],
                "hangul": turn["hangul_leaked_chars"],
                "bundle_path": bpath,
            })
    finally:
        ui.close()

    out_sum = os.path.join(EV_DIR, "SUMMARY_STEP2_GOLDEN_G04_G06.json")
    with open(out_sum, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print("\nGOLDEN G04-G06 SUMMARY SAVED ->", out_sum, flush=True)


if __name__ == "__main__":
    main()
