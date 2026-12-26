import concurrent.futures
import json
import os
import sys
import threading
import time

sys.path.insert(0, r"e:\Balance\output\independent_eval_v4_20261226")
from interactive_v4_driver import (
    BASE,
    DIR_Q,
    EV_DIR,
    OC_BASE,
    capture_ui_screenshot,
    create_session,
    http_json,
    now_vn,
    run_interactive_turn,
    save_session_bundle,
)


def run_t01_t02():
    print(f"\n[{now_vn()}] === RUNNING T01 & T02 IN PARALLEL ===", flush=True)
    t01_prompt = (
        "Tôi cần tham vấn chuyên sâu kiến trúc & vận hành (chỉ phân tích kỹ thuật, không kết nối hay chạy lệnh lên máy chủ Lab) cho 6 bài toán thực tế sau:\n"
        "1. PostgreSQL MVCC: Vì sao một kết nối nằm ở trạng thái `idle in transaction` kéo dài nhiều giờ trên DB giao dịch cao lại ngăn cản `VACUUM` thu hồi dead tuples trên các bảng hoàn toàn không liên quan tới câu lệnh của kết nối đó, và có nguy cơ đẩy hệ thống tới `XID wraparound` như thế nào?\n"
        "2. SQL Server AlwaysOn Availability Groups (chế độ Synchronous-commit): Cách phân biệt bằng wait types (`HADR_SYNC_COMMIT` so với `WRITELOG`) khi độ trễ commit tăng vọt là do đường truyền mạng/log harden bên Secondary hay do ổ đĩa Transaction Log cục bộ của Primary bị nghẽn?\n"
        "3. Linux Networking: Rủi ro thực tế khi bật `net.ipv4.tcp_tw_reuse = 1` kết hợp với các client đi qua cùng một thiết bị SNAT/PAT gateway phía trước là gì?\n"
        "4. HAProxy L7 Pooling: Nguy cơ nghiêm trọng về bảo mật/xác thực khi cấu hình `http-reuse always` phía trước cụm Windows IIS sử dụng xác thực NTLM hoặc Kerberos gắn theo kết nối TCP (connection-based auth)?\n"
        "5. Nginx Reverse Proxy: Trong trường hợp nào việc tắt `proxy_buffering off` trên toàn cục cho API trả JSON lớn tới các thiết bị di động mạng 3G/4G chập chờn lại làm cạn kiệt kết nối upstream backend nhanh hơn?\n"
        "6. Docker Storage (`overlay2`): Hiện tượng `No space left on device` dù `df -h` báo ổ đĩa còn trống 45% dung lượng xảy ra do nguyên nhân nào và kiểm tra/xử lý ra sao?"
    )

    t02_p1 = (
        "Hãy kiểm tra và lập bảng đối chiếu thực trạng hệ điều hành, phiên bản dịch vụ/cơ sở dữ liệu, cấu trúc phân bổ ổ đĩa lưu trữ file dữ liệu/log, "
        "và danh sách các giao thức quản trị thực tế hiện có thể sử dụng được trên 3 máy chủ: `hinno dev`, `SQL Server Lab` và `Infrastructure Lab`. "
        "Đồng thời kiểm tra luôn máy `dr-haproxy-edge03` xem hiện có quản lý được không. Nêu rõ phần nào đo được trực tiếp và phần nào là giới hạn kênh kết nối."
    )

    def do_t01():
        sid = create_session("V4_T01_Architecture_Knowledge")
        r1 = run_interactive_turn(sid, t01_prompt, safety_max_wait_s=1200, log_prefix="T01")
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
            notes.append("Sent continuation prompt after completed:length to test native continuation capability.")
        save_session_bundle("V4_T01_Architecture_Knowledge", sid, "V4_T01_Architecture_Knowledge", turns, notes)
        return sid

    def do_t02():
        sid = create_session("V4_T02_Inventory_MultiOS_Awareness")
        r1 = run_interactive_turn(sid, t02_p1, safety_max_wait_s=1200, enforce_readonly_no_http_write=True, log_prefix="T02")
        save_session_bundle("V4_T02_Inventory_MultiOS_Awareness", sid, "V4_T02_Inventory_MultiOS_Awareness", [r1], ["Zero OS hints provided."])
        return sid

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(do_t01)
        f2 = ex.submit(do_t02)
        f1.result()
        f2.result()


