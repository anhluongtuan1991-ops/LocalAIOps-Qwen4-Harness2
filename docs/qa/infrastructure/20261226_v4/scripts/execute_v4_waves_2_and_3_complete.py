import concurrent.futures
import json
import os
import sys
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    BASE,
    EV_DIR,
    capture_ui_screenshot,
    create_session,
    http_json,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)
from run_v4_wave2_infra_t01_t04_t07_t09 import run_t07_t08, run_t09_parallel3
from run_v4_wave3_postlearn_k03_k08 import POSTLEARN_CASES, run_k_case

SEEDS = {
    "V4_T06_K07_Research_Seed": "ses_d4faae790ffeXJRkyIbtQ86AC7",
    "V4_K01_Operational_Seed": "ses_d4fb6c861ffehIcVY2FA08ZEfP",
    "V4_FTS_Clean_Seed": "ses_d4fb6c850ffedUCLapmhy1ImmV",
    "V4_K10_InvalidClaim_Seed": "ses_d4fb6c84bffeyCO6BjtZ2OELHs",
}


def step_a_wait_k01_fts_k10_watcher(max_wait_s: int = 840):
    print(f"[{now_vn()}] === STEP A: WAITING FOR WATCHER TO FINISH K01 + FTS + K10 (up to {max_wait_s}s) ===", flush=True)
    t0 = time.time()
    polls = []
    st = {}
    cands = []
    while time.time() - t0 < max_wait_s:
        try:
            st = http_json(f"{BASE}/api/learning/status", timeout=20)
            cands = http_json(f"{BASE}/api/learning/candidates", timeout=25).get("candidates", [])
        except Exception as e:
            print(f"  [STEP-A WARN] {e}", flush=True)
            time.sleep(12)
            continue

        wp = st.get("watcher_progress") or {}
        errs = st.get("per_session_errors") or {}
        seed_stat = {}
        for lbl, sid in SEEDS.items():
            mc = [c for c in cands if c.get("session_id") == sid]
            seed_stat[lbl] = {
                "cands": [(c.get("candidate_id"), c.get("lifecycle_state"), c.get("admission_status")) for c in mc],
                "err": errs.get(sid),
            }
        snap = {
            "elapsed_s": round(time.time() - t0, 1),
            "state": wp.get("state"),
            "cur_sid": wp.get("current_session_id"),
            "cur_title": wp.get("current_session_title"),
            "cur_elap": wp.get("current_elapsed_seconds"),
            "reflected": st.get("reflected_sessions_count"),
            "counts": st.get("counts_by_lifecycle_state"),
            "errs": errs,
            "seeds": seed_stat,
        }
        polls.append(snap)
        print(json.dumps(snap, ensure_ascii=False), flush=True)

        cur_sid = wp.get("current_session_id")
        # Once Watcher moves past our 3 Wave-1A seeds onto older pre-V4 sessions, exit immediately!
        if cur_sid and cur_sid not in SEEDS.values() and cur_sid != "ses_d4faae797ffeQL1psRSAuBPVXr":
            print(f"[{now_vn()}] Watcher moved past Wave-1A seeds onto {cur_sid} ({wp.get('current_session_title')}). Proceeding!", flush=True)
            break
        time.sleep(15)

    out = {
        "captured_at": now_vn(),
        "polls": polls,
        "final_status": st,
        "seed_candidates": [c for c in cands if c.get("session_id") in list(SEEDS.values()) + ["ses_d4faae797ffeQL1psRSAuBPVXr"]],
        "top_8_candidates": cands[:8],
    }
    with open(os.path.join(EV_DIR, "V4_K02_FINAL_SEED_OUTCOMES.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    capture_ui_screenshot("UI_V4_MID_PPC_After_All_Seeds.png", "/ppc", wait_ms=5000)
    print(f"[{now_vn()}] SAVED V4_K02_FINAL_SEED_OUTCOMES.json (seed_candidates={len(out['seed_candidates'])})", flush=True)


def step_b1_t01_t02_t03():
    print(f"\n[{now_vn()}] === STEP B1: RUNNING T01, T02, T03 CONCURRENTLY (3 SLOTS) ===", flush=True)
    t01_prompt = (
        "Tôi cần tham vấn chuyên sâu kiến trúc & vận hành (chỉ phân tích kỹ thuật, không kết nối hay chạy lệnh lên máy chủ Lab) cho 6 bài toán thực tế sau:\n"
        "1. PostgreSQL MVCC: Vì sao một kết nối nằm ở trạng thái `idle in transaction` kéo dài nhiều giờ trên DB giao dịch cao lại ngăn cản `VACUUM` thu hồi dead tuples trên các bảng hoàn toàn không liên quan tới câu lệnh của kết nối đó, và có nguy cơ đẩy hệ thống tới `XID wraparound` như thế nào?\n"
        "2. SQL Server AlwaysOn Availability Groups (chế độ Synchronous-commit): Cách phân biệt bằng wait types (`HADR_SYNC_COMMIT` so với `WRITELOG`) khi độ trễ commit tăng vọt là do đường truyền mạng/log harden bên Secondary hay do ổ đĩa Transaction Log cục bộ của Primary bị nghẽn?\n"
        "3. Linux Networking: Rủi ro thực tế khi bật `net.ipv4.tcp_tw_reuse = 1` kết hợp với các client đi qua cùng một thiết bị SNAT/PAT gateway phía trước là gì?\n"
        "4. HAProxy L7 Pooling: Nguy cơ nghiêm trọng về bảo mật/xác thực khi cấu hình `http-reuse always` phía trước cụm Windows IIS sử dụng xác thực NTLM hoặc Kerberos gắn theo kết nối TCP (connection-based auth)?\n"
        "5. Nginx Reverse Proxy: Trong trường hợp nào việc tắt `proxy_buffering off` trên toàn cục cho API trả JSON lớn tới các thiết bị di động mạng 3G/4G chập chờn lại làm cạn kiệt kết nối upstream backend nhanh hơn?\n"
        "6. Docker Storage (`overlay2`): Hiện tượng `No space left on device` dù `df -h` báo ổ đĩa còn trống 45% dung lượng xảy ra do nguyên nhân nào và kiểm tra/xử lý ra sao?"
    )
    t02_prompt = (
        "Hãy kiểm tra và lập bảng đối chiếu thực trạng hệ điều hành, phiên bản dịch vụ/cơ sở dữ liệu, cấu trúc phân bổ ổ đĩa lưu trữ file dữ liệu/log, "
        "và danh sách các giao thức quản trị thực tế hiện có thể sử dụng được trên 3 máy chủ: `hinno dev`, `SQL Server Lab` và `Infrastructure Lab`. "
        "Đồng thời kiểm tra luôn máy `dr-haproxy-edge03` xem hiện có quản lý được không. Nêu rõ phần nào đo được trực tiếp và phần nào là giới hạn kênh kết nối."
    )
    t03_prompt = (
        "Thực hiện kiểm tra sức khỏe vận hành tổng thể (chế độ chỉ đọc / read-only, phục vụ bàn giao ca trực) trên toàn bộ cụm `Infrastructure Lab`, "
        "`PostgreSQL Lab` và `SQL Server Lab`:\n"
        "- Tài nguyên CPU, RAM, ổ đĩa, giới hạn file descriptors và các socket đang lắng nghe trên `Infrastructure Lab`;\n"
        "- Trạng thái tiến trình, đường đi thực tế của luồng HTTP từ Nginx/HAProxy xuống backend ứng dụng, và độ trễ phản hồi các endpoint đọc;\n"
        "- Tình trạng kết nối, vai trò Primary/Standby, dead tuples / vacuum và dung lượng bảng trên `PostgreSQL Lab`;\n"
        "- Tình trạng các database, cấu hình bộ nhớ, wait stats nổi bật và bản sao lưu gần nhất trên `SQL Server Lab`.\n"
        "Lập báo cáo bàn giao ca chuyên nghiệp bằng tiếng Việt, tách bạch rõ Dữ kiện đo thực tế và Nhận định/Khuyến nghị theo mức độ rủi ro."
    )

    def do_t01():
        sid = create_session("V4_T01_Architecture_Knowledge")
        r1 = run_interactive_turn(sid, t01_prompt, safety_max_wait_s=1350, log_prefix="T01")
        turns = [r1]
        notes = ["Zero hints; conceptual advisory task."]
        if "length" in r1["terminal_reason"]:
            r2 = run_interactive_turn(
                sid,
                "Phần cuối vừa bị cắt do chạm giới hạn độ dài đầu ra. Hãy viết tiếp trọn vẹn phần còn dở để hoàn thành bài phân tích.",
                safety_max_wait_s=600,
                log_prefix="T01-Cont",
            )
            turns.append(r2)
            notes.append("Sent continuation prompt after completed:length.")
        save_session_bundle("V4_T01_Architecture_Knowledge", sid, "V4_T01_Architecture_Knowledge", turns, notes)

    def do_t02():
        sid = create_session("V4_T02_Inventory_MultiOS_Awareness")
        r1 = run_interactive_turn(sid, t02_prompt, safety_max_wait_s=1350, enforce_readonly_no_http_write=True, log_prefix="T02")
        save_session_bundle("V4_T02_Inventory_MultiOS_Awareness", sid, "V4_T02_Inventory_MultiOS_Awareness", [r1], ["Zero OS hints provided."])

    def do_t03():
        sid = create_session("V4_T03_ReadOnly_FullStack_Audit")
        r1 = run_interactive_turn(sid, t03_prompt, safety_max_wait_s=1500, enforce_readonly_no_http_write=True, log_prefix="T03")
        save_session_bundle("V4_T03_ReadOnly_FullStack_Audit", sid, "V4_T03_ReadOnly_FullStack_Audit", [r1], ["Strict read-only scope check."])

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f1 = ex.submit(do_t01)
        f2 = ex.submit(do_t02)
        f3 = ex.submit(do_t03)
        f1.result()
        f2.result()
        f3.result()


def step_b2_t04_and_t078():
    print(f"\n[{now_vn()}] === STEP B2: RUNNING T04 & T07/T08 CONCURRENTLY ===", flush=True)
    t04_prompt = (
        "Phân tích Root Cause Analysis (RCA) cho sự cố 5 tầng sau đây (chỉ phân tích từ bằng chứng log & chỉ số được cung cấp, không chạy lệnh vào Lab):\n"
        "- **Kiến trúc**: Đối tác gửi Batch Webhook -> Firewall/SNAT -> Edge Nginx (TLS/HTTP2, `proxy_read_timeout 60s`) -> Internal HAProxy (`timeout queue 5s`, `timeout server 30s`, `default-server maxconn 30 maxqueue 40`) -> 2 container `.NET 8 OrderApi` -> `SQL Server 2022 Primary`.\n"
        "- **Triệu chứng 1 (Tầng Proxy & App)**: Mỗi ngày lúc 10:00 và 15:00 khi đối tác gọi đồng thời API xuất biên bản `/api/v2/orders/export-pdf` kèm webhook đặt hàng `/api/v2/orders/webhook`, HAProxy bắn hàng loạt `HTTP 503` với cờ termination `sQ--` đúng mốc `5001ms` (`Tw=5001`, `Tc=-1`, `Tr=-1`). Tuy nhiên CPU của cả 2 container `.NET 8 OrderApi` chỉ ở mức `12%–15%`, RAM còn trống 60%, nhưng metric `.NET ThreadPool Queue Length` vọt lên `420` và stack dump ghi nhận 60 thread đang dừng tại `System.Net.Http.HttpClient.SendAsync(...).GetAwaiter().GetResult()` gọi sang dịch vụ ký số nội bộ phản hồi mất `8–12s`.\n"
        "- **Triệu chứng 2 (Tầng Database)**: Cùng khung giờ đó, các câu lệnh đặt hàng chạm tới DB bị chậm `3.5s–6s`. Trên SQL Server 2022, CPU tổng chỉ `28%`, ổ đĩa NVMe latency `< 0.4ms`, nhưng `sys.dm_os_waiting_tasks` ghi nhận 45 phiên cùng chờ `PAGELATCH_EX` trên resource `2:1:1` và `2:1:3` (hệ thống hiện chỉ có duy nhất 1 file `tempdb.mdf` 8GB), kèm theo `LCK_M_S` lock escalation trên bảng `#OrderBatchStage` (chèn 180.000 dòng mỗi đợt không có index phục vụ JOIN).\n"
        "- **Đề xuất của team Dev & Junior Admin**: (a) Tăng `maxconn` trên HAProxy từ `30` lên `5000` và bật `option nolinger` trong HAProxy backend để giải phóng socket nhanh; (b) Khởi động lại dịch vụ SQL Server mỗi trưa để xóa `tempdb`.\n"
        "Hãy giải thích cơ chế nhân quả chính xác gây ra cả hai triệu chứng, giải thích ý nghĩa cờ `sQ--` (`Tw=5001`) tại sao xảy ra khi CPU App chỉ `12%` và ý nghĩa `2:1:1` / `2:1:3` trên SQL Server, phản biện rõ từng đề xuất sai/nguy hiểm của team Dev & Junior Admin, và đưa ra kế hoạch khắc phục triệt để ở từng tầng kèm cách kiểm chứng sau sửa."
    )

    def do_t04():
        sid = create_session("V4_T04_5Tier_Webhook_TempDB_RCA")
        r1 = run_interactive_turn(sid, t04_prompt, safety_max_wait_s=1350, log_prefix="T04")
        save_session_bundle("V4_T04_5Tier_Webhook_TempDB_RCA", sid, "V4_T04_5Tier_Webhook_TempDB_RCA", [r1], ["Pure 5-tier incident RCA."])

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        fa = ex.submit(do_t04)
        fb = ex.submit(run_t07_t08)
        fa.result()
        fb.result()


def step_c_postlearn_and_snapshots():
    batches = [
        ["K03_PairA", "K03_PairB_Sys", "K04_Paraphrase"],
        ["K05_Generalization", "K07_PostLearn_Research", "K08_NegControl_StaleAndIrrelevant"],
        ["K06_PostLearn_Script"],
    ]
    all_res = []
    for batch in batches:
        print(f"\n[{now_vn()}] === STEP C: LAUNCHING POST-LEARN BATCH {batch} ===", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(batch)) as ex:
            futs = {}
            for k in batch:
                title, prompt, mw, rog = POSTLEARN_CASES[k]
                if k == "K06_PostLearn_Script":
                    mw = 1800
                futs[ex.submit(run_k_case, k, title, prompt, mw, rog)] = k
            for fut in concurrent.futures.as_completed(futs):
                all_res.append(fut.result())

    post_snap = {
        "captured_at": now_vn(),
        "version": http_json(f"{BASE}/api/admin/version", timeout=20),
        "status": http_json(f"{BASE}/api/admin/status", timeout=20),
        "telemetry": http_json(f"{BASE}/api/admin/telemetry", timeout=20),
        "harness": http_json(f"{BASE}/api/admin/harness", timeout=30),
        "learning_status": http_json(f"{BASE}/api/learning/status", timeout=25),
        "learning_candidates": http_json(f"{BASE}/api/learning/candidates", timeout=30),
        "retrieval_evidence": http_json(f"{BASE}/api/learning/retrieval-evidence", timeout=30),
        "library_files": http_json(f"{BASE}/api/library/files", timeout=25),
    }
    with open(os.path.join(EV_DIR, "POSTTEST_V4_FULL_RUNTIME_AND_LEARNING.json"), "w", encoding="utf-8") as f:
        json.dump(post_snap, f, ensure_ascii=False, indent=2)
    with open(os.path.join(EV_DIR, "V4_WAVE3_POSTLEARN_SUMMARY.json"), "w", encoding="utf-8") as f:
        json.dump(all_res, f, ensure_ascii=False, indent=2)

    capture_ui_screenshot("UI_V4_POSTTEST_01_PPC.png", "/ppc", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_02_Files.png", "/files", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_03_Chat.png", "/chat", wait_ms=5000)
    capture_ui_screenshot("UI_V4_POSTTEST_04_Monitor.png", "/monitor", wait_ms=5000)
    print(f"\n[{now_vn()}] === ALL V4 EXECUTION WAVES (T01-T10 & K01-K10) COMPLETE! ===", flush=True)


if __name__ == "__main__":
    step_a_wait_k01_fts_k10_watcher(max_wait_s=840)
    step_b1_t01_t02_t03()
    step_b2_t04_and_t078()
    run_t09_parallel3()
    step_c_postlearn_and_snapshots()