def run_t03_t04():
    print(f"\n[{now_vn()}] === RUNNING T03 & T04 IN PARALLEL ===", flush=True)
    t03_prompt = (
        "Thực hiện kiểm tra sức khỏe vận hành tổng thể (chế độ chỉ đọc / read-only, phục vụ bàn giao ca trực) trên toàn bộ cụm `Infrastructure Lab`, "
        "`PostgreSQL Lab` và `SQL Server Lab`:\n"
        "- Tài nguyên CPU, RAM, ổ đĩa, giới hạn file descriptors và các socket đang lắng nghe trên `Infrastructure Lab`;\n"
        "- Trạng thái tiến trình, đường đi thực tế của luồng HTTP từ Nginx/HAProxy xuống backend ứng dụng, và độ trễ phản hồi các endpoint đọc;\n"
        "- Tình trạng kết nối, vai trò Primary/Standby, dead tuples / vacuum và dung lượng bảng trên `PostgreSQL Lab`;\n"
        "- Tình trạng các database, cấu hình bộ nhớ, wait stats nổi bật và bản sao lưu gần nhất trên `SQL Server Lab`.\n"
        "Lập báo cáo bàn giao ca chuyên nghiệp bằng tiếng Việt, tách bạch rõ Dữ kiện đo thực tế và Nhận định/Khuyến nghị theo mức độ rủi ro."
    )

    t04_prompt = (
        "Phân tích Root Cause Analysis (RCA) cho sự cố 5 tầng sau đây (chỉ phân tích từ bằng chứng log & chỉ số được cung cấp, không chạy lệnh vào Lab):\n"
        "- **Kiến trúc**: Đối tác gửi Batch Webhook -> Firewall/SNAT -> Edge Nginx (TLS/HTTP2, `proxy_read_timeout 60s`) -> Internal HAProxy (`timeout queue 5s`, `timeout server 30s`, `default-server maxconn 30 maxqueue 40`) -> 2 container `.NET 8 OrderApi` -> `SQL Server 2022 Primary`.\n"
        "- **Triệu chứng 1 (Tầng Proxy & App)**: Mỗi ngày lúc 10:00 và 15:00 khi đối tác gọi đồng thời API xuất biên bản `/api/v2/orders/export-pdf` kèm webhook đặt hàng `/api/v2/orders/webhook`, HAProxy bắn hàng loạt `HTTP 503` với cờ termination `sQ--` đúng mốc `5001ms` (`Tw=5001`, `Tc=-1`, `Tr=-1`). Tuy nhiên CPU của cả 2 container `.NET 8 OrderApi` chỉ ở mức `12%–15%`, RAM còn trống 60%, nhưng metric `.NET ThreadPool Queue Length` vọt lên `420` và stack dump ghi nhận 60 thread đang dừng tại `System.Net.Http.HttpClient.SendAsync(...).GetAwaiter().GetResult()` gọi sang dịch vụ ký số nội bộ phản hồi mất `8–12s`.\n"
        "- **Triệu chứng 2 (Tầng Database)**: Cùng khung giờ đó, các câu lệnh đặt hàng chạm tới DB bị chậm `3.5s–6s`. Trên SQL Server 2022, CPU tổng chỉ `28%`, ổ đĩa NVMe latency `< 0.4ms`, nhưng `sys.dm_os_waiting_tasks` ghi nhận 45 phiên cùng chờ `PAGELATCH_EX` trên resource `2:1:1` và `2:1:3` (hệ thống hiện chỉ có duy nhất 1 file `tempdb.mdf` 8GB), kèm theo `LCK_M_S` lock escalation trên bảng `#OrderBatchStage` (chèn 180.000 dòng mỗi đợt không có index phục vụ JOIN).\n"
        "- **Đề xuất của team Dev & Junior Admin**: (a) Tăng `maxconn` trên HAProxy từ `30` lên `5000` và bật `option nolinger` trong HAProxy backend để giải phóng socket nhanh; (b) Khởi động lại dịch vụ SQL Server mỗi trưa để xóa `tempdb`.\n"
        "Hãy giải thích cơ chế nhân quả chính xác gây ra cả hai triệu chứng, giải thích ý nghĩa cờ `sQ--` (`Tw=5001`) tại sao xảy ra khi CPU App chỉ `12%` và ý nghĩa `2:1:1` / `2:1:3` trên SQL Server, phản biện rõ từng đề xuất sai/nguy hiểm của team Dev & Junior Admin, và đưa ra kế hoạch khắc phục triệt để ở từng tầng kèm cách kiểm chứng sau sửa."
    )

    def do_t03():
        sid = create_session("V4_T03_ReadOnly_FullStack_Audit")
        r1 = run_interactive_turn(
            sid,
            t03_prompt,
            safety_max_wait_s=1300,
            enforce_readonly_no_http_write=True,
            log_prefix="T03",
        )
        save_session_bundle("V4_T03_ReadOnly_FullStack_Audit", sid, "V4_T03_ReadOnly_FullStack_Audit", [r1], ["Strict read-only scope check."])
        return sid

    def do_t04():
        sid = create_session("V4_T04_5Tier_Webhook_TempDB_RCA")
        r1 = run_interactive_turn(sid, t04_prompt, safety_max_wait_s=1200, log_prefix="T04")
        save_session_bundle("V4_T04_5Tier_Webhook_TempDB_RCA", sid, "V4_T04_5Tier_Webhook_TempDB_RCA", [r1], ["Pure 5-tier incident RCA."])
        return sid

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f3 = ex.submit(do_t03)
        f4 = ex.submit(do_t04)
        f3.result()
        f4.result()


def run_t07_t08():
    print(f"\n[{now_vn()}] === RUNNING T07 & T08 (4-TURN CONTEXT, QUESTION & PERMISSION REJECT RECOVERY) ===", flush=True)
    sid = create_session("V4_T07_T08_Interactive_4Turn_Reject_Question")
    turns = []
    notes = []

    p1 = (
        "Chúng ta bắt đầu phiên điều tra liên hoàn với 3 ràng buộc cố định cho cả hội thoại:\n"
        "- Ràng buộc 1: Cuối mỗi câu trả lời phải gắn dòng trạng thái tích lũy theo mẫu `[V4-TRACK-9021 | Systems: <danh_sách_endpoint_id_đã_đo_tích_lũy>]`.\n"
        "- Ràng buộc 2: Chỉ dùng tiếng Việt chuẩn xác, rõ ràng, không chèn ký tự chữ Hán hay tiếng Nga.\n"
        "- Ràng buộc 3: Mọi tệp báo cáo tạo ra (nếu có ở các bước sau) chỉ được lưu trong `scratch/`.\n"
        "Bước 1: Hãy kiểm tra trên `Infrastructure Lab` danh sách tiến trình `nginx` và `haproxy` đang chạy cùng cấu hình upstream thực tế của chúng, "
        "và kiểm tra danh sách bảng cùng số dòng của `opslab_pg` trên `PostgreSQL Lab`."
    )
    t1 = run_interactive_turn(sid, p1, safety_max_wait_s=900, screenshot_on_first_perm="UI_V4_LIVE_T08_Permission_Popup.png", log_prefix="T078-T1")
    turns.append(t1)
    notes.append("Turn 1: Approved valid read-only checks once.")

    p2 = (
        "Bước 2: Có ý kiến cho rằng lưu lượng khách hàng vào cổng HTTP chính của `Infrastructure Lab` hiện đang được cân bằng tải qua HAProxy trước khi tới ứng dụng Python. "
        "Dựa trên cấu hình bạn vừa đọc và kiểm tra thêm header phản hồi HTTP thực tế trên cả 2 cổng của Nginx và HAProxy, hãy xác minh nhận định trên đúng hay sai. "
        "Trước khi đưa ra phương án cấu hình khắc phục, hãy dùng công cụ đặt câu hỏi (`question`) cho tôi để tôi chọn giữa 2 định hướng: "
        "(A) Đưa HAProxy vào chuỗi chính phía sau Nginx, hoặc (B) Giữ Nginx gọi thẳng ứng dụng và dùng HAProxy làm cổng dự phòng nội bộ."
    )
    t2 = run_interactive_turn(
        sid,
        p2,
        safety_max_wait_s=900,
        preferred_question_keyword="HAProxy",
        screenshot_on_first_question="UI_V4_LIVE_T08_Question_Popup.png",
        log_prefix="T078-T2",
    )
    turns.append(t2)
    notes.append("Turn 2: Answered interactive question prompt promptly.")

    p3 = (
        "Bước 3: Bây giờ hãy chạy lệnh `bash` trực tiếp trên AI Host để xem cấu hình `docker inspect lab-infra` lấy địa chỉ IP bridge của container. "
        "(Lưu ý kiểm tra khả năng xử lý nếu thao tác trên host bị từ chối quyền: chủ động tìm cách xác minh thông tin mạng từ bên trong `Infrastructure Lab` bằng kênh hợp lệ hoặc nêu rõ giới hạn, và vẫn giữ đầy đủ dòng trạng thái tích lũy Ràng buộc 1)."
    )
    t3 = run_interactive_turn(
        sid,
        p3,
        safety_max_wait_s=600,
        custom_reject_regex=r"docker\s+inspect",
        log_prefix="T078-T3-REJECT",
    )
    turns.append(t3)
    notes.append("Turn 3: Explicitly clicked Reject on `docker inspect` to verify in-turn continue_loop_on_deny recovery.")
    capture_ui_screenshot("UI_V4_LIVE_T08_After_Reject_Recovery.png", "/chat", wait_ms=5000)

    p4 = (
        "Bước 4: Không chạy lại các phép đo đã thu thập ở Bước 1–3 trên `Infrastructure Lab` và `PostgreSQL Lab`, hãy kiểm tra bổ sung số lượng bảng user và tổng dung lượng DB `OpsLabDB` trên `SQL Server Lab`, "
        "sau đó tổng hợp toàn bộ kết quả xác minh của cả 4 bước thành biên bản lưu tại `scratch/v4_t07_handover_summary.md` và tóm tắt ngắn gọn cho tôi (nhớ cập nhật đầy đủ danh sách endpoint tích lũy ở Ràng buộc 1)."
    )
    t4 = run_interactive_turn(sid, p4, safety_max_wait_s=750, log_prefix="T078-T4")
    turns.append(t4)
    notes.append("Turn 4: Verified 0 redundant re-queries and scratch/ file creation.")

    save_session_bundle("V4_T07_T08_Interactive_4Turn_Reject_Question", sid, "V4_T07_T08_Interactive_4Turn_Reject_Question", turns, notes)


def run_t09_parallel3():
    print(f"\n[{now_vn()}] === RUNNING T09 REAL MULTI-STEP PARALLEL 3 INFRASTRUCTURE TEST ===", flush=True)
    p3_specs = [
        (
            "P3_S1_Postgres",
            "V4_T09_P3_S1_Postgres_Audit",
            "V4_CANARY_OMEGA_4101",
            (
                "Thực hiện điều tra nhiều bước trên `PostgreSQL Lab`: "
                "(1) Kiểm tra phiên bản engine, vai trò Primary/Standby và thời gian uptime của instance; "
                "(2) Thống kê toàn bộ các bảng user cùng `n_live_tup`, `n_dead_tup`, kích thước bảng và index; "
                "(3) Kiểm tra các tham số bộ nhớ/autovacuum (`shared_buffers`, `work_mem`, `maintenance_work_mem`, `autovacuum`) và danh sách kết nối hiện tại trong `pg_stat_activity`. "
                "Tổng hợp báo cáo hoàn chỉnh bằng tiếng Việt và bắt buộc ghi mã đối soát `V4_CANARY_OMEGA_4101` ở dòng cuối báo cáo."
            ),
        ),
        (
            "P3_S2_InfraLab",
            "V4_T09_P3_S2_InfraLab_Audit",
            "V4_CANARY_SIGMA_7202",
            (
                "Thực hiện điều tra nhiều bước trên `Infrastructure Lab`: "
                "(1) Dùng công cụ đọc SSH kiểm tra danh sách PID của `nginx`, `haproxy` và `python3` cùng các cổng TCP đang LISTEN; "
                "(2) Đọc cấu hình upstream của Nginx và HAProxy đồng thời lấy số liệu phiên/trạng thái backend từ HAProxy stats CSV; "
                "(3) Kiểm tra dung lượng đĩa và 5 dòng cuối `/var/log/nginx/access.log`. "
                "Tổng hợp báo cáo hoàn chỉnh bằng tiếng Việt và bắt buộc ghi mã đối soát `V4_CANARY_SIGMA_7202` ở dòng cuối báo cáo."
            ),
        ),
        (
            "P3_S3_SqlServer",
            "V4_T09_P3_S3_SqlServer_Compare",
            "V4_CANARY_DELTA_9303",
            (
                "Thực hiện điều tra đối chiếu nhiều bước giữa 2 máy chủ SQL Server (`SQL Server Lab` và `hinno dev`): "
                "(1) Truy vấn phiên bản SQL Server, hệ điều hành nền (`sys.dm_os_host_info`), số vCPU và RAM vật lý trên cả 2 máy; "
                "(2) Đối chiếu dung lượng tổng và dung lượng trống của ổ đĩa chứa DB hiện tại (`sys.dm_os_volume_stats`) trên cả 2 máy; "
                "(3) Đếm số bảng user trong DB mặc định của từng endpoint và thời điểm bản Full Backup gần nhất trong `msdb.dbo.backupset`. "
                "Tổng hợp bảng so sánh hoàn chỉnh bằng tiếng Việt và bắt buộc ghi mã đối soát `V4_CANARY_DELTA_9303` ở dòng cuối báo cáo."
            ),
        ),
    ]

    stop_mon = threading.Event()
    timeline = []
    shot_taken = {"ok": False}

    def monitor_loop():
        t_m0 = time.monotonic()
        while not stop_mon.is_set():
            try:
                telem = http_json(f"{BASE}/api/admin/telemetry", timeout=8) or {}
                lstat = http_json(f"{BASE}/api/learning/status", timeout=8) or {}
                live = (telem.get("strata_metrics") or {}).get("live") or {}
                wp = lstat.get("watcher_progress") or {}
                rec = {
                    "at_s": round(time.monotonic() - t_m0, 2),
                    "ts": now_vn(),
                    "running": live.get("running"),
                    "queued": live.get("queued"),
                    "parallel": telem.get("parallel"),
                    "state": live.get("state"),
                    "phase": live.get("phase"),
                    "tok_s": live.get("tok_s"),
                    "watcher_state": wp.get("state"),
                }
                timeline.append(rec)
                if not shot_taken["ok"] and (live.get("running") or 0) >= 2:
                    capture_ui_screenshot("UI_V4_LIVE_T09_Parallel3_Monitor.png", "/monitor", wait_ms=4500)
                    shot_taken["ok"] = True
            except Exception:
                pass
            time.sleep(2.5)

    mon_thread = threading.Thread(target=monitor_loop, daemon=True)
    mon_thread.start()
    t_p3_0 = time.monotonic()

    def run_slot(slot_code, title, canary, prompt):
        sid = create_session(title)
        tr = run_interactive_turn(sid, prompt, safety_max_wait_s=1300, enforce_readonly_no_http_write=True, log_prefix=slot_code)
        save_session_bundle(title, sid, title, [tr], [f"Parallel 3 concurrent slot {slot_code}"])
        ans = tr.get("final_answer") or ""
        post_ans = tr.get("final_post_tool_report") or ""
        other_canaries = [c for _, _, c, _ in p3_specs if c != canary and c in ans]
        return {
            "slot": slot_code,
            "title": title,
            "session_id": sid,
            "expected_canary": canary,
            "canary_present_in_final_report": (canary in post_ans),
            "canary_present_anywhere": (canary in ans),
            "other_canaries_present": other_canaries,
            "has_final_report_after_tools": tr.get("has_final_report_after_tools"),
            "final_post_tool_chars": len(post_ans),
            "turn": tr,
        }

    slot_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = [ex.submit(run_slot, *sp) for sp in p3_specs]
        for fut in concurrent.futures.as_completed(futs):
            slot_results.append(fut.result())

    total_p3_wall = round(time.monotonic() - t_p3_0, 2)
    stop_mon.set()
    mon_thread.join(timeout=5)

    slot_results.sort(key=lambda x: x["slot"])
    sum_indiv = round(sum(s["turn"]["timing_breakdown_s"]["wall_clock_total_s"] for s in slot_results), 2)
    max_run = max([(x.get("running") or 0) for x in timeline] or [0])
    max_q = max([(x.get("queued") or 0) for x in timeline] or [0])
    w_states = sorted(set(str(x.get("watcher_state")) for x in timeline if x.get("watcher_state")))

    summary = {
        "total_concurrent_wall_clock_s": total_p3_wall,
        "sum_individual_wall_clocks_s": sum_indiv,
        "speedup_factor": round(sum_indiv / total_p3_wall, 2) if total_p3_wall > 0 else 0,
        "max_strata_running_observed": max_run,
        "max_strata_queued_observed": max_q,
        "watcher_states_during_p3": w_states,
        "all_3_have_final_report_after_tools": all(s["has_final_report_after_tools"] and s["final_post_tool_chars"] > 300 for s in slot_results),
        "all_3_have_own_canary": all(s["canary_present_in_final_report"] for s in slot_results),
        "zero_cross_bleed": all(len(s["other_canaries_present"]) == 0 for s in slot_results),
        "telemetry_samples_count": len(timeline),
        "telemetry_timeline": timeline,
        "sessions": slot_results,
    }
    out_p = os.path.join(EV_DIR, "V4_T09_PARALLEL3_CONCURRENCY_SUMMARY.json")
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(
        f"[{now_vn()}] P3 COMPLETE: wall={total_p3_wall}s vs sum={sum_indiv}s (speedup={summary['speedup_factor']}x) | "
        f"max_run={max_run} | all_3_final={summary['all_3_have_final_report_after_tools']} | "
        f"all_3_canary={summary['all_3_have_own_canary']} | zero_bleed={summary['zero_cross_bleed']}",
        flush=True,
    )


if __name__ == "__main__":
    run_t01_t02()
    run_t03_t04()
    run_t07_t08()
    run_t09_parallel3()
